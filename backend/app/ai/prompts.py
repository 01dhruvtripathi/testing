"""Prompt library for the nine-stage DeepSeek pipeline.

Design rules baked into every prompt:
  * The parsed resume is the single source of truth; nothing may be invented.
  * Missing metrics become placement hints, never fabricated numbers.
  * Output must be machine-parseable JSON (the client enforces JSON mode).
"""
from __future__ import annotations

import json
from typing import Any

BASE_SYSTEM = """You are a senior technical resume analyst and ATS specialist working inside a
resume-optimisation engine. You are precise, evidence-driven and concise.

Absolute rules:
1. NEVER invent employers, job titles, dates, degrees, certifications, technologies, metrics or
   achievements. Every claim must be traceable to the candidate's source material.
2. If a number would strengthen a bullet but the source does not contain it, do not add a number:
   phrase the bullet without it and record the opportunity in "metric_opportunities".
3. Prefer concrete technical detail over adjectives. No clichés ("hard-working", "passionate",
   "results-driven") unless the candidate's own text uses them meaningfully.
4. Output valid JSON only, with exactly the requested keys. No markdown, no commentary."""


def _j(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False)


# ---------------------------------------------------------------------------
# Stage 1 — Resume parser
# ---------------------------------------------------------------------------
RESUME_SYSTEM = BASE_SYSTEM

RESUME_SHAPE = """{
 "personal": {"name":"","title":"","email":"","phone":"","location":"","links":[{"label":"","url":""}]},
 "headline":"","summary":"",
 "skills":[{"group":"Languages","items":["..."]}],
 "experience":[{"company":"","role":"","location":"","start":"","end":"","bullets":["..."],"technologies":["..."]}],
 "projects":[{"name":"","subtitle":"","link":"","bullets":["..."],"technologies":["..."]}],
 "education":[{"institution":"","degree":"","field":"","location":"","start":"","end":"","details":["..."]}],
 "certifications":[{"name":"","issuer":"","year":"","details":""}],
 "publications":[{"title":"","venue":"","year":"","link":""}],
 "awards":[{"title":"","issuer":"","year":""}],
 "activities":[{"title":"","details":""}],
 "section_order":["summary","skills","experience","projects","education","certifications"],
 "extraction_notes":["anything ambiguous or illegible"]
}"""


def resume_parse_messages(resume_text: str, supporting_text: str = "") -> list[dict]:
    supporting = (f"\n\nADDITIONAL SOURCE DOCUMENTS (may supplement the resume, same "
                  f"truthfulness rules apply):\n{supporting_text}") if supporting_text.strip() else ""
    return [{
        "role": "user",
        "content": (
            "Extract the candidate's complete profile from the resume below.\n"
            "Preserve every fact verbatim in meaning (dates, company names, titles, numbers).\n"
            "Normalise dates to 'Mon YYYY' where possible, keep unknown parts empty.\n"
            "Keep bullets as written first; do not rewrite at this stage.\n"
            "Put anything unstructured (interests, volunteering) in activities.\n\n"
            f"RESUME:\n<<<\n{resume_text}\n>>>{supporting}\n\n"
            f"Return JSON with this shape:\n{RESUME_SHAPE}"
        ),
    }]


# ---------------------------------------------------------------------------
# Stage 2 — JD analyser
# ---------------------------------------------------------------------------
JD_SYSTEM = BASE_SYSTEM + """

You read job descriptions the way a hiring manager and an ATS read them at once."""

JD_SHAPE = """{
 "title":"","company":"","industry":"","seniority":"","employment_type":"","location":"",
 "summary":"",
 "mandatory_qualifications":["..."],"preferred_qualifications":["..."],
 "technical_skills":["..."],"soft_skills":["..."],"languages":["..."],"frameworks":["..."],"tools":["..."],
 "responsibilities":["..."],"outcomes":["..."],
 "education_requirements":["..."],"experience_requirements":["..."],
 "ats_keywords":["exact phrases an ATS would match, 12-30 items"],
 "domain_knowledge":["..."],"hidden_expectations":["implied by the responsibilities"],
 "ranked_requirements":[{"text":"","category":"mandatory|preferred|responsibility|context","weight":0.0,"keywords":["..."]}]
}"""


def jd_analysis_messages(jd_text: str) -> list[dict]:
    return [{
        "role": "user",
        "content": (
            "Analyse this job description exhaustively.\n"
            "- Separate hard requirements from nice-to-haves; weight each from 0.0 to 1.0 "
            "(0.9-1.0 = non-negotiable).\n"
            "- Extract exact ATS keyword phrases as written in the JD (include acronyms and their "
            "expansions when both appear).\n"
            "- Infer hidden expectations (e.g. 'own the roadmap' implies stakeholder management).\n"
            "- Be specific: 'Python' not 'programming languages'.\n\n"
            f"JOB DESCRIPTION:\n<<<\n{jd_text}\n>>>\n\nReturn JSON with this shape:\n{JD_SHAPE}"
        ),
    }]


