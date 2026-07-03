import { Check, Flame } from "lucide-react";

// A faithful, self-contained still of the actual app UI — the plan screen with
// its practice-log grid and a live week. Deliberately a *server* component with
// no data or client JS: it renders as static HTML (crawlable, zero hydration
// cost) and shows, rather than tells, what Coachera produces. It reuses the
// exact Marginalia vocabulary (paper, ink, the earned amber mark) so the
// landing page previews the real thing instead of a marketing mock.

// Practice-log grid: one square per day. Colour is earned (green/yellow) or
// lost by skipping ahead (red); untouched days stay on paper.
type Cell = "done" | "partial" | "missed" | "todo";
const GRID: Cell[][] = [
  ["done", "done", "done", "partial", "done", "done", "todo"],
  ["done", "done", "missed", "done", "done", "partial", "done"],
  ["done", "done", "partial", "done", "todo", "todo", "todo"],
  ["todo", "todo", "todo", "todo", "todo", "todo", "todo"],
];
const CELL_CLASS: Record<Cell, string> = {
  done: "bg-green border-transparent",
  partial: "bg-yellow border-transparent",
  missed: "bg-red border-transparent",
  todo: "bg-card border-line",
};

const TASKS: { label: string; done: boolean }[] = [
  { label: "Automate the Boring Stuff, ch. 4–5 (lists, dicts)", done: true },
  { label: "Build a contact book stored in a dict", done: true },
  { label: "Explain when you'd pick a list vs. a dict", done: false },
];

// Static progress ring — 62% of the way through, drawn straight to SVG.
function Ring({ pct = 0.62, size = 54 }: { pct?: number; size?: number }) {
  const stroke = 6;
  const r = (size - stroke) / 2;
  const c = 2 * Math.PI * r;
  return (
    <div className="relative shrink-0" style={{ width: size, height: size }}>
      <svg width={size} height={size} className="-rotate-90">
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="var(--paper-deep)" strokeWidth={stroke} />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={r}
          fill="none"
          stroke="var(--mark)"
          strokeWidth={stroke}
          strokeLinecap="round"
          strokeDasharray={c}
          strokeDashoffset={c * (1 - pct)}
        />
      </svg>
      <span className="font-display absolute inset-0 flex items-center justify-center text-[13px] font-semibold text-ink">
        {Math.round(pct * 100)}%
      </span>
    </div>
  );
}

export function ProductPreview() {
  return (
    <div className="relative w-full max-w-md">
      {/* soft amber glow behind the card — the one earned accent */}
      <div
        aria-hidden
        className="absolute -inset-6 -z-10 rounded-[2.5rem] bg-[radial-gradient(60%_60%_at_70%_20%,rgba(229,155,46,0.16),transparent_70%)]"
      />
      <div className="rounded-3xl border border-border bg-card p-5 shadow-[0_2px_4px_rgba(60,50,30,0.05),0_24px_60px_rgba(60,50,30,0.14)]">
        {/* plan header */}
        <div className="flex items-center gap-3">
          <Ring />
          <div className="min-w-0 flex-1">
            <p className="font-mono text-[10px] uppercase tracking-[0.2em] text-ink-soft">
              Week 3 of 8
            </p>
            <h3 className="font-display truncate text-[17px] font-semibold text-ink">
              Learn Python
            </h3>
          </div>
          <span className="inline-flex shrink-0 items-center gap-1 rounded-full border border-mark/40 bg-mark-soft px-2.5 py-1 font-mono text-[11px] font-semibold text-mark-deep">
            <Flame className="size-3.5" strokeWidth={2} />
            12
          </span>
        </div>

        {/* practice-log grid */}
        <div className="mt-5 grid grid-cols-7 gap-1.5">
          {GRID.flatMap((row, w) =>
            row.map((cell, d) => (
              <span
                key={`${w}-${d}`}
                className={`aspect-square rounded-[5px] border ${CELL_CLASS[cell]}`}
              />
            ))
          )}
        </div>

        {/* live week card */}
        <div className="mt-5 rounded-2xl border border-border bg-paper p-4">
          <div className="flex items-center justify-between">
            <p className="font-display text-[14px] font-semibold text-ink">
              Lists &amp; dictionaries
            </p>
            <span className="font-mono text-[11px] text-ink-soft">2/3</span>
          </div>
          <ul className="mt-3 flex flex-col gap-2.5">
            {TASKS.map((t) => (
              <li key={t.label} className="flex items-start gap-2.5">
                <span
                  className={`mt-px flex size-[18px] shrink-0 items-center justify-center rounded-[6px] border ${
                    t.done ? "border-mark bg-mark text-ink" : "border-input bg-card"
                  }`}
                >
                  {t.done && <Check className="size-3" strokeWidth={3} />}
                </span>
                <span
                  className={`text-[13px] leading-snug ${
                    t.done ? "mark-done text-ink" : "text-ink-soft"
                  }`}
                >
                  {t.label}
                </span>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </div>
  );
}
