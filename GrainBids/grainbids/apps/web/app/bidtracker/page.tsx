import HistoryPage from "../history/page";

export const metadata = {
  title: "BidTracker — historical cash bids and basis — GrainBids",
  description:
    "BidTracker: historical Company – Town cash prices and basis, trends, and seasonal patterns, separately in CAD and USD.",
};

export default function BidTrackerPage({
  searchParams,
}: {
  searchParams?: { commodity?: string; currency?: string; days?: string };
}) {
  return <HistoryPage searchParams={searchParams} />;
}
