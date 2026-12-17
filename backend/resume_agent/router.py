from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel
from .agent import tailor
from .pdf import build_pdf

router = APIRouter()

class JD(BaseModel):
    job_description: str

@router.post("/generate")   # add your login dependency here, e.g. dependencies=[Depends(get_current_user)]
def generate(req: JD):
    if len(req.job_description.strip()) < 50:
        raise HTTPException(400, "Paste a full job description")
    try:
        d = tailor(req.job_description)
    except Exception as ex:
        raise HTTPException(502, f"LLM error: {ex}")
    return Response(build_pdf(d), media_type="application/pdf", headers={
        "Content-Disposition": 'attachment; filename="resume_tailored.pdf"',
        "X-Missing-Keywords": ", ".join(d["missing"]).encode("ascii", "ignore").decode(),
        "Access-Control-Expose-Headers": "X-Missing-Keywords"})
