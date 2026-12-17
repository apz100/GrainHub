import type { Metadata } from "next";

import JsonLd from "../../_components/json-ld";
import { pageJsonLd, pageMetadata } from "../../../lib/seo";

export const metadata: Metadata = pageMetadata("/prototypes/price-finder");

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <>
      <JsonLd data={pageJsonLd("/prototypes/price-finder")} exactPath="/prototypes/price-finder" />
      {children}
    </>
  );
}
