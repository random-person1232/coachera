"use client";

import { useState } from "react";
import { BookOpen, ChevronDown } from "lucide-react";
import type { GlossaryTerm } from "@/lib/api";
import { cn } from "@/lib/utils";

/** Read-only glossary the coach builds as it teaches — just the keyword and a
 *  plain one-line definition (the deeper AI context stays backend-side).
 *  Collapsed by default to keep the sheet clean; only appears once it has terms. */
export function GlossaryPanel({ terms }: { terms: GlossaryTerm[] }) {
  const [open, setOpen] = useState(false);
  if (!terms.length) return null;

  return (
    <section className="mt-8 rounded-3xl border border-border bg-card p-5 sm:p-6">
      <button
        onClick={() => setOpen((o) => !o)}
        className="flex w-full items-center gap-2"
      >
        <BookOpen className="size-3.5 text-mark-deep" />
        <span className="font-mono text-[11px] uppercase tracking-[0.22em] text-mark-deep">
          Glossary
        </span>
        <span className="font-mono text-[11px] text-ink-soft">
          {terms.length}
        </span>
        <span className="flex-1" />
        <ChevronDown
          className={cn(
            "size-4 text-ink-soft/60 transition-transform",
            open ? "rotate-0" : "-rotate-90"
          )}
        />
      </button>

      {open && (
        <dl className="mt-4 flex flex-col gap-3">
          {terms.map((g) => (
            <div key={g.term}>
              <dt className="text-[14px] font-semibold text-ink">{g.term}</dt>
              <dd className="text-[13px] leading-snug text-ink-soft">
                {g.definition}
                {g.aliases && (
                  <span className="text-ink-soft/70"> · not: {g.aliases}</span>
                )}
              </dd>
            </div>
          ))}
        </dl>
      )}
    </section>
  );
}
