
import secrets
import json
import urllib.error
import urllib.request

from datetime import datetime, timedelta, timezone

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from pydantic import BaseModel, EmailStr, Field

from . import pipeline
from .config import settings
from .db import Base, engine, get_db
from .models import (
    AuditEvent,
    UsedChallenge,
    User,
    ChatConversation,
    ChatMessage,
    now,
)
from .security import (
    current_user,
    decrypt_template,
    encrypt_template,
    hash_password,
    make_token,
    read_token,
    verified_user,
    verify_password,
)


CONSENT_VERSION = "2026-12"
FALLBACK = "password_login"

OLLAMA_URL = "http://172.20.215.61:11434/api/chat"
OLLAMA_MODEL = "llama3.2:1b"

app = FastAPI(title="Face verification")


# --------------------------------------------------
# Face login rate limiting
# --------------------------------------------------

_face_login_last_request = {}
FACE_LOGIN_COOLDOWN_SECONDS = 2.0


def face_login_rate_limited(request: Request, email: str) -> bool:
    now_ts = __import__("time").monotonic()
    ip = request.client.host if request.client else "unknown"

    key = (ip, email.strip().lower())
    previous = _face_login_last_request.get(key, 0.0)

    if now_ts - previous < FACE_LOGIN_COOLDOWN_SECONDS:
        return True

    _face_login_last_request[key] = now_ts
    return False


# --------------------------------------------------
# Startup
# --------------------------------------------------

@app.on_event("startup")
def startup():
    Base.metadata.create_all(engine)
    pipeline.preload()


# --------------------------------------------------
# Audit logging
# --------------------------------------------------

def audit(db: Session, request: Request, user_id, event, outcome, reason=None):
    ip = request.client.host if request.client else None

    db.add(
        AuditEvent(
            user_id=user_id,
            event=event,
            outcome=outcome,
            reason=reason,
            ip=ip,
        )
    )
    db.commit()


def fail(reason: str, status: int = 200):
    return JSONResponse(
        {"ok": False, "reason": reason, "fallback": FALLBACK},
        status_code=status,
    )


# --------------------------------------------------
# Authentication
# --------------------------------------------------

class Credentials(BaseModel):
    email: EmailStr
    password: str


@app.post("/auth/register")
def register(
    body: Credentials,
    db: Session = Depends(get_db),
):
    if len(body.password) < 8:
        raise HTTPException(
            400,
            "Password must be at least 8 characters.",
        )

    db.add(
        User(
            email=body.email.lower(),
            password_hash=hash_password(body.password),
        )
    )

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Email already registered.")

    return {"ok": True}


@app.post("/auth/login")
def login(
    body: Credentials,
    request: Request,
    db: Session = Depends(get_db),
):
    user = db.scalar(
        select(User).where(User.email == body.email.lower())
    )

    if not user or not verify_password(
        body.password,
        user.password_hash,
    ):
        audit(
            db,
            request,
            user.id if user else None,
            "login",
            "failure",
            "bad_credentials",
        )
        raise HTTPException(401, "Wrong email or password.")

    audit(db, request, user.id, "login", "success")

    return {"token": make_token(user.id, "session", 3600)}


@app.get("/me")
def me(user: User = Depends(current_user)):
    return {
        "email": user.email,
        "enrolled": user.face_template is not None,
    }


# --------------------------------------------------
# Face challenge
# --------------------------------------------------

@app.post("/face/challenge")
def challenge(
    mode: str,
    user: User = Depends(current_user),
):
    if mode not in ("enroll", "verify"):
        raise HTTPException(400, "bad_mode")

    token = make_token(
        user.id,
        "face_challenge",
        settings.challenge_ttl_seconds,
        mode=mode,
        action=secrets.choice(["left", "right"]),
        nonce=secrets.token_hex(16),
    )

    data = read_token(token, "face_challenge")

    return {
        "challenge": token,
        "action": data["action"],
        "expires_in": settings.challenge_ttl_seconds,
    }


def consume_challenge(
    db: Session,
    user: User,
    token: str,
    mode: str,
) -> str:

    data = read_token(token, "face_challenge")

    if data["sub"] != str(user.id) or data["mode"] != mode:
        raise HTTPException(401, "challenge_mismatch")

    db.add(UsedChallenge(nonce=data["nonce"]))

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(401, "challenge_already_used")

    return data["action"]


# --------------------------------------------------
# Face enrollment
# --------------------------------------------------

