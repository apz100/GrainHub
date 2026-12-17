import MoreThanBids from "../_components/more-than-bids";

export const metadata = {
  title: "More than bids — GrainBids",
  description:
    "Prices, GrainTracker flows, reports, and positioning data on GrainBids: basis movers, regional averages, vessel and rail flows, CGC stocks, WASDE, export sales, COT positioning, and more — free.",
};

export default function MoreThanBidsPage() {
  return (
    <main className="mx-auto w-full max-w-7xl px-4 pb-16 sm:px-6">
      <MoreThanBids />
    </main>
  );
}
