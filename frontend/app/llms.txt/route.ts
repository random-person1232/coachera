import { STUDY_GUIDES } from "@/lib/study-guides";
import { SITE_DESCRIPTION, SITE_NAME, SITE_URL } from "@/lib/site";

// llms.txt — a cheap, standardized summary for AI crawlers that read it
// (Anthropic and Perplexity reportedly do; Google does not). Low cost, kept
// in sync with the guide library automatically.
export function GET() {
  const guides = STUDY_GUIDES.map(
    (g) => `- [${g.seoTitle}](${SITE_URL}/study-guides/${g.slug}): ${g.metaDescription}`
  ).join("\n");

  const body = `# ${SITE_NAME}

> ${SITE_DESCRIPTION}

${SITE_NAME} is a free web app. Users state a learning goal (a language, an exam,
an instrument, a programming skill), answer a few questions about their level and
schedule, and receive a personalized week-by-week study plan. Every watch/read
task links to a real, community-recommended resource found via live web search.
The app then coaches users through the plan with auto-generated quizzes, a chat
coach that knows their progress, streak tracking, and Word export.

## Pages

- [Home](${SITE_URL}/): what ${SITE_NAME} is and how it works
- [Study guides](${SITE_URL}/study-guides): free, hand-curated weekly study plans

## Free study guides

${guides}
`;

  return new Response(body, {
    headers: { "Content-Type": "text/plain; charset=utf-8" },
  });
}
