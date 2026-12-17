import type { Metadata } from "next";

import JsonLd from "../../_components/json-ld";
import { pageJsonLd, pageMetadata } from "../../../lib/seo";

export const metadata: Metadata = pageMetadata("/research/rail-flows");

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <>
      <JsonLd data={pageJsonLd("/research/rail-flows")} exactPath="/research/rail-flows" />
      {children}
    </>
  );
}
