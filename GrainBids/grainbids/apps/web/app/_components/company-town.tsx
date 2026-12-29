/**
 * Company on top, town underneath only slightly smaller — never
 * truncated with an ellipsis (Adam, 2026-12-28). Labels arrive as
 * "Company – Town"; split on the first separator so a town like
 * "Snobelen - Northern Locations" stays whole on its own line.
 */
export function splitCompanyTown(label: string): { company: string; town: string | null } {
  const idx = label.indexOf(" – ");
  if (idx < 0) return { company: label, town: null };
  return { company: label.slice(0, idx), town: label.slice(idx + 3) || null };
}

export default function CompanyTown({
  label,
  className = "",
  badge,
}: {
  label: string;
  className?: string;
  badge?: React.ReactNode;
}) {
  const { company, town } = splitCompanyTown(label);
  return (
    <span className={`block min-w-0 ${className}`}>
      <span className="block break-words font-semibold leading-snug text-field-900">
        {company}
        {badge}
      </span>
      {town ? (
        <span className="block break-words text-[0.92em] font-medium leading-snug text-field-900/70">
          {town}
        </span>
      ) : null}
    </span>
  );
}
