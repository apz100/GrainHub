export const BIDSPRO = {
  name: "BidsPro",
  monthlyCad: "$29.99 CAD",
  monthlyUsd: "$19.99 USD",
  annualCad: "$249.99 CAD",
  foundingTrialDays: 30,
  benefits: [
    "Search cash bids by location and haul radius",
    "Save searches, watchlists, and price alerts",
    "Track basis movements and delivery months",
    "Read the research and analysis behind the market",
  ],
} as const;

export function bundleDisplayName(bundle: string | null | undefined): string {
  if (!bundle) return "Free";
  if (bundle === "grower") return BIDSPRO.name;
  return bundle.charAt(0).toUpperCase() + bundle.slice(1);
}

export function siloDisplayName(silo: string): string {
  const labels: Record<string, string> = {
    pro: "Cash bids, basis, watchlists, and alerts",
    research: "Research, analysis, and the Daily Briefing",
    advisor: "Advisor",
    ops: "Elevator operations",
  };
  return labels[silo] ?? silo;
}
