"use client";

import { useEffect, useState } from "react";
import { Logo } from "@/components/logo";

/** Full-screen "the coach is working" state with rotating status lines. */
export function GeneratingScreen({
  title,
  lines,
}: {
  title: string;
  lines: string[];
}) {
  const [index, setIndex] = useState(0);

  useEffect(() => {
    const id = setInterval(
      () => setIndex((i) => (i + 1) % lines.length),
      2400
    );
    return () => clearInterval(id);
  }, [lines.length]);

  return (
    <main className="paper-texture flex min-h-screen flex-col">
      <header className="mx-auto flex w-full max-w-5xl items-center px-6 py-7">
        <Logo />
      </header>
      <div className="flex flex-1 flex-col items-center justify-center px-6 pb-24 text-center">
        <div className="relative flex size-24 items-center justify-center">
          <span className="anim-spin-slow absolute inset-0 rounded-full border border-dashed border-flame/50" />
          <span className="anim-breathe font-display text-5xl italic text-flame">
            *
          </span>
        </div>
        <h1 className="font-display mt-8 text-3xl font-medium text-ink">
          {title}
        </h1>
        <p
          key={index}
          className="anim-rise mt-3 font-mono text-[13px] uppercase tracking-[0.18em] text-ink-soft"
        >
          {lines[index]}
        </p>
      </div>
    </main>
  );
}
