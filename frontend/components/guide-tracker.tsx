"use client";

import { useCallback, useMemo, useSyncExternalStore } from "react";
import Link from "next/link";
import {
  ArrowRight,
  BookOpen,
  Check,
  Dumbbell,
  Eye,
  Flame,
  RotateCcw,
  Sparkles,
} from "lucide-react";
import { toast } from "sonner";
import type { GuideTask, GuideWeek } from "@/lib/study-guides";
import { cn } from "@/lib/utils";

const TASK_ICON: Record<GuideTask["kind"], typeof BookOpen> = {
  read: BookOpen,
  watch: Eye,
  practice: Dumbbell,
  review: RotateCcw,
};

const taskId = (w: number, t: number) => `${w}:${t}`;
const storageKey = (slug: string) => `coachera-guide:${slug}`;

// localStorage-backed store, read through useSyncExternalStore. This is the
// React-sanctioned way to surface an external store: the server snapshot is a
// stable empty array (so SSR HTML matches first paint — no hydration mismatch,
// full SEO content), and the client re-syncs to saved progress after mount.
const listeners = new Map<string, Set<() => void>>();
const cache = new Map<string, { raw: string | null; value: string[] }>();
const EMPTY: string[] = [];

function snapshot(slug: string): string[] {
  let raw: string | null = null;
  try {
    raw = localStorage.getItem(storageKey(slug));
  } catch {
    /* storage unavailable */
  }
  // useSyncExternalStore demands a referentially-stable snapshot; only rebuild
  // the array when the underlying string actually changed.
  const cached = cache.get(slug);
  if (cached && cached.raw === raw) return cached.value;
  let value: string[] = EMPTY;
  try {
    value = raw ? (JSON.parse(raw) as string[]) : EMPTY;
  } catch {
    value = EMPTY;
  }
  cache.set(slug, { raw, value });
  return value;
}

function subscribe(slug: string, cb: () => void): () => void {
  let set = listeners.get(slug);
  if (!set) {
    set = new Set();
    listeners.set(slug, set);
  }
  set.add(cb);
  const onStorage = (e: StorageEvent) => {
    if (e.key === storageKey(slug)) cb();
  };
  window.addEventListener("storage", onStorage);
  return () => {
    set!.delete(cb);
    window.removeEventListener("storage", onStorage);
  };
}

function writeProgress(slug: string, ids: string[]) {
  try {
    localStorage.setItem(storageKey(slug), JSON.stringify(ids));
  } catch {
    /* storage full or blocked — progress just won't persist */
  }
  cache.delete(slug); // force a fresh snapshot on next read
  listeners.get(slug)?.forEach((cb) => cb());
}

