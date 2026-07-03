"use client";

export function ProgressRing({
  done,
  total,
  size = 92,
}: {
  done: number;
  total: number;
  size?: number;
}) {
  const pct = total > 0 ? done / total : 0;
  const stroke = 7;
  const r = (size - stroke) / 2;
  const c = 2 * Math.PI * r;

  return (
    <div className="relative" style={{ width: size, height: size }}>
      <svg width={size} height={size} className="-rotate-90">
        <circle
          cx={size / 2}
          cy={size / 2}
          r={r}
          fill="none"
          stroke="var(--paper-deep)"
          strokeWidth={stroke}
        />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={r}
          fill="none"
          stroke={pct >= 1 ? "var(--mark-4)" : "var(--mark)"}
          strokeWidth={stroke}
          strokeLinecap="round"
          strokeDasharray={c}
          strokeDashoffset={c * (1 - pct)}
          className="transition-all duration-700 ease-out"
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <span className="font-display text-xl font-semibold leading-none text-ink">
          {Math.round(pct * 100)}
          <span className="text-xs">%</span>
        </span>
        <span className="mt-0.5 font-mono text-[10px] text-ink-soft">
          {done}/{total}
        </span>
      </div>
    </div>
  );
}
