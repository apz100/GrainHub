"use client";

// Menu popout that actually disappears (Adam 2026-12-28): native
// <details> stays open on outside tap / scroll / same-page link.
// Close on outside pointerdown, page scroll (not menu's own),
// Esc, and any link tap inside.
import { useEffect, useRef, type ReactNode } from "react";

export default function NavMenu({
  className,
  summary,
  summaryClassName,
  summaryLabel,
  children,
}: {
  className?: string;
  summary: ReactNode;
  summaryClassName?: string;
  summaryLabel?: string;
  children: ReactNode;
}) {
  const ref = useRef<HTMLDetailsElement>(null);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const close = () => { el.open = false; };
    const onPointer = (e: PointerEvent) => {
      if (el.open && !el.contains(e.target as Node)) close();
    };
    const onScroll = (e: Event) => {
      if (el.open && !el.contains(e.target as Node)) close();
    };
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") close(); };
    const onClick = (e: MouseEvent) => {
      if ((e.target as HTMLElement).closest("a")) close();
    };
    document.addEventListener("pointerdown", onPointer, true);
    document.addEventListener("scroll", onScroll, true);
    document.addEventListener("keydown", onKey, true);
    el.addEventListener("click", onClick);
    return () => {
      document.removeEventListener("pointerdown", onPointer, true);
      document.removeEventListener("scroll", onScroll, true);
      document.removeEventListener("keydown", onKey, true);
      el.removeEventListener("click", onClick);
    };
  }, []);

  return (
    <details ref={ref} className={className}>
      <summary aria-label={summaryLabel} className={summaryClassName}>
        {summary}
      </summary>
      {children}
    </details>
  );
}