// The public study guides are static, logged-out SEO pages, so real progress
// can't live on a server. This component makes them *playable* anyway: it keeps
// per-task progress in localStorage, lets a stranger earn the amber mark and
// watch weeks hit "complete", and — once they've invested a few checks — offers
// to save it all behind a free account. Investment first, ask second.
//
// The task text is rendered identically on the server (all-unchecked) so the
// first paint matches the SSR HTML: no hydration mismatch, full SEO content.
export function GuideTracker({
  slug,
  weeks,
}: {
  slug: string;
  weeks: GuideWeek[];
}) {
  const ids = useSyncExternalStore(
    useCallback((cb) => subscribe(slug, cb), [slug]),
    useCallback(() => snapshot(slug), [slug]),
    () => EMPTY
  );
  const done = useMemo(() => new Set(ids), [ids]);

  const total = useMemo(
    () => weeks.reduce((n, w) => n + w.tasks.length, 0),
    [weeks]
  );

  const completed = done.size;
  const pct = total > 0 ? Math.round((completed / total) * 100) : 0;

  function toggle(w: number, t: number, week: GuideWeek) {
    const id = taskId(w, t);
    const next = new Set(done);
    if (next.has(id)) {
      next.delete(id);
    } else {
      next.add(id);
      // Celebrate the meaningful milestone — a finished week — not every click.
      const weekIds = week.tasks.map((_, ti) => taskId(w, ti));
      if (weekIds.every((x) => next.has(x))) {
        toast.success(`Week ${w + 1} complete — nice work.`, {
          icon: <Sparkles className="size-4 text-mark-deep" />,
        });
      }
      if (next.size === total) {
        toast.success("You finished the whole guide. Time for the real thing.");
      }
    }
    writeProgress(slug, [...next]);
  }

  function reset() {
    writeProgress(slug, []);
    toast("Progress cleared.");
  }

  return (
    <section className="anim-rise anim-d6 mt-12">
      {/* Live progress header — the momentum gauge that makes it a game. */}
      <div className="sticky top-3 z-10 rounded-2xl border border-border bg-card/95 p-4 shadow-[0_2px_10px_rgba(60,50,30,0.06)] backdrop-blur">
        <div className="flex items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <h2 className="font-display text-lg font-semibold tracking-tight text-ink">
              The week-by-week plan
            </h2>
            {completed > 0 && (
              <span className="inline-flex items-center gap-1 rounded-full border border-mark/40 bg-mark-soft px-2 py-0.5 font-mono text-[11px] font-semibold text-mark-deep">
                <Flame className="size-3" strokeWidth={2.25} />
                {completed}
              </span>
            )}
          </div>
          <span className="font-mono text-[12px] text-ink-soft">
            {completed}/{total} · {pct}%
          </span>
        </div>
        <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-paper-deep">
          <div
            className="h-full rounded-full bg-mark transition-all duration-500"
            style={{ width: `${pct}%` }}
          />
        </div>
        {completed > 0 && (
          <button
            onClick={reset}
            className="mt-2 font-mono text-[10px] uppercase tracking-wider text-ink-soft/60 transition-colors hover:text-ink-soft"
          >
            Reset progress
          </button>
        )}
      </div>

      {/* Endowment hook: only after they've invested effort do we ask them to
          save it. By then the progress bar is theirs and losing it stings. */}
      {completed >= 3 && (
        <Link
          href="/login"
          className="anim-rise group mt-4 flex items-center gap-3 rounded-2xl border border-mark/40 bg-mark-soft/60 p-4 transition-shadow hover:shadow-[0_6px_20px_rgba(229,155,46,0.16)]"
        >
          <Sparkles className="size-5 shrink-0 text-mark-deep" strokeWidth={1.75} />
          <div className="min-w-0 flex-1">
            <p className="font-display text-[14.5px] font-semibold text-ink">
              You&apos;re {pct}% in — save your progress.
            </p>
            <p className="text-[13px] leading-snug text-ink-soft">
              Create a free account to keep this streak, get quizzes, and resize
              the plan to your real schedule.
            </p>
          </div>
          <ArrowRight className="size-4 shrink-0 text-mark-deep transition-transform group-hover:translate-x-0.5" />
        </Link>
      )}

      <ol className="mt-5 flex flex-col gap-4">
        {weeks.map((week, w) => {
          const weekDone = week.tasks.filter((_, t) =>
            done.has(taskId(w, t))
          ).length;
          const weekComplete = weekDone === week.tasks.length && week.tasks.length > 0;
          return (
            <li
              key={week.title}
              className={cn(
                "relative rounded-2xl border bg-card p-6 transition-colors",
                weekComplete ? "border-mark/50" : "border-border"
              )}
            >
              {weekComplete && (
                <span className="absolute -top-2.5 right-6 -rotate-2 rounded-md border border-mark/50 bg-mark-soft px-2.5 py-0.5 font-mono text-[10px] font-bold uppercase tracking-widest text-mark-deep shadow-sm">
                  Week complete
                </span>
              )}
              <div className="flex items-center justify-between gap-3">
                <p className="font-mono text-[11px] uppercase tracking-[0.18em] text-mark-deep">
                  Week {w + 1}
                </p>
                <span className="font-mono text-[11px] text-ink-soft">
                  {weekDone}/{week.tasks.length}
                </span>
              </div>
              <h3 className="font-display mt-1.5 text-[17px] font-semibold text-ink">
                {week.title}
              </h3>
              <p className="mt-1 text-[14px] italic leading-relaxed text-ink-soft">
                {week.focus}
              </p>
              <ul className="mt-4 flex flex-col gap-1">
                {week.tasks.map((task, t) => {
                  const Icon = TASK_ICON[task.kind];
                  const isDone = done.has(taskId(w, t));
                  return (
                    <li key={task.title}>
                      <button
                        type="button"
                        onClick={() => toggle(w, t, week)}
                        aria-pressed={isDone}
                        className="group flex w-full items-start gap-3 rounded-xl px-2 py-2 text-left transition-colors hover:bg-paper-deep/60"
                      >
                        <span
                          className={cn(
                            "mt-px flex size-[20px] shrink-0 items-center justify-center rounded-[7px] border transition-colors",
                            isDone
                              ? "border-mark bg-mark text-ink"
                              : "border-input bg-card group-hover:border-ink/40"
                          )}
                        >
                          {isDone && <Check className="size-3.5" strokeWidth={3} />}
                        </span>
                        <span className="min-w-0 flex-1">
                          <span
                            className={cn(
                              "flex items-center gap-1.5 text-[14.5px] leading-snug",
                              isDone ? "mark-done text-ink" : "text-ink"
                            )}
                          >
                            <Icon
                              className="inline size-3.5 shrink-0 text-ink-soft/70"
                              strokeWidth={1.75}
                              aria-label={task.kind}
                            />
                            {task.title}
                          </span>
                          {task.detail && (
                            <span className="mt-0.5 block text-[13px] leading-relaxed text-ink-soft">
                              {task.detail}
                            </span>
                          )}
                        </span>
                      </button>
                    </li>
                  );
                })}
              </ul>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