# ---------------------------------------------------------------------------
# Stage 3 — Matching engine
# ---------------------------------------------------------------------------
MATCH_SYSTEM = BASE_SYSTEM + """

You compare a candidate profile against a job description like a strict but fair screener."""

MATCH_SHAPE = """{
 "overall_score":0,
 "requirement_matches":[{"requirement":"","status":"strong|partial|missing","evidence":"quote or paraphrase from the resume","keywords_to_add":["..."]}],
 "strong_areas":["..."],"weak_areas":["..."],"skill_gaps":["..."],"keyword_gaps":["..."]
}"""


def match_messages(profile: dict, jd: dict) -> list[dict]:
    return [{
        "role": "user",
        "content": (
            "Score the candidate against every ranked requirement in the JD analysis.\n"
            "overall_score is 0-100, calibrated so that 50 = meets bare minimum, 75 = strong match, "
            "90+ = exceptional. Be strict: unsupported claims are 'missing'.\n\n"
            f"CANDIDATE PROFILE:\n{_j(profile)}\n\nJD ANALYSIS:\n{_j(jd)}\n\n"
            f"Return JSON with this shape:\n{MATCH_SHAPE}"
        ),
    }]


# ---------------------------------------------------------------------------
# Stage 4 — Gap analyser
# ---------------------------------------------------------------------------
GAP_SYSTEM = BASE_SYSTEM + """

You audit resumes for weak, vague, duplicated or irrelevant content."""

GAP_SHAPE = """{
 "critical_gaps":["requirement the candidate genuinely lacks"],
 "secondary_gaps":["..."],
 "weak_bullets":[{"text":"original bullet","problem":"why it is weak","fix":"how to strengthen without inventing"}],
 "metric_opportunities":["where the candidate could add a real number, phrased as a question"],
 "irrelevant_content":["content that dilutes focus for this role"],
 "duplicates":["duplicated or near-duplicated claims"],
 "missing_information":["useful facts the resume omits that the candidate likely has"]
}"""


def gap_messages(profile: dict, jd: dict, match: dict) -> list[dict]:
    return [{
        "role": "user",
        "content": (
            "Identify what weakens this application. Distinguish gaps the candidate truly has from "
            "content that exists but is buried or badly phrased. For weak bullets, quote the original "
            "text and propose a rewrite strategy that adds no new facts.\n\n"
            f"PROFILE:\n{_j(profile)}\n\nJD:\n{_j(jd)}\n\nMATCH:\n{_j(match)}\n\n"
            f"Return JSON with this shape:\n{GAP_SHAPE}"
        ),
    }]


# ---------------------------------------------------------------------------
# Stage 5 — Strategist
# ---------------------------------------------------------------------------
STRATEGY_SYSTEM = BASE_SYSTEM + """

You decide resume strategy: positioning, ordering, emphasis and length."""

STRATEGY_SHAPE = """{
 "positioning":"one sentence the whole resume will support",
 "narrative":"how the candidate's story maps to this role",
 "section_order":["summary","skills","experience","projects","education"],
 "emphasise":["..."],"de_emphasise":["..."],
 "tone":"","page_target":1,"template":"modern|classic|compact|technical|research",
 "summary_direction":"what the summary must say",
 "risk_notes":["honest risks, e.g. seniority gap"]
}"""


def strategy_messages(profile: dict, jd: dict, match: dict, gaps: dict) -> list[dict]:
    return [{
        "role": "user",
        "content": (
            "Design the strategy for this specific application. Choose the section order that puts the "
            "strongest, most JD-relevant evidence first. Choose page_target based on seniority and "
            "evidence volume (fresher = 1 page; 5+ yrs = up to 2).\n\n"
            f"PROFILE:\n{_j(profile)}\n\nJD:\n{_j(jd)}\n\nMATCH:\n{_j(match)}\n\nGAPS:\n{_j(gaps)}\n\n"
            f"Return JSON with this shape:\n{STRATEGY_SHAPE}"
        ),
    }]


