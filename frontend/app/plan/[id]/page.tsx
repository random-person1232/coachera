"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import {
  ArrowLeft,
  FileDown,
  Flame,
  MessageCircle,
  PartyPopper,
  Plus,
} from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Logo } from "@/components/logo";
import { GeneratingScreen } from "@/components/generating";
import { ProgressRing } from "@/components/progress-ring";
import { WeekCard } from "@/components/week-card";
import { ContributionGrid } from "@/components/contribution-grid";
import { GlossaryPanel } from "@/components/glossary-panel";
import { ChatPanel, type ChatPanelHandle } from "@/components/chat-panel";
import { TaskDialog, type TaskDialogState } from "@/components/task-dialog";
import { WeekDialog, type WeekDialogState } from "@/components/week-dialog";
import { api, downloadExport, type Task, type Week } from "@/lib/api";
import { dayKey, planDayStatuses, type DayInfo } from "@/lib/days";
import { usePlan } from "@/lib/use-plan";
import { useRequireAuth } from "@/lib/auth";
import { cn } from "@/lib/utils";

export default function PlanPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const { user, loading: authLoading } = useRequireAuth();
  const planId = Number(params.id);
  // Only fetch once authenticated — avoids a guaranteed 401 before login.
  const { plan, error, refresh } = usePlan(
    user && Number.isFinite(planId) ? planId : null
  );

  const chatRef = useRef<ChatPanelHandle>(null);
  const [mobileChatOpen, setMobileChatOpen] = useState(false);
  // Desktop coach docks beside the plan and can be collapsed away / pulled back.
  const [desktopChatOpen, setDesktopChatOpen] = useState(true);
  const [taskDialog, setTaskDialog] = useState<TaskDialogState>({
    open: false,
  });
  const [weekDialog, setWeekDialog] = useState<WeekDialogState>({
    open: false,
    planId,
  });
  // Which day a calendar square last pointed at — drives open + scroll. The
  // nonce makes clicking the same square again re-trigger the scroll.
  const [focus, setFocus] = useState<{ key: string; nonce: number }>({
    key: "",
    nonce: 0,
  });

  // One status pass shared by the calendar grid and the per-week day rows, so
  // colours and the secret free day always agree across both.
  const dayInfo = useMemo(
    () => planDayStatuses(plan?.weeks ?? []),
    [plan?.weeks]
  );

  const selectDay = useCallback(
    (weekId: number, dayIndex: number, info: DayInfo) => {
      if (info.isFree) {
        toast("Surprise — it's a FREE DAY! 🎉", {
          description:
            "Nothing scheduled today. Rest, wander, or get ahead — your call.",
        });
      }
      setFocus((f) => ({ key: dayKey(weekId, dayIndex), nonce: f.nonce + 1 }));
    },
    []
  );

  useEffect(() => {
    // Every pre-active step lives on the onboarding route.
    if (
      plan &&
      ["onboarding", "outlining", "outline"].includes(plan.status)
    ) {
      router.replace(`/plan/${plan.id}/onboarding`);
    }
  }, [plan, router]);

  if (authLoading || !user) {
    return <GeneratingScreen title="Loading…" lines={["Checking your session…"]} />;
  }
  if (error && !plan) {
    return <GeneratingScreen title="Plan not found" lines={[error]} />;
  }
  if (!plan) {
    return <GeneratingScreen title="Loading…" lines={["Opening your plan…"]} />;
  }
  if (plan.status === "generating") {
    return (
      <GeneratingScreen
        title="Building your study plan"
        lines={[
          "Laying out your weekdays…",
          "Sizing tasks to your schedule…",
          "Curating learning resources…",
          "Designing your mini-projects…",
        ]}
      />
    );
  }
  if (plan.status === "failed") {
    return (
      <main className="paper-texture flex min-h-screen flex-col items-center justify-center px-6 text-center">
        <p className="font-display text-3xl text-ink">Generation failed.</p>
        <p className="mt-3 max-w-md text-sm text-ink-soft">{plan.error}</p>
        <Button
          className="mt-6 rounded-full px-6"
          onClick={async () => {
            try {
              await api.retry(plan.id);
              await refresh();
            } catch (err) {
              toast.error(err instanceof Error ? err.message : "Retry failed.");
            }
          }}
        >
          Try again
        </Button>
      </main>
    );
  }

  const { progress } = plan;
  const allDone =
    progress.total_tasks > 0 &&
    progress.completed_tasks === progress.total_tasks;

  return (
    <main
      className={cn(
        "paper-texture relative min-h-screen",
        desktopChatOpen && "lg:pr-[26rem]"
      )}
    >
      <div className="mx-auto flex w-full max-w-3xl flex-col px-6 pb-24">
        <header className="flex items-center justify-between py-7">
          <div className="flex items-center gap-3">
            <Button
              variant="ghost"
              size="icon"
              aria-label="Back to home"
              onClick={() => router.push("/")}
              className="text-ink-soft"
            >
              <ArrowLeft className="size-4" />
            </Button>
            <Logo />
          </div>
          <Button
            variant="outline"
            className="rounded-full border-border bg-card font-medium"
            onClick={async () => {
              try {
                await downloadExport(plan.id);
              } catch (err) {
                toast.error(
                  err instanceof Error ? err.message : "Could not export the plan."
                );
              }
            }}
          >
            <FileDown className="size-4" />
            <span className="hidden sm:inline">Download .docx</span>
          </Button>
        </header>

        <section className="anim-rise flex flex-col items-start justify-between gap-6 py-4 sm:flex-row sm:items-center">
          <div className="min-w-0">
            <p className="text-[12px] font-medium uppercase tracking-[0.16em] text-ink-soft">
              {plan.goal}
            </p>
            <h1 className="font-display mt-2 text-balance text-3xl font-medium leading-tight tracking-tight text-ink sm:text-4xl">
              {plan.title ?? plan.goal}
            </h1>
            <div className="mt-4 flex flex-wrap gap-2 font-mono text-[11px] uppercase tracking-wider text-ink-soft">
              <span className="rounded-full border border-border bg-card px-3 py-1">
                {plan.total_weeks ?? plan.weeks.length} weeks
              </span>
              {progress.streak_days >= 2 && (
                <span className="inline-flex items-center gap-1 rounded-full border border-mark/40 bg-mark-soft px-3 py-1 text-mark-deep">
                  <Flame className="size-3" />
                  {progress.streak_days}-day streak
                </span>
              )}
            </div>
          </div>
          <div className="shrink-0">
            <ProgressRing
              done={progress.completed_tasks}
              total={progress.total_tasks}
            />
          </div>
        </section>

        {allDone && (
          <div className="anim-rise mt-2 flex items-center gap-3 rounded-2xl border border-mark/50 bg-mark-soft px-5 py-4">
            <PartyPopper className="size-5 shrink-0 text-mark-deep" />
            <p className="text-[14px] font-medium text-mark-deep">
              Every task checked off — you finished the whole plan. Ask your
              coach what&rsquo;s next!
            </p>
          </div>
        )}

        {plan.weeks.length > 0 && (
          <div className="mt-8">
            <ContributionGrid
              weeks={plan.weeks}
              dayInfo={dayInfo}
              onSelect={selectDay}
            />
          </div>
        )}

        <div className="mt-6 flex flex-col gap-5">
          {plan.weeks.map((week, i) => (
            <div
              key={week.id}
              className="anim-rise"
              style={{ animationDelay: `${Math.min(i * 0.07, 0.5)}s` }}
            >
              <WeekCard
                week={week}
                dayInfo={dayInfo}
                focus={focus}
                onChanged={refresh}
                onEditTask={(task: Task) => setTaskDialog({ open: true, task })}
                onAddTask={(weekId, dayIndex) =>
                  setTaskDialog({ open: true, weekId, dayIndex })
                }
                onEditWeek={(w: Week) =>
                  setWeekDialog({ open: true, planId: plan.id, week: w })
                }
                onAddWeekAfter={(weekNumber) =>
                  setWeekDialog({
                    open: true,
                    planId: plan.id,
                    afterWeek: weekNumber,
                  })
                }
                onTaskCompleted={(task) => chatRef.current?.checkIn(task)}
              />
            </div>
          ))}

          <button
            onClick={() =>
              setWeekDialog({
                open: true,
                planId: plan.id,
                afterWeek: plan.weeks.length,
              })
            }
            className="flex items-center justify-center gap-2 rounded-3xl border-2 border-dashed border-input bg-card/40 py-5 font-medium text-ink-soft transition-colors hover:border-mark/40 hover:text-ink"
          >
            <Plus className="size-4" />
            Add a week
          </button>
        </div>

        <GlossaryPanel terms={plan.glossary} />
      </div>

      <ChatPanel
        ref={chatRef}
        planId={plan.id}
        mobileOpen={mobileChatOpen}
        onMobileClose={() => setMobileChatOpen(false)}
        desktopOpen={desktopChatOpen}
        onDesktopCollapse={() => setDesktopChatOpen(false)}
        onPlanChanged={refresh}
      />

      {/* Reopen the coach: always available on mobile (it slides over), and on
          desktop only while the docked panel is collapsed. */}
      <button
        onClick={() => {
          setMobileChatOpen(true);
          setDesktopChatOpen(true);
        }}
        aria-label="Open coach chat"
        className={cn(
          "fixed bottom-5 right-5 z-30 flex size-13 items-center justify-center rounded-full bg-mark p-3.5 text-ink shadow-[0_8px_24px_rgba(229,155,46,0.4)] transition-transform hover:scale-105",
          desktopChatOpen ? "lg:hidden" : "lg:flex"
        )}
      >
        <MessageCircle className="size-5" />
      </button>

      <TaskDialog
        state={taskDialog}
        onClose={() => setTaskDialog({ open: false })}
        onSaved={refresh}
      />
      <WeekDialog
        state={weekDialog}
        onClose={() => setWeekDialog({ open: false, planId: plan.id })}
        onSaved={refresh}
      />
    </main>
  );
}
