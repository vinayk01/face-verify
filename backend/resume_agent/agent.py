import json, os
import httpx

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
MODEL = os.getenv("OLLAMA_MODEL", "llama3.2:3b")
PROFILE = os.path.join(os.path.dirname(__file__), "profile.json")

SYS_JD = ('You analyse job descriptions. Reply ONLY with JSON: '
          '{"role_title": str, "keywords": [up to 20 important skills/tools/technologies from the JD]}')

SYS_TAILOR = ('You tailor a resume to a job description. Use ONLY facts given. Never invent skills, '
              'employers, numbers or years. Reply ONLY with JSON: '
              '{"headline": str (short job title line matching the role), '
              '"summary": str (2-3 sentences, built only from the base summary and listed skills), '
              '"skill_order": [skills copied exactly from the list, most relevant to the JD first], '
              '"bullet_order": [bullet ids, most relevant to the JD first]}')


def _chat(system, user):
    r = httpx.post(f"{OLLAMA_URL}/api/chat", timeout=600, json={
        "model": MODEL, "stream": False, "format": "json",
        "options": {"temperature": 0.2, "num_ctx": 8192},
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": user}]})
    r.raise_for_status()
    try:
        return json.loads(r.json()["message"]["content"])
    except Exception:
        return {}


def _score(text, kws):
    t = text.lower()
    return sum(1 for k in kws if k.lower() in t)


def tailor(jd: str) -> dict:
    p = json.load(open(PROFILE))
    job = p["experience"][0]
    jd = jd.strip()[:6000]

    info = _chat(SYS_JD, "JOB DESCRIPTION:\n" + jd)
    kws = [k for k in info.get("keywords", []) if isinstance(k, str)][:25]

    bullets = {b["id"]: b["text"] for b in job["bullets"]}
    out = _chat(SYS_TAILOR,
        f"JD role: {info.get('role_title','')}\nJD keywords: {kws}\n"
        f"BASE SUMMARY: {p['base_summary']}\nSKILLS: {p['skills']}\n"
        "BULLETS:\n" + "\n".join(f"{i}: {t}" for i, t in bullets.items()))

    # --- guardrails: keep only real skills / real bullet ids, then fill gaps by keyword score
    skills = [s for s in out.get("skill_order", []) if s in p["skills"]]
    skills += sorted([s for s in p["skills"] if s not in skills], key=lambda s: -_score(s, kws))
    order = [i for i in out.get("bullet_order", []) if i in bullets]
    order += sorted([i for i in bullets if i not in order], key=lambda i: -_score(bullets[i], kws))

    blob = (json.dumps(p)).lower()
    missing = [k for k in kws if k.lower() not in blob]

    summary = out.get("summary") if isinstance(out.get("summary"), str) and out.get("summary") else p["base_summary"]
    headline = out.get("headline") if isinstance(out.get("headline"), str) and out.get("headline") else p["headline"]
    return {"profile": p, "headline": headline, "summary": summary, "skills": skills,
            "bullets": [bullets[i] for i in order], "missing": missing}
