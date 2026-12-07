import secrets
from datetime import datetime, timedelta, timezone

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse
#from pydantic import BaseModel, EmailStr
from sqlalchemy import func, select
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import pipeline
from .config import settings
from .db import Base, engine, get_db
from .models import AuditEvent, UsedChallenge, User, now
from .security import (current_user, decrypt_template, encrypt_template, hash_password,
                       make_token, read_token, verified_user, verify_password)

CONSENT_VERSION = "2026-12"
FALLBACK = "password_login"

app = FastAPI(title="Face verification")


@app.on_event("startup")
def startup():
    Base.metadata.create_all(engine)  # use Alembic migrations in production
    pipeline.preload()


def audit(db: Session, request: Request, user_id, event, outcome, reason=None):
    ip = request.client.host if request.client else None
    db.add(AuditEvent(user_id=user_id, event=event, outcome=outcome, reason=reason, ip=ip))
    db.commit()


def fail(reason: str, status: int = 200):
    return JSONResponse({"ok": False, "reason": reason, "fallback": FALLBACK}, status_code=status)


# ---------------- auth ----------------
class Credentials(BaseModel):
    email: EmailStr
    password: str


@app.post("/auth/register")
def register(body: Credentials, db: Session = Depends(get_db)):
    if len(body.password) < 8:
        raise HTTPException(400, "Password must be at least 8 characters.")
    db.add(User(email=body.email.lower(), password_hash=hash_password(body.password)))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Email already registered.")
    return {"ok": True}


@app.post("/auth/login")
def login(body: Credentials, request: Request, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if not user or not verify_password(body.password, user.password_hash):
        audit(db, request, user.id if user else None, "login", "failure", "bad_credentials")
        raise HTTPException(401, "Wrong email or password.")
    audit(db, request, user.id, "login", "success")
    return {"token": make_token(user.id, "session", 3600)}


@app.get("/me")
def me(user: User = Depends(current_user)):
    return {"email": user.email, "enrolled": user.face_template is not None}


# ---------------- challenge ----------------
@app.post("/face/challenge")
def challenge(mode: str, user: User = Depends(current_user)):
    if mode not in ("enroll", "verify"):
        raise HTTPException(400, "bad_mode")
    token = make_token(user.id, "face_challenge", settings.challenge_ttl_seconds,
                       mode=mode, action=secrets.choice(["left", "right"]),
                       nonce=secrets.token_hex(16))
    data = read_token(token, "face_challenge")
    return {"challenge": token, "action": data["action"], "expires_in": settings.challenge_ttl_seconds}


def consume_challenge(db: Session, user: User, token: str, mode: str) -> str:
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


# ---------------- enroll ----------------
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
    action = consume_challenge(db, user, challenge, "enroll")
    try:
        embedding = pipeline.process(neutral.file.read(), turned.file.read(), action)
    except pipeline.PipelineError as e:
        audit(db, request, user.id, "enroll", "failure", e.code)
        return fail(e.code)
    user.face_template = encrypt_template(embedding)
    user.consent_at = now()
    user.consent_version = CONSENT_VERSION
    db.commit()
    audit(db, request, user.id, "enroll", "success")
    return {"ok": True}


# ---------------- verify (1:1 against this account only) ----------------
def recent_failures(db: Session, user_id: int) -> int:
    since = datetime.now(timezone.utc) - timedelta(minutes=settings.lockout_minutes)
    return db.scalar(
        select(func.count()).select_from(AuditEvent).where(
            AuditEvent.user_id == user_id, AuditEvent.event == "verify",
            AuditEvent.outcome == "failure", AuditEvent.created_at > since)
    ) or 0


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
        audit(db, request, user.id, "verify", "failure", "locked_out")
        return fail("locked_out", 429)

    action = consume_challenge(db, user, challenge, "verify")
    try:
        probe = pipeline.process(neutral.file.read(), turned.file.read(), action)
    except pipeline.PipelineError as e:
        audit(db, request, user.id, "verify", "failure", e.code)
        return fail(e.code)

    if pipeline.cosine(probe, decrypt_template(user.face_template)) < settings.match_threshold:
        audit(db, request, user.id, "verify", "failure", "no_match")
        return fail("no_match")

    audit(db, request, user.id, "verify", "success")
    return {"ok": True, "verified_token": make_token(user.id, "face_verified", 300)}


# ---------------- delete biometric data ----------------
@app.delete("/face")
def delete_face(request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    user.face_template = None
    user.consent_at = None
    user.consent_version = None
    db.commit()
    audit(db, request, user.id, "delete", "success")
    return {"ok": True}


# ---------------- page that is only available after a face match ----------------
@app.get("/secure/hello")
def secure_hello(user: User = Depends(verified_user)):
    return {"message": f"Welcome, {user.email}", "face_verified": True}

class AssistantQuestion(BaseModel):
    question: str = Field(min_length=1, max_length=500)


@app.post("/assistant/ask")
def ask_assistant(body: AssistantQuestion, user: User = Depends(current_user)):
    import json
    import urllib.error
    import urllib.request

    payload = json.dumps({
        "model": "llama3.2:1b",
        "prompt": body.question,
        "stream": False,
    }).encode()

    request = urllib.request.Request(
        "http://172.20.215.61:11434/api/generate",
        data=payload,
        headers={"Content-Type": "application/json"},
    )

    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            result = json.loads(response.read())
    except (urllib.error.URLError, TimeoutError) as error:
        raise HTTPException(502, "The language model is unavailable.") from error

    return {"answer": result["response"]}
