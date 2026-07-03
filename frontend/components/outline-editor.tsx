"use client";

import { useMemo, useState } from "react";
import { ChevronDown, ChevronUp, Plus, Sparkles, X } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Logo } from "@/components/logo";
import { api, type Plan } from "@/lib/api";
import { cn } from "@/lib/utils";

interface Chip {
  key: number;
  theme: string;
}

const MAX_WEEKS = 20; // matches the backend OutlineRequest cap

/** The outline-editing step: the AI sketched one theme per week; the learner
 *  adds, removes, renames, and reorders the rounded-rectangle chips, then hits
 *  Finish to generate the full day-by-day sheet. */
export function OutlineEditor({
  plan,
  onStarted,
}: {
  plan: Plan;
  onStarted: () => void;
}) {
  const initial = useMemo<Chip[]>(
    () => plan.weeks.map((w, i) => ({ key: i, theme: w.theme })),
    [plan.weeks]
  );
  const [chips, setChips] = useState<Chip[]>(initial);
  const [nextKey, setNextKey] = useState(initial.length);
  const [busy, setBusy] = useState(false);

  function rename(key: number, theme: string) {
    setChips((cs) => cs.map((c) => (c.key === key ? { ...c, theme } : c)));
  }
  function remove(key: number) {
    setChips((cs) => cs.filter((c) => c.key !== key));
  }
  function add() {
    setChips((cs) => (cs.length >= MAX_WEEKS ? cs : [...cs, { key: nextKey, theme: "" }]));
    setNextKey((k) => k + 1);
  }
  function move(index: number, dir: -1 | 1) {
    setChips((cs) => {
      const next = [...cs];
      const j = index + dir;
      if (j < 0 || j >= next.length) return cs;
      [next[index], next[j]] = [next[j], next[index]];
      return next;
    });
  }

  async function finish() {
    const themes = chips.map((c) => c.theme.trim()).filter(Boolean);
    if (themes.length === 0) {
      toast.error("Add at least one week.");
      return;
    }
    setBusy(true);
    try {
      await api.finalizeOutline(plan.id, themes.map((theme) => ({ theme })));
      onStarted();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Could not start generation.");
      setBusy(false);
    }
  }

  const valid = chips.some((c) => c.theme.trim().length > 0);

  return (
    <main className="paper-texture flex min-h-screen flex-col">
      <header className="mx-auto flex w-full max-w-5xl items-center justify-between px-6 py-7">
        <Logo />
        <span className="max-w-[50%] truncate rounded-full border border-border bg-card px-4 py-1.5 text-[13px] text-ink-soft">
          {plan.goal}
        </span>
      </header>

      <div className="mx-auto flex w-full max-w-2xl flex-1 flex-col px-6 pb-28 pt-2">
        <div className="anim-rise">
          <p className="text-[13px] font-medium text-ink-soft">Your outline</p>
          <h1 className="font-display mt-3 text-balance text-3xl font-medium leading-tight text-ink sm:text-4xl">
            {plan.title ?? "Your week-by-week plan"}
          </h1>
          <p className="mt-3 text-[14.5px] leading-relaxed text-ink-soft">
            Here&rsquo;s a theme for each week. Rename anything, drop weeks you
            don&rsquo;t want, add your own — then hit Finish and I&rsquo;ll fill
            in the daily tasks.
          </p>
        </div>

        <div className="anim-rise anim-d2 mt-7 flex flex-col gap-2.5">
          {chips.map((chip, i) => (
            <div
              key={chip.key}
              className="group flex items-center gap-2 rounded-2xl border border-border bg-card p-2 pl-3 transition-shadow focus-within:border-mark/50 focus-within:shadow-[0_4px_14px_rgba(229,155,46,0.10)]"
            >
              <span className="flex size-7 shrink-0 items-center justify-center rounded-full bg-paper-deep font-mono text-[12px] font-semibold text-ink-soft">
                {i + 1}
              </span>
              <input
                value={chip.theme}
                onChange={(e) => rename(chip.key, e.target.value)}
                placeholder="Name this week…"
                maxLength={80}
                className="h-9 flex-1 bg-transparent text-[15px] font-medium text-ink outline-none placeholder:text-ink-soft/50"
              />
              <div className="flex shrink-0 items-center">
                <button
                  aria-label="Move up"
                  onClick={() => move(i, -1)}
                  disabled={i === 0}
                  className="rounded-md p-1.5 text-ink-soft/40 transition-colors hover:text-ink disabled:opacity-30"
                >
                  <ChevronUp className="size-3.5" />
                </button>
                <button
                  aria-label="Move down"
                  onClick={() => move(i, 1)}
                  disabled={i === chips.length - 1}
                  className="rounded-md p-1.5 text-ink-soft/40 transition-colors hover:text-ink disabled:opacity-30"
                >
                  <ChevronDown className="size-3.5" />
                </button>
                <button
                  aria-label="Remove week"
                  onClick={() => remove(chip.key)}
                  className="rounded-md p-1.5 text-ink-soft/50 transition-colors hover:bg-destructive/10 hover:text-destructive"
                >
                  <X className="size-3.5" />
                </button>
              </div>
            </div>
          ))}

          {chips.length < MAX_WEEKS && (
            <button
              onClick={add}
              className="flex items-center justify-center gap-2 rounded-2xl border-2 border-dashed border-input bg-card/40 py-3.5 text-[14px] font-medium text-ink-soft transition-colors hover:border-mark/40 hover:text-ink"
            >
              <Plus className="size-4" />
              Add a week
            </button>
          )}
        </div>
      </div>

      {/* sticky finish bar */}
      <div
        className={cn(
          "fixed inset-x-0 bottom-0 border-t border-border bg-paper/85 backdrop-blur",
          "px-6 py-4"
        )}
      >
        <div className="mx-auto flex w-full max-w-2xl items-center justify-between gap-4">
          <span className="font-mono text-[11px] uppercase tracking-wider text-ink-soft">
            {chips.filter((c) => c.theme.trim()).length} weeks
          </span>
          <Button
            onClick={finish}
            disabled={!valid || busy}
            size="lg"
            className="rounded-full px-7 font-semibold"
          >
            <Sparkles className="size-4" />
            {busy ? "Starting…" : "Finish & build plan"}
          </Button>
        </div>
      </div>
    </main>
  );
}
