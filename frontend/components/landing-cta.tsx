"use client";

import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/lib/auth";

// The landing page itself is a server component (it must be crawlable HTML);
// only these two buttons need to know whether a session exists.

export function HeaderCta() {
  const { user, loading } = useAuth();
  const href = user ? "/dashboard" : "/login";
  const label = user ? "Open dashboard" : "Sign in";
  return (
    <Button asChild variant="ghost" size="sm" className="rounded-full text-ink-soft hover:text-ink">
      {/* Render the signed-out label during the auth check so crawlers and
          first paint see stable content; it swaps only for signed-in users. */}
      <Link href={loading ? "/login" : href}>{loading ? "Sign in" : label}</Link>
    </Button>
  );
}

export function HeroCta() {
  const { user } = useAuth();
  return (
    <Button asChild size="lg" className="h-12 rounded-full px-7 text-[15px] font-semibold">
      <Link href={user ? "/dashboard" : "/login"}>
        Create your free study plan
        <ArrowRight className="size-4" />
      </Link>
    </Button>
  );
}
