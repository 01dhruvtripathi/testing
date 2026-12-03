"use client";
import { useState } from "react";
import {
  AlertOctagon, BadgeCheck, ChartNoAxesColumn, CircleAlert, CircleCheck, CircleDashed,
  Info, ListChecks, ShieldQuestion, Target, TriangleAlert,
} from "lucide-react";
import type { AnalysisBundle } from "@/lib/types";
import { cn, scoreTone } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { Progress, ScoreRing } from "@/components/ui/progress";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

const statusTone = {
  strong: { tone: "success" as const, icon: CircleCheck, label: "Strong" },
  partial: { tone: "warn" as const, icon: CircleDashed, label: "Partial" },
  missing: { tone: "danger" as const, icon: CircleAlert, label: "Missing" },
};

export function AnalysisView({ bundle, full = true }: { bundle: AnalysisBundle; full?: boolean }) {
  const { jd, match, gaps, strategy, ats, recruiter, quality } = bundle;
  const [tab, setTab] = useState("requirements");

  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Card className="flex items-center gap-4 p-4">
          <ScoreRing score={match.overall_score} label="match" size={84} />
          <div>
            <p className="eyebrow">Profile match</p>
            <p className="mt-1 text-[13px] text-[var(--color-muted)]">
              {match.requirement_matches.filter((r) => r.status === "strong").length} strong ·{" "}
              {match.requirement_matches.filter((r) => r.status === "partial").length} partial ·{" "}
              {match.requirement_matches.filter((r) => r.status === "missing").length} missing
            </p>
          </div>
        </Card>
        <Card className="flex items-center gap-4 p-4">
          <ScoreRing score={ats.score} label="ATS" size={84} />
          <div>
            <p className="eyebrow">ATS estimate</p>
            <p className="mt-1 text-[13px] text-[var(--color-muted)]">{ats.grade} · {Math.round(ats.keyword_coverage * 100)}% keyword coverage</p>
          </div>
        </Card>
        <Card className="flex items-center gap-4 p-4">
          {full ? (
            <ScoreRing score={recruiter.overall} label="recruiter" size={84} />
          ) : (
            <div className="grid size-[84px] place-items-center rounded-full border border-dashed border-[var(--color-line)] text-[10px] uppercase tracking-wider text-[var(--color-dim)]">
              next
            </div>
          )}
          <div>
            <p className="eyebrow">Recruiter view</p>
            <p className="mt-1 line-clamp-2 text-[13px] text-[var(--color-muted)]">
              {full ? recruiter.verdict || recruiter.first_impression
                : "Available after you generate the optimised resume."}
            </p>
          </div>
        </Card>
        <Card className="p-4">
          <div className="flex items-center justify-between">
            <p className="eyebrow">Target</p>
            <Badge tone={full ? (quality.passed ? "success" : "warn") : "outline"}>
              {full ? (quality.passed ? "QC passed" : `${quality.issues.length} issues`) : "QC at optimisation"}
            </Badge>
          </div>
          <h3 className="mt-2 text-[15px] font-medium">{jd.title || "Role"}</h3>
          <p className="text-[12px] text-[var(--color-muted)]">
            {[jd.company, jd.seniority, jd.location].filter(Boolean).join(" · ") || "Extracted from JD"}
          </p>
          <div className="mt-3 flex flex-wrap gap-1">
            {(jd.technical_skills || []).slice(0, 6).map((s) => (
              <span key={s} className="rounded-md bg-white/[0.05] px-1.5 py-0.5 text-[10.5px] text-[var(--color-muted)]">{s}</span>
            ))}
            {(jd.technical_skills || []).length > 6 && (
              <span className="text-[10.5px] text-[var(--color-dim)]">+{jd.technical_skills.length - 6}</span>
            )}
          </div>
        </Card>
      </div>

      <Tabs value={tab} onValueChange={setTab}>
        <TabsList className="flex-wrap">
          <TabsTrigger value="requirements">Requirements</TabsTrigger>
          <TabsTrigger value="gaps">Gaps</TabsTrigger>
          <TabsTrigger value="strategy">Strategy</TabsTrigger>
          <TabsTrigger value="ats">ATS</TabsTrigger>
          <TabsTrigger value="recruiter">Recruiter</TabsTrigger>
          <TabsTrigger value="quality">Quality</TabsTrigger>
        </TabsList>

        <TabsContent value="requirements" className="mt-4 grid gap-4 lg:grid-cols-[1.35fr_1fr]">
          <Card className="p-5">
            <div className="mb-3 flex items-center gap-2">
              <Target className="size-4 text-[var(--color-accent)]" />
              <h3 className="text-sm font-semibold">Requirement match, ranked</h3>
            </div>
            <ul className="space-y-2">
              {match.requirement_matches.map((r, i) => {
                const st = statusTone[r.status] ?? statusTone.missing;
                return (
                  <li key={i} className="rounded-xl border border-[var(--color-line)] bg-[var(--color-panel)]/60 p-3">
                    <div className="flex items-start gap-2">
                      <st.icon className={cn("mt-0.5 size-3.5 shrink-0",
                        r.status === "strong" ? "text-[var(--color-accent-2)]" :
                        r.status === "partial" ? "text-[var(--color-warn)]" : "text-[var(--color-danger)]")} />
                      <div className="min-w-0">
                        <p className="text-[13px] font-medium">{r.requirement}</p>
                        {r.evidence && <p className="mt-1 text-[12px] leading-relaxed text-[var(--color-muted)]">{r.evidence}</p>}
                        {(r.keywords_to_add?.length ?? 0) > 0 && (
                          <p className="mt-1.5 text-[11px] text-[var(--color-dim)]">Could surface: {r.keywords_to_add.join(", ")}</p>
                        )}
                      </div>
                      <Badge tone={st.tone} className="ml-auto shrink-0">{st.label}</Badge>
                    </div>
                  </li>
                );
              })}
              {match.requirement_matches.length === 0 && <Empty text="No requirement breakdown returned." />}
            </ul>
          </Card>
          <div className="space-y-4">
            <Card className="p-5">
              <h3 className="text-sm font-semibold">Mandatory</h3>
              <ul className="mt-2 space-y-1.5">
                {jd.mandatory_qualifications.map((q, i) => (
                  <li key={i} className="flex gap-2 text-[12.5px] text-[var(--color-muted)]">
                    <span className="mt-1.5 size-1 shrink-0 rounded-full bg-[var(--color-danger)]" />{q}
                  </li>
                ))}
              </ul>
              {jd.preferred_qualifications.length > 0 && (
                <>
                  <h3 className="mt-4 text-sm font-semibold">Preferred</h3>
                  <ul className="mt-2 space-y-1.5">
                    {jd.preferred_qualifications.map((q, i) => (
                      <li key={i} className="flex gap-2 text-[12.5px] text-[var(--color-muted)]">
                        <span className="mt-1.5 size-1 shrink-0 rounded-full bg-[var(--color-warn)]" />{q}
                      </li>
                    ))}
                  </ul>
                </>
              )}
            </Card>
            {jd.hidden_expectations.length > 0 && (
              <Card className="p-5">
                <div className="flex items-center gap-2"><ShieldQuestion className="size-4 text-[var(--color-warn)]" /><h3 className="text-sm font-semibold">Implied expectations</h3></div>
                <ul className="mt-2 space-y-1.5">
                  {jd.hidden_expectations.map((q, i) => (
                    <li key={i} className="text-[12.5px] leading-relaxed text-[var(--color-muted)]">— {q}</li>
                  ))}
                </ul>
              </Card>
            )}
          </div>
        </TabsContent>

        <TabsContent value="gaps" className="mt-4 grid gap-4 lg:grid-cols-2">
          <Card className="p-5">
            <div className="flex items-center gap-2"><AlertOctagon className="size-4 text-[var(--color-danger)]" /><h3 className="text-sm font-semibold">Critical gaps</h3></div>
            <ul className="mt-2 space-y-1.5">
              {gaps.critical_gaps.map((g, i) => <li key={i} className="text-[12.5px] leading-relaxed text-[var(--color-muted)]">— {g}</li>)}
              {gaps.critical_gaps.length === 0 && <Empty text="No critical gaps identified." />}
            </ul>
            <h3 className="mt-4 text-sm font-semibold">Secondary gaps</h3>
            <ul className="mt-2 space-y-1.5">
              {gaps.secondary_gaps.map((g, i) => <li key={i} className="text-[12.5px] text-[var(--color-muted)]">— {g}</li>)}
            </ul>
          </Card>
          <Card className="p-5">
            <div className="flex items-center gap-2"><TriangleAlert className="size-4 text-[var(--color-warn)]" /><h3 className="text-sm font-semibold">Weak bullets &amp; metric opportunities</h3></div>
            <ul className="mt-2 space-y-2">
              {gaps.weak_bullets.map((b, i) => (
                <li key={i} className="rounded-lg border border-[var(--color-line)] bg-[var(--color-panel)]/60 p-2.5">
                  <p className="text-[12.5px]">{b.text}</p>
                  <p className="mt-1 text-[11.5px] text-[var(--color-warn)]">{b.problem}</p>
                  <p className="mt-1 text-[11.5px] text-[var(--color-muted)]">Fix: {b.fix}</p>
                </li>
              ))}
            </ul>
            {gaps.metric_opportunities.length > 0 && (
              <>
                <h3 className="mt-4 text-sm font-semibold">Add real numbers here</h3>
                <ul className="mt-2 space-y-1">
                  {gaps.metric_opportunities.map((m, i) => (
                    <li key={i} className="text-[12px] text-[var(--color-muted)]">• {m}</li>
                  ))}
                </ul>
              </>
            )}
          </Card>
          <Card className="p-5">
            <h3 className="text-sm font-semibold">Irrelevant content</h3>
            <ul className="mt-2 space-y-1">{gaps.irrelevant_content.map((x, i) => <li key={i} className="text-[12.5px] text-[var(--color-muted)]">— {x}</li>)}</ul>
            <h3 className="mt-4 text-sm font-semibold">Duplicates</h3>
            <ul className="mt-2 space-y-1">{gaps.duplicates.map((x, i) => <li key={i} className="text-[12.5px] text-[var(--color-muted)]">— {x}</li>)}</ul>
          </Card>
          <Card className="p-5">
            <h3 className="text-sm font-semibold">Information you could add</h3>
            <p className="mt-1 text-[11.5px] text-[var(--color-dim)]">The engine will not invent these — supply them and regenerate.</p>
            <ul className="mt-2 space-y-1">{gaps.missing_information.map((x, i) => <li key={i} className="text-[12.5px] text-[var(--color-muted)]">• {x}</li>)}</ul>
          </Card>
        </TabsContent>

        <TabsContent value="strategy" className="mt-4 grid gap-4 lg:grid-cols-[1fr_1fr]">
          <Card className="p-5">
            <h3 className="text-sm font-semibold">Positioning</h3>
            <p className="mt-1.5 text-[13px] leading-relaxed text-[var(--color-muted)]">{strategy.positioning}</p>
            <h3 className="mt-4 text-sm font-semibold">Narrative</h3>
            <p className="mt-1.5 text-[13px] leading-relaxed text-[var(--color-muted)]">{strategy.narrative}</p>
            <div className="mt-4 flex flex-wrap gap-2">
              <Badge tone="accent">template: {strategy.template}</Badge>
              <Badge tone="neutral">{strategy.page_target} page target</Badge>
              <Badge tone="neutral">tone: {strategy.tone}</Badge>
            </div>
          </Card>
          <div className="space-y-4">
            <Card className="p-5">
              <h3 className="text-sm font-semibold">Section order</h3>
              <ol className="mt-2 flex flex-wrap items-center gap-1.5 text-[12px]">
                {strategy.section_order.map((s, i) => (
                  <li key={s} className="flex items-center gap-1.5">
                    <span className="rounded-md border border-[var(--color-line)] bg-[var(--color-panel)] px-2 py-1">{i + 1}. {s}</span>
                    {i < strategy.section_order.length - 1 && <span className="text-[var(--color-dim)]">→</span>}
                  </li>
                ))}
              </ol>
            </Card>
            <Card className="p-5">
              <h3 className="text-sm font-semibold">Emphasise</h3>
              <ul className="mt-2 space-y-1">{strategy.emphasise.map((x, i) => <li key={i} className="text-[12.5px] text-[var(--color-muted)]">+ {x}</li>)}</ul>
              <h3 className="mt-4 text-sm font-semibold">De-emphasise</h3>
              <ul className="mt-2 space-y-1">{strategy.de_emphasise.map((x, i) => <li key={i} className="text-[12.5px] text-[var(--color-dim)]">− {x}</li>)}</ul>
              {strategy.risk_notes.length > 0 && (
                <><h3 className="mt-4 text-sm font-semibold">Honest risks</h3>
                <ul className="mt-2 space-y-1">{strategy.risk_notes.map((x, i) => <li key={i} className="text-[12.5px] text-[var(--color-warn)]">! {x}</li>)}</ul></>
              )}
            </Card>
          </div>
        </TabsContent>

        <TabsContent value="ats" className="mt-4 grid gap-4 lg:grid-cols-[1.1fr_1fr]">
          <Card className="p-5">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2"><ChartNoAxesColumn className="size-4 text-[var(--color-accent)]" /><h3 className="text-sm font-semibold">Score breakdown</h3></div>
              <div className="flex items-baseline gap-1">
                <span className={cn("stat-num text-2xl font-semibold", scoreTone(ats.score).text)}>{ats.score}</span>
                <span className="text-[11px] text-[var(--color-dim)]">/100</span>
              </div>
            </div>
            <div className="mt-3 space-y-3">
              {ats.breakdown.map((b) => (
                <div key={b.dimension}>
                  <div className="flex items-baseline justify-between text-[12.5px]">
                    <span>{b.dimension}</span>
                    <span className="text-[var(--color-muted)]">{b.score}/{b.max_score}</span>
                  </div>
                  <Progress value={(b.score / b.max_score) * 100} className="mt-1.5" />
                  <p className="mt-1 text-[11px] leading-relaxed text-[var(--color-dim)]">{b.detail}</p>
                </div>
              ))}
            </div>
            <p className="mt-4 rounded-lg border border-[var(--color-line)] bg-[var(--color-panel)]/60 p-2.5 text-[11px] leading-relaxed text-[var(--color-dim)]">
              {ats.methodology}
            </p>
          </Card>
          <div className="space-y-4">
            <Card className="p-5">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-semibold">Keyword coverage</h3>
                <span className="text-[12px] text-[var(--color-muted)]">{Math.round(ats.keyword_coverage * 100)}%</span>
              </div>
              <Progress value={ats.keyword_coverage * 100} className="mt-2" />
              <p className="mt-3 text-[11px] uppercase tracking-wider text-[var(--color-dim)]">Present</p>
              <div className="mt-1.5 flex flex-wrap gap-1">
                {ats.matched_keywords.slice(0, 40).map((k) => <Badge key={k} tone="success">{k}</Badge>)}
              </div>
              {ats.missing_keywords.length > 0 && (
                <>
                  <p className="mt-3 text-[11px] uppercase tracking-wider text-[var(--color-dim)]">Missing (only add if true)</p>
                  <div className="mt-1.5 flex flex-wrap gap-1">
                    {ats.missing_keywords.slice(0, 30).map((k) => <Badge key={k} tone="danger">{k}</Badge>)}
                  </div>
                </>
              )}
            </Card>
            <Card className="p-5">
              <h3 className="text-sm font-semibold">Section recommendations</h3>
              <ul className="mt-2 space-y-1.5">
                {ats.section_recommendations.map((r, i) => (
                  <li key={i} className="text-[12.5px] leading-relaxed text-[var(--color-muted)]">
                    <span className="text-[var(--color-ink)]">{r.section}:</span> {r.recommendation}
                  </li>
                ))}
              </ul>
              {ats.formatting_flags.length > 0 && (
                <div className="mt-3 rounded-lg border border-[var(--color-warn)]/25 bg-[var(--color-warn)]/[0.06] p-2.5">
                  <p className="text-[11px] font-medium text-[var(--color-warn)]">Formatting flags</p>
                  <ul className="mt-1 space-y-1">{ats.formatting_flags.map((f, i) => <li key={i} className="text-[11.5px] text-[var(--color-muted)]">• {f}</li>)}</ul>
                </div>
              )}
            </Card>
          </div>
        </TabsContent>

        <TabsContent value="recruiter" className="mt-4 grid gap-4 lg:grid-cols-[1fr_1.15fr]">
          <Card className="p-5">
            <div className="flex items-center gap-2"><BadgeCheck className="size-4 text-[var(--color-accent-2)]" /><h3 className="text-sm font-semibold">First impression</h3></div>
            <p className="mt-2 text-[13px] leading-relaxed text-[var(--color-muted)]">{recruiter.first_impression}</p>
            <div className="mt-4 space-y-2.5">
              {recruiter.dimensions.map((d) => (
                <div key={d.dimension}>
                  <div className="flex justify-between text-[12px]">
                    <span className="capitalize">{d.dimension.replaceAll("_", " ")}</span>
                    <span className="text-[var(--color-muted)]">{d.score}/10</span>
                  </div>
                  <Progress value={d.score * 10} className="mt-1" />
                  <p className="mt-0.5 text-[11px] text-[var(--color-dim)]">{d.comment}</p>
                </div>
              ))}
            </div>
          </Card>
          <div className="space-y-4">
            <Card className="p-5">
              <h3 className="text-sm font-semibold">Concerns</h3>
              <ul className="mt-2 space-y-1.5">{recruiter.concerns.map((x, i) => (
                <li key={i} className="flex gap-2 text-[12.5px] leading-relaxed text-[var(--color-muted)]"><CircleAlert className="mt-0.5 size-3 shrink-0 text-[var(--color-warn)]" />{x}</li>
              ))}</ul>
            </Card>
            <Card className="p-5">
              <h3 className="text-sm font-semibold">Recommendations</h3>
              <ul className="mt-2 space-y-1.5">{recruiter.recommendations.map((x, i) => (
                <li key={i} className="flex gap-2 text-[12.5px] leading-relaxed text-[var(--color-muted)]"><ListChecks className="mt-0.5 size-3 shrink-0 text-[var(--color-accent)]" />{x}</li>
              ))}</ul>
            </Card>
          </div>
        </TabsContent>

        <TabsContent value="quality" className="mt-4 space-y-4">
          {full ? (
          <Card className="p-5">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold">Factuality &amp; consistency gate</h3>
              <Badge tone={quality.passed ? "success" : "danger"}>{quality.passed ? "Passed" : "Needs review"}</Badge>
            </div>
            <ul className="mt-3 space-y-2">
              {quality.issues.map((i, idx) => (
                <li key={idx} className="rounded-lg border border-[var(--color-line)] bg-[var(--color-panel)]/60 p-2.5">
                  <div className="flex items-center gap-2">
                    {i.severity === "error" ? <AlertOctagon className="size-3 text-[var(--color-danger)]" /> :
                     i.severity === "warning" ? <TriangleAlert className="size-3 text-[var(--color-warn)]" /> :
                     <Info className="size-3 text-[var(--color-accent)]" />}
                    <span className="text-[12px] font-medium capitalize">{i.severity}</span>
                    <span className="text-[11px] text-[var(--color-dim)]">{i.location}</span>
                  </div>
                  <p className="mt-1 text-[12.5px]">{i.issue}</p>
                  <p className="mt-0.5 text-[11.5px] text-[var(--color-muted)]">{i.suggestion}</p>
                </li>
              ))}
              {quality.issues.length === 0 && <Empty text="No issues found." />}
            </ul>
          </Card>
          ) : (
            <Card className="p-6 text-center text-[13px] text-[var(--color-muted)]">
              The factuality and consistency gate runs after the resume is rewritten. Generate the
              optimised resume to see it.
            </Card>
          )}
          {full && (quality.factuality_notes.length > 0 || quality.consistency_notes.length > 0) && (
            <div className="grid gap-4 sm:grid-cols-2">
              <Card className="p-5">
                <h3 className="text-sm font-semibold">Factuality notes</h3>
                <ul className="mt-2 space-y-1">{quality.factuality_notes.map((n, i) => <li key={i} className="text-[12.5px] text-[var(--color-muted)]">— {n}</li>)}</ul>
              </Card>
              <Card className="p-5">
                <h3 className="text-sm font-semibold">Consistency notes</h3>
                <ul className="mt-2 space-y-1">{quality.consistency_notes.map((n, i) => <li key={i} className="text-[12.5px] text-[var(--color-muted)]">— {n}</li>)}</ul>
              </Card>
            </div>
          )}
        </TabsContent>
      </Tabs>
    </div>
  );
}

function Empty({ text }: { text: string }) {
  return <li className="text-[12.5px] text-[var(--color-dim)]">{text}</li>;
}
