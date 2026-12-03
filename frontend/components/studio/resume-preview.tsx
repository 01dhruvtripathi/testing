"use client";
import type { Layout, ResumeContent } from "@/lib/types";
import { dateRange, flatten, layoutCss, orderedSections, wordCount } from "@/lib/resume-utils";

export function ResumePreview({
  content,
  layout,
  className = "",
}: {
  content: ResumeContent;
  layout: Partial<Layout>;
  className?: string;
}) {
  const p = content.personal;
  const contact = [p.email, p.phone, p.location].filter(Boolean);
  const links = (p.links || []).map((l) => l.url).filter(Boolean);
  const sections = orderedSections(content);

  return (
    <div className={`paper ${className}`} style={layoutCss(layout)}>
      <header className="text-center">
        <div className="resume-name">{p.name || "Your Name"}</div>
        {(content.headline || p.title) && (
          <div className="mt-0.5 text-[0.98em] text-[#3b4450]">{content.headline || p.title}</div>
        )}
        {(contact.length > 0 || links.length > 0) && (
          <div className="muted mt-1 text-[0.86em]">
            {[...contact, ...links].join("  •  ")}
          </div>
        )}
        <hr className="mx-auto mt-2 w-full border-0 border-t" style={{ borderColor: "var(--paper-accent)", borderTopWidth: 1 }} />
      </header>

      {sections.map((key) => (
        <section key={key}>
          <h2>{sectionTitle(key)}</h2>
          {key === "summary" && <p className="whitespace-pre-line">{flatten(content.summary)}</p>}

          {key === "skills" && (
            <div className="space-y-0.5">
              {content.skills.map((g, i) => (
                <div key={i}>
                  <span className="font-semibold">{g.group}: </span>
                  <span>{g.items.join(", ")}</span>
                </div>
              ))}
            </div>
          )}

          {key === "experience" && (
            <div className="space-y-2">
              {content.experience.map((e, i) => (
                <div key={i}>
                  <div className="flex items-baseline justify-between gap-3">
                    <div className="font-semibold">
                      {e.role}
                      {e.company && <span className="font-normal"> — {e.company}</span>}
                    </div>
                    <div className="muted shrink-0 text-[0.88em]">{dateRange(e.start, e.end)}</div>
                  </div>
                  {e.location && <div className="muted text-[0.85em] italic">{e.location}</div>}
                  <ul className="list-disc">
                    {e.bullets.map((b, j) => (
                      <li key={j}>{b}</li>
                    ))}
                  </ul>
                </div>
              ))}
            </div>
          )}

          {key === "projects" && (
            <div className="space-y-2">
              {content.projects.map((pr, i) => (
                <div key={i}>
                  <div className="flex items-baseline justify-between gap-3">
                    <div className="font-semibold">{pr.name}</div>
                    {pr.link && <a className="text-[0.85em]" href={pr.link.startsWith("http") ? pr.link : `https://${pr.link}`}>{pr.link}</a>}
                  </div>
                  {pr.subtitle && <div className="muted text-[0.88em] italic">{pr.subtitle}</div>}
                  <ul className="list-disc">
                    {pr.bullets.map((b, j) => (
                      <li key={j}>{b}</li>
                    ))}
                  </ul>
                </div>
              ))}
            </div>
          )}

          {key === "education" && (
            <div className="space-y-1.5">
              {content.education.map((ed, i) => (
                <div key={i}>
                  <div className="flex items-baseline justify-between gap-3">
                    <div className="font-semibold">
                      {ed.institution}
                      {ed.location && <span className="font-normal muted"> · {ed.location}</span>}
                    </div>
                    <div className="muted shrink-0 text-[0.88em]">{dateRange(ed.start, ed.end)}</div>
                  </div>
                  <div className="text-[0.95em]">
                    {[ed.degree, ed.field].filter(Boolean).join(", ")}
                    {ed.details.length > 0 && <span className="muted"> — {ed.details.join(" · ")}</span>}
                  </div>
                </div>
              ))}
            </div>
          )}

          {key === "certifications" && (
            <ul className="list-disc">
              {content.certifications.map((c, i) => (
                <li key={i}>
                  <span className="font-semibold">{c.name}</span>
                  {(c.issuer || c.year) && <span className="muted"> — {[c.issuer, c.year].filter(Boolean).join(", ")}</span>}
                </li>
              ))}
            </ul>
          )}

          {key === "publications" && (
            <ul className="list-disc">
              {content.publications.map((pub, i) => (
                <li key={i}>
                  {pub.title}
                  {(pub.venue || pub.year) && <span className="muted"> — {[pub.venue, pub.year].filter(Boolean).join(", ")}</span>}
                </li>
              ))}
            </ul>
          )}

          {key === "awards" && (
            <ul className="list-disc">
              {content.awards.map((a, i) => (
                <li key={i}>
                  {a.title}
                  {(a.issuer || a.year) && <span className="muted"> — {[a.issuer, a.year].filter(Boolean).join(", ")}</span>}
                </li>
              ))}
            </ul>
          )}

          {key === "activities" && (
            <ul className="list-disc">
              {content.activities.map((a, i) => (
                <li key={i}>
                  <span className="font-semibold">{a.title}</span> {a.details}
                </li>
              ))}
            </ul>
          )}
        </section>
      ))}

      <footer className="mt-3 flex justify-between text-[0.7em] text-[#9aa4b2]">
        <span>{p.name || "Resume"}</span>
        <span>{wordCount(content)} words</span>
      </footer>
    </div>
  );
}

function sectionTitle(key: string) {
  const map: Record<string, string> = {
    summary: "Professional Summary",
    skills: "Technical Skills",
    experience: "Professional Experience",
    projects: "Projects",
    education: "Education",
    certifications: "Certifications",
    publications: "Publications",
    awards: "Awards & Achievements",
    activities: "Activities",
  };
  return map[key] || key;
}