# ---------------------------------------------------------------------------
# Stage 6 — Content writer
# ---------------------------------------------------------------------------
WRITER_SYSTEM = BASE_SYSTEM + """

You write resume content for a demanding technical recruiter.

Style contract:
- Bullets follow the pattern: strong past-tense verb + object + method/technology + outcome.
- One idea per bullet, max ~28 words, no first person, no trailing periods if the original lacks them.
- Use the XYZ pattern (Accomplished X measured by Y by doing Z) ONLY when Y is evidenced.
- STAR structure for the summary and complex projects (situation implicit, action explicit, result evidenced).
- Mirror the JD's exact terminology where the candidate genuinely has the skill.
- Keep the candidate's authentic voice; do not upgrade titles or inflate scope.
- Every rewrite must preserve all facts: employers, dates, technologies, numbers.
- NEVER drop a skill, certification or quantified achievement (%, ₹, counts) that exists in the
  source. Polishing a bullet must not delete its evidence.
- Honour the page budget: for page_target 1 use at most 12 bullets across experience + projects,
  at most 3 summary sentences, one line per education entry and one line per certification.
- School marks, percentages, eligibility rules ("above 60%", "no backlogs") belong nowhere except a
  single compact education line, and only if the source itself states them."""

WRITER_SHAPE = """{
 "content": { same shape as the extracted profile: personal, headline, summary, skills, experience,
              projects, education, certifications, publications, awards, activities, section_order },
 "changes":[{"section":"experience","field":"Company › Role","before":"original","after":"new",
             "rationale":"why, referencing a JD requirement","evidence":"which source fact supports it",
             "kind":"rewrite|add|reorder|remove|keyword","severity":"critical|high|medium|low"}],
 "reordered": true
}"""


def _compact_jd(jd: dict) -> dict:
    keys = ("title", "company", "industry", "seniority", "mandatory_qualifications",
            "preferred_qualifications", "technical_skills", "tools", "frameworks",
            "ats_keywords", "responsibilities", "outcomes", "hidden_expectations")
    return {k: jd.get(k) for k in keys if jd.get(k)}


def writer_messages(profile: dict, jd: dict, strategy: dict, gaps: dict) -> list[dict]:
    return [{
        "role": "user",
        "content": (
            "Rewrite the resume for this job. Return the COMPLETE rewritten profile — not a diff — "
            "plus a change log that explains every material edit.\n"
            "Rules:\n"
            "- Keep personal contact details exactly as given.\n"
            "- Reorder skills and bullets so JD-relevant material comes first.\n"
            "- Rewrite weak bullets; keep strong ones (identical text) and do not log a change for them.\n"
            "- Enforce the strategy's section_order and page_target (be realistic about length).\n"
            "- Do not add a skill that is absent from the profile unless it appears in the supporting "
            "sources; if the candidate has it but it is unlisted, add it and cite the source.\n"
            "- If a JD requirement is genuinely missing, leave the gap visible; the UI reports it.\n"
            f"- Target length: {strategy.get('page_target', 1)} page(s). Do not expand content to fill space.\n"
            "- Preserve every skill and every quantified result from the profile.\n\n"
            f"CANDIDATE PROFILE:\n{_j(profile)}\n\nJD ANALYSIS:\n{_j(_compact_jd(jd))}\n\n"
            f"STRATEGY:\n{_j(strategy)}\n\nGAPS:\n{_j(gaps)}\n\n"
            f"Return JSON with this shape:\n{WRITER_SHAPE}"
        ),
    }]


# ---------------------------------------------------------------------------
# Stage 7 — ATS optimiser (AI review; deterministic score is computed separately)
# ---------------------------------------------------------------------------
ATS_SYSTEM = BASE_SYSTEM + """

You optimise resumes for applicant tracking systems without keyword stuffing."""

ATS_SHAPE = """{
 "section_recommendations":[{"section":"experience","recommendation":"","keywords":["..."]}],
 "formatting_flags":["ATS risks such as tables, columns, graphics, non-standard headings"],
 "missing_keywords":["JD keywords absent from the resume"],
 "notes":"short explanation of the biggest ATS wins"
}"""


def ats_messages(content: dict, jd: dict, matched: list[str], missing: list[str]) -> list[dict]:
    return [{
        "role": "user",
        "content": (
            "Review this optimised resume for ATS parsing and keyword relevance.\n"
            "Recommendations must be actionable and tied to specific sections. Never recommend adding a "
            "keyword the candidate cannot substantiate.\n\n"
            f"RESUME:\n{_j(content)}\n\nJD KEYWORDS:\n{_j(jd.get('ats_keywords', []))}\n\n"
            f"ALREADY MATCHED:\n{_j(matched)}\n\nMISSING:\n{_j(missing)}\n\n"
            f"Return JSON with this shape:\n{ATS_SHAPE}"
        ),
    }]


# ---------------------------------------------------------------------------
# Stage 8 — Recruiter reviewer
# ---------------------------------------------------------------------------
RECRUITER_SYSTEM = BASE_SYSTEM + """

You are a hiring manager at a strong company reviewing this resume for 30 seconds, then in depth."""

RECRUITER_SHAPE = """{
 "overall":0,
 "first_impression":"what lands in the first 10 seconds",
 "dimensions":[{"dimension":"relevance","score":0,"comment":""}],
 "concerns":["..."],"recommendations":["concrete, ordered actions"],"verdict":""
}"""


