import type { Metadata, Viewport } from "next";
import { Instrument_Sans, Instrument_Serif } from "next/font/google";
import SiteFooter from "./_components/site-footer";
import TopNav from "./_components/top-nav";
import PwaRegister from "./_components/pwa-register";
import InstallPrompt from "./_components/install-prompt";
import { SHOW_FUTURES } from "@/lib/features";
import "./globals.css";

const sans = Instrument_Sans({ subsets: ["latin"], variable: "--font-sans" });
const serif = Instrument_Serif({ subsets: ["latin"], weight: "400", variable: "--font-serif" });

export const metadata: Metadata = {
  title: SHOW_FUTURES
    ? "GrainBids | North American Grain Prices, Futures & USDA Research"
    : "GrainBids | North American Grain Prices & USDA Research",
  description:
    SHOW_FUTURES
      ? "Compare cash grain bids across North America, follow futures and basis, and read the free daily market report, USDA research articles, and GrainBids Daily podcast."
      : "Compare cash grain bids and basis across North America, and read the free daily market report, USDA research articles, and GrainBids Daily podcast.",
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
        <TopNav />
        <div className="flex-1">{children}</div>
        <SiteFooter />
        <PwaRegister />
        <InstallPrompt />
      </body>
    </html>
  );
}
