"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowRight, Loader2 } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Logo } from "@/components/logo";
import { useAuth } from "@/lib/auth";

type Mode = "signin" | "register";

export default function LoginPage() {
  const router = useRouter();
  const { user, loading, login, register } = useAuth();

  const [mode, setMode] = useState<Mode>("signin");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);

  // Already signed in? Don't show the form — go home.
  useEffect(() => {
    if (!loading && user) router.replace("/");
  }, [loading, user, router]);

  const isRegister = mode === "register";

  async function submit() {
    const e = email.trim();
    if (!e || !password) {
      toast.error("Enter your email and password.");
      return;
    }
    if (isRegister && password.length < 8) {
      toast.error("Password must be at least 8 characters.");
      return;
    }
    setSubmitting(true);
    try {
      if (isRegister) {
        await register(e, password);
      } else {
        await login(e, password);
      }
      router.replace("/");
    } catch (err) {
      toast.error(
        err instanceof Error
          ? err.message
          : isRegister
            ? "Could not create your account."
            : "Could not sign you in."
      );
      setSubmitting(false);
    }
  }

  // While the session check runs, or if we're about to redirect, show nothing
  // heavy — avoids a flash of the form for already-authenticated users.
  if (loading || user) {
    return (
      <main className="paper-texture flex min-h-screen items-center justify-center">
        <Loader2 className="size-5 animate-spin text-ink-soft" />
      </main>
    );
  }

  return (
    <main className="paper-texture relative flex min-h-screen flex-col overflow-x-hidden">
      <div
        aria-hidden
        className="font-display pointer-events-none absolute -right-24 top-32 select-none text-[26rem] italic leading-none text-flame/[0.05]"
      >
        *
      </div>

      <header className="anim-rise anim-d1 mx-auto flex w-full max-w-5xl items-center justify-between px-6 py-7">
        <Logo />
        <span className="font-mono text-[11px] uppercase tracking-[0.22em] text-ink-soft">
          plan · practice · progress
        </span>
      </header>

      <section className="mx-auto flex w-full max-w-md flex-1 flex-col justify-center px-6 pb-16">
        <p className="anim-rise anim-d1 font-mono text-xs uppercase tracking-[0.3em] text-flame">
          {isRegister ? "Create your account" : "Welcome back"}
        </p>
        <h1 className="anim-rise anim-d2 font-display mt-4 text-balance text-4xl font-medium leading-[1.1] tracking-tight text-ink">
          {isRegister ? (
            <>
              Start learning,
              <br />
              <em className="coach-underline pr-1 font-light">with a coach.</em>
            </>
          ) : (
            <>
              Pick up right
              <br />
              <em className="coach-underline pr-1 font-light">where you left off.</em>
            </>
          )}
        </h1>

        <div className="anim-rise anim-d4 mt-9 flex flex-col gap-4 rounded-3xl border border-border bg-card p-6 shadow-[0_2px_4px_rgba(60,50,30,0.05),0_14px_40px_rgba(60,50,30,0.10)]">
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="email" className="text-ink-soft">
              Email
            </Label>
            <Input
              id="email"
              type="email"
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && !submitting && submit()}
              placeholder="you@example.com"
              className="h-11 rounded-xl bg-paper/40 px-3.5 text-[15px]"
            />
          </div>

          <div className="flex flex-col gap-1.5">
            <Label htmlFor="password" className="text-ink-soft">
              Password
            </Label>
            <Input
              id="password"
              type="password"
              autoComplete={isRegister ? "new-password" : "current-password"}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && !submitting && submit()}
              placeholder={isRegister ? "At least 8 characters" : "Your password"}
              className="h-11 rounded-xl bg-paper/40 px-3.5 text-[15px]"
            />
          </div>

          <Button
            onClick={submit}
            disabled={submitting}
            size="lg"
            className="mt-1 h-11 rounded-full text-[15px] font-semibold"
          >
            {submitting ? (
              <Loader2 className="size-4 animate-spin" />
            ) : (
              <>
                {isRegister ? "Create account" : "Sign in"}
                <ArrowRight className="size-4" />
              </>
            )}
          </Button>
        </div>

        <p className="anim-rise anim-d5 mt-6 text-center text-[14px] text-ink-soft">
          {isRegister ? "Already have an account?" : "New to Coachera?"}{" "}
          <button
            onClick={() => setMode(isRegister ? "signin" : "register")}
            className="font-medium text-flame underline-offset-4 hover:underline"
          >
            {isRegister ? "Sign in" : "Create one"}
          </button>
        </p>
      </section>

      <footer className="border-t border-border/70 py-5 text-center font-mono text-[11px] uppercase tracking-[0.22em] text-ink-soft/70">
        Coachera — a coach, not just a generator
      </footer>
    </main>
  );
}
