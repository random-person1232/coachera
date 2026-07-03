"use client";

import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { api, type Task, type TaskKind } from "@/lib/api";
import { cn } from "@/lib/utils";

const KINDS: { value: TaskKind; label: string }[] = [
  { value: "study", label: "Study" },
  { value: "practice", label: "Practice" },
  { value: "project", label: "Mini-project" },
  { value: "resource", label: "Setup" },
];

const DAY_ABBR = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

export interface TaskDialogState {
  open: boolean;
  weekId?: number; // set when creating
  dayIndex?: number; // weekday to add the task to (0=Mon … 6=Sun)
  task?: Task; // set when editing
}

export function TaskDialog({
  state,
  onClose,
  onSaved,
}: {
  state: TaskDialogState;
  onClose: () => void;
  onSaved: () => void;
}) {
  const editing = Boolean(state.task);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [kind, setKind] = useState<TaskKind>("study");
  const [minutes, setMinutes] = useState("");
  const [url, setUrl] = useState("");
  const [day, setDay] = useState(0);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (state.open) {
      setTitle(state.task?.title ?? "");
      setDescription(state.task?.description ?? "");
      setKind(state.task?.kind ?? "study");
      setMinutes(
        state.task?.estimated_minutes ? String(state.task.estimated_minutes) : ""
      );
      setUrl(state.task?.resource_url ?? "");
      setDay(state.task?.day_index ?? state.dayIndex ?? 0);
    }
  }, [state]);

  async function save() {
    if (!title.trim()) {
      toast.error("Give the task a title.");
      return;
    }
    setBusy(true);
    const payload = {
      title: title.trim(),
      description: description.trim() || undefined,
      kind,
      estimated_minutes: minutes ? Math.max(1, parseInt(minutes, 10) || 0) : undefined,
      resource_url: url.trim() || undefined,
      day_index: day,
    };
    try {
      if (editing && state.task) {
        await api.patchTask(state.task.id, {
          ...payload,
          description: description.trim() || null,
          resource_url: url.trim() || null,
          estimated_minutes: minutes
            ? Math.max(1, parseInt(minutes, 10) || 0)
            : null,
        });
      } else if (state.weekId) {
        await api.createTask(state.weekId, payload);
      }
      toast.success(editing ? "Task updated." : "Task added.");
      onSaved();
      onClose();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Could not save the task.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open={state.open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="rounded-2xl bg-card sm:max-w-md">
        <DialogHeader>
          <DialogTitle className="font-display text-xl">
            {editing ? "Edit task" : "Add a task"}
          </DialogTitle>
        </DialogHeader>
        <div className="flex flex-col gap-4">
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="task-title">Title</Label>
            <Input
              id="task-title"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g. Print a calibration cube"
            />
          </div>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="task-description">
              What it means{" "}
              <span className="font-normal text-ink-soft">(optional)</span>
            </Label>
            <Textarea
              id="task-description"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="One or two sentences explaining what this task involves and why it matters."
              className="min-h-20"
            />
          </div>
          <div className="flex flex-col gap-1.5">
            <Label>Type</Label>
            <div className="flex flex-wrap gap-1.5">
              {KINDS.map((k) => (
                <button
                  key={k.value}
                  type="button"
                  onClick={() => setKind(k.value)}
                  className={cn(
                    "rounded-full border px-3 py-1.5 text-[13px] font-medium transition-colors",
                    kind === k.value
                      ? "border-mark bg-mark-soft text-mark-deep"
                      : "border-border bg-card text-ink-soft hover:border-ink-soft/50"
                  )}
                >
                  {k.label}
                </button>
              ))}
            </div>
          </div>
          <div className="flex flex-col gap-1.5">
            <Label>Day</Label>
            <div className="flex flex-wrap gap-1.5">
              {DAY_ABBR.map((d, i) => (
                <button
                  key={d}
                  type="button"
                  onClick={() => setDay(i)}
                  className={cn(
                    "rounded-full border px-2.5 py-1.5 text-[12.5px] font-medium transition-colors",
                    day === i
                      ? "border-mark bg-mark-soft text-mark-deep"
                      : "border-border bg-card text-ink-soft hover:border-ink-soft/50"
                  )}
                >
                  {d}
                </button>
              ))}
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="task-minutes">Minutes (optional)</Label>
              <Input
                id="task-minutes"
                type="number"
                min={1}
                value={minutes}
                onChange={(e) => setMinutes(e.target.value)}
                placeholder="45"
              />
            </div>
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="task-url">Resource URL (optional)</Label>
              <Input
                id="task-url"
                value={url}
                onChange={(e) => setUrl(e.target.value)}
                placeholder="https://…"
              />
            </div>
          </div>
        </div>
        <DialogFooter className="mt-2">
          <Button variant="ghost" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button onClick={save} disabled={busy} className="rounded-full px-6">
            {editing ? "Save changes" : "Add task"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
