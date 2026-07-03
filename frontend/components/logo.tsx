import Link from "next/link";
import { cn } from "@/lib/utils";

export function Logo({
  className,
  asLink = true,
  // App screens are the common case, so the logo leads back to the dashboard;
  // public pages (landing, login) pass href="/" explicitly.
  href = "/dashboard",
}: {
  className?: string;
  asLink?: boolean;
  href?: string;
}) {
  const mark = (
    <span
      className={cn(
        "font-display text-2xl font-semibold tracking-tight text-ink",
        className
      )}
    >
      Coachera<span className="text-mark">*</span>
    </span>
  );
  if (!asLink) return mark;
  return (
    <Link href={href} className="transition-opacity hover:opacity-70">
      {mark}
    </Link>
  );
}
