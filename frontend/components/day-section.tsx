"use client";

import { useEffect, useRef, useState } from "react";
import { PartyPopper, Plus } from "lucide-react";
import { TaskRow } from "@/components/task-row";
import type { Task } from "@/lib/api";
import { WEEKDAYS, type DayStatus } from "@/lib/days";
import { cn } from "@/lib/utils";

/** One collapsible weekday inside a week. Collapsed by default — the learner
 *  opens the day they're working on. The week's single task-free day looks like
 *  any other day; opening it reveals the FREE DAY surprise. */
export function DaySection({
  weekId,
  dayIndex,
  tasks,
  status,
  done,
  isFree,
  focused,
  focusNonce,
  onChanged,
  onEditTask,
  onAddTask,
  onTaskCompleted,
}: {
  weekId: number;
  dayIndex: number;
  tasks: Task[];
  status: DayStatus;
  done: number;
  isFree: boolean;
  focused: boolean;
  focusNonce: number;
  onChanged: () => void;
  onEditTask: (task: Task) => void;
  onAddTask: (weekId: number, dayIndex: number) => void;
  onTaskCompleted?: (task: Task) => void;
}) {
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);

  // When a calendar square points here, open this day (render-phase adjust, so
  // it's expanded before the scroll effect runs). The nonce lets a repeat click
  // on the same day re-open it after a manual collapse.
  const [seenNonce, setSeenNonce] = useState(focusNonce);
  if (focused && focusNonce !== seenNonce) {
    setSeenNonce(focusNonce);
    setOpen(true);
  }

  // Scrolling the day into view is a real DOM side effect — that's an effect's job.
  useEffect(() => {
    if (!focused) return;
    rootRef.current?.scrollIntoView({ behavior: "smooth", block: "center" });
  }, [focused, focusNonce]);

  return (
    <div
      ref={rootRef}
      className={cn(
        "scroll-mt-24 rounded-xl border transition-colors",
        open ? "border-border bg-paper/40" : "border-transparent",
        focused && "border-mark/50"
      )}
    >
      <button
        onClick={() => setOpen((o) => !o)}
        className="flex w-full items-center gap-2.5 px-2.5 py-2 text-left"
      >
        <span
          className={cn(
            "flex-1 text-[13.5px] font-medium",
            status === "empty" ? "text-ink-soft" : "text-ink"
          )}
        >
          {WEEKDAYS[dayIndex]}
        </span>
        <StatusChip status={status} done={done} total={tasks.length} isFree={isFree} />
      </button>

      {open && (
        <div className="px-2.5 pb-2.5">
          {isFree ? (
            <div className="flex items-start gap-2 rounded-lg bg-mark-soft px-2.5 py-2 text-[12.5px] text-mark-deep">
              <PartyPopper className="mt-px size-4 shrink-0" />
              <span>
                <span className="font-semibold">Surprise — FREE DAY!</span>{" "}
                Nothing scheduled today. Rest, wander, or get ahead — your call.
              </span>
            </div>
          ) : tasks.length === 0 ? (
            <p className="px-1 pb-1 text-[12.5px] text-ink-soft">
              Nothing scheduled here yet.
            </p>
          ) : (
            <div className="flex flex-col gap-1">
              {tasks.map((task) => (
                <TaskRow
                  key={task.id}
                  task={task}
                  onChanged={onChanged}
                  onEdit={onEditTask}
                  onCompleted={onTaskCompleted}
                />
              ))}
            </div>
          )}
          {!isFree && (
            <button
              onClick={() => onAddTask(weekId, dayIndex)}
              className="mt-1 inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[12.5px] font-medium text-ink-soft transition-colors hover:bg-paper-deep hover:text-ink"
            >
              <Plus className="size-3.5" />
              Add task
            </button>
          )}
        </div>
      )}
    </div>
  );
}

function StatusChip({
  status,
  done,
  total,
  isFree,
}: {
  status: DayStatus;
  done: number;
  total: number;
  isFree: boolean;
}) {
  // The free day masquerades as an ordinary unstarted day ("0/1") — no label
  // gives it away until you open it.
  if (isFree) {
    return (
      <span className="font-mono text-[11px] font-semibold text-ink-soft">0/1</span>
    );
  }
  if (status === "empty") {
    return <span className="font-mono text-[11px] text-ink-soft/50">—</span>;
  }
  // A jumped-over day reads red so it's clear something got left behind.
  if (status === "skipped") {
    return (
      <span className="flex items-center gap-1.5 font-mono text-[11px] font-semibold text-red">
        <span className="size-1.5 rounded-full bg-red" />
        {done}/{total}
      </span>
    );
  }
  // A small amber dot marks a fully-finished day; otherwise the count stays ink.
  return (
    <span className="flex items-center gap-1.5 font-mono text-[11px] font-semibold text-ink-soft">
      {status === "done" && <span className="size-1.5 rounded-full bg-mark" />}
      <span className={status === "done" ? "text-ink" : undefined}>
        {done}/{total}
      </span>
    </span>
  );
}
