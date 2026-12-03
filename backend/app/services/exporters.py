"""PDF / DOCX / TXT renderers for resume content.

Layouts are single-column, text-selectable and ATS-parseable: no tables, no
text boxes, no headers/footers, real bullet lists.
"""
from __future__ import annotations

import io
import re
from typing import Iterable

from app.models.schemas import ResumeContent

SECTIONS = {
    "summary": "Professional Summary",
    "skills": "Technical Skills",
    "experience": "Professional Experience",
    "projects": "Projects",
    "education": "Education",
    "certifications": "Certifications",
    "publications": "Publications",
    "awards": "Awards & Achievements",
    "activities": "Activities",
}

_UNICODE_CACHE: dict[str, tuple[str, str]] = {}


def _unicode_font_pair(sample: str) -> tuple[str, str] | None:
    """Pick a system TrueType font that can actually draw non-Latin scripts.

    ReportLab's built-in Helvetica only covers WinAnsi, so Devanagari/CJK/Arabic
    text would silently render as empty boxes. If such characters appear we
    register a Unicode-capable system font instead.
    """
    if not any(ord(ch) > 0x24F for ch in sample):
        return None
    if "fonts" in _UNICODE_CACHE:
        return _UNICODE_CACHE["fonts"]
    from pathlib import Path

    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    win = Path(r"C:\Windows\Fonts")
    candidates = [
        ("NirmalaUI", win / "NIRMALA.TTF", win / "NIRMALAB.TTF"),
        ("SegoeUI", win / "segoeui.ttf", win / "segoeuib.ttf"),
        ("ArialUnicode", win / "ARIALUNI.TTF", win / "ARIALUNI.TTF"),
        ("DejaVuSans", Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
         Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")),
    ]
    for name, regular, bold in candidates:
        try:
            if regular.exists():
                pdfmetrics.registerFont(TTFont(name, str(regular)))
                bold_name = name
                if bold.exists():
                    pdfmetrics.registerFont(TTFont(name + "-Bold", str(bold)))
                    bold_name = name + "-Bold"
                _UNICODE_CACHE["fonts"] = (name, bold_name)
                return _UNICODE_CACHE["fonts"]
        except Exception:  # noqa: BLE001
            continue
    return None


FONT_MAP = {
    "inter": "Helvetica", "helvetica": "Helvetica", "arial": "Helvetica",
    "jetbrains mono": "Courier", "courier": "Courier", "mono": "Courier",
    "times": "Times-Roman", "georgia": "Times-Roman", "serif": "Times-Roman",
    "calibri": "Helvetica", "source sans": "Helvetica",
}


def _coerce(content: ResumeContent | dict) -> ResumeContent:
    return content if isinstance(content, ResumeContent) else ResumeContent.model_validate(content or {})


def _meta_suffix(title: str, parts: list[str], sep: str = " — ") -> str:
    """Append only the metadata that is not already inside the title.

    Source resumes often bake the year/issuer into the text ("Granted 2 patents
    (2026): ..."), which used to render as "… — 2026, 2026".
    """
    low = (title or "").lower()
    keep: list[str] = []
    for part in parts:
        if not part:
            continue
        for piece in re.split(r"\s*[/,]\s*", str(part)):
            if piece and piece.lower() not in low and piece not in keep:
                keep.append(piece)
    return (sep + ", ".join(keep)) if keep else ""


def _order(c: ResumeContent) -> list[str]:
    order = [s for s in c.section_order if s]
    return order or ["summary", "skills", "experience", "projects", "education", "certifications"]


def _daterange(start: str, end: str) -> str:
    return " – ".join(x for x in (start, end) if x)


def _flatten(text: str) -> str:
    return re.sub(r"\s*\n\s*", " ", text or "").strip()


# ---------------------------------------------------------------------------
# DOCX
# ---------------------------------------------------------------------------
def to_docx(content: ResumeContent | dict, layout: dict | None = None) -> bytes:
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Mm, Pt, RGBColor

    c = _coerce(content)
    layout = layout or {}
    doc = Document()

    section = doc.sections[0]
    margin = Mm(float(layout.get("margin_mm", 16)))
    section.top_margin = section.bottom_margin = margin
    section.left_margin = section.right_margin = margin
    if layout.get("page_size", "a4") == "letter":
        section.page_width, section.page_height = Mm(215.9), Mm(279.4)

    base_size = Pt(float(layout.get("font_size", 10)))
    style = doc.styles["Normal"]
    style.font.name = FONT_MAP.get(str(layout.get("font_family", "inter")).lower(), "Helvetica")
    style.font.size = base_size
    style.paragraph_format.space_after = Pt(0)
    style.paragraph_format.line_spacing = float(layout.get("line_spacing", 1.15))

    accent = str(layout.get("accent", "#1f6feb")).lstrip("#")
    try:
        accent_rgb = RGBColor.from_string(accent.upper())
    except Exception:  # noqa: BLE001
        accent_rgb = RGBColor(0x1F, 0x6F, 0xEB)

    def heading(text: str) -> None:
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(8)
        p.paragraph_format.space_after = Pt(3)
        run = p.add_run(text.upper() if layout.get("heading_style") == "caps" else text)
        run.bold = True
        run.font.size = Pt(base_size + 1)
        run.font.color.rgb = accent_rgb
        pPr = p._p.get_or_add_pPr()
        borders = OxmlElement("w:pBdr")
        bottom = OxmlElement("w:bottom")
        bottom.set(qn("w:val"), "single")
        bottom.set(qn("w:sz"), "6")
        bottom.set(qn("w:space"), "1")
        bottom.set(qn("w:color"), accent)
        borders.append(bottom)
        pPr.append(borders)

    def bullet(text: str) -> None:
        p = doc.add_paragraph(text, style="List Bullet")
        p.paragraph_format.space_after = Pt(1)
        p.paragraph_format.left_indent = Mm(5)
        for r in p.runs:
            r.font.size = base_size

    def meta_line(left: str, right: str, sub: str = "") -> None:
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(4)
        tab_stops = p.paragraph_format.tab_stops
        tab_stops.add_tab_stop(Mm(178 if layout.get("page_size") != "letter" else 190),
                               alignment=2)  # right
        r = p.add_run(left)
        r.bold = True
        r.font.size = Pt(base_size)
        if right:
            p.add_run("\t" + right).italic = True
        if sub:
            sp = doc.add_paragraph()
            sp.paragraph_format.space_after = Pt(2)
            sr = sp.add_run(sub)
            sr.italic = True
            sr.font.size = Pt(base_size - 0.5)

    # Header
    p = c.personal
    if p.name:
        hp = doc.add_paragraph()
        hp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = hp.add_run(p.name)
        run.bold = True
        run.font.size = Pt(base_size + 8)
    if c.headline or p.title:
        sp = doc.add_paragraph()
        sp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = sp.add_run(c.headline or p.title)
        run.font.size = Pt(base_size + 1)
    contact = [x for x in (p.email, p.phone, p.location) if x] + [l.url for l in p.links if l.url]
    if contact:
        cp = doc.add_paragraph()
        cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        cr = cp.add_run(" • ".join(contact))
        cr.font.size = Pt(base_size - 0.5)
        cp.paragraph_format.space_after = Pt(4)

    for key in _order(c):
        if key == "summary" and c.summary:
            heading(SECTIONS["summary"])
            doc.add_paragraph(_flatten(c.summary))
        elif key == "skills" and c.skills:
            heading(SECTIONS["skills"])
            for g in c.skills:
                para = doc.add_paragraph()
                r = para.add_run(f"{g.group}: ")
                r.bold = True
                para.add_run(", ".join(g.items))
        elif key == "experience" and c.experience:
            heading(SECTIONS["experience"])
            for e in c.experience:
                meta_line(f"{e.role} — {e.company}" if e.role else e.company,
                          _daterange(e.start, e.end), e.location)
                for b in e.bullets:
                    bullet(b)
        elif key == "projects" and c.projects:
            heading(SECTIONS["projects"])
            for pr in c.projects:
                meta_line(pr.name, pr.link or pr.subtitle)
                for b in pr.bullets:
                    bullet(b)
        elif key == "education" and c.education:
            heading(SECTIONS["education"])
            for ed in c.education:
                degree = " ".join(x for x in (ed.degree, ed.field) if x)
                meta_line(ed.institution, _daterange(ed.start, ed.end), degree)
                for d in ed.details:
                    bullet(d)
        elif key == "certifications" and c.certifications:
            heading(SECTIONS["certifications"])
            for cert in c.certifications:
                bullet(f"{cert.name}{_meta_suffix(cert.name, [cert.issuer, cert.year])}")
        elif key == "publications" and c.publications:
            heading(SECTIONS["publications"])
            for pub in c.publications:
                bullet(f"{pub.title}{_meta_suffix(pub.title, [pub.venue, pub.year])}")
        elif key == "awards" and c.awards:
            heading(SECTIONS["awards"])
            for a in c.awards:
                bullet(f"{a.title}{_meta_suffix(a.title, [a.issuer, a.year])}")
        elif key == "activities" and c.activities:
            heading(SECTIONS["activities"])
            for a in c.activities:
                bullet(f"{a.title} {a.details}".strip())

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# PDF (ReportLab, selectable text, single column)
# ---------------------------------------------------------------------------
def _count_pages(pdf_bytes: bytes) -> int:
    try:
        from pypdf import PdfReader
        import io as _io
        return len(PdfReader(_io.BytesIO(pdf_bytes)).pages)
    except Exception:  # noqa: BLE001
        return 99


def to_pdf_fitted(content: ResumeContent | dict, layout: dict | None = None,
                  target_pages: int = 1) -> tuple[bytes, int, dict, bool]:
    """Render PDF and shrink type/margins until it fits the page budget.

    Returns (pdf, pages, layout_used, shrank). Recruiters rarely read past page
    one for early-career profiles, so the default target is a single page.
    """
    current = dict(layout or {})
    current.setdefault("font_size", 10)
    current.setdefault("margin_mm", 16)
    current.setdefault("line_spacing", 1.25)
    data = _build_pdf(content, current)
    pages = _count_pages(data)
    shrank = False
    attempts = 0
    while pages > target_pages and attempts < 10:
        fs = float(current["font_size"])
        mg = float(current["margin_mm"])
        ls = float(current["line_spacing"])
        if fs <= 8.5 and mg <= 10 and ls <= 1.08:
            break
        current["font_size"] = round(max(8.5, fs - 0.4), 2)
        current["margin_mm"] = round(max(10.0, mg - 1.0), 2)
        current["line_spacing"] = round(max(1.05, ls - 0.04), 2)
        shrank = True
        data = _build_pdf(content, current)
        pages = _count_pages(data)
        attempts += 1
    return data, pages, current, shrank


def to_pdf(content: ResumeContent | dict, layout: dict | None = None) -> bytes:
    """Unfitted render (kept for tests and callers that manage pagination)."""
    return _build_pdf(content, layout)


def _build_pdf(content: ResumeContent | dict, layout: dict | None = None) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
    from reportlab.lib.pagesizes import A4, LETTER
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import (
        HRFlowable, ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer,
    )

    c = _coerce(content)
    layout = layout or {}
    page = LETTER if layout.get("page_size") == "letter" else A4
    margin = float(layout.get("margin_mm", 16)) * mm
    base = float(layout.get("font_size", 10))
    font = FONT_MAP.get(str(layout.get("font_family", "inter")).lower(), "Helvetica")
    bold = {"Helvetica": "Helvetica-Bold", "Times-Roman": "Times-Bold",
            "Courier": "Courier-Bold"}.get(font, "Helvetica-Bold")
    sample = " ".join([
        c.personal.name, c.personal.location, c.summary, c.headline,
        *[x for e in c.experience for x in [e.company, e.role, *e.bullets]],
        *[x for p_ in c.projects for x in [p_.name, p_.subtitle, *p_.bullets]],
        *[x for g in c.skills for x in [g.group, *g.items]],
        *[x for ed in c.education for x in [ed.institution, ed.degree, *ed.details]],
        *[x.name for x in c.certifications], *[x.title for x in c.publications],
        *[x.title for x in c.awards], *[x.title for x in c.activities],
    ])
    unicode_pair = _unicode_font_pair(sample)
    if unicode_pair:
        font, bold = unicode_pair
    accent_hex = str(layout.get("accent", "#1f6feb"))
    try:
        accent = colors.HexColor(accent_hex)
    except Exception:  # noqa: BLE001
        accent = colors.HexColor("#1f6feb")

    name_style = ParagraphStyle("name", fontName=bold, fontSize=base + 8, leading=(base + 8) * 1.15,
                                alignment=TA_CENTER, spaceAfter=1)
    head_style = ParagraphStyle("head", fontName=font, fontSize=base, leading=base * 1.25,
                                alignment=TA_CENTER, textColor=colors.HexColor("#333333"), spaceAfter=1)
    contact_style = ParagraphStyle("contact", fontName=font, fontSize=base - 1, leading=(base - 1) * 1.3,
                                   alignment=TA_CENTER, textColor=colors.HexColor("#444444"), spaceAfter=3)
    section_style = ParagraphStyle("section", fontName=bold, fontSize=base + 1.2, leading=(base + 1.2) * 1.2,
                                   textColor=accent, spaceBefore=5, spaceAfter=1.5, keepWithNext=1)
    body_style = ParagraphStyle("body", fontName=font, fontSize=base, leading=base * min(float(layout.get("line_spacing", 1.2)), 1.2),
                                alignment=TA_JUSTIFY)
    bullet_style = ParagraphStyle("bullet", parent=body_style, leftIndent=9, bulletIndent=2, spaceAfter=0.5)
    role_style = ParagraphStyle("role", fontName=bold, fontSize=base, leading=base * 1.25, spaceBefore=3)
    meta_style = ParagraphStyle("meta", fontName=font, fontSize=base - 0.4, leading=(base - 0.4) * 1.3,
                                textColor=colors.HexColor("#555555"), alignment=TA_LEFT)

    def esc(t: str) -> str:
        text = str(t or "")
        # Currency/symbol glyphs missing from the built-in Type1 fonts make
        # ReportLab drop the whole paragraph, so normalise them first.
        for src, dst in (("\u20b9", "Rs. "), ("\u20b8", "Tenge "), ("\u20bd", "RUB "),
                         ("\u2265", ">="), ("\u2264", "<="), ("\u2192", "->")):
            text = text.replace(src, dst)
        return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    story: list = []
    p = c.personal
    if p.name:
        story.append(Paragraph(esc(p.name), name_style))
    if c.headline or p.title:
        story.append(Paragraph(esc(c.headline or p.title), head_style))
    contact = [x for x in (p.email, p.phone, p.location) if x] + [l.url for l in p.links if l.url]
    if contact:
        story.append(Paragraph(" &nbsp;•&nbsp; ".join(esc(x) for x in contact), contact_style))
    story.append(HRFlowable(width="100%", thickness=1, color=accent, spaceBefore=2, spaceAfter=4))

    for key in _order(c):
        title = SECTIONS.get(key)
        if not title:
            continue
        if key == "summary" and c.summary:
            story += [Paragraph(title.upper() if layout.get("heading_style") == "caps" else title, section_style),
                      Paragraph(esc(_flatten(c.summary)), body_style)]
        elif key == "skills" and c.skills:
            story.append(Paragraph(title.upper() if layout.get("heading_style") == "caps" else title, section_style))
            for g in c.skills:
                story.append(Paragraph(f"<b>{esc(g.group)}:</b> {esc(', '.join(g.items))}", body_style))
        elif key == "experience" and c.experience:
            story.append(Paragraph(title.upper() if layout.get("heading_style") == "caps" else title, section_style))
            for e in c.experience:
                left = f"{esc(e.role)}" + (f" — {esc(e.company)}" if e.company else "")
                if e.location and e.location.lower() not in f"{e.company} {e.role}".lower():
                    left += f" · {esc(e.location)}"
                right = esc(_daterange(e.start, e.end))
                story.append(Paragraph(f"{left}<font color='#666666'> &nbsp;&nbsp;|&nbsp;&nbsp; {right}</font>", role_style))
                if e.bullets:
                    story.append(ListFlowable(
                        [ListItem(Paragraph(esc(b), bullet_style), leftIndent=9) for b in e.bullets],
                        bulletType="bullet", start="•", leftIndent=9, bulletFontSize=base - 1,
                        bulletColor=accent, spaceBefore=1))
        elif key == "projects" and c.projects:
            story.append(Paragraph(title.upper() if layout.get("heading_style") == "caps" else title, section_style))
            for pr in c.projects:
                label = f"{esc(pr.name)}" + (f" — {esc(pr.subtitle)}" if pr.subtitle else "")
                story.append(Paragraph(label, role_style))
                if pr.link:
                    story.append(Paragraph(esc(pr.link), meta_style))
                if pr.bullets:
                    story.append(ListFlowable(
                        [ListItem(Paragraph(esc(b), bullet_style), leftIndent=9) for b in pr.bullets],
                        bulletType="bullet", start="•", leftIndent=9, bulletFontSize=base - 1,
                        bulletColor=accent, spaceBefore=1))
        elif key == "education" and c.education:
            story.append(Paragraph(title.upper() if layout.get("heading_style") == "caps" else title, section_style))
            for ed in c.education:
                degree = " ".join(x for x in (ed.degree, ed.field) if x)
                story.append(Paragraph(
                    f"<b>{esc(ed.institution)}</b><font color='#666666'> &nbsp;&nbsp;|&nbsp;&nbsp; "
                    f"{esc(_daterange(ed.start, ed.end))}</font>", role_style))
                bits = [degree] + [d for d in ed.details if d]
                line = " · ".join(x for x in bits if x)
                if line:
                    loc = f" · {esc(ed.location)}" if ed.location and ed.location.lower() not in ed.institution.lower() else ""
                    story.append(Paragraph(esc(line) + loc, meta_style))
        elif key == "certifications" and c.certifications:
            story.append(Paragraph(title.upper() if layout.get("heading_style") == "caps" else title, section_style))
            for cert in c.certifications:
                story.append(Paragraph(f"• <b>{esc(cert.name)}</b>{esc(_meta_suffix(cert.name, [cert.issuer, cert.year]))}", body_style))
        elif key == "publications" and c.publications:
            story.append(Paragraph(title.upper() if layout.get("heading_style") == "caps" else title, section_style))
            for pub in c.publications:
                story.append(Paragraph(f"• {esc(pub.title)}{esc(_meta_suffix(pub.title, [pub.venue, pub.year]))}", body_style))
        elif key == "awards" and c.awards:
            story.append(Paragraph(title.upper() if layout.get("heading_style") == "caps" else title, section_style))
            for a in c.awards:
                story.append(Paragraph(f"• {esc(a.title)}{esc(_meta_suffix(a.title, [a.issuer, a.year]))}", body_style))
        elif key == "activities" and c.activities:
            story.append(Paragraph(title.upper() if layout.get("heading_style") == "caps" else title, section_style))
            for a in c.activities:
                story.append(Paragraph(f"• <b>{esc(a.title)}</b> {esc(a.details)}", body_style))

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=page, leftMargin=margin, rightMargin=margin,
        topMargin=margin, bottomMargin=margin,
        title=f"{p.name} — Resume" if p.name else "Resume",
        author=p.name or "", subject=c.headline or "Resume",
    )
    doc.build(story)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# TXT
