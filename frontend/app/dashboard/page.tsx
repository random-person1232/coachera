"use client";

import { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowRight, Loader2, LogOut, Plus, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Logo } from "@/components/logo";
import { ProgressRing } from "@/components/progress-ring";
import { api, type PlanListItem } from "@/lib/api";
import { useRequireAuth, useAuth } from "@/lib/auth";
import { cn } from "@/lib/utils";

const EXAMPLES = [
  "Learn 3D printing",
  "Learn Python",
  "Get better at debate",
  "Learn guitar",
  "Master watercolor",
];

const STATUS_LABEL: Record<string, string> = {
  onboarding: "Awaiting your answers",
  outlining: "Sketching outline",
  outline: "Review your outline",
  generating: "Generating plan",
  active: "In progress",
  completed: "Completed",
  failed: "Needs retry",
};

// Returning users come back to *continue*, not to start over — so the ones with
// live momentum surface first. New/generating plans that need an action outrank
// finished ones; ties break on most-recently-touched.
const STATUS_RANK: Record<string, number> = {
  active: 0,
  generating: 1,
  outline: 2,
  outlining: 3,
  onboarding: 4,
  failed: 5,
  completed: 6,
};

function planHref(p: PlanListItem): string {
  return p.status === "active" || p.status === "completed"
    ? `/plan/${p.id}`
    : `/plan/${p.id}/onboarding`;
}

function pctOf(p: PlanListItem): number {
  return p.progress.total_tasks > 0
    ? Math.round((p.progress.completed_tasks / p.progress.total_tasks) * 100)
    : 0;
}

