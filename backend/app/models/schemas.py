"""Pydantic contracts shared by the API, the AI pipeline and the renderers."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class Base(BaseModel):
    model_config = ConfigDict(extra="ignore")


# ---------------------------------------------------------------------------
# Resume document model
# ---------------------------------------------------------------------------
class Link(Base):
    label: str = ""
    url: str = ""


class PersonalInfo(Base):
    name: str = ""
    title: str = ""
    email: str = ""
    phone: str = ""
    location: str = ""
    links: list[Link] = Field(default_factory=list)


class SkillGroup(Base):
    group: str = "Skills"
    items: list[str] = Field(default_factory=list)


class ExperienceItem(Base):
    company: str = ""
    role: str = ""
    location: str = ""
    start: str = ""
    end: str = ""
    bullets: list[str] = Field(default_factory=list)
    technologies: list[str] = Field(default_factory=list)


class ProjectItem(Base):
    name: str = ""
    subtitle: str = ""
    link: str = ""
    bullets: list[str] = Field(default_factory=list)
    technologies: list[str] = Field(default_factory=list)


class EducationItem(Base):
    institution: str = ""
    degree: str = ""
    field: str = ""
    location: str = ""
    start: str = ""
    end: str = ""
    details: list[str] = Field(default_factory=list)


class CertificationItem(Base):
    name: str = ""
    issuer: str = ""
    year: str = ""
    details: str = ""


class PublicationItem(Base):
    title: str = ""
    venue: str = ""
    year: str = ""
    link: str = ""


class AwardItem(Base):
    title: str = ""
    issuer: str = ""
    year: str = ""


class ActivityItem(Base):
    title: str = ""
    details: str = ""


class CustomSection(Base):
    heading: str = ""
    items: list[str] = Field(default_factory=list)


class ResumeContent(Base):
    personal: PersonalInfo = Field(default_factory=PersonalInfo)
    headline: str = ""
    summary: str = ""
    skills: list[SkillGroup] = Field(default_factory=list)
    experience: list[ExperienceItem] = Field(default_factory=list)
    projects: list[ProjectItem] = Field(default_factory=list)
    education: list[EducationItem] = Field(default_factory=list)
    certifications: list[CertificationItem] = Field(default_factory=list)
    publications: list[PublicationItem] = Field(default_factory=list)
    awards: list[AwardItem] = Field(default_factory=list)
    activities: list[ActivityItem] = Field(default_factory=list)
    custom_sections: list[CustomSection] = Field(default_factory=list)
    section_order: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Job description intelligence
# ---------------------------------------------------------------------------
class RankedRequirement(Base):
    text: str = ""
    category: Literal["mandatory", "preferred", "responsibility", "context"] = "mandatory"
    weight: float = 0.5
    keywords: list[str] = Field(default_factory=list)


class JDAnalysis(Base):
    title: str = ""
    company: str = ""
    industry: str = ""
    seniority: str = ""
    employment_type: str = ""
    location: str = ""
    summary: str = ""
    mandatory_qualifications: list[str] = Field(default_factory=list)
    preferred_qualifications: list[str] = Field(default_factory=list)
    technical_skills: list[str] = Field(default_factory=list)
    soft_skills: list[str] = Field(default_factory=list)
    languages: list[str] = Field(default_factory=list)
    frameworks: list[str] = Field(default_factory=list)
    tools: list[str] = Field(default_factory=list)
    responsibilities: list[str] = Field(default_factory=list)
    outcomes: list[str] = Field(default_factory=list)
    education_requirements: list[str] = Field(default_factory=list)
    experience_requirements: list[str] = Field(default_factory=list)
    ats_keywords: list[str] = Field(default_factory=list)
    domain_knowledge: list[str] = Field(default_factory=list)
    hidden_expectations: list[str] = Field(default_factory=list)
    ranked_requirements: list[RankedRequirement] = Field(default_factory=list)


class RequirementMatch(Base):
    requirement: str = ""
    status: Literal["strong", "partial", "missing"] = "missing"
    evidence: str = ""
    keywords_to_add: list[str] = Field(default_factory=list)


class MatchReport(Base):
    overall_score: int = 0
    requirement_matches: list[RequirementMatch] = Field(default_factory=list)
    strong_areas: list[str] = Field(default_factory=list)
    weak_areas: list[str] = Field(default_factory=list)
    skill_gaps: list[str] = Field(default_factory=list)
    keyword_gaps: list[str] = Field(default_factory=list)


class GapReport(Base):
    critical_gaps: list[str] = Field(default_factory=list)
    secondary_gaps: list[str] = Field(default_factory=list)
    weak_bullets: list[dict] = Field(default_factory=list)
    metric_opportunities: list[str] = Field(default_factory=list)
    irrelevant_content: list[str] = Field(default_factory=list)
    duplicates: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)


class Strategy(Base):
    positioning: str = ""
    narrative: str = ""
    section_order: list[str] = Field(default_factory=list)
    emphasise: list[str] = Field(default_factory=list)
    de_emphasise: list[str] = Field(default_factory=list)
    tone: str = "professional"
    page_target: int = 1
    template: str = "modern"
    summary_direction: str = ""
    risk_notes: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Changes / editing
# ---------------------------------------------------------------------------
class ResumeChange(Base):
    id: str = ""
    section: str = ""
    field: str = ""
    index: int | None = None
    before: str = ""
    after: str = ""
    rationale: str = ""
    evidence: str = ""
    status: Literal["pending", "accepted", "rejected"] = "pending"
    severity: Literal["critical", "high", "medium", "low"] = "medium"
    kind: Literal["rewrite", "add", "reorder", "remove", "keyword"] = "rewrite"


# ---------------------------------------------------------------------------
# Scoring
# ---------------------------------------------------------------------------
class ATSBreakdown(Base):
    dimension: str = ""
    score: float = 0
    max_score: float = 0
    detail: str = ""


class ATSReport(Base):
    score: int = 0
    grade: str = ""
    breakdown: list[ATSBreakdown] = Field(default_factory=list)
    keyword_coverage: float = 0.0
    matched_keywords: list[str] = Field(default_factory=list)
    missing_keywords: list[str] = Field(default_factory=list)
    section_recommendations: list[dict] = Field(default_factory=list)
    formatting_flags: list[str] = Field(default_factory=list)
    methodology: str = ""


class RecruiterDimension(Base):
    dimension: str = ""
    score: int = 0
    comment: str = ""


class RecruiterReview(Base):
    overall: int = 0
    first_impression: str = ""
    dimensions: list[RecruiterDimension] = Field(default_factory=list)
    concerns: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    verdict: str = ""


class QualityIssue(Base):
    severity: Literal["error", "warning", "info"] = "info"
    location: str = ""
    issue: str = ""
    suggestion: str = ""


class QualityReport(Base):
    passed: bool = True
    issues: list[QualityIssue] = Field(default_factory=list)
    factuality_notes: list[str] = Field(default_factory=list)
    consistency_notes: list[str] = Field(default_factory=list)


class AnalysisBundle(Base):
    jd: JDAnalysis = Field(default_factory=JDAnalysis)
    match: MatchReport = Field(default_factory=MatchReport)
    gaps: GapReport = Field(default_factory=GapReport)
    strategy: Strategy = Field(default_factory=Strategy)
    ats: ATSReport = Field(default_factory=ATSReport)
    recruiter: RecruiterReview = Field(default_factory=RecruiterReview)
    quality: QualityReport = Field(default_factory=QualityReport)


# ---------------------------------------------------------------------------
# Layout / templates
# ---------------------------------------------------------------------------
class Layout(Base):
    template: str = "modern"
    font_family: str = "Inter"
    font_size: float = 10.0
    margin_mm: float = 16.0
    line_spacing: float = 1.25
    accent: str = "#1f6feb"
    page_size: Literal["a4", "letter"] = "a4"
    page_target: int = 1
    show_photo: bool = False
    heading_style: Literal["rule", "caps", "block"] = "rule"
    bullets_style: Literal["dash", "dot", "square"] = "dot"


# ---------------------------------------------------------------------------
# API requests
# ---------------------------------------------------------------------------
class TextInput(Base):
    kind: Literal["resume", "jd", "supporting"] = "resume"
    text: str
    filename: str | None = None
    format: Literal["text", "latex"] = "text"


class AnalyzeRequest(Base):
    resume_document_id: str | None = None
    resume_text: str | None = None
    jd_document_id: str | None = None
    jd_text: str | None = None
    supporting_document_ids: list[str] = Field(default_factory=list)
    target_role: str | None = None
    project_id: str | None = None


class CreateVersionRequest(Base):
    project_id: str
    label: str = ""
    role_family: str | None = None
    template: str | None = None
    layout: dict | None = None
    run_pipeline: bool = True


class UpdateVersionRequest(Base):
    content: dict | None = None
    layout: dict | None = None
    label: str | None = None
    latex: str | None = None


class RegenerateRequest(Base):
    section: str
    instruction: str = ""
    items: dict | None = None


class SuggestionAction(Base):
    change_id: str
    action: Literal["accept", "reject"]


class ToolRequest(Base):
    tool: Literal["summary", "headline", "cover_letter", "interview_questions",
                  "linkedin_summary", "skills", "keywords", "checklist", "improve_project"]
    project_id: str | None = None
    version_id: str | None = None
    jd_text: str | None = None
    resume_text: str | None = None
    extra: str | None = None


class ProjectCreate(Base):
    name: str
    resume_document_id: str | None = None
    jd_document_id: str | None = None
    supporting_document_ids: list[str] = Field(default_factory=list)


class ExportOptions(Base):
    format: Literal["pdf", "docx", "tex", "txt", "json"]
    template: str | None = None


class LatexCompileRequest(Base):
    latex: str


class ApiError(Base):
    error: str
    detail: Any | None = None
