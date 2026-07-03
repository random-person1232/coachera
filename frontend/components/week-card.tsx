"use client";

import { useState } from "react";
import { GraduationCap, MoreHorizontal, Pencil, Plus, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { DaySection } from "@/components/day-section";
import { api, type Task, type Week } from "@/lib/api";
import { dayKey, tasksByDay, type DayInfo } from "@/lib/days";
import { cn } from "@/lib/utils";

const EMPTY_DAY: DayInfo = { status: "empty", done: 0, total: 0, isFree: false };

export function WeekCard({
  week,
  dayInfo,
  focus,
  onChanged,
  onEditTask,
  onAddTask,
  onEditWeek,
  onAddWeekAfter,
  onTaskCompleted,
}: {
  week: Week;
  dayInfo: Map<string, DayInfo>;
  focus: { key: string; nonce: number };
  onChanged: () => void;
  onEditTask: (task: Task) => void;
  onAddTask: (weekId: number, dayIndex: number) => void;
  onEditWeek: (week: Week) => void;
  onAddWeekAfter: (weekNumber: number) => void;
  onTaskCompleted?: (task: Task) => void;
}) {
  const total = week.tasks.length;
  const done = week.tasks.filter((t) => t.completed).length;
  const complete = total > 0 && done === total;
  const byDay = tasksByDay(week);
  const [quizBusy, setQuizBusy] = useState(false);

  async function startQuiz() {
    if (quizBusy) return;
    setQuizBusy(true);
    // Open the tab synchronously (inside the click) so popup blockers allow it,
    // then point it at the quiz once the backend has built it.
    const win = window.open("about:blank", "_blank");
    try {
      const { token } = await api.generateQuiz(week.id);
      const url = api.quizUrl(token);
      if (win) win.location.href = url;
      else window.open(url, "_blank");
    } catch (err) {
      win?.close();
      toast.error(err instanceof Error ? err.message : "Could not build the quiz.");
    } finally {
      setQuizBusy(false);
    }
  }

  async function removeWeek() {
    try {
      await api.deleteWeek(week.id);
      toast.success(`Week ${week.week_number} deleted.`);
      onChanged();
    } catch {
      toast.error("Could not delete the week.");
    }
  }

  return (
    <section
      className={cn(
        "relative rounded-3xl border bg-card p-5 shadow-[0_1px_2px_rgba(60,50,30,0.05),0_10px_30px_rgba(60,50,30,0.06)] transition-shadow hover:shadow-[0_1px_2px_rgba(60,50,30,0.05),0_14px_38px_rgba(60,50,30,0.10)] sm:p-6",
        complete ? "border-mark/50" : "border-border"
      )}
    >
      {complete && (
        <span className="absolute -top-2.5 right-6 -rotate-2 rounded-md border border-mark/50 bg-mark-soft px-2.5 py-0.5 font-mono text-[10px] font-bold uppercase tracking-widest text-mark-deep shadow-sm">
          Week complete
        </span>
      )}

      <div className="flex items-start gap-4 sm:gap-5">
        <div className="flex shrink-0 flex-col items-center">
          <span
            className={cn(
              "font-display text-[2.6rem] font-semibold leading-none tracking-tight transition-colors",
              complete ? "text-mark" : "text-ink/20"
            )}
          >
            {String(week.week_number).padStart(2, "0")}
          </span>
          <span className="mt-1 font-mono text-[9px] uppercase tracking-[0.25em] text-ink-soft">
            week
          </span>
        </div>

        <div className="min-w-0 flex-1">
          <div className="flex items-start justify-between gap-2">
            <div className="min-w-0">
              <h3 className="font-display text-balance text-xl font-semibold leading-snug text-ink">
                {week.theme}
              </h3>
              {week.summary && (
                <p className="mt-1 text-[13.5px] leading-relaxed text-ink-soft">
                  {week.summary}
                </p>
              )}
            </div>
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label="Week options"
                  className="shrink-0 text-ink-soft/60"
                >
                  <MoreHorizontal className="size-4" />
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" className="rounded-xl">
                <DropdownMenuItem onClick={() => onEditWeek(week)}>
                  <Pencil className="size-3.5" /> Edit week
                </DropdownMenuItem>
                <DropdownMenuItem onClick={() => onAddWeekAfter(week.week_number)}>
                  <Plus className="size-3.5" /> Add week after
                </DropdownMenuItem>
                <DropdownMenuSeparator />
                <DropdownMenuItem variant="destructive" onClick={removeWeek}>
                  <Trash2 className="size-3.5" /> Delete week
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </div>

          {total > 0 && (
            <div className="mt-3 flex items-center gap-2.5">
              <div className="h-1 flex-1 overflow-hidden rounded-full bg-paper-deep">
                <div
                  className="h-full rounded-full bg-mark transition-all duration-500"
                  style={{ width: `${total ? (done / total) * 100 : 0}%` }}
                />
              </div>
              <span className="font-mono text-[11px] text-ink-soft">
                {done}/{total}
              </span>
            </div>
          )}

          <div className="mt-3 flex flex-col gap-0.5">
            {byDay.map((dayTasks, day) => {
              const key = dayKey(week.id, day);
              const info = dayInfo.get(key) ?? EMPTY_DAY;
              return (
                <DaySection
                  key={day}
                  weekId={week.id}
                  dayIndex={day}
                  tasks={dayTasks}
                  status={info.status}
                  done={info.done}
                  isFree={info.isFree}
                  focused={focus.key === key}
                  focusNonce={focus.nonce}
                  onChanged={onChanged}
                  onEditTask={onEditTask}
                  onAddTask={onAddTask}
                  onTaskCompleted={onTaskCompleted}
                />
              );
            })}
          </div>

          <div className="mt-2.5 flex flex-wrap items-center gap-1">
            <button
              onClick={startQuiz}
              disabled={quizBusy || total === 0}
              title={
                total === 0
                  ? "Add some tasks first"
                  : "Test yourself on this week from memory"
              }
              className="inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-[13px] font-medium text-ink-soft transition-colors hover:bg-paper-deep hover:text-ink disabled:cursor-not-allowed disabled:opacity-40 disabled:hover:bg-transparent disabled:hover:text-ink-soft"
            >
              <GraduationCap className="size-3.5" />
              {quizBusy ? "Building quiz…" : "Quiz me"}
            </button>
          </div>
        </div>
      </div>
    </section>
  );
}