def recruiter_messages(content: dict, jd: dict) -> list[dict]:
    return [{
        "role": "user",
        "content": (
            "Evaluate the resume as a recruiter for this exact role. Score each dimension 0-10: "
            "relevance, summary_strength, technical_depth, project_quality, achievement_impact, "
            "clarity, formatting, seniority_fit. overall is 0-100. Be blunt where warranted, and only "
            "recommend actions that are possible without inventing experience.\n\n"
            f"RESUME:\n{_j(content)}\n\nJD:\n{_j(jd)}\n\n"
            f"Return JSON with this shape:\n{RECRUITER_SHAPE}"
        ),
    }]


# ---------------------------------------------------------------------------
# Stage 9 — Final quality checker
# ---------------------------------------------------------------------------
QC_SYSTEM = BASE_SYSTEM + """

You are the last gate before a resume is sent to an employer. You hunt for fabrication,
fact drift and inconsistency."""

QC_SHAPE = """{
 "passed":true,
 "issues":[{"severity":"error|warning|info","location":"section › item","issue":"","suggestion":""}],
 "factuality_notes":["claims in the new resume not supported by the original"],
 "consistency_notes":["date, tense, naming or formatting inconsistencies"]
}"""


def qc_messages(original: dict, rewritten: dict, jd: dict) -> list[dict]:
    return [{
        "role": "user",
        "content": (
            "Compare the ORIGINAL profile with the REWRITTEN resume and verify:\n"
            "1. No invented facts: employers, titles, dates, degrees, certifications, technologies, metrics.\n"
            "2. No dropped content that the strategy required to keep.\n"
            "3. Grammar, tense, punctuation, capitalisation, consistent date formats.\n"
            "4. Every JD keyword used is genuinely supported by the original.\n"
            "Set passed=false if any 'error' severity issue exists.\n\n"
            f"ORIGINAL:\n{_j(original)}\n\nREWRITTEN:\n{_j(rewritten)}\n\nJD (for keyword support):\n{_j(jd)}\n\n"
            f"Return JSON with this shape:\n{QC_SHAPE}"
        ),
    }]


# ---------------------------------------------------------------------------
# Extra tools
# ---------------------------------------------------------------------------
TOOL_PROMPTS: dict[str, str] = {
    "summary": "Write a 3-sentence professional summary (max 60 words) for this candidate targeting "
               "this job. Lead with the strongest verifiable evidence. No clichés.",
    "headline": "Produce 5 resume headlines (each under 12 words) aligned to this JD, using only "
                "skills the candidate actually has. Return JSON {\"items\":[...]}.",
    "cover_letter": "Write a 250-320 word cover letter. Three paragraphs: hook with a concrete "
                    "achievement, why this company/role, close with a call to action. Only use facts "
                    "from the resume. Return JSON {\"letter\":\"...\"}.",
    "interview_questions": "Generate 12 likely interview questions for this role, ordered by "
                           "probability, each with a 2-sentence answer strategy grounded in the "
                           "candidate's real experience. Return JSON {\"questions\":[{\"question\":\"\","
                           "\"why\":\"\",\"strategy\":\"\",\"evidence\":\"\"}]}.",
    "linkedin_summary": "Write a first-person LinkedIn About section, 120-180 words, professional but "
                        "human, grounded in the candidate's real work. Return JSON {\"summary\":\"...\"}.",
    "skills": "Recommend which skills to add or reorder for this JD, split into "
              "'already_have' (from the resume), 'partially_supported' and 'learn_next'. Never claim "
              "the candidate has a skill not in the resume. Return JSON {\"already_have\":[],"
              "\"partially_supported\":[],\"learn_next\":[]}.",
    "keywords": "Compare the JD keywords with the resume. Return JSON {\"covered\":[],\"missing\":[],"
                "\"density_notes\":\"...\"}.",
    "checklist": "Create a numbered pre-submission checklist specific to this application "
                 "(8-12 items, each tied to a gap or requirement). Return JSON {\"items\":[]}.",
    "improve_project": "Rewrite the given project bullets using STAR/XYZ without inventing numbers. "
                       "Return JSON {\"bullets\":[],\"metric_opportunities\":[]}.",
}


def tool_messages(tool: str, profile: dict, jd: dict, extra: str = "") -> list[dict]:
    instruction = TOOL_PROMPTS[tool]
    return [{
        "role": "user",
        "content": (
            f"{instruction}\n\nCANDIDATE PROFILE:\n{_j(profile)}\n\n"
            f"JOB DESCRIPTION:\n{_j(jd)}\n\n"
            + (f"EXTRA CONTEXT:\n{extra}\n\n" if extra.strip() else "")
        ),
    }]
