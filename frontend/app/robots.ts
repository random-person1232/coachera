import type { MetadataRoute } from "next";
import { SITE_URL } from "@/lib/site";

// One permissive rule for everyone — including AI crawlers (GPTBot, ClaudeBot,
// PerplexityBot, Bingbot). AI-search visibility depends on these bots being
// able to read the public pages; only the auth-gated app is off-limits.
export default function robots(): MetadataRoute.Robots {
  return {
    rules: [
      {
        userAgent: "*",
        allow: "/",
        disallow: ["/dashboard", "/plan/", "/api/", "/uploads/"],
      },
    ],
    sitemap: `${SITE_URL}/sitemap.xml`,
  };
}
