import { ImageResponse } from "next/og";

export const alt =
  "GrainBids — cash grain bids, basis, grain flows, and market research for Canada and the U.S.";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

/** Branded social card (green/gold wordmark system), generated at build. */
export default function OpenGraphImage() {
  return new ImageResponse(
    (
      <div
        style={{
          width: "100%",
          height: "100%",
          display: "flex",
          flexDirection: "column",
          justifyContent: "center",
          padding: "72px 84px",
          background: "linear-gradient(135deg, #123524 0%, #1b4a31 58%, #0d2a1c 100%)",
          color: "#ffffff",
          fontFamily: "sans-serif",
        }}
      >
        <div style={{ display: "flex", alignItems: "baseline", fontSize: 118, fontWeight: 800, letterSpacing: -3 }}>
          <span>grain</span>
          <span style={{ color: "#f5c518" }}>bids</span>
        </div>
        <div style={{ marginTop: 28, fontSize: 44, lineHeight: 1.25, color: "#e7f0e9", maxWidth: 980 }}>
          Cash grain bids, basis, grain flows, and market research — Canada and the U.S. in one place.
        </div>
        <div style={{ marginTop: 44, fontSize: 30, fontWeight: 700, color: "#f5c518" }}>
          grainbids.com
        </div>
      </div>
    ),
    size
  );
}
