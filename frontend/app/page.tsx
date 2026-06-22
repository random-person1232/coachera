"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowRight, Loader2, LogOut, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Logo } from "@/components/logo";
import { api, type PlanListItem } from "@/lib/api";
import { useRequireAuth, useAuth } from "@/lib/auth";

const EXAMPLES = [
  "Learn 3D printing",
  "Learn Python",
  "Get better at debate",
  "Learn guitar",
  "Master watercolor",
];

const STATUS_LABEL: Record<string, string> = {
  preparing: "Preparing questions",
  onboarding: "Awaiting your answers",
  generating: "Generating plan",
  active: "In progress",
  completed: "Completed",
  failed: "Needs retry",
};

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

  return (
    <main className="paper-texture relative flex min-h-screen flex-col overflow-x-hidden">
      {/* decorative oversized glyph */}
      <div
        aria-hidden
        className="font-display pointer-events-none absolute -right-24 top-40 select-none text-[26rem] italic leading-none text-flame/[0.05]"
      >
        &amp;
      </div>

      <header className="anim-rise anim-d1 mx-auto flex w-full max-w-5xl items-center justify-between px-6 py-7">
        <Logo />
        <div className="flex items-center gap-3">
          <span className="hidden max-w-[40vw] truncate font-mono text-[11px] uppercase tracking-[0.18em] text-ink-soft sm:inline">
            {user.email}
          </span>
          <Button
            variant="ghost"
            size="sm"
            onClick={logout}
            className="gap-1.5 rounded-full text-ink-soft hover:text-flame"
          >
            <LogOut className="size-3.5" />
            Sign out
          </Button>
        </div>
      </header>

      <section className="mx-auto flex w-full max-w-3xl flex-1 flex-col items-center justify-center px-6 pb-10 pt-6 text-center">
        <p className="anim-rise anim-d1 font-mono text-xs uppercase tracking-[0.3em] text-flame">
          Your personal learning coach
        </p>
        <h1 className="anim-rise anim-d2 font-display mt-5 text-balance text-5xl font-medium leading-[1.05] tracking-tight text-ink sm:text-[4.2rem]">
          Master anything,
          <br />
          <em className="coach-underline pr-1 font-light">
            one week at a time.
          </em>
        </h1>

        <div className="anim-rise anim-d4 mt-10 w-full">
          <div className="flex w-full items-center gap-2 rounded-full border border-border bg-card p-2 pl-6 shadow-[0_2px_4px_rgba(60,50,30,0.05),0_14px_40px_rgba(60,50,30,0.10)] transition-shadow focus-within:shadow-[0_2px_4px_rgba(60,50,30,0.06),0_14px_44px_rgba(205,79,34,0.14)]">
            <input
              value={goal}
              onChange={(e) => setGoal(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && !creating && createPlan()}
              placeholder="I want to learn…"
              maxLength={300}
              className="h-11 flex-1 bg-transparent text-base text-ink outline-none placeholder:text-ink-soft/60"
            />
            <Button
              onClick={createPlan}
              disabled={creating}
              size="lg"
              className="h-11 shrink-0 rounded-full px-6 text-[15px] font-semibold"
            >
              {creating ? (
                <Loader2 className="size-4 animate-spin" />
              ) : (
                <>
                  Create My Plan
                  <ArrowRight className="size-4" />
                </>
              )}
            </Button>
          </div>
          <div className="mt-4 flex flex-wrap items-center justify-center gap-2">
            <span className="font-mono text-[11px] uppercase tracking-widest text-ink-soft/80">
              try
            </span>
            {EXAMPLES.map((ex) => (
              <button
                key={ex}
                onClick={() => setGoal(ex)}
                className="rounded-full border border-border bg-card/70 px-3.5 py-1.5 text-[13px] text-ink-soft transition-colors hover:border-flame/40 hover:text-flame"
              >
                {ex}
              </button>
            ))}
          </div>
        </div>
      </section>

      {plansLoaded && plans.length > 0 && (
        <section className="anim-rise anim-d6 mx-auto w-full max-w-3xl px-6 pb-20">
          <div className="mb-4 flex items-center gap-3">
            <h2 className="font-display text-xl font-semibold text-ink">
              Pick up where you left off
            </h2>
            <div className="h-px flex-1 bg-border" />
          </div>
          <div className="flex flex-col gap-3">
            {plans.map((p) => {
              const pct =
                p.progress.total_tasks > 0
                  ? Math.round(
                      (p.progress.completed_tasks / p.progress.total_tasks) * 100
                    )
                  : 0;
              const href =
                p.status === "active" || p.status === "completed"
                  ? `/plan/${p.id}`
                  : `/plan/${p.id}/onboarding`;
              return (
                <div
                  key={p.id}
                  className="group flex items-center gap-4 rounded-2xl border border-border bg-card p-4 transition-shadow hover:shadow-[0_8px_24px_rgba(60,50,30,0.08)]"
                >
                  <button
                    onClick={() => router.push(href)}
                    className="flex flex-1 items-center gap-4 text-left"
                  >
                    <div className="flex-1 min-w-0">
                      <p className="truncate font-display text-[15px] font-semibold text-ink">
                        {p.title ?? p.goal}
                      </p>
                      <p className="mt-0.5 font-mono text-[11px] uppercase tracking-wider text-ink-soft">
                        {STATUS_LABEL[p.status] ?? p.status}
                        {p.total_weeks ? ` · ${p.total_weeks} weeks` : ""}
                      </p>
                    </div>
                    {p.progress.total_tasks > 0 && (
                      <div className="hidden w-36 shrink-0 items-center gap-2 sm:flex">
                        <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-paper-deep">
                          <div
                            className="h-full rounded-full bg-moss transition-all"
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
        </section>
      )}

      <footer className="border-t border-border/70 py-5 text-center font-mono text-[11px] uppercase tracking-[0.22em] text-ink-soft/70">
        Coachera — a coach, not just a generator
      </footer>
    </main>
  );
}
