import type { Metadata } from "next";
import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { Logo } from "@/components/logo";
import { JsonLd } from "@/components/json-ld";
import { HeaderCta, HeroCta } from "@/components/landing-cta";
import { STUDY_GUIDES } from "@/lib/study-guides";
import { SITE_NAME, SITE_URL } from "@/lib/site";

export const metadata: Metadata = {
  title: "Free Study Guides & Weekly Study Plans",
  description:
    "Hand-curated, free study guides with week-by-week plans and real resources: Python, guitar, Spanish, SQL, IELTS, watercolor, and more. Follow one as-is or generate a personalized version.",
  alternates: { canonical: "/study-guides" },
};

export default function StudyGuidesIndex() {
  return (
    <main className="paper-texture flex min-h-screen flex-col">
      <JsonLd
        data={{
          "@context": "https://schema.org",
          "@type": "CollectionPage",
          name: "Free study guides and weekly study plans",
          url: `${SITE_URL}/study-guides`,
          isPartOf: { "@id": `${SITE_URL}/#website` },
          hasPart: STUDY_GUIDES.map((g) => ({
            "@type": "Article",
            headline: g.heading,
            url: `${SITE_URL}/study-guides/${g.slug}`,
            dateModified: g.updated,
          })),
        }}
      />

      <header className="anim-rise anim-d1 mx-auto flex w-full max-w-5xl items-center justify-between px-6 py-7">
        <Logo href="/" />
        <nav className="flex items-center gap-2">
          <HeaderCta />
        </nav>
      </header>

      <section className="mx-auto w-full max-w-5xl flex-1 px-6 pb-24">
        <div className="max-w-2xl pt-8">
          <h1 className="anim-rise anim-d2 font-display text-balance text-4xl font-semibold leading-[1.07] tracking-tight text-ink sm:text-5xl">
            Free study guides, <span className="mark">week by week</span>.
          </h1>
          <p className="anim-rise anim-d3 mt-5 text-[16px] leading-relaxed text-ink-soft">
            Each guide below is a complete weekly study plan with real,
            community-recommended resources — written and reviewed by hand.
            Follow one exactly as it is, or let {SITE_NAME} generate a version
            personalized to your level, deadline, and weekly hours.
          </p>
        </div>

        <div className="anim-rise anim-d4 mt-12 grid gap-4 sm:grid-cols-2">
          {STUDY_GUIDES.map((g) => (
            <Link
              key={g.slug}
              href={`/study-guides/${g.slug}`}
              className="group rounded-2xl border border-border bg-card p-6 transition-shadow hover:shadow-[0_6px_20px_rgba(60,50,30,0.07)]"
            >
              <p className="font-mono text-[11px] uppercase tracking-[0.18em] text-ink-soft">
                {g.weeks.length} weeks · {g.hoursPerWeek} · {g.level}
              </p>
              <h2 className="font-display mt-2 text-lg font-semibold leading-snug text-ink">
                {g.heading}
              </h2>
              <p className="mt-2 line-clamp-2 text-[14px] leading-relaxed text-ink-soft">
                {g.summary[0]}
              </p>
              <span className="mt-4 inline-flex items-center gap-1 text-[13.5px] font-medium text-mark-deep">
                Read the guide
                <ArrowRight className="size-3.5 transition-transform group-hover:translate-x-0.5" />
              </span>
            </Link>
          ))}
        </div>

        <div className="mt-16 rounded-3xl border border-border bg-card p-8 text-center sm:p-10">
          <h2 className="font-display text-2xl font-semibold tracking-tight text-ink">
            Studying something else?
          </h2>
          <p className="mx-auto mt-2 max-w-xl text-[15px] leading-relaxed text-ink-soft">
            These guides are examples. {SITE_NAME} builds the same kind of plan
            for any goal — sized to your schedule, with resources found by live
            web search.
          </p>
          <div className="mt-6 flex justify-center">
            <HeroCta />
          </div>
        </div>
      </section>

      <footer className="border-t border-border/70">
        <div className="mx-auto flex w-full max-w-5xl items-center justify-between px-6 py-8 text-[13px] text-ink-soft">
          <Link href="/" className="hover:text-ink">
            {SITE_NAME}
          </Link>
          <Link href="/login" className="hover:text-ink">
            Sign in
          </Link>
        </div>
      </footer>
    </main>
  );
}
