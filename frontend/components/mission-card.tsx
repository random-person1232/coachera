"use client";

import { Check, Compass } from "lucide-react";
import type { Mission } from "@/lib/api";

/** The learner's mission — the real-world reason for the plan. Shown at the
 *  top so everything below it reads as steps toward this outcome. */
export function MissionCard({ mission }: { mission: Mission }) {
  return (
    <section className="anim-rise mt-6 rounded-3xl border border-flame/25 bg-flame-soft/30 p-5 sm:p-6">
      <div className="flex items-center gap-2 font-mono text-[11px] uppercase tracking-[0.25em] text-flame">
        <Compass className="size-3.5" />
        Your mission
      </div>
      <p className="font-display mt-2.5 text-balance text-lg leading-snug text-ink sm:text-xl">
        {mission.why}
      </p>

      {mission.success.length > 0 && (
        <div className="mt-4">
          <p className="font-mono text-[10px] uppercase tracking-widest text-ink-soft">
            Success looks like
          </p>
          <ul className="mt-2 flex flex-col gap-1.5">
            {mission.success.map((s, i) => (
              <li
                key={i}
                className="flex items-start gap-2.5 text-[14px] leading-snug text-ink"
              >
                <span className="mt-0.5 flex size-[18px] shrink-0 items-center justify-center rounded-full bg-flame/15 text-flame">
                  <Check className="size-2.5" />
                </span>
                {s}
              </li>
            ))}
          </ul>
        </div>
      )}

      {(mission.constraints || mission.out_of_scope) && (
        <div className="mt-4 flex flex-col gap-1 border-t border-flame/15 pt-3 text-[12.5px] leading-relaxed text-ink-soft">
          {mission.constraints && (
            <p>
              <span className="font-medium text-ink">Constraints:</span>{" "}
              {mission.constraints}
            </p>
          )}
          {mission.out_of_scope && (
            <p>
              <span className="font-medium text-ink">Not right now:</span>{" "}
              {mission.out_of_scope}
            </p>
          )}
        </div>
      )}
    </section>
  );
}
