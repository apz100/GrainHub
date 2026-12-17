import type { Metadata, Viewport } from "next";
import { Instrument_Sans, Instrument_Serif } from "next/font/google";
import SiteFooter from "./_components/site-footer";
import TopNav from "./_components/top-nav";
import PwaRegister from "./_components/pwa-register";
import InstallPrompt from "./_components/install-prompt";
import JsonLd from "./_components/json-ld";
import {
  OG_IMAGE,
  SITE_DESCRIPTION,
  SITE_NAME,
  SITE_URL,
  TWITTER_HANDLE,
  organizationJsonLd,
  pageJsonLd,
  websiteJsonLd,
} from "@/lib/seo";
import "./globals.css";

const sans = Instrument_Sans({ subsets: ["latin"], variable: "--font-sans" });
const serif = Instrument_Serif({ subsets: ["latin"], weight: "400", variable: "--font-serif" });

export const metadata: Metadata = {
  metadataBase: new URL(SITE_URL),
  title: {
    default: "GrainBids | Cash Grain Bids, Basis & Market Research",
    template: "%s | GrainBids",
  },
  description: SITE_DESCRIPTION,
  keywords: [
    "grain prices",
    "cash grain bids",
    "best grain bids",
    "grain basis",
    "corn bids",
    "soybean bids",
    "wheat bids",
    "Canada grain prices",
    "U.S. grain prices",
    "grain market report",
    "USDA research",
    "GrainTracker",
  ],
  authors: [{ name: SITE_NAME, url: SITE_URL }],
  creator: SITE_NAME,
  publisher: SITE_NAME,
  category: "agriculture",
  alternates: { canonical: "/" },
  robots: {
    index: true,
    follow: true,
    googleBot: {
      index: true,
      follow: true,
      "max-image-preview": "large",
      "max-snippet": -1,
      "max-video-preview": -1,
    },
  },
  openGraph: {
    type: "website",
    url: `${SITE_URL}/`,
    siteName: SITE_NAME,
    title: "GrainBids | Cash Grain Bids, Basis & Market Research",
    description: SITE_DESCRIPTION,
    locale: "en_CA",
    alternateLocale: ["en_US"],
    images: [OG_IMAGE],
  },
  twitter: {
    card: "summary_large_image",
    site: TWITTER_HANDLE,
    creator: TWITTER_HANDLE,
    title: "GrainBids | Cash Grain Bids, Basis & Market Research",
    description: SITE_DESCRIPTION,
    images: [OG_IMAGE.url],
  },
  verification: {
    ...(process.env.NEXT_PUBLIC_GOOGLE_SITE_VERIFICATION
      ? { google: process.env.NEXT_PUBLIC_GOOGLE_SITE_VERIFICATION }
      : {}),
    ...(process.env.NEXT_PUBLIC_BING_SITE_VERIFICATION
      ? { other: { "msvalidate.01": process.env.NEXT_PUBLIC_BING_SITE_VERIFICATION } }
      : {}),
  },
  applicationName: "GrainBids",
  appleWebApp: {
    capable: true,
    title: "GrainBids",
    statusBarStyle: "default",
  },
  icons: {
    icon: [
      { url: "/favicon.ico", sizes: "any" },
      { url: "/icons/icon-192.png", sizes: "192x192", type: "image/png" },
      { url: "/icons/icon-512.png", sizes: "512x512", type: "image/png" },
      { url: "/icons/icon.svg", type: "image/svg+xml" },
    ],
    apple: [{ url: "/icons/apple-touch-icon.png", sizes: "180x180", type: "image/png" }],
  },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
  themeColor: "#123524",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${sans.variable} ${serif.variable}`}>
      <body className="flex min-h-screen flex-col antialiased">
        <JsonLd
          data={{
            "@context": "https://schema.org",
            "@graph": [organizationJsonLd(), websiteJsonLd()],
          }}
        />
        <JsonLd data={pageJsonLd("/")} exactPath="/" />
        <TopNav />
        <div className="flex-1">{children}</div>
        <SiteFooter />
        <PwaRegister />
        <InstallPrompt />
      </body>
    </html>
  );
}
