import type { Metadata } from "next";

import JsonLd from "../_components/json-ld";
import { pageJsonLd, pageMetadata } from "../../lib/seo";

export const metadata: Metadata = pageMetadata("/more-than-bids");

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <>
      <JsonLd data={pageJsonLd("/more-than-bids")} exactPath="/more-than-bids" />
      {children}
    </>
  );
}
