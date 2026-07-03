import { ImageResponse } from "next/og";
import { SITE_NAME } from "@/lib/site";

// Brand card for link shares (Reddit, Discord, X, iMessage). Marginalia
// style: warm paper, ink type, one amber highlighter mark.
export const alt =
  "Coachera — free AI study plan and study guide generator";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

export default function OgImage() {
  return new ImageResponse(
    (
      <div
        style={{
          width: "100%",
          height: "100%",
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          padding: 72,
          backgroundColor: "#faf7f1",
          color: "#211e1a",
          fontFamily: "sans-serif",
        }}
      >
        <div style={{ display: "flex", fontSize: 40, fontWeight: 700 }}>
          {SITE_NAME}
          <span style={{ color: "#e59b2e" }}>*</span>
        </div>

        <div style={{ display: "flex", flexDirection: "column" }}>
          <div style={{ fontSize: 76, fontWeight: 700, lineHeight: 1.08, letterSpacing: -2 }}>
            Master anything,
          </div>
          <div
            style={{
              display: "flex",
              alignItems: "center",
              fontSize: 76,
              fontWeight: 700,
              lineHeight: 1.08,
              letterSpacing: -2,
            }}
          >
            one
            <span
              style={{
                marginLeft: 20,
                backgroundImage:
                  "linear-gradient(180deg, rgba(229,155,46,0) 55%, rgba(229,155,46,0.5) 55%)",
              }}
            >
              week at a time
            </span>
            .
          </div>
        </div>

        <div style={{ display: "flex", fontSize: 30, color: "#5e574b" }}>
          Free AI study plans with real resources — plan · practice · progress
        </div>
      </div>
    ),
    { ...size }
  );
}
