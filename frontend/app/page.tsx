import type { Metadata } from "next";
import Link from "next/link";
import {
  ArrowRight,
  BookOpenCheck,
  CalendarRange,
  FileDown,
  LineChart,
  Link2,
  MessageCircle,
} from "lucide-react";
import { Logo } from "@/components/logo";
import { JsonLd } from "@/components/json-ld";
import { HeaderCta, HeroCta } from "@/components/landing-cta";
import { ProductPreview } from "@/components/product-preview";
import { STUDY_GUIDES } from "@/lib/study-guides";
import { SITE_DESCRIPTION, SITE_NAME, SITE_TITLE, SITE_URL } from "@/lib/site";

// The public, crawlable face of the product. This page is a server component
// on purpose: search engines and AI crawlers (GPTBot, ClaudeBot, Perplexity)
// judge the raw HTML, and retrieval systems weigh the first ~200 words most.
export const metadata: Metadata = {
  title: SITE_TITLE,
  description: SITE_DESCRIPTION,
  alternates: { canonical: "/" },
};

const STEPS = [
  {
    n: "01",
    title: "Tell it your goal",
    body: "“Learn Python”, “pass IELTS”, “play guitar” — then answer a few quick questions about your level, your deadline, and the hours you actually have.",
  },
  {
    n: "02",
    title: "Get a week-by-week study guide",
    body: "A structured plan with clear weekly scopes, and every watch/read task linked to a real, community-recommended resource found by live web search — no invented links.",
  },
  {
    n: "03",
    title: "Get coached through it",
    body: "Check off tasks, take auto-generated quizzes, ask your coach when you're stuck, and watch your practice log fill in. The plan adapts; you keep moving.",
  },
];

const FEATURES = [
  {
    icon: Link2,
    title: "Real resources, verified",
    body: "Every resource task links to an actual course, video, or article sourced from community recommendations via web search — not hallucinated URLs.",
  },
  {
    icon: CalendarRange,
    title: "Weeks with honest scope",
    body: "Each week states what it covers and what it deliberately leaves out, so the plan never quietly skips fundamentals or repeats itself.",
  },
  {
    icon: BookOpenCheck,
    title: "Quizzes that check you",
    body: "Auto-generated quizzes at the end of a week tell you whether to move on or review — before gaps compound.",
  },
  {
    icon: MessageCircle,
    title: "A coach in the loop",
    body: "Stuck on a task? Ask. The chat coach knows your plan, your progress, and what this week is supposed to teach you.",
  },
  {
    icon: LineChart,
    title: "A practice log you can see",
    body: "Streaks and a contribution-style grid make consistency visible — the quiet engine of actually finishing.",
  },
  {
    icon: FileDown,
    title: "Yours to keep",
    body: "Export any plan to a Word document. Print it, annotate it, take it offline — it's your study guide, not ours.",
  },
];

const FAQ = [
  {
    q: "What is Coachera?",
    a: "Coachera is a free AI study plan generator. You give it a learning goal — a language, an exam, an instrument, a programming skill — and it builds a personalized week-by-week study guide with real linked resources, then coaches you through it with quizzes, chat, and progress tracking.",
  },
  {
    q: "Is Coachera free?",
    a: "Yes. Creating an account and generating study plans is free.",
  },
  {
    q: "How is this different from asking ChatGPT for a study plan?",
    a: "A chat answer is a wall of text you read once. Coachera produces a living plan: every resource link is found by real web search and verified to exist, each week has an explicit scope so nothing is skipped or repeated, and the plan tracks your progress, quizzes you, and adapts as you go.",
  },
  {
    q: "Can it make a study guide for any subject?",
    a: "Any subject you can learn through structured weekly practice: programming, languages, exams like IELTS or the SAT, music, art, fitness theory, professional certifications. If a syllabus could exist for it, Coachera can draft one for you.",
  },
  {
    q: "Do the resource links actually work?",
    a: "Yes — this is a core design decision. Resources are retrieved through live web search from community recommendations and checked before they land in your plan, instead of being generated from the model's memory.",
  },
  {
    q: "Can I change the plan after it's generated?",
    a: "Yes. You review and edit the outline before the full plan is generated, and afterwards you can reshape weeks and tasks in chat — the coach updates the plan for you.",
  },
];

