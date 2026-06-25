"use client";

import { useState } from "react";
import { Clock, ExternalLink, Pencil, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { api, type Task } from "@/lib/api";
import { cn } from "@/lib/utils";

const KIND_STYLES: Record<Task["kind"], { label: string; chip: string }> = {
  study: { label: "Study", chip: "bg-moss-soft text-moss" },
  practice: { label: "Practice", chip: "bg-gold-soft text-gold" },
  project: { label: "Mini-project", chip: "bg-flame text-primary-foreground" },
  resource: { label: "Setup", chip: "bg-paper-deep text-ink-soft" },
};

/** A clean label for a resource link — the domain, so the sub-text reads like
 *  "the URL to the material" rather than a generic button. */
function resourceLabel(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return "Open resource";
  }
}

export function TaskRow({
  task,
  onChanged,
  onEdit,
  onCompleted,
}: {
  task: Task;
  onChanged: () => void;
  onEdit: (task: Task) => void;
  onCompleted?: (task: Task) => void;
}) {
  const [busy, setBusy] = useState(false);
  const kind = KIND_STYLES[task.kind] ?? KIND_STYLES.study;

  async function toggle() {
    if (busy) return;
    setBusy(true);
    const nowCompleted = !task.completed;
    try {
      await api.patchTask(task.id, { completed: nowCompleted });
      onChanged();
      if (nowCompleted) onCompleted?.(task);
    } catch {
      toast.error("Could not update the task.");
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    setBusy(true);
    try {
      await api.deleteTask(task.id);
      toast.success("Task deleted.");
      onChanged();
    } catch {
      toast.error("Could not delete the task.");
      setBusy(false);
    }
  }

  return (
    <div
      className={cn(
        "group/task flex items-start gap-3 rounded-xl px-3 py-2.5 transition-colors hover:bg-paper/70",
        task.kind === "project" && "border border-flame/25 bg-flame-soft/40 hover:bg-flame-soft/60"
      )}
    >
      <button
        onClick={toggle}
        disabled={busy}
        aria-label={task.completed ? "Mark as not done" : "Mark as done"}
        className={cn(
          "mt-0.5 flex size-[22px] shrink-0 items-center justify-center rounded-md border-2 transition-all",
          task.completed
            ? "border-moss bg-moss"
            : "border-input bg-card hover:border-moss"
        )}
      >
        <svg
          viewBox="0 0 14 14"
          className={cn(
            "size-3 transition-all duration-300",
            task.completed ? "opacity-100" : "opacity-0"
          )}
        >
          <path
            d="M2 7.5L5.5 11L12 3"
            fill="none"
            stroke="#fff"
            strokeWidth="2.4"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
      </button>

      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <span
            className={cn(
              "text-[14.5px] font-medium leading-snug text-ink transition-all",
              task.completed && "text-ink-soft/70 line-through decoration-moss/60"
            )}
          >
            {task.title}
          </span>
          <span
            className={cn(
              "rounded-full px-2 py-px font-mono text-[10px] font-semibold uppercase tracking-wide",
              kind.chip
            )}
          >
            {kind.label}
          </span>
          {task.estimated_minutes ? (
            <span className="inline-flex items-center gap-1 font-mono text-[11px] text-ink-soft">
              <Clock className="size-3" />
              {task.estimated_minutes}m
            </span>
          ) : null}
        </div>
        {task.description && (
          <p
            className={cn(
              "mt-1 text-[12.5px] leading-relaxed text-ink-soft",
              task.completed && "text-ink-soft/60"
            )}
          >
            {task.description}
          </p>
        )}
        {task.resource_url && (
          <a
            href={task.resource_url}
            target="_blank"
            rel="noopener noreferrer"
            className="mt-1 inline-flex max-w-full items-center gap-1 text-[12.5px] font-medium text-flame underline-offset-2 hover:underline"
          >
            <ExternalLink className="size-3 shrink-0" />
            <span className="truncate">{resourceLabel(task.resource_url)}</span>
          </a>
        )}
      </div>

      <div className="flex shrink-0 gap-0.5 opacity-0 transition-opacity group-hover/task:opacity-100">
        <button
          onClick={() => onEdit(task)}
          aria-label="Edit task"
          className="rounded-md p-1.5 text-ink-soft/60 transition-colors hover:bg-paper-deep hover:text-ink"
        >
          <Pencil className="size-3.5" />
        </button>
        <button
          onClick={remove}
          aria-label="Delete task"
          className="rounded-md p-1.5 text-ink-soft/60 transition-colors hover:bg-flame-soft hover:text-destructive"
        >
          <Trash2 className="size-3.5" />
        </button>
      </div>
    </div>
  );
}
