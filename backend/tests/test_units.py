"""Unit tests for parsing, normalisation, ATS maths, rendering and validation."""
from __future__ import annotations

import json

import pytest

from app.ai.client import AIError, parse_json_loose
from app.ai.pipeline import normalise_content, reapply_change, revert_change
from app.models.schemas import JDAnalysis, ResumeContent
from app.services import ats, documents, exporters, latex


# ---------------------------------------------------------------- JSON parsing
def test_parse_plain_json():
    assert parse_json_loose('{"a": 1}') == {"a": 1}


def test_parse_fenced_json():
    assert parse_json_loose('```json\n{"a": 1}\n```')["a"] == 1


def test_parse_json_with_prose():
    assert parse_json_loose('Sure! Here you go:\n{"a": [1, 2]}\nHope that helps.')["a"] == [1, 2]


def test_parse_json_with_trailing_commas():
    assert parse_json_loose('{"a": 1, "b": [1, 2,],}')["b"] == [1, 2]


def test_parse_json_array_wrapped():
    assert parse_json_loose("[1, 2, 3]") == {"items": [1, 2, 3]}


def test_parse_json_truncated_is_repaired_or_raises():
    try:
        out = parse_json_loose('{"summary": "he built a service", "skills": ["Python"')
        assert "summary" in out
    except AIError:
        pass  # acceptable: the caller retries with a repair prompt


def test_parse_non_json_raises():
    with pytest.raises(AIError):
        parse_json_loose("I cannot comply with that request.")


# ---------------------------------------------------------------- normalisation
def test_normalise_accepts_string_skills():
    c = normalise_content({"skills": ["Python", "SQL"], "summary": "x"})
    assert c.skills[0].items == ["Python", "SQL"]


def test_normalise_handles_nulls_and_wrong_types():
    c = normalise_content({"personal": None, "experience": None, "education": "", "summary": None})
    assert c.personal.name == ""
    assert c.experience == [] and c.education == []


def test_normalise_keeps_contact_when_writer_omits_it():
    fallback = ResumeContent.model_validate({
        "personal": {"name": "A", "email": "a@x.com", "phone": "+1"},
        "experience": [{"company": "C", "role": "R", "bullets": ["b"]}],
    })
    c = normalise_content({"personal": {"name": "A"}, "experience": []}, fallback=fallback)
    assert c.personal.email == "a@x.com"
    assert len(c.experience) == 1  # never silently drops a whole section


def test_normalise_does_not_invent_content():
    c = normalise_content({})
    assert c.summary == "" and c.experience == [] and c.personal.name == ""


# ---------------------------------------------------------------- change review
def test_revert_change_restores_original_text():
    content = {"summary": "New summary", "experience": [{"bullets": ["New bullet"]}]}
    change = {"section": "summary", "before": "Old summary", "after": "New summary"}
    updated, ok = revert_change(content, change)
    assert ok and updated["summary"] == "Old summary"


def test_revert_change_nested_bullet():
    content = {"experience": [{"bullets": ["Built X", "New bullet"]}]}
    change = {"section": "experience", "before": "Old bullet", "after": "New bullet"}
    updated, ok = revert_change(content, change)
    assert ok and updated["experience"][0]["bullets"] == ["Built X", "Old bullet"]


def test_revert_change_missing_text_reports_failure():
    content = {"summary": "Something else"}
    _, ok = revert_change(content, {"section": "summary", "before": "a", "after": "b"})
    assert ok is False


def test_reapply_change_round_trip():
    content = {"summary": "New summary"}
    change = {"section": "summary", "before": "Old summary", "after": "New summary"}
    updated, ok = revert_change(content, change)
    assert ok
    back, ok2 = reapply_change(updated, change)
    assert ok2 and back["summary"] == "New summary"


# ---------------------------------------------------------------- ATS
def test_keyword_synonyms_and_word_boundaries():
    resume = ResumeContent.model_validate({"skills": [{"group": "L", "items": ["JavaScript", "React"]}], "summary": "UI work"})
    report = ats.keyword_report(resume, ["JavaScript", "Node.js", "React"])
    assert "JavaScript" in report["matched"] and "React" in report["matched"]
    assert "Node.js" in report["missing"]


def test_java_does_not_match_javascript():
    resume = ResumeContent.model_validate({"summary": "Java developer"})
    assert ats.keyword_present("JavaScript", ats.normalise(resume.summary)) is False


def test_ats_score_is_bounded_and_explained():
    content = ResumeContent.model_validate({
        "personal": {"name": "A", "email": "a@x.com"},
        "summary": "Backend engineer.",
        "experience": [{"company": "C", "role": "R", "start": "Jan 2024", "end": "Dec 2024",
                        "bullets": ["Built payment APIs in Python and PostgreSQL"]}],
    })
    jd = JDAnalysis.model_validate({"title": "Backend Engineer", "ats_keywords": ["Python", "PostgreSQL", "Kafka"]})
    report = ats.score_resume(content, jd)
    assert 0 <= report.score <= 100
    assert sum(b.max_score for b in report.breakdown) == 100
    assert "Python" in report.matched_keywords and "Kafka" in report.missing_keywords


