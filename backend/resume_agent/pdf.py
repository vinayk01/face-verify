from io import BytesIO
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, HRFlowable, ListFlowable, ListItem
from xml.sax.saxutils import escape as e

def build_pdf(d: dict) -> bytes:
    p = d["profile"]
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=16*mm, rightMargin=16*mm,
                            topMargin=14*mm, bottomMargin=14*mm, title=p["name"] + " - Resume")
    name = ParagraphStyle("n", fontName="Helvetica-Bold", fontSize=20, leading=24)
    sub = ParagraphStyle("s", fontName="Helvetica", fontSize=10, textColor=colors.HexColor("#444444"), leading=13)
    h = ParagraphStyle("h", fontName="Helvetica-Bold", fontSize=11, spaceBefore=8, spaceAfter=2, textColor=colors.HexColor("#1f3a5f"))
    b = ParagraphStyle("b", fontName="Helvetica", fontSize=9.5, leading=12.5)
    role = ParagraphStyle("r", fontName="Helvetica-Bold", fontSize=10, leading=13, spaceBefore=4)

    def section(t):
        return [Paragraph(t.upper(), h), HRFlowable(width="100%", thickness=0.6, color=colors.HexColor("#1f3a5f")), Spacer(1, 3)]

    def bl(items):
        return ListFlowable([ListItem(Paragraph(e(x), b), leftIndent=10) for x in items],
                            bulletType="bullet", start="•", leftIndent=10, bulletFontSize=8)

    s = [Paragraph(e(p["name"]), name), Paragraph(e(d["headline"]), sub), Paragraph(e(p["contact"]), sub)]
    s += section("Summary") + [Paragraph(e(d["summary"]), b)]
    s += section("Key Skills") + [Paragraph(e(" | ".join(d["skills"][:28])), b)]
    job = p["experience"][0]
    s += section("Experience")
    s += [Paragraph(f'{e(job["title"])} - {e(job["company"])} <font size=9 color="#555555">({e(job["dates"])})</font>', role), bl(d["bullets"])]
    for j in p["other_experience"]:
        s += [Paragraph(f'{e(j["title"])} - {e(j["company"])} <font size=9 color="#555555">({e(j["dates"])})</font>', role), bl(j["bullets"])]
    s += section("Education") + [Paragraph(e(p["education"]), b)]
    doc.build(s)
    return buf.getvalue()
