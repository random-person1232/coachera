import Link from "next/link";
import { cn } from "@/lib/utils";

export function Logo({
  className,
  asLink = true,
}: {
  className?: string;
  asLink?: boolean;
}) {
  const mark = (
    <span
      className={cn(
        "font-display text-2xl font-semibold tracking-tight text-ink",
        className
      )}
    >
      Coachera<span className="text-flame">*</span>
    </span>
  );
  if (!asLink) return mark;
  return (
    <Link href="/" className="transition-opacity hover:opacity-70">
      {mark}
    </Link>
  );
}
