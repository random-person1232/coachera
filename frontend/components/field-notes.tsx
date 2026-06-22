"use client";

import { BookOpen, ExternalLink, Sparkles, Users } from "lucide-react";
import type { Community, GlossaryTerm, LearningRecord } from "@/lib/api";

const RECORD_LABEL: Record<LearningRecord["kind"], string> = {
  demonstrated: "Mastered",
  "prior-knowledge": "Already knew",
  "misconception-corrected": "Cleared up",
  "mission-shift": "Mission shift",
};

/** The learning artifacts that accrue as the coach teaches: what the learner
 *  has proven (learning records), the canonical vocabulary (glossary), and
 *  where to test skills on real people (communities). Each card only appears
 *  once it has something to show, so a fresh plan stays clean and these earn
 *  their place over time. */
export function FieldNotes({
  communities,
  records,
  glossary,
}: {
  communities: Community[];
  records: LearningRecord[];
  glossary: GlossaryTerm[];
}) {
  const mastered = records.filter((r) => !r.superseded_by);
  if (!communities.length && !mastered.length && !glossary.length) return null;

  return (
    <div className="mt-8 flex flex-col gap-5">
      {mastered.length > 0 && (
        <section className="rounded-3xl border border-moss/30 bg-moss-soft/30 p-5 sm:p-6">
          <div className="flex items-center gap-2 font-mono text-[11px] uppercase tracking-[0.22em] text-moss">
            <Sparkles className="size-3.5" />
            What you&rsquo;ve shown your coach
          </div>
          <ul className="mt-3 flex flex-col gap-3">
            {mastered.map((r) => (
              <li key={r.id} className="flex flex-col gap-0.5">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="rounded-full bg-moss/15 px-2 py-px font-mono text-[9px] font-semibold uppercase tracking-wide text-moss">
                    {RECORD_LABEL[r.kind] ?? "Noted"}
                  </span>
                  <span className="text-[14px] font-medium text-ink">
                    {r.title}
                  </span>
                </div>
                <p className="text-[13px] leading-snug text-ink-soft">
                  {r.insight}
                </p>
              </li>
            ))}
          </ul>
        </section>
      )}

      {glossary.length > 0 && (
        <section className="rounded-3xl border border-border bg-card p-5 sm:p-6">
          <div className="flex items-center gap-2 font-mono text-[11px] uppercase tracking-[0.22em] text-gold">
            <BookOpen className="size-3.5" />
            Your vocabulary
          </div>
          <dl className="mt-3 flex flex-col gap-3">
            {glossary.map((g) => (
              <div key={g.id}>
                <dt className="text-[14px] font-semibold text-ink">{g.term}</dt>
                <dd className="text-[13px] leading-snug text-ink-soft">
                  {g.definition}
                  {g.aliases && (
                    <span className="text-ink-soft/70">
                      {" "}
                      · not: {g.aliases}
                    </span>
                  )}
                </dd>
              </div>
            ))}
          </dl>
        </section>
      )}

      {communities.length > 0 && (
        <section className="rounded-3xl border border-border bg-card p-5 sm:p-6">
          <div className="flex items-center gap-2 font-mono text-[11px] uppercase tracking-[0.22em] text-flame">
            <Users className="size-3.5" />
            Where to test your skills
          </div>
          <p className="mt-1.5 text-[12.5px] leading-relaxed text-ink-soft">
            Real feedback from real people — the wisdom lessons can&rsquo;t give
            you.
          </p>
          <ul className="mt-3 flex flex-col gap-2.5">
            {communities.map((c, i) => (
              <li key={i} className="flex flex-col gap-0.5">
                {c.url ? (
                  <a
                    href={c.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex w-fit items-center gap-1 text-[14px] font-medium text-flame underline-offset-2 hover:underline"
                  >
                    <ExternalLink className="size-3" />
                    {c.name}
                  </a>
                ) : (
                  <span className="text-[14px] font-medium text-ink">
                    {c.name}
                  </span>
                )}
                {c.why && (
                  <span className="text-[13px] leading-snug text-ink-soft">
                    {c.why}
                  </span>
                )}
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