export default function Home() {
  const router = useRouter();
  const { user, loading: authLoading } = useRequireAuth();
  const { logout } = useAuth();
  const [goal, setGoal] = useState("");
  const [creating, setCreating] = useState(false);
  const [plans, setPlans] = useState<PlanListItem[]>([]);
  const [plansLoaded, setPlansLoaded] = useState(false);

  useEffect(() => {
    if (!user) return;
    api
      .listPlans()
      .then(setPlans)
      .catch(() => undefined)
      .finally(() => setPlansLoaded(true));
  }, [user]);

  const sorted = useMemo(
    () =>
      [...plans].sort((a, b) => {
        const r = (STATUS_RANK[a.status] ?? 9) - (STATUS_RANK[b.status] ?? 9);
        if (r !== 0) return r;
        return b.updated_at.localeCompare(a.updated_at);
      }),
    [plans]
  );

  // Wait for the auth check; useRequireAuth redirects to /login if signed out.
  if (authLoading || !user) {
    return (
      <main className="paper-texture flex min-h-screen items-center justify-center">
        <Loader2 className="size-5 animate-spin text-ink-soft" />
      </main>
    );
  }

  async function createPlan() {
    const trimmed = goal.trim();
    if (trimmed.length < 3) {
      toast.error("Tell me a bit more about your goal first.");
      return;
    }
    setCreating(true);
    try {
      const { id } = await api.createPlan(trimmed);
      router.push(`/plan/${id}/onboarding`);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Could not create the plan.");
      setCreating(false);
    }
  }

  async function removePlan(id: number) {
    try {
      await api.deletePlan(id);
      setPlans((prev) => prev.filter((p) => p.id !== id));
      toast.success("Plan deleted.");
    } catch {
      toast.error("Could not delete that plan.");
    }
  }

  const hasPlans = sorted.length > 0;
  const featured = sorted[0];
  const rest = sorted.slice(1);

  return (
    <main className="paper-texture flex min-h-screen flex-col">
      <header className="anim-rise anim-d1 mx-auto flex w-full max-w-4xl items-center justify-between px-6 py-7">
        <Logo />
        <div className="flex items-center gap-3">
          <span className="hidden max-w-[40vw] truncate text-[13px] text-ink-soft sm:inline">
            {user.email}
          </span>
          <Button
            variant="ghost"
            size="sm"
            onClick={logout}
            className="gap-1.5 rounded-full text-ink-soft hover:text-ink"
          >
            <LogOut className="size-3.5" />
            Sign out
          </Button>
        </div>
      </header>

      {!plansLoaded ? (
        <div className="flex flex-1 items-center justify-center">
          <Loader2 className="size-5 animate-spin text-ink-soft" />
        </div>
      ) : hasPlans ? (
        /* ---------- Returning user: plans first, new-plan demoted ---------- */
        <div className="mx-auto w-full max-w-2xl flex-1 px-6 pb-16 pt-2">
          <h1 className="anim-rise anim-d1 font-display text-[1.6rem] font-semibold tracking-tight text-ink">
            Welcome back.
          </h1>
          <p className="anim-rise anim-d1 mt-1 text-[14px] text-ink-soft">
            Pick up where you left off.
          </p>

          {/* Featured: one-click resume of the plan with the most momentum. */}
          <button
            onClick={() => router.push(planHref(featured))}
            className="anim-rise anim-d2 group mt-6 flex w-full items-center gap-5 rounded-3xl border border-mark/40 bg-card p-5 text-left shadow-[0_2px_4px_rgba(60,50,30,0.05),0_18px_44px_rgba(229,155,46,0.10)] transition-shadow hover:shadow-[0_2px_4px_rgba(60,50,30,0.05),0_22px_52px_rgba(229,155,46,0.16)] sm:p-6"
          >
            <div className="hidden shrink-0 sm:block">
              <ProgressRing
                done={featured.progress.completed_tasks}
                total={featured.progress.total_tasks}
                size={84}
              />
            </div>
            <div className="min-w-0 flex-1">
              <p className="font-mono text-[10px] uppercase tracking-[0.2em] text-mark-deep">
                Continue
              </p>
              <p className="mt-1 truncate font-display text-xl font-semibold text-ink">
                {featured.title ?? featured.goal}
              </p>
              <p className="mt-0.5 text-[13px] text-ink-soft">
                {STATUS_LABEL[featured.status] ?? featured.status}
                {featured.total_weeks ? ` · ${featured.total_weeks} weeks` : ""}
                {featured.progress.streak_days > 0
                  ? ` · ${featured.progress.streak_days}-day streak`
                  : ""}
              </p>
            </div>
            <span className="flex size-11 shrink-0 items-center justify-center rounded-full bg-primary text-primary-foreground transition-transform group-hover:translate-x-0.5">
              <ArrowRight className="size-5" />
            </span>
          </button>

          {/* The rest, as compact rows. */}
          {rest.length > 0 && (
            <div className="anim-rise anim-d3 mt-8">
              <div className="mb-3 flex items-center gap-3">
                <h2 className="font-display text-[15px] font-semibold text-ink">
                  All plans
                </h2>
                <div className="h-px flex-1 bg-border" />
              </div>
              <div className="flex flex-col gap-2.5">
                {rest.map((p) => {
                  const pct = pctOf(p);
                  return (
                    <div
                      key={p.id}
                      className="group flex items-center gap-4 rounded-2xl border border-border bg-card p-4 transition-shadow hover:shadow-[0_6px_20px_rgba(60,50,30,0.07)]"
                    >
                      <button
                        onClick={() => router.push(planHref(p))}
                        className="flex flex-1 items-center gap-4 text-left"
                      >
                        <div className="min-w-0 flex-1">
                          <p className="truncate font-display text-[15px] font-semibold text-ink">
                            {p.title ?? p.goal}
                          </p>
                          <p className="mt-0.5 text-[12.5px] text-ink-soft">
                            {STATUS_LABEL[p.status] ?? p.status}
                            {p.total_weeks ? ` · ${p.total_weeks} weeks` : ""}
                          </p>
                        </div>
                        {p.progress.total_tasks > 0 && (
                          <div className="hidden w-36 shrink-0 items-center gap-2 sm:flex">
                            <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-paper-deep">
                              <div
                                className="h-full rounded-full bg-mark transition-all"
                                style={{ width: `${pct}%` }}
                              />
                            </div>
                            <span className="font-mono text-[11px] text-ink-soft">
                              {pct}%
                            </span>
                          </div>
                        )}
                      </button>
                      <Button
                        variant="ghost"
                        size="icon"
                        aria-label="Delete plan"
                        className="text-ink-soft/50 opacity-0 transition-opacity hover:text-destructive group-hover:opacity-100"
                        onClick={() => removePlan(p.id)}
                      >
                        <Trash2 className="size-4" />
                      </Button>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {/* New plan: present but deliberately quiet — a single-line bar that
              never competes with the work already in progress. */}
          <div className="anim-rise anim-d4 mt-10">
            <div className="mb-3 flex items-center gap-3">
              <h2 className="font-display text-[15px] font-semibold text-ink">
                Start something new
              </h2>
              <div className="h-px flex-1 bg-border" />
            </div>
            <NewPlanBar
              goal={goal}
              setGoal={setGoal}
              creating={creating}
              onCreate={createPlan}
            />
          </div>
        </div>
      ) : (
        /* ---------- New user: the big, single-purpose hero ---------- */
        <section className="mx-auto flex w-full max-w-2xl flex-1 flex-col items-center justify-center px-6 pb-12 pt-4 text-center">
          <p className="anim-rise anim-d1 text-[13px] font-medium text-ink-soft">
            Your personal learning coach
          </p>
          <h1 className="anim-rise anim-d2 font-display mt-4 text-balance text-[2.7rem] font-semibold leading-[1.04] tracking-tight text-ink sm:text-[3.6rem]">
            Master anything,
            <br />
            one <span className="mark">week at a time</span>.
          </h1>

          <div className="anim-rise anim-d4 mt-10 w-full max-w-xl">
            <NewPlanBar
              goal={goal}
              setGoal={setGoal}
              creating={creating}
              onCreate={createPlan}
              large
            />
            <div className="mt-4 flex flex-wrap items-center justify-center gap-2">
              <span className="text-[13px] text-ink-soft/80">Try</span>
              {EXAMPLES.map((ex) => (
                <button
                  key={ex}
                  onClick={() => setGoal(ex)}
                  className="rounded-full border border-border bg-card px-3.5 py-1.5 text-[13px] text-ink-soft transition-colors hover:border-mark/45 hover:text-ink"
                >
                  {ex}
                </button>
              ))}
            </div>
          </div>
        </section>
      )}

      <footer className="mx-auto w-full max-w-4xl px-6 py-6 text-[12.5px] text-ink-soft/70">
        Coachera — a coach, not just a generator.
      </footer>
    </main>
  );
}

// Shared goal input. `large` is the empty-state hero size; the compact form is
// the quiet bar returning users see below their existing plans.
function NewPlanBar({
  goal,
  setGoal,
  creating,
  onCreate,
  large = false,
}: {
  goal: string;
  setGoal: (v: string) => void;
  creating: boolean;
  onCreate: () => void;
  large?: boolean;
}) {
  return (
    <div
      className={cn(
        "flex w-full items-center gap-2 rounded-2xl border border-border bg-card shadow-[0_1px_2px_rgba(60,50,30,0.04),0_10px_30px_rgba(60,50,30,0.06)] transition-shadow focus-within:border-mark/50 focus-within:shadow-[0_1px_2px_rgba(60,50,30,0.05),0_12px_34px_rgba(229,155,46,0.12)]",
        large ? "p-2 pl-5" : "p-1.5 pl-4"
      )}
    >
      {!large && <Plus className="size-4 shrink-0 text-ink-soft/70" />}
      <input
        value={goal}
        onChange={(e) => setGoal(e.target.value)}
        onKeyDown={(e) => e.key === "Enter" && !creating && onCreate()}
        placeholder="I want to learn…"
        maxLength={300}
        className={cn(
          "flex-1 bg-transparent text-ink outline-none placeholder:text-ink-soft/55",
          large ? "h-11 text-base" : "h-9 text-[15px]"
        )}
      />
      <Button
        onClick={onCreate}
        disabled={creating}
        size="lg"
        className={cn(
          "shrink-0 rounded-xl font-semibold",
          large ? "h-11 px-5 text-[15px]" : "h-9 px-4 text-[14px]"
        )}
      >
        {creating ? (
          <Loader2 className="size-4 animate-spin" />
        ) : (
          <>
            {large ? "Start" : "Create"}
            <ArrowRight className="size-4" />
          </>
        )}
      </Button>
    </div>
  );
}
