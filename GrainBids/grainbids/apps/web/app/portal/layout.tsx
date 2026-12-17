import type { Metadata } from "next";

import JsonLd from "../_components/json-ld";
import { pageJsonLd, pageMetadata } from "../../lib/seo";

export const metadata: Metadata = pageMetadata("/portal");

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <>
      <JsonLd data={pageJsonLd("/portal")} exactPath="/portal" />
      {children}
    </>
  );
}
