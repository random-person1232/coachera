// Single source of truth for the public-facing identity of the site.
// NEXT_PUBLIC_SITE_URL must be set to the real public origin at build time
// (see docker-compose.yml) — sitemap, OG tags, and JSON-LD all derive from it.
export const SITE_URL = (
  process.env.NEXT_PUBLIC_SITE_URL ?? "https://coachera.app"
).replace(/\/$/, "");

export const SITE_NAME = "Coachera";

export const SITE_TITLE =
  "Coachera — Free AI Study Plan & Study Guide Generator";

export const SITE_DESCRIPTION =
  "Coachera turns any learning goal into a personalized, week-by-week study plan with real, community-recommended resources — then coaches you through it with quizzes, chat, and progress tracking. Free to use.";