# ---------------------------------------------------------------------------
def to_txt(content: ResumeContent | dict) -> bytes:
    c = _coerce(content)
    lines: list[str] = []
    p = c.personal
    if p.name:
        lines.append(p.name.upper())
    if c.headline or p.title:
        lines.append(c.headline or p.title)
    contact = [x for x in (p.email, p.phone, p.location) if x] + [l.url for l in p.links if l.url]
    if contact:
        lines.append(" | ".join(contact))
    lines.append("")
    for key in _order(c):
        title = SECTIONS.get(key)
        if not title:
            continue
        body: list[str] = []
        if key == "summary" and c.summary:
            body.append(_flatten(c.summary))
        elif key == "skills" and c.skills:
            body += [f"{g.group}: {', '.join(g.items)}" for g in c.skills]
        elif key == "experience" and c.experience:
            for e in c.experience:
                body.append(f"{e.role} — {e.company} ({_daterange(e.start, e.end)})")
                body += [f"- {b}" for b in e.bullets]
                body.append("")
        elif key == "projects" and c.projects:
            for pr in c.projects:
                body.append(pr.name + (f" — {pr.subtitle}" if pr.subtitle else ""))
                body += [f"- {b}" for b in pr.bullets]
                body.append("")
        elif key == "education" and c.education:
            for ed in c.education:
                body.append(f"{ed.institution} — {' '.join(x for x in (ed.degree, ed.field) if x)}"
                            f" ({_daterange(ed.start, ed.end)})")
                body += [f"- {d}" for d in ed.details]
        elif key == "certifications" and c.certifications:
            body += [f"- {x.name}" + (f" — {', '.join(y for y in (x.issuer, x.year) if y)}" if (x.issuer or x.year) else "")
                     for x in c.certifications]
        elif key == "publications" and c.publications:
            body += [f"- {x.title}{_meta_suffix(x.title, [x.venue, x.year])}" for x in c.publications]
        elif key == "awards" and c.awards:
            body += [f"- {x.title}{_meta_suffix(x.title, [x.issuer, x.year])}" for x in c.awards]
        elif key == "activities" and c.activities:
            body += [f"- {x.title} {x.details}".strip() for x in c.activities]
        if body:
            lines.append(title.upper())
            lines.extend(body)
            lines.append("")
    return "\n".join(lines).encode("utf-8")
