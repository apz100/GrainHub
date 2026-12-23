import type { MetadataRoute } from "next";

// Installable PWA manifest (served at /manifest.webmanifest by Next.js).
// Colours match the live colour system: field green #123524, paper #f4f6f4,
// wheat gold #f5c518.
export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "GrainBids — Grain Prices & Market Research",
    short_name: "GrainBids",
    description:
      "Cash grain bids, futures, the daily market report, and USDA research for North American farmers and merchandisers.",
    id: "/",
    start_url: "/",
    scope: "/",
    display: "standalone",
    orientation: "portrait",
    background_color: "#f4f6f4",
    theme_color: "#123524",
    categories: ["business", "finance", "news"],
    icons: [
      {
        src: "/icons/icon-192.png",
        sizes: "192x192",
        type: "image/png",
        purpose: "any",
      },
      {
        src: "/icons/icon-512.png",
        sizes: "512x512",
        type: "image/png",
        purpose: "any",
      },
      {
        src: "/icons/icon-maskable-512.png",
        sizes: "512x512",
        type: "image/png",
        purpose: "maskable",
      },
      {
        src: "/icons/icon.svg",
        sizes: "any",
        type: "image/svg+xml",
        purpose: "any",
      },
    ],
  };
}
