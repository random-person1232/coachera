import type { Task, Week } from "./api";

export const WEEKDAYS = [
  "Monday",
  "Tuesday",
  "Wednesday",
  "Thursday",
  "Friday",
  "Saturday",
  "Sunday",
];

export const WEEKDAYS_SHORT = ["M", "T", "W", "T", "F", "S", "S"];

/** Progress states for a single day:
 *  - done    every task in the day is checked off            → green
 *  - partial some tasks done                                 → yellow
 *  - skipped has untouched tasks, but a *later* day already
 *            has progress — i.e. it got jumped over          → red
 *  - todo    has tasks, none done yet, nothing later started → white (fresh)
 *  - free    the week's one task-free day — a secret rest    → white (disguised)
 *  - empty   no tasks and not a real week                    → white */
export type DayStatus = "done" | "partial" | "skipped" | "todo" | "free" | "empty";

export interface DayInfo {
  status: DayStatus;
  done: number;
  total: number;
  /** True for the week's single task-free day — shown as a normal day, but
   *  opening it reveals the FREE DAY surprise. */
  isFree: boolean;
}

/** Stable map key for a (week, weekday) cell. Uses the week *id* (not its
 *  number) so inserting/renumbering weeks never collides. */
export function dayKey(weekId: number, dayIndex: number): string {
  return `${weekId}:${dayIndex}`;
}

/** Bucket a week's tasks into seven weekday lists (index 0 = Monday). */
export function tasksByDay(week: Week): Task[][] {
  const days: Task[][] = [[], [], [], [], [], [], []];
  for (const t of week.tasks) {
    const d = t.day_index >= 0 && t.day_index <= 6 ? t.day_index : 0;
    days[d].push(t);
  }
  return days;
}

/** Compute the status of every day across the whole plan in one pass, so the
 *  calendar grid and the per-week day rows always agree.
 *
 *  The "skipped" (red) rule: a fresh day (tasks, none done) is marked red once
 *  any *later* day in the plan has been started — that's the "checked a new day
 *  without doing the one before" case. A free or empty day never goes red and
 *  never breaks the chain. */
export function planDayStatuses(weeks: Week[]): Map<string, DayInfo> {
  const ordered = [...weeks].sort((a, b) => a.week_number - b.week_number);

  interface Cell extends DayInfo {
    key: string;
  }
  const seq: Cell[] = [];

  for (const w of ordered) {
    const byDay = tasksByDay(w);
    // A week with real tasks has exactly one task-free day (the secret free
    // day). A brand-new week with nothing scheduled has none — its blank days
    // read as plain "empty", not as free days.
    const weekHasTasks = w.tasks.length > 0;
    for (let day = 0; day < 7; day++) {
      const tasks = byDay[day];
      const total = tasks.length;
      const done = tasks.filter((t) => t.completed).length;
      const isFree = weekHasTasks && total === 0;

      let status: DayStatus;
      if (total === 0) status = isFree ? "free" : "empty";
      else if (done === total) status = "done";
      else if (done > 0) status = "partial";
      else status = "todo";

      seq.push({ key: dayKey(w.id, day), status, done, total, isFree });
    }
  }

  // Back-to-front sweep: flip any untouched "todo" day to "skipped" once a
  // later day has been started.
  let laterStarted = false;
  for (let i = seq.length - 1; i >= 0; i--) {
    const c = seq[i];
    if (c.status === "todo" && laterStarted) c.status = "skipped";
    if (c.done > 0) laterStarted = true;
  }

  const map = new Map<string, DayInfo>();
  for (const c of seq) {
    map.set(c.key, { status: c.status, done: c.done, total: c.total, isFree: c.isFree });
  }
  return map;
}
