"use client";

import { useEffect, useMemo, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { ArrowLeft, ArrowRight, PencilLine, Sparkles } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Logo } from "@/components/logo";
import { GeneratingScreen } from "@/components/generating";
import { OutlineEditor } from "@/components/outline-editor";
import { api } from "@/lib/api";
import { usePlan } from "@/lib/use-plan";
import { useRequireAuth } from "@/lib/auth";
import { cn } from "@/lib/utils";

const OTHER = "__other__";

const OUTLINE_LINES = [
  "Reading your answers…",
  "Shaping the learning arc…",
  "Naming each week…",
  "Almost there…",
];

const PLAN_LINES = [
  "Laying out your weekdays…",
  "Sizing tasks to your schedule…",
  "Curating learning resources…",
  "Designing your mini-projects…",
  "Building your glossary…",
  "Polishing the capstone…",
];

type Draft = { option: string | null; other: string };

export default function OnboardingPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const { user, loading: authLoading } = useRequireAuth();
  const planId = Number(params.id);
  const { plan, error, refresh } = usePlan(
    user && Number.isFinite(planId) ? planId : null
  );

  const [step, setStep] = useState(0);
  const [drafts, setDrafts] = useState<Record<number, Draft>>({});
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (plan && (plan.status === "active" || plan.status === "completed")) {
      router.replace(`/plan/${plan.id}`);
    }
  }, [plan, router]);

  const questions = useMemo(() => plan?.questions ?? [], [plan]);
  const current = questions[step];
  const isText = (current?.options.length ?? 0) === 0;
  const draft: Draft = (current && drafts[current.id]) || {
    option: null,
    other: "",
  };
  // Free-text questions are optional — they can always proceed.
  const answered =
    isText ||
    (draft.option !== null &&
      (draft.option !== OTHER || draft.other.trim().length > 0));

  function setDraft(next: Draft) {
    if (!current) return;
    setDrafts((prev) => ({ ...prev, [current.id]: next }));
  }

  async function submit() {
    if (!plan) return;
    setSubmitting(true);
    try {
      await api.submitAnswers(
        plan.id,
        questions.map((q) => {
          const d = drafts[q.id];
          const isOther = d?.option === OTHER;
          return {
            question_id: q.id,
            option: isOther ? undefined : d?.option ?? undefined,
            other_text: isOther ? d.other.trim() : undefined,
          };
        })
      );
      await refresh();
    } catch (err) {
      toast.error(
        err instanceof Error ? err.message : "Could not submit your answers."
      );
    } finally {
      setSubmitting(false);
    }
  }

  if (authLoading || !user) {
    return (
      <GeneratingScreen title="Loading…" lines={["Checking your session…"]} />
    );
  }
  if (error && !plan) {
    return (
      <ErrorShell
        message={error}
        onRetry={() => router.push("/")}
        retryLabel="Back to home"
      />
    );
  }
  if (!plan) {
    return (
      <GeneratingScreen title="Loading…" lines={["Fetching your plan…"]} />
    );
  }
  if (plan.status === "outlining") {
    return (
      <GeneratingScreen title="Sketching your outline" lines={OUTLINE_LINES} />
    );
  }
  if (plan.status === "outline") {
    return <OutlineEditor plan={plan} onStarted={refresh} />;
  }
  if (plan.status === "generating") {
    return (
      <GeneratingScreen title="Building your study plan" lines={PLAN_LINES} />
    );
  }
  if (plan.status === "failed") {
    return (
      <ErrorShell
        message={plan.error ?? "Something went wrong while generating."}
        onRetry={async () => {
          try {
            await api.retry(plan.id);
            await refresh();
          } catch (err) {
            toast.error(err instanceof Error ? err.message : "Retry failed.");
          }
        }}
        retryLabel="Try again"
      />
    );
  }
  if (plan.status !== "onboarding" || !current) {
    return (
      <GeneratingScreen title="One moment…" lines={["Syncing your plan…"]} />
    );
  }

  const isLast = step === questions.length - 1;

  return (
    <main className="paper-texture flex min-h-screen flex-col">
      <header className="mx-auto flex w-full max-w-5xl items-center justify-between px-6 py-7">
        <Logo />
        <span className="max-w-[50%] truncate rounded-full border border-border bg-card px-4 py-1.5 text-[13px] text-ink-soft">
          {plan.goal}
        </span>
      </header>

      <div className="mx-auto flex w-full max-w-2xl flex-1 flex-col justify-center px-6 pb-24">
        <div className="anim-rise">
          <div className="flex items-center justify-between font-mono text-[11px] uppercase tracking-[0.2em] text-ink-soft">
            <span>
              Question {step + 1} / {questions.length}
            </span>
            <span>{Math.round(((step + 1) / questions.length) * 100)}%</span>
          </div>
          <div className="mt-2 h-1 overflow-hidden rounded-full bg-paper-deep">
            <div
              className="h-full rounded-full bg-mark transition-all duration-500"
              style={{ width: `${((step + 1) / questions.length) * 100}%` }}
            />
          </div>
        </div>

        <h1
          key={current.id}
          className="anim-rise font-display mt-8 text-balance text-[1.7rem] font-medium leading-snug text-ink sm:text-3xl"
        >
          {current.text}
        </h1>

        {isText ? (
          <div key={`opts-${current.id}`} className="anim-rise anim-d2 mt-7">
            <Textarea
              autoFocus
              value={draft.other}
              onChange={(e) => setDraft({ option: OTHER, other: e.target.value })}
              placeholder="Type anything that'll help your coach — or leave this blank."
              className="min-h-28 rounded-2xl border-border bg-card text-[15px]"
            />
            <p className="mt-2 font-mono text-[11px] uppercase tracking-wider text-ink-soft/70">
              Optional — leave blank to skip
            </p>
          </div>
        ) : (
          <div
            key={`opts-${current.id}`}
            className="anim-rise anim-d2 mt-7 flex flex-col gap-2.5"
          >
            {current.options.map((opt, i) => {
              const selected = draft.option === opt;
              return (
                <button
                  key={i}
                  onClick={() => setDraft({ option: opt, other: "" })}
                  className={cn(
                    "flex items-start gap-3.5 rounded-2xl border bg-card p-4 text-left transition-all",
                    selected
                      ? "border-mark bg-mark-soft/60 shadow-[0_6px_18px_rgba(229,155,46,0.14)]"
                      : "border-border hover:-translate-y-px hover:border-ink-soft/40"
                  )}
                >
                  <span
                    className={cn(
                      "mt-0.5 flex size-6 shrink-0 items-center justify-center rounded-full font-mono text-[12px] font-semibold",
                      selected
                        ? "bg-mark text-ink"
                        : "bg-paper-deep text-ink-soft"
                    )}
                  >
                    {String.fromCharCode(65 + i)}
                  </span>
                  <span className="text-[15px] leading-snug text-ink">{opt}</span>
                </button>
              );
            })}

            <button
              onClick={() => setDraft({ option: OTHER, other: draft.other })}
              className={cn(
                "flex items-start gap-3.5 rounded-2xl border border-dashed bg-card/60 p-4 text-left transition-all",
                draft.option === OTHER
                  ? "border-mark bg-mark-soft/60"
                  : "border-input hover:border-ink-soft/50"
              )}
            >
              <span
                className={cn(
                  "mt-0.5 flex size-6 shrink-0 items-center justify-center rounded-full",
                  draft.option === OTHER
                    ? "bg-mark text-ink"
                    : "bg-paper-deep text-ink-soft"
                )}
              >
                <PencilLine className="size-3.5" />
              </span>
              <span className="text-[15px] leading-snug text-ink-soft">
                Other — let me explain
              </span>
            </button>

            {draft.option === OTHER && (
              <Textarea
                autoFocus
                value={draft.other}
                onChange={(e) =>
                  setDraft({ option: OTHER, other: e.target.value })
                }
                placeholder="Tell your coach in your own words…"
                className="anim-rise min-h-24 rounded-2xl border-mark/40 bg-card text-[15px]"
              />
            )}
          </div>
        )}

        <div className="mt-9 flex items-center justify-between">
          <Button
            variant="ghost"
            onClick={() => setStep((s) => Math.max(0, s - 1))}
            disabled={step === 0 || submitting}
            className="text-ink-soft"
          >
            <ArrowLeft className="size-4" />
            Back
          </Button>
          {isLast ? (
            <Button
              onClick={submit}
              disabled={!answered || submitting}
              size="lg"
              className="rounded-full px-7 font-semibold"
            >
              <Sparkles className="size-4" />
              See my outline
            </Button>
          ) : (
            <Button
              onClick={() => setStep((s) => s + 1)}
              disabled={!answered}
              size="lg"
              className="rounded-full px-7 font-semibold"
            >
              Next
              <ArrowRight className="size-4" />
            </Button>
          )}
        </div>
      </div>
    </main>
  );
}

function ErrorShell({
  message,
  onRetry,
  retryLabel,
}: {
  message: string;
  onRetry: () => void;
  retryLabel: string;
}) {
  return (
    <main className="paper-texture flex min-h-screen flex-col">
      <header className="mx-auto flex w-full max-w-5xl items-center px-6 py-7">
        <Logo />
      </header>
      <div className="flex flex-1 flex-col items-center justify-center px-6 pb-24 text-center">
        <p className="font-display text-3xl text-ink">
          Hmm, that didn&rsquo;t work.
        </p>
        <p className="mt-3 max-w-md text-sm leading-relaxed text-ink-soft">
          {message}
        </p>
        <Button onClick={onRetry} className="mt-6 rounded-full px-6">
          {retryLabel}
        </Button>
      </div>
    </main>
  );
}
