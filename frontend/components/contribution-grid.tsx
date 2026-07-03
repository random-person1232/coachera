"use client";

import { useMemo } from "react";
import type { Week } from "@/lib/api";
import {
  WEEKDAYS,
  WEEKDAYS_SHORT,
  dayKey,
  type DayInfo,
  type DayStatus,
} from "@/lib/days";
import { cn } from "@/lib/utils";

// Every cell starts white; colour is earned by doing (green/yellow) or lost by
// skipping ahead (red). A free day stays white so it hides among the rest —
// todo/free/empty deliberately share the neutral look.
const NEUTRAL_CELL = "bg-card border-line hover:border-ink/30";
const CELL: Record<DayStatus, string> = {
  done: "bg-green border-transparent",
  partial: "bg-yellow border-transparent",
  skipped: "bg-red border-transparent",
  todo: NEUTRAL_CELL,
  free: NEUTRAL_CELL,
  empty: NEUTRAL_CELL,
};

const EMPTY: DayInfo = { status: "empty", done: 0, total: 0, isFree: false };

/** A GitHub-style calendar of the whole plan: one square per day. Positional
 *  (week × weekday), not tied to real dates — you move at your own pace. Click a
 *  square to jump to that day; the one secret free day surprises you. */
export function ContributionGrid({
  weeks,
  dayInfo,
  onSelect,
}: {
  weeks: Week[];
  dayInfo: Map<string, DayInfo>;
  onSelect: (weekId: number, dayIndex: number, info: DayInfo) => void;
}) {
  const rows = useMemo(
    () =>
      [...weeks]
        .sort((a, b) => a.week_number - b.week_number)
        .map((w) => ({
          weekId: w.id,
          week_number: w.week_number,
          cells: Array.from({ length: 7 }, (_, day) => ({
            day,
            info: dayInfo.get(dayKey(w.id, day)) ?? EMPTY,
          })),
        })),
    [weeks, dayInfo]
  );

  if (rows.length === 0) return null;

  return (
    <section className="anim-rise rounded-3xl border border-border bg-card p-5 sm:p-6">
      <div className="flex items-center justify-between">
        <p className="font-mono text-[11px] uppercase tracking-[0.22em] text-ink-soft">
          Daily progress
        </p>
        <div className="hidden items-center gap-3 font-mono text-[10px] uppercase tracking-wider text-ink-soft sm:flex">
          <Legend className="bg-green" label="done" />
          <Legend className="bg-yellow" label="partial" />
          <Legend className="bg-red" label="missed" />
        </div>
      </div>

      <div className="mt-4 overflow-x-auto">
        <div className="inline-grid grid-cols-[auto_repeat(7,minmax(0,1fr))] gap-1.5">
          {/* weekday header */}
          <span />
          {WEEKDAYS_SHORT.map((d, i) => (
            <span
              key={i}
              className="text-center font-mono text-[10px] text-ink-soft/70"
              title={WEEKDAYS[i]}
            >
              {d}
            </span>
          ))}

          {rows.map((row) => (
            <Row key={row.weekId} row={row} onSelect={onSelect} />
          ))}
        </div>
      </div>
    </section>
  );
}

function Row({
  row,
  onSelect,
}: {
  row: {
    weekId: number;
    week_number: number;
    cells: { day: number; info: DayInfo }[];
  };
  onSelect: (weekId: number, dayIndex: number, info: DayInfo) => void;
}) {
  return (
    <>
      <span className="flex items-center pr-1 font-mono text-[10px] uppercase tracking-wider text-ink-soft/70">
        W{row.week_number}
      </span>
      {row.cells.map((c) => (
        <button
          key={c.day}
          type="button"
          onClick={() => onSelect(row.weekId, c.day, c.info)}
          aria-label={`Week ${row.week_number}, ${WEEKDAYS[c.day]}`}
          title={`Week ${row.week_number} · ${WEEKDAYS[c.day]} — ${cellHint(c.info)}`}
          className={cn(
            "aspect-square w-full max-w-6 cursor-pointer rounded-[5px] border transition-colors",
            CELL[c.info.status]
          )}
        />
      ))}
    </>
  );
}

/** Hover text. Keeps white days vague so the free day never gives itself away. */
function cellHint(info: DayInfo): string {
  switch (info.status) {
    case "done":
      return `all done (${info.done}/${info.total})`;
    case "partial":
      return `${info.done}/${info.total} done`;
    case "skipped":
      return "missed — catch up when you can";
    default:
      return "not started — click to open";
  }
}

function Legend({ className, label }: { className: string; label: string }) {
  return (
    <span className="inline-flex items-center gap-1.5">
      <span className={cn("size-2.5 rounded-[3px]", className)} />
      {label}
    </span>
  );
}
