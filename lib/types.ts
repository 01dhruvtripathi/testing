export type Kind = "resume" | "jd" | "supporting";

export interface DocumentRecord {
  id: string;
  kind: Kind;
  filename: string | null;
  text: string;
  chars: number;
  meta: { source?: string; warnings?: string[]; latex_source?: string | null };
  created_at: number;
}

export interface PersonalInfo {
  name: string; title: string; email: string; phone: string; location: string;
  links: { label: string; url: string }[];
}
export interface SkillGroup { group: string; items: string[]; }
export interface ExperienceItem {
  company: string; role: string; location: string; start: string; end: string;
  bullets: string[]; technologies: string[];
}
export interface ProjectItem {
  name: string; subtitle: string; link: string; bullets: string[]; technologies: string[];
}
export interface EducationItem {
  institution: string; degree: string; field: string; location: string;
  start: string; end: string; details: string[];
}
export interface CertificationItem { name: string; issuer: string; year: string; details: string; }
export interface PublicationItem { title: string; venue: string; year: string; link: string; }
export interface AwardItem { title: string; issuer: string; year: string; }
export interface ActivityItem { title: string; details: string; }

export interface ResumeContent {
  personal: PersonalInfo;
  headline: string;
  summary: string;
  skills: SkillGroup[];
  experience: ExperienceItem[];
  projects: ProjectItem[];
  education: EducationItem[];
  certifications: CertificationItem[];
  publications: PublicationItem[];
  awards: AwardItem[];
  activities: ActivityItem[];
  custom_sections: { heading: string; items: string[] }[];
  section_order: string[];
}

export interface Layout {
  template: string;
  font_family: string;
  font_size: number;
  margin_mm: number;
  line_spacing: number;
  accent: string;
  page_size: "a4" | "letter";
  page_target: number;
  heading_style: "rule" | "caps" | "block";
  bullets_style: "dash" | "dot" | "square";
  show_photo: boolean;
}

export interface RankedRequirement {
  text: string; category: "mandatory" | "preferred" | "responsibility" | "context";
  weight: number; keywords: string[];
}

export interface JDAnalysis {
  title: string; company: string; industry: string; seniority: string;
  employment_type: string; location: string; summary: string;
  mandatory_qualifications: string[]; preferred_qualifications: string[];
  technical_skills: string[]; soft_skills: string[]; languages: string[];
  frameworks: string[]; tools: string[]; responsibilities: string[];
  outcomes: string[]; education_requirements: string[]; experience_requirements: string[];
  ats_keywords: string[]; domain_knowledge: string[]; hidden_expectations: string[];
  ranked_requirements: RankedRequirement[];
}

export interface RequirementMatch {
  requirement: string; status: "strong" | "partial" | "missing";
  evidence: string; keywords_to_add: string[];
}

export interface MatchReport {
  overall_score: number;
  requirement_matches: RequirementMatch[];
  strong_areas: string[]; weak_areas: string[]; skill_gaps: string[]; keyword_gaps: string[];
}

export interface GapReport {
  critical_gaps: string[]; secondary_gaps: string[];
  weak_bullets: { text: string; problem: string; fix: string }[];
  metric_opportunities: string[]; irrelevant_content: string[]; duplicates: string[];
  missing_information: string[];
}

export interface Strategy {
  positioning: string; narrative: string; section_order: string[];
  emphasise: string[]; de_emphasise: string[]; tone: string;
  page_target: number; template: string; summary_direction: string; risk_notes: string[];
}

export interface ATSBreakdown { dimension: string; score: number; max_score: number; detail: string; }
export interface ATSReport {
  score: number; grade: string; breakdown: ATSBreakdown[];
  keyword_coverage: number; matched_keywords: string[]; missing_keywords: string[];
  section_recommendations: { section: string; recommendation: string }[];
  formatting_flags: string[]; methodology: string;
}

export interface RecruiterReview {
  overall: number; first_impression: string;
  dimensions: { dimension: string; score: number; comment: string }[];
  concerns: string[]; recommendations: string[]; verdict: string;
}

export interface QualityReport {
  passed: boolean;
  issues: { severity: "error" | "warning" | "info"; location: string; issue: string; suggestion: string }[];
  factuality_notes: string[]; consistency_notes: string[];
}

export interface AnalysisBundle {
  jd: JDAnalysis; match: MatchReport; gaps: GapReport; strategy: Strategy;
  ats: ATSReport; recruiter: RecruiterReview; quality: QualityReport;
}

export interface ResumeChange {
  id: string; section: string; field: string; index?: number | null;
  before: string; after: string; rationale: string; evidence: string;
  status: "pending" | "accepted" | "rejected";
  severity: "critical" | "high" | "medium" | "low";
  kind: "rewrite" | "add" | "reorder" | "remove" | "keyword";
}

export interface Version {
  id: string;
  project_id: string;
  label: string;
  role_family: string | null;
  template: string;
  layout: Layout;
  content: ResumeContent;
  source: ResumeContent;
  jd: AnalysisBundle;
  scores: { ats?: number; match?: number; recruiter?: number };
  changes: ResumeChange[];
  history: { at: number; kind: string; note: string; label: string; content: ResumeContent; layout: Layout }[];
  latex: string;
  created_at: number;
  updated_at: number;
}

export interface VersionSummary {
  id: string; project_id: string; label: string; role_family: string | null;
  template: string; scores: { ats?: number; match?: number; recruiter?: number };
  created_at: number; updated_at: number;
}

export interface Project {
  id: string; name: string; jd_document_id: string | null;
  resume_document_id: string | null;  supporting_ids: string[];
  analysis?: (AnalysisBundle & { source?: ResumeContent }) | null;
  created_at: number; updated_at: number; version_count?: number;
  resume_document?: { id: string; filename: string | null; chars: number; preview: string } | null;
  jd_document?: { id: string; filename: string | null; chars: number; preview: string } | null;
  versions?: VersionSummary[];
}

export interface Stage {
  key: string; label: string; status: "pending" | "running" | "done" | "failed" | "skipped";
  detail: string; started_at: number | null; finished_at: number | null;
}

export interface Job {
  id: string; kind: "analysis" | "optimize"; status: "queued" | "running" | "done" | "failed";
  stage: string; progress: number; stages: Stage[];
  result: { version_id?: string; scores?: Record<string, number>; content?: ResumeContent; bundle?: AnalysisBundle; ats?: ATSReport } | null;
  error: string | null;
}

export interface AtsStatus {
  configured: boolean; connected: boolean; model: string;
  latency_ms?: number; error?: string; status?: number; reply?: string;
}

export type ToolName =
  | "summary" | "headline" | "cover_letter" | "interview_questions"
  | "linkedin_summary" | "skills" | "keywords" | "checklist" | "improve_project";

export interface DiffSection {
  section: string; title: string; before: string; after: string; changed: boolean;
  changes: ResumeChange[];
}
