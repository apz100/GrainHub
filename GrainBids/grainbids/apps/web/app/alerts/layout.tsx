import type { Metadata } from "next";

import JsonLd from "../_components/json-ld";
import { pageJsonLd, pageMetadata } from "../../lib/seo";

export const metadata: Metadata = pageMetadata("/alerts");

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <>
      <JsonLd data={pageJsonLd("/alerts")} exactPath="/alerts" />
      {children}
    </>
  );
}
