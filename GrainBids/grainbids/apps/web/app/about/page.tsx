import Link from "next/link";

export const metadata = {
  title: "About GrainBids",
  description:
    "GrainBids compares cash grain bids from public boards across the U.S. and Canada, with free daily market reports and USDA research in plain language.",
};

export default function AboutPage() {
  return (
    <main className="mx-auto w-full max-w-7xl px-4 sm:px-6">
      <section aria-labelledby="about-heading" className="gb-band mt-10 sm:mt-12">
        <p className="gb-eyebrow">About GrainBids</p>
        <h1
          id="about-heading"
          className="mt-2 max-w-2xl font-serif text-2xl tracking-tight sm:text-4xl"
        >
          Built in Ontario, independent of every elevator.
        </h1>
        <p className="mt-3 max-w-2xl text-sm leading-6 text-ink/70 sm:text-base">
          GrainBids was built because comparing bids meant checking buyer websites
          one by one and reading USDA reports written for analysts. It does not buy
          grain, broker sales, or take commissions — every buyer is shown by the
          same price sort, and every number carries its source and date. Market
          information only, never marketing advice.
        </p>
        <p className="mt-3 max-w-2xl text-sm leading-6 text-ink/70 sm:text-base">
          Cash bids and basis come from public buyer boards across the United
          States and Canada, labelled in CAD or USD and never converted raw.
          Futures references are prior-day settlements with their trade date.
          The daily market report and USDA research pages are free.
        </p>
        <div className="mt-5 flex flex-col gap-3 sm:flex-row">
          <Link href="/best-bids" className="gb-btn-primary">
            Compare best bids
          </Link>
          <Link href="/research/daily" className="gb-btn-secondary">
            Get the free daily report
          </Link>
          <Link href="/pricing" className="gb-btn-secondary">
            See pricing
          </Link>
        </div>
      </section>
    </main>
  );
}