@app.post("/face/enroll")
def enroll(
    request: Request,
    challenge: str = Form(...),
    consent: bool = Form(...),
    neutral: UploadFile = File(...),
    turned: UploadFile = File(...),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):

    if not consent:
        raise HTTPException(400, "consent_required")

    action = consume_challenge(
        db,
        user,
        challenge,
        "enroll",
    )

    try:
        embedding = pipeline.process(
            neutral.file.read(),
            turned.file.read(),
            action,
        )

    except pipeline.PipelineError as e:
        audit(db, request, user.id, "enroll", "failure", e.code)
        return fail(e.code)

    user.face_template = encrypt_template(embedding)
    user.consent_at = now()
    user.consent_version = CONSENT_VERSION

    db.commit()

    audit(db, request, user.id, "enroll", "success")

    return {"ok": True}


# --------------------------------------------------
# Face verification failure counts
# --------------------------------------------------

def recent_failures(db: Session, user_id: int) -> int:

    since = datetime.now(timezone.utc) - timedelta(
        minutes=settings.lockout_minutes
    )

    return db.scalar(
        select(func.count())
        .select_from(AuditEvent)
        .where(
            AuditEvent.user_id == user_id,
            AuditEvent.event == "verify",
            AuditEvent.outcome == "failure",
            AuditEvent.created_at > since,
        )
    ) or 0


def recent_face_login_failures(
    db: Session,
    user_id: int,
) -> int:

    since = datetime.now(timezone.utc) - timedelta(
        minutes=settings.lockout_minutes
    )

    return db.scalar(
        select(func.count())
        .select_from(AuditEvent)
        .where(
            AuditEvent.user_id == user_id,
            AuditEvent.event == "face_login",
            AuditEvent.outcome == "failure",
            AuditEvent.created_at > since,
        )
    ) or 0


# --------------------------------------------------
# Face login
# --------------------------------------------------

@app.post("/auth/face/login")
def face_login(
    request: Request,
    email: str = Form(...),
    image: UploadFile = File(...),
    db: Session = Depends(get_db),
):

    if face_login_rate_limited(request, email):
        return fail("scan_too_soon", 429)

    user = db.scalar(
        select(User).where(
            User.email == email.strip().lower()
        )
    )

    if not user or user.face_template is None:
        audit(
            db,
            request,
            user.id if user else None,
            "face_login",
            "failure",
            "authentication_failed",
        )
        return fail("face_login_failed", 401)

    if recent_face_login_failures(db, user.id) >= settings.max_failed_attempts:
        audit(
            db,
            request,
            user.id,
            "face_login",
            "failure",
            "locked_out",
        )
        return fail("locked_out", 429)

    try:
        enrolled_embedding = decrypt_template(user.face_template)

        pipeline.process_login(
            image.file.read(),
            enrolled_embedding,
        )

    except pipeline.PipelineError as e:

        if e.code in {
            "no_face",
            "no_suitable_face",
            "face_too_small",
            "blurry",
            "bad_lighting",
            "low_confidence",
            "face_not_frontal",
        }:
            return fail(e.code)

        if e.code != "face_login_failed":
            audit(
                db,
                request,
                user.id,
                "face_login",
                "failure",
                e.code,
            )

        return fail(
            e.code,
            401 if e.code == "face_login_failed" else 400,
        )

    audit(db, request, user.id, "face_login", "success")

    return {
        "ok": True,
        "token": make_token(user.id, "session", 3600),
        "verified_token": make_token(
            user.id,
            "face_verified",
            300,
        ),
    }


# --------------------------------------------------
# Face verification
# --------------------------------------------------

@app.post("/face/verify")
def verify(
    request: Request,
    challenge: str = Form(...),
    neutral: UploadFile = File(...),
    turned: UploadFile = File(...),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):

    if user.face_template is None:
        return fail("not_enrolled")

    if recent_failures(db, user.id) >= settings.max_failed_attempts:
        audit(
            db,
            request,
            user.id,
            "verify",
            "failure",
            "locked_out",
        )
        return fail("locked_out", 429)

    action = consume_challenge(
        db,
        user,
        challenge,
        "verify",
    )

    try:
        probe = pipeline.process(
            neutral.file.read(),
            turned.file.read(),
            action,
        )

    except pipeline.PipelineError as e:
        audit(db, request, user.id, "verify", "failure", e.code)
        return fail(e.code)

    if pipeline.cosine(
        probe,
        decrypt_template(user.face_template),
    ) < settings.match_threshold:

        audit(
            db,
            request,
            user.id,
            "verify",
            "failure",
            "no_match",
        )
        return fail("no_match")

    audit(db, request, user.id, "verify", "success")

    return {
        "ok": True,
        "verified_token": make_token(
            user.id,
            "face_verified",
            300,
        ),
    }


# --------------------------------------------------
# Delete biometric data
# --------------------------------------------------

@app.delete("/face")
def delete_face(
    request: Request,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):

    user.face_template = None
    user.consent_at = None
    user.consent_version = None

    db.commit()

    audit(db, request, user.id, "delete", "success")

    return {"ok": True}


