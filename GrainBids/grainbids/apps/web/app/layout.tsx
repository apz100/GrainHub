import type { Metadata } from "next";
import { Instrument_Sans, Instrument_Serif } from "next/font/google";
import SiteFooter from "./_components/site-footer";
import TopNav from "./_components/top-nav";
import "./globals.css";

const sans = Instrument_Sans({ subsets: ["latin"], variable: "--font-sans" });
const serif = Instrument_Serif({ subsets: ["latin"], weight: "400", variable: "--font-serif" });

export const metadata: Metadata = {
  title: "GrainBids | North American Grain Prices, Futures & USDA Research",
  description:
    "Compare cash grain bids across North America, follow futures and basis, and read the free daily market report, USDA research articles, and GrainBids Daily podcast.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${sans.variable} ${serif.variable}`}>
      <body className="flex min-h-screen flex-col antialiased">
        <TopNav />
        <div className="flex-1">{children}</div>
        <SiteFooter />
      </body>
    </html>
  );
}
