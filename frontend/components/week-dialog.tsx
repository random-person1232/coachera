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
import { api, type Week } from "@/lib/api";

export interface WeekDialogState {
  open: boolean;
  planId: number;
  week?: Week; // editing an existing week
  afterWeek?: number; // creating: insert after this week number
}

export function WeekDialog({
  state,
  onClose,
  onSaved,
}: {
  state: WeekDialogState;
  onClose: () => void;
  onSaved: () => void;
}) {
  const editing = Boolean(state.week);
  const [theme, setTheme] = useState("");
  const [summary, setSummary] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (state.open) {
      setTheme(state.week?.theme ?? "");
      setSummary(state.week?.summary ?? "");
    }
  }, [state]);

  async function save() {
    if (!theme.trim()) {
      toast.error("Give the week a theme.");
      return;
    }
    setBusy(true);
    try {
      if (editing && state.week) {
        await api.patchWeek(state.week.id, {
          theme: theme.trim(),
          summary: summary.trim() || undefined,
        });
      } else {
        await api.createWeek(state.planId, {
          after_week: state.afterWeek ?? 0,
          theme: theme.trim(),
          summary: summary.trim() || undefined,
        });
      }
      toast.success(editing ? "Week updated." : "Week added.");
      onSaved();
      onClose();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Could not save the week.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open={state.open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="rounded-2xl bg-card sm:max-w-md">
        <DialogHeader>
          <DialogTitle className="font-display text-xl">
            {editing ? `Edit Week ${state.week?.week_number}` : "Add a week"}
          </DialogTitle>
        </DialogHeader>
        <div className="flex flex-col gap-4">
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="week-theme">Theme</Label>
            <Input
              id="week-theme"
              value={theme}
              onChange={(e) => setTheme(e.target.value)}
              placeholder="e.g. Calibration & first prints"
            />
          </div>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="week-summary">Summary (optional)</Label>
            <Textarea
              id="week-summary"
              value={summary}
              onChange={(e) => setSummary(e.target.value)}
              placeholder="What this week achieves"
              className="min-h-20"
            />
          </div>
        </div>
        <DialogFooter className="mt-2">
          <Button variant="ghost" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button onClick={save} disabled={busy} className="rounded-full px-6">
            {editing ? "Save changes" : "Add week"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
