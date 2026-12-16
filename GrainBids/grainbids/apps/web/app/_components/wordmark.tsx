/**
 * GrainBids wordmark (approved Dec 15, 2026).
 *
 * Lowercase bold "grainbids": "grain" white, "bids" gold.
 * The i in "grain" is dotted with a gold grain kernel;
 * the i in "bids" is dotted with a gold rising chart arrow.
 *
 * Built from styled text + inline SVG dots so it stays crisp at
 * any size. The letters use dotless ı (U+0131) so the custom
 * dots sit where the font's own dots would.
 */

function KernelDot() {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 24 24"
      className="absolute left-1/2 top-[0.02em] h-[0.34em] w-[0.34em] -translate-x-1/2"
    >
      {/* Gold grain kernel: tilted teardrop with a center crease. */}
      <path
        d="M12 1.5c4.6 3.4 7 8 7 12.6 0 4.7-3.1 8.4-7 8.4s-7-3.7-7-8.4C5 9.5 7.4 4.9 12 1.5Z"
        fill="#f5c518"
        transform="rotate(18 12 12)"
      />
      <path
        d="M12 4.5c-1.8 4.6-1.8 10.4 0 15.5"
        fill="none"
        stroke="#123524"
        strokeWidth="1.9"
        strokeLinecap="round"
        transform="rotate(18 12 12)"
      />
    </svg>
  );
}

function ArrowDot() {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 24 24"
      className="absolute left-1/2 top-0 h-[0.40em] w-[0.48em] -translate-x-1/2"
      fill="none"
      stroke="#f5c518"
      strokeWidth="3.4"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      {/* Rising chart tick with arrowhead. */}
      <path d="M2.5 20 9 12.5l4 3.5L20.5 5" />
      <path d="M14.5 4.5h6v6" />
    </svg>
  );
}

function DottedI({ dot }: { dot: "kernel" | "arrow" }) {
  return (
    <span className="relative inline-block">
      {"\u0131"}
      {dot === "kernel" ? <KernelDot /> : <ArrowDot />}
    </span>
  );
}

export default function Wordmark({ className = "" }: { className?: string }) {
  return (
    <span
      role="img"
      aria-label="grainbids"
      className={`inline-flex select-none items-baseline font-sans font-extrabold lowercase leading-none tracking-tight ${className}`}
    >
      <span aria-hidden="true" className="text-white">
        gra
        <DottedI dot="kernel" />n
      </span>
      <span aria-hidden="true" className="text-wheat">
        b
        <DottedI dot="arrow" />
        ds
      </span>
    </span>
  );
}
