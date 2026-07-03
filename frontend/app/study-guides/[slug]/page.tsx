import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { ArrowRight } from "lucide-react";
import { Logo } from "@/components/logo";
import { JsonLd } from "@/components/json-ld";
import { HeaderCta, HeroCta } from "@/components/landing-cta";
import { GuideTracker } from "@/components/guide-tracker";
import { getGuide, STUDY_GUIDES } from "@/lib/study-guides";
import { SITE_NAME, SITE_URL } from "@/lib/site";

// Fully static: every guide is prerendered at build time.
export function generateStaticParams() {
  return STUDY_GUIDES.map((g) => ({ slug: g.slug }));
}

export const dynamicParams = false;

type Props = { params: Promise<{ slug: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { slug } = await params;
  const guide = getGuide(slug);
  if (!guide) return {};
  return {
    title: guide.seoTitle,
    description: guide.metaDescription,
    alternates: { canonical: `/study-guides/${guide.slug}` },
    openGraph: {
      title: guide.seoTitle,
      description: guide.metaDescription,
      type: "article",
      modifiedTime: guide.updated,
    },
  };
}

export default async function StudyGuidePage({ params }: Props) {
  const { slug } = await params;
  const guide = getGuide(slug);
  if (!guide) notFound();

  const url = `${SITE_URL}/study-guides/${guide.slug}`;

  return (
    <main className="paper-texture flex min-h-screen flex-col">
      <JsonLd
        data={{
          "@context": "https://schema.org",
          "@graph": [
            {
              "@type": "Article",
              headline: guide.heading,
              description: guide.metaDescription,
              url,
              dateModified: guide.updated,
              author: { "@id": `${SITE_URL}/#organization` },
              publisher: { "@id": `${SITE_URL}/#organization` },
            },
            {
              "@type": "BreadcrumbList",
              itemListElement: [
                { "@type": "ListItem", position: 1, name: "Home", item: SITE_URL },
                { "@type": "ListItem", position: 2, name: "Study guides", item: `${SITE_URL}/study-guides` },
                { "@type": "ListItem", position: 3, name: guide.topic, item: url },
              ],
            },
            {
              "@type": "FAQPage",
              mainEntity: guide.faq.map(({ q, a }) => ({
                "@type": "Question",
                name: q,
                acceptedAnswer: { "@type": "Answer", text: a },
              })),
            },
          ],
        }}
      />

      <header className="anim-rise anim-d1 mx-auto flex w-full max-w-4xl items-center justify-between px-6 py-7">
        <Logo href="/" />
        <nav className="flex items-center gap-2">
          <Link
            href="/study-guides"
            className="rounded-full px-3.5 py-2 text-[13.5px] font-medium text-ink-soft transition-colors hover:text-ink"
          >
            All guides
          </Link>
          <HeaderCta />
        </nav>
      </header>

      <article className="mx-auto w-full max-w-3xl flex-1 px-6 pb-24">
        <nav aria-label="Breadcrumb" className="anim-rise anim-d1 pt-4 text-[12.5px] text-ink-soft">
          <Link href="/" className="hover:text-ink">Home</Link>
          <span className="mx-1.5">/</span>
          <Link href="/study-guides" className="hover:text-ink">Study guides</Link>
          <span className="mx-1.5">/</span>
          <span className="text-ink">{guide.topic}</span>
        </nav>

        <h1 className="anim-rise anim-d2 font-display mt-6 text-balance text-4xl font-semibold leading-[1.08] tracking-tight text-ink">
          {guide.heading}
        </h1>

        <p className="anim-rise anim-d3 mt-4 font-mono text-[12px] uppercase tracking-[0.16em] text-ink-soft">
          {guide.weeks.length} weeks · {guide.hoursPerWeek} · {guide.level} ·
          updated {guide.updated}
        </p>

        <div className="anim-rise anim-d4 mt-6 flex flex-col gap-4">
          {guide.summary.map((p) => (
            <p key={p.slice(0, 40)} className="text-[16px] leading-relaxed text-ink-soft">
              {p}
            </p>
          ))}
        </div>

        {/* Core resources */}
        <section className="anim-rise anim-d5 mt-10">
          <h2 className="font-display text-xl font-semibold tracking-tight text-ink">
            Core resources
          </h2>
          <ul className="mt-4 flex flex-col gap-3">
            {guide.resources.map((r) => (
              <li key={r.name} className="rounded-2xl border border-border bg-card p-5">
                <a
                  href={r.url}
                  rel="noopener"
                  target="_blank"
                  className="font-medium text-mark-deep underline-offset-4 hover:underline"
                >
                  {r.name}
                </a>
                <p className="mt-1 text-[14px] leading-relaxed text-ink-soft">{r.why}</p>
              </li>
            ))}
          </ul>
        </section>

        {/* The weekly plan — interactive: check tasks off, earn the mark,
            and get nudged to save progress once you're invested. */}
        <GuideTracker slug={guide.slug} weeks={guide.weeks} />

        {/* Personalization CTA */}
        <section className="mt-12 rounded-3xl border border-border bg-card p-8 text-center">
          <h2 className="font-display text-2xl font-semibold tracking-tight text-ink">
            Make this plan <span className="mark">yours</span>.
          </h2>
          <p className="mx-auto mt-2 max-w-md text-[14.5px] leading-relaxed text-ink-soft">
            {SITE_NAME} regenerates this guide around your level, your deadline,
            and the hours you really have — then quizzes you and tracks your
            progress week by week. Free.
          </p>
          <div className="mt-6 flex justify-center">
            <HeroCta />
          </div>
        </section>

        {/* FAQ */}
        <section className="mt-12">
          <h2 className="font-display text-xl font-semibold tracking-tight text-ink">
            Frequently asked questions
          </h2>
          <dl className="mt-5 flex flex-col gap-4">
            {guide.faq.map(({ q, a }) => (
              <div key={q} className="rounded-2xl border border-border bg-card p-5">
                <dt className="font-display text-[15.5px] font-semibold text-ink">{q}</dt>
                <dd className="mt-1.5 text-[14px] leading-relaxed text-ink-soft">{a}</dd>
              </div>
            ))}
          </dl>
        </section>

        {/* Cross-links keep crawlers (and readers) moving through the library. */}
        <section className="mt-12">
          <h2 className="font-display text-xl font-semibold tracking-tight text-ink">
            More free study guides
          </h2>
          <ul className="mt-4 flex flex-wrap gap-2.5">
            {STUDY_GUIDES.filter((g) => g.slug !== guide.slug).map((g) => (
              <li key={g.slug}>
                <Link
                  href={`/study-guides/${g.slug}`}
                  className="inline-flex items-center gap-1.5 rounded-full border border-border bg-card px-4 py-2 text-[13.5px] text-ink-soft transition-colors hover:border-mark/45 hover:text-ink"
                >
                  {g.topic}
                  <ArrowRight className="size-3.5" />
                </Link>
              </li>
            ))}
          </ul>
        </section>
      </article>

      <footer className="border-t border-border/70">
        <div className="mx-auto flex w-full max-w-4xl items-center justify-between px-6 py-8 text-[13px] text-ink-soft">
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