# --------------------------------------------------
# Secure page
# --------------------------------------------------

@app.get("/secure/hello")
def secure_hello(user: User = Depends(verified_user)):
    return {
        "message": f"Welcome, {user.email}",
        "face_verified": True,
    }


# --------------------------------------------------
# AI Assistant request model
# --------------------------------------------------

class AssistantQuestion(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    conversation_id: int | None = None


# --------------------------------------------------
# List conversations belonging to logged-in user
# --------------------------------------------------

@app.get("/assistant/conversations")
def list_conversations(
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):

    conversations = db.scalars(
        select(ChatConversation)
        .where(ChatConversation.user_id == user.id)
        .order_by(ChatConversation.updated_at.desc())
    ).all()

    return {
        "conversations": [
            {
                "id": chat.id,
                "title": chat.title,
                "created_at": chat.created_at.isoformat(),
                "updated_at": chat.updated_at.isoformat(),
            }
            for chat in conversations
        ]
    }


# --------------------------------------------------
# Get messages from a conversation
# --------------------------------------------------

@app.get("/assistant/conversations/{conversation_id}")
def get_conversation(
    conversation_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):

    conversation = db.scalar(
        select(ChatConversation).where(
            ChatConversation.id == conversation_id,
            ChatConversation.user_id == user.id,
        )
    )

    if not conversation:
        raise HTTPException(404, "Conversation not found.")

    messages = db.scalars(
        select(ChatMessage)
        .where(
            ChatMessage.conversation_id == conversation.id
        )
        .order_by(
            ChatMessage.created_at.asc(),
            ChatMessage.id.asc(),
        )
    ).all()

    return {
        "conversation": {
            "id": conversation.id,
            "title": conversation.title,
        },
        "messages": [
            {
                "id": message.id,
                "role": message.role,
                "content": message.content,
                "created_at": message.created_at.isoformat(),
            }
            for message in messages
        ],
    }


# --------------------------------------------------
# Ask AI Assistant with conversation memory
# --------------------------------------------------

@app.post("/assistant/ask")
def ask_assistant(
    body: AssistantQuestion,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):

    question = body.question.strip()

    if not question:
        raise HTTPException(400, "Question cannot be empty.")

    # Find existing conversation or create a new one.
    if body.conversation_id is not None:

        conversation = db.scalar(
            select(ChatConversation).where(
                ChatConversation.id == body.conversation_id,
                ChatConversation.user_id == user.id,
            )
        )

        if not conversation:
            raise HTTPException(404, "Conversation not found.")

    else:

        conversation = ChatConversation(
            user_id=user.id,
            title=question[:60],
        )

        db.add(conversation)
        db.flush()

    # Load the latest 20 messages.
    previous_messages = db.scalars(
        select(ChatMessage)
        .where(
            ChatMessage.conversation_id == conversation.id
        )
        .order_by(ChatMessage.id.desc())
        .limit(10)
    ).all()

    previous_messages.reverse()

    # Prepare conversation context for Ollama.
    ollama_messages = [
        {
            "role": message.role,
            "content": message.content,
        }
        for message in previous_messages
    ]

    ollama_messages.append(
        {
            "role": "user",
            "content": question,
        }
    )

    payload = json.dumps({
        "model": OLLAMA_MODEL,
        "messages": ollama_messages,
        "stream": False,
        "keep_alive": "30m",
        "options": {"num_predict": 300, "num_ctx": 2048},
    }).encode()

    ollama_request = urllib.request.Request(
        OLLAMA_URL,
        data=payload,
        headers={
            "Content-Type": "application/json",
        },
    )

    try:

        with urllib.request.urlopen(
            ollama_request,
            timeout=120,
        ) as response:

            result = json.loads(response.read())

        answer = result["message"]["content"]

        if not isinstance(answer, str) or not answer.strip():
            raise ValueError("Empty model response")

    except (
        urllib.error.URLError,
        TimeoutError,
        KeyError,
        ValueError,
    ) as error:

        db.rollback()

        raise HTTPException(
            502,
            "The language model is unavailable or returned an invalid response.",
        ) from error

    # Save user question and assistant answer together.
    try:

        db.add(
            ChatMessage(
                conversation_id=conversation.id,
                role="user",
                content=question,
            )
        )

        db.add(
            ChatMessage(
                conversation_id=conversation.id,
                role="assistant",
                content=answer,
            )
        )

        conversation.updated_at = now()

        db.commit()

    except Exception:

        db.rollback()

        raise HTTPException(
            500,
            "Unable to save the conversation.",
        )

    return {
        "conversation_id": conversation.id,
        "answer": answer,
    }



