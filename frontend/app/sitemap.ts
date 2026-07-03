import type { MetadataRoute } from "next";
import { STUDY_GUIDES } from "@/lib/study-guides";
import { SITE_URL } from "@/lib/site";

// Only public, indexable routes belong here. The app itself (/dashboard,
// /plan/*) is auth-gated and disallowed in robots.ts.
export default function sitemap(): MetadataRoute.Sitemap {
  const guides = STUDY_GUIDES.map((g) => ({
    url: `${SITE_URL}/study-guides/${g.slug}`,
    lastModified: g.updated,
    changeFrequency: "monthly" as const,
    priority: 0.8,
  }));

  return [
    {
      url: SITE_URL,
      changeFrequency: "weekly",
      priority: 1,
    },
    {
      url: `${SITE_URL}/study-guides`,
      changeFrequency: "weekly",
      priority: 0.9,
    },
    ...guides,
  ];
}