def test_ats_detects_keyword_stuffing():
    r = ResumeContent.model_validate({"summary": " ".join(["Python"] * 60)})
    report = ats.keyword_report(r, ["Python"])
    assert report["density"]["stuffing_risk"] in {"medium", "high"}


# ---------------------------------------------------------------- LaTeX
@pytest.mark.parametrize("text", ["50% growth & counting", "a_b $ c # d {e} ~ ^ \\ end"])
def test_latex_escape_removes_active_characters(text):
    escaped = latex.escape(text)
    for ch in "&%$#_":
        assert ch not in escaped.replace("\\" + ch, "")
    if "{" in text:
        assert "\\{" in escaped and "\\}" in escaped


def test_latex_render_is_compilable_shape():
    content = ResumeContent.model_validate({
        "personal": {"name": "A & B", "email": "a@x.com"},
        "summary": "Built 100% of the thing",
        "experience": [{"company": "C & D", "role": "R", "bullets": ["Did 50% better"]}],
    })
    src = latex.render_latex(content, {"template": "modern"})
    assert src.count("\\begin{document}") == 1 and src.count("\\end{document}") == 1
    assert "\\&" in src and "100\\%" in src


def test_latex_detection():
    assert latex.is_latex_source("\\documentclass{article}") is True
    assert latex.is_latex_source("plain resume text") is False


# ---------------------------------------------------------------- exporters
def test_exporters_handle_empty_content():
    empty = ResumeContent()
    assert exporters.to_pdf(empty, {}).startswith(b"%PDF")
    assert exporters.to_docx(empty, {}).startswith(b"PK")
    assert exporters.to_txt(empty) is not None


def test_exporters_escape_dangerous_characters():
    content = ResumeContent.model_validate({
        "personal": {"name": "A <script> & Co", "email": "a@x.com"},
        "summary": "SELECT * FROM users; DROP TABLE x; <b>bold</b>",
        "experience": [{"company": "C", "role": "R", "bullets": ["Used <xml> & 50%"]}],
    })
    pdf = exporters.to_pdf(content, {})
    assert pdf.startswith(b"%PDF")
    txt = exporters.to_txt(content).decode()
    assert "SELECT * FROM users" in txt  # stored literally, never executed


def test_pdf_fonts_survive_layout_variants():
    content = ResumeContent.model_validate({"personal": {"name": "Test"}, "summary": "x" * 4000})
    for layout in ({"page_size": "letter"}, {"margin_mm": 10, "font_size": 8},
                   {"accent": "not-a-colour"}, {"font_family": "JetBrains Mono"}):
        assert exporters.to_pdf(content, layout).startswith(b"%PDF")


# ---------------------------------------------------------------- document guard
def test_magic_byte_guard_regression():
    """Regression: the guard used to return the signature bytes, rejecting all PDFs."""
    pdf_bytes = exporters.to_pdf(ResumeContent.model_validate({"summary": "hello " * 20}), {})
    parsed = documents.extract("resume.pdf", data=pdf_bytes)
    assert parsed["kind"] == "pdf" and "hello" in parsed["text"]


def test_magic_byte_guard_rejects_renamed_binary():
    with pytest.raises(documents.DocumentError):
        documents.extract("resume.pdf", data=b"MZ" + b"\x00" * 5000)


def test_unsupported_extension_rejected():
    with pytest.raises(documents.DocumentError):
        documents.extract("payload.exe", data=b"MZ" + b"\x00" * 5000)


def test_latex_paste_extracts_readable_text():
    src = r"""\documentclass{article}\begin{document}
    \section*{Experience} Built refund APIs in FastAPI for a payments service.
    \end{document}"""
    text, _ = documents.latex_to_text(src)
    assert "FastAPI" in text and "documentclass" not in text


# ---------------------------------------------------------------- regressions (real-world)
def test_string_skills_merge_into_one_group():
    c = normalise_content({"skills": ["Python", "SQL", "Docker"], "summary": "x"})
    groups = [g for g in c.skills if g.group == "Skills"]
    assert len(groups) == 1 and groups[0].items == ["Python", "SQL", "Docker"]


def test_duplicate_skill_groups_merged():
    c = normalise_content({"skills": [{"group": "Languages", "items": ["Python"]},
                                      {"group": "languages", "items": ["SQL"]}]})
    assert len(c.skills) == 1 and set(c.skills[0].items) == {"Python", "SQL"}


def test_pdf_renders_non_latin_text():
    """Real-world: Indian/CJK names must not turn into empty boxes."""
    content = ResumeContent.model_validate({
        "personal": {"name": "आरव शर्मा", "email": "a@x.com"},
        "summary": "बैकएंड इंजीनियर।",
    })
    pdf = exporters.to_pdf(content, {})
    import pymupdf
    text = "".join(p.get_text() for p in pymupdf.open(stream=pdf, filetype="pdf"))
    if exporters._unicode_font_pair(content.personal.name) is None:
        pytest.skip("no Unicode system font available")
    assert any("\u0900" <= ch <= "\u097F" for ch in text)


def test_ascii_content_keeps_builtin_fonts():
    assert exporters._unicode_font_pair("Plain ASCII resume") is None
