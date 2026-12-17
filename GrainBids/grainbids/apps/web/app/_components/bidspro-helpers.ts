export type BidPreviewRow = {
  id: string;
  captured_at: string | null;
  location: string | null;
  source_name: string | null;
  commodity_name: string | null;
  delivery_label: string | null;
  futures_month: string | null;
  basis: number | null;
  cash_price_bu: number | null;
  currency?: string | null;
};

export function companyTown(row: Pick<BidPreviewRow, "source_name" | "location">): string {
  const company = row.source_name?.trim();
  const town = row.location?.trim();
  if (company && town && company.toLowerCase() !== town.toLowerCase()) return `${company} – ${town}`;
  return company || town || "Bid";
}

export function signedBasis(value: number | null | undefined): string {
  if (value == null || Number.isNaN(value)) return "Basis —";
  return `${value >= 0 ? "+" : "−"}$${Math.abs(value).toFixed(2)} basis`;
}