export default function LandingPage() {
  return (
    <main className="paper-texture flex min-h-screen flex-col">
      <JsonLd
        data={{
          "@context": "https://schema.org",
          "@graph": [
            {
              "@type": "WebSite",
              "@id": `${SITE_URL}/#website`,
              url: SITE_URL,
              name: SITE_NAME,
              description: SITE_DESCRIPTION,
            },
            {
              "@type": "Organization",
              "@id": `${SITE_URL}/#organization`,
              name: SITE_NAME,
              url: SITE_URL,
            },
            {
              "@type": "WebApplication",
              name: SITE_NAME,
              url: SITE_URL,
              applicationCategory: "EducationalApplication",
              operatingSystem: "Web",
              description: SITE_DESCRIPTION,
              offers: { "@type": "Offer", price: "0", priceCurrency: "USD" },
            },
            {
              "@type": "FAQPage",
              mainEntity: FAQ.map(({ q, a }) => ({
                "@type": "Question",
                name: q,
                acceptedAnswer: { "@type": "Answer", text: a },
              })),
            },
          ],
        }}
      />

      <header className="anim-rise anim-d1 mx-auto flex w-full max-w-5xl items-center justify-between px-6 py-7">
        <Logo href="/" />
        <nav className="flex items-center gap-2">
          <Link
            href="/study-guides"
            className="rounded-full px-3.5 py-2 text-[13.5px] font-medium text-ink-soft transition-colors hover:text-ink"
          >
            Study guides
          </Link>
          <HeaderCta />
        </nav>
      </header>

      {/* Hero — the H1 and first paragraph answer the query in plain words;
          the preview beside it *shows* the product so the page never reads as
          a wall of text. */}
      <section className="mx-auto grid w-full max-w-6xl items-center gap-12 px-6 pb-20 pt-10 lg:grid-cols-[1.05fr_0.95fr] lg:gap-10 lg:pt-16">
        <div className="flex flex-col items-center text-center lg:items-start lg:text-left">
          <p className="anim-rise anim-d1 font-mono text-[11px] uppercase tracking-[0.22em] text-ink-soft">
            plan · practice · progress
          </p>
          <h1 className="anim-rise anim-d2 font-display mt-5 text-balance text-[2.6rem] font-semibold leading-[1.05] tracking-tight text-ink sm:text-[3.5rem]">
            A free AI study plan generator that{" "}
            <span className="mark">coaches you through it</span>.
          </h1>
          <p className="anim-rise anim-d3 mt-6 max-w-xl text-balance text-[17px] leading-relaxed text-ink-soft lg:text-pretty">
            Coachera turns any learning goal into a personalized, week-by-week
            study guide — with every task linked to a real, community-recommended
            resource — then keeps you on track with quizzes, a chat coach, and a
            visible practice log.
          </p>
          <div className="anim-rise anim-d4 mt-9 flex flex-col items-center gap-4 sm:flex-row lg:items-start">
            <HeroCta />
            <Link
              href="/study-guides"
              className="inline-flex h-12 items-center gap-1.5 rounded-full border border-border bg-card px-6 text-[15px] font-medium text-ink transition-colors hover:border-mark/45"
            >
              Try a free study guide
              <ArrowRight className="size-4" />
            </Link>
          </div>
          <p className="anim-rise anim-d5 mt-4 text-[13px] text-ink-soft/80">
            Free · works for any subject · export to Word anytime
          </p>
        </div>

        <div className="anim-rise anim-d4 flex justify-center lg:justify-end">
          <ProductPreview />
        </div>
      </section>

      {/* How it works */}
      <section className="mx-auto w-full max-w-5xl px-6 pb-20">
        <div className="mb-8 flex items-center gap-3">
          <h2 className="font-display text-2xl font-semibold tracking-tight text-ink">
            How it works
          </h2>
          <div className="h-px flex-1 bg-border" />
        </div>
        <div className="grid gap-4 sm:grid-cols-3">
          {STEPS.map((s) => (
            <div
              key={s.n}
              className="rounded-2xl border border-border bg-card p-6 shadow-[0_1px_2px_rgba(60,50,30,0.04),0_10px_30px_rgba(60,50,30,0.05)]"
            >
              <span className="font-mono text-[11px] text-mark-deep">{s.n}</span>
              <h3 className="font-display mt-2 text-[17px] font-semibold text-ink">
                {s.title}
              </h3>
              <p className="mt-2 text-[14px] leading-relaxed text-ink-soft">
                {s.body}
              </p>
            </div>
          ))}
        </div>
      </section>

      {/* Features */}
      <section className="mx-auto w-full max-w-5xl px-6 pb-20">
        <div className="mb-8 flex items-center gap-3">
          <h2 className="font-display text-2xl font-semibold tracking-tight text-ink">
            A coach, not just a generator
          </h2>
          <div className="h-px flex-1 bg-border" />
        </div>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {FEATURES.map((f) => (
            <div key={f.title} className="rounded-2xl border border-border bg-card p-6">
              <f.icon className="size-5 text-mark-deep" strokeWidth={1.75} />
              <h3 className="font-display mt-3 text-[16px] font-semibold text-ink">
                {f.title}
              </h3>
              <p className="mt-1.5 text-[14px] leading-relaxed text-ink-soft">
                {f.body}
              </p>
            </div>
          ))}
        </div>
      </section>

      {/* Example study guides — real indexable content, not marketing claims. */}
      <section className="mx-auto w-full max-w-5xl px-6 pb-20">
        <div className="mb-3 flex items-center gap-3">
          <h2 className="font-display text-2xl font-semibold tracking-tight text-ink">
            Free example study guides
          </h2>
          <div className="h-px flex-1 bg-border" />
        </div>
        <p className="mb-8 max-w-2xl text-[14.5px] leading-relaxed text-ink-soft">
          Hand-curated weekly plans you can follow as-is — and exactly the kind
          of plan Coachera generates, personalized to your level and schedule.
        </p>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {STUDY_GUIDES.map((g) => (
            <Link
              key={g.slug}
              href={`/study-guides/${g.slug}`}
              className="group rounded-2xl border border-border bg-card p-6 transition-shadow hover:shadow-[0_6px_20px_rgba(60,50,30,0.07)]"
            >
              <p className="font-mono text-[11px] uppercase tracking-[0.18em] text-ink-soft">
                {g.weeks.length} weeks · {g.hoursPerWeek}
              </p>
              <h3 className="font-display mt-2 text-[16px] font-semibold leading-snug text-ink">
                {g.heading}
              </h3>
              <span className="mt-3 inline-flex items-center gap-1 text-[13.5px] font-medium text-mark-deep">
                Read the guide
                <ArrowRight className="size-3.5 transition-transform group-hover:translate-x-0.5" />
              </span>
            </Link>
          ))}
        </div>
      </section>

      {/* FAQ — visible text mirrors the FAQPage JSON-LD above. */}
      <section className="mx-auto w-full max-w-3xl px-6 pb-24">
        <div className="mb-8 flex items-center gap-3">
          <h2 className="font-display text-2xl font-semibold tracking-tight text-ink">
            Frequently asked questions
          </h2>
          <div className="h-px flex-1 bg-border" />
        </div>
        <dl className="flex flex-col gap-6">
          {FAQ.map(({ q, a }) => (
            <div key={q} className="rounded-2xl border border-border bg-card p-6">
              <dt className="font-display text-[16px] font-semibold text-ink">{q}</dt>
              <dd className="mt-2 text-[14.5px] leading-relaxed text-ink-soft">{a}</dd>
            </div>
          ))}
        </dl>
      </section>

      {/* Closing CTA */}
      <section className="mx-auto w-full max-w-3xl px-6 pb-24 text-center">
        <h2 className="font-display text-3xl font-semibold tracking-tight text-ink">
          Master anything, one <span className="mark">week at a time</span>.
        </h2>
        <div className="mt-7 flex justify-center">
          <HeroCta />
        </div>
      </section>

      <footer className="border-t border-border/70">
        <div className="mx-auto flex w-full max-w-5xl flex-col items-center justify-between gap-3 px-6 py-8 text-[13px] text-ink-soft sm:flex-row">
          <span>
            {SITE_NAME} — a coach, not just a generator.
          </span>
          <nav className="flex items-center gap-5">
            <Link href="/study-guides" className="hover:text-ink">
              Study guides
            </Link>
            <Link href="/login" className="hover:text-ink">
              Sign in
            </Link>
          </nav>
        </div>
      </footer>
    </main>
  );
}
