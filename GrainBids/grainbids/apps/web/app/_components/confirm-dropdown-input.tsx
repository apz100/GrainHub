"use client";

// Shared address/town/company confirm dropdown (Adam 2026-12-28:
// "dropdown everywhere"). Every search/location input uses this so
// typing always offers places to tap/confirm instead of forcing a
// blind submit — same behaviour first built on Best bids.
//
// - Mapped towns appear instantly (placeSuggestions).
// - Geocoder address/place hits are debounced in (Nominatim, free).
// - extraSuggestions (companies, regions, facet values…) are
//   filtered by the typed text and shown above places.
// Tapping a place calls onPickPlace (default: fill the box with its
// label); tapping an extra calls onPickExtra (default: fill box).

import { useEffect, useId, useMemo, useRef, useState, type ReactNode } from "react";
import {
  originCandidates,
  placeSuggestions,
  type OriginCandidate,
} from "../best-bids/best-bids-search";

export type ExtraSuggestion = { label: string; detail?: string; icon?: string };

type Item =
  | { kind: "extra"; label: string; detail?: string; icon?: string }
  | { kind: "place"; candidate: OriginCandidate };

export default function ConfirmDropdownInput({
  value,
  onChange,
  placeholder,
  className,
  id,
  name,
  ariaLabel,
  autoComplete = "off",
  places = true,
  remote = true,
  extraSuggestions,
  extraLimit = 4,
  onPickPlace,
  onPickExtra,
  trailing,
}: {
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  className?: string;
  id?: string;
  name?: string;
  ariaLabel?: string;
  autoComplete?: string;
  /** Include mapped-town + geocoder place suggestions. */
  places?: boolean;
  /** Include debounced geocoder address suggestions. */
  remote?: boolean;
  extraSuggestions?: ExtraSuggestion[];
  extraLimit?: number;
  onPickPlace?: (candidate: OriginCandidate) => void;
  onPickExtra?: (label: string) => void;
  trailing?: ReactNode;
}) {
  const uid = useId().replace(/[^a-zA-Z0-9]/g, "");
  const listboxId = `confirm-dropdown-${uid}`;
  const [placeItems, setPlaceItems] = useState<OriginCandidate[]>([]);
  const [open, setOpen] = useState(false);
  const [highlight, setHighlight] = useState(-1);
  const confirmed = useRef("");
  const rootRef = useRef<HTMLSpanElement>(null);
  // Set when the user dismisses (outside tap / scroll / Esc / pick):
  // suggestion effects must not reopen until the text changes.
  const dismissed = useRef(false);
  const close = () => { dismissed.current = true; setOpen(false); setHighlight(-1); };

  useEffect(() => {
    if (!open) return;
    const onPointer = (e: PointerEvent) => {
      if (!rootRef.current?.contains(e.target as Node)) close();
    };
    const onScroll = (e: Event) => {
      if (!rootRef.current?.contains(e.target as Node)) close();
    };
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") close(); };
    document.addEventListener("pointerdown", onPointer, true);
    document.addEventListener("scroll", onScroll, true);
    document.addEventListener("keydown", onKey, true);
    return () => {
      document.removeEventListener("pointerdown", onPointer, true);
      document.removeEventListener("scroll", onScroll, true);
      document.removeEventListener("keydown", onKey, true);
    };
  }, [open]);

  const extras = useMemo<Item[]>(() => {
    const q = value.trim().toLowerCase();
    if (!extraSuggestions || q.length < 2 || value === confirmed.current) return [];
    return extraSuggestions
      .filter((s) => s.label.toLowerCase().includes(q) && s.label.toLowerCase() !== q)
      .sort(
        (a, b) =>
          Number(b.label.toLowerCase().startsWith(q)) -
            Number(a.label.toLowerCase().startsWith(q)) ||
          a.label.localeCompare(b.label)
      )
      .slice(0, extraLimit)
      .map((s) => ({ kind: "extra" as const, ...s }));
  }, [extraSuggestions, extraLimit, value]);

  const items = useMemo<Item[]>(
    () => [
      ...extras,
      ...placeItems.map((candidate) => ({ kind: "place" as const, candidate })),
    ],
    [extras, placeItems]
  );

  // Live place suggestions: mapped towns instantly, geocoder
  // addresses debounced. Skipped right after a tap-confirm.
  useEffect(() => {
    const q = value.trim();
    if (!places || q.length < 2 || value === confirmed.current) {
      setPlaceItems([]);
      return;
    }
    const local = placeSuggestions(q);
    setPlaceItems(local);
    if (!dismissed.current) setOpen(true);
    setHighlight(-1);
    if (!remote || q.length < 3) return;
    const ctrl = new AbortController();
    const timer = setTimeout(() => {
      fetch(
        `https://nominatim.openstreetmap.org/search?format=json&limit=5&addressdetails=1&countrycodes=ca,us&q=${encodeURIComponent(q)}`,
        { headers: { Accept: "application/json" }, signal: ctrl.signal }
      )
        .then((res) => (res.ok ? res.json() : []))
        .then((hits: Array<{ lat: string; lon: string; display_name: string }>) => {
          const remoteHits = originCandidates(hits, q).map((c) => ({
            ...c,
            detail: "Address / place — tap to confirm",
          }));
          const merged = [...local];
          for (const c of remoteHits) {
            const dup = merged.some(
              (m) => Math.abs(m.lat - c.lat) < 0.05 && Math.abs(m.lng - c.lng) < 0.05
            );
            if (!dup) merged.push(c);
          }
          setPlaceItems(merged.slice(0, 6));
          if (!dismissed.current) setOpen(true);
        })
        .catch(() => {
          /* local suggestions still stand */
        });
    }, 350);
    return () => {
      clearTimeout(timer);
      ctrl.abort();
    };
  }, [value, places, remote]);

  useEffect(() => {
    if (extras.length > 0 && !dismissed.current) setOpen(true);
  }, [extras.length]);

  function pick(item: Item) {
    close();
    setHighlight(-1);
    setPlaceItems([]);
    if (item.kind === "place") {
      confirmed.current = item.candidate.label;
      if (onPickPlace) onPickPlace(item.candidate);
      else onChange(item.candidate.label);
    } else {
      confirmed.current = item.label;
      if (onPickExtra) onPickExtra(item.label);
      else onChange(item.label);
    }
  }

  return (
    <span
      ref={rootRef}
      className="relative block"
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget as Node)) close();
      }}
    >
      <input
        id={id}
        name={name}
        value={value}
        autoComplete={autoComplete}
        aria-label={ariaLabel}
        role="combobox"
        aria-expanded={open && items.length > 0}
        aria-controls={listboxId}
        aria-activedescendant={highlight >= 0 ? `${listboxId}-${highlight}` : undefined}
        onChange={(e) => {
          confirmed.current = "";
          dismissed.current = false;
          onChange(e.target.value);
        }}
        onFocus={() => {
          dismissed.current = false;
          if (items.length) setOpen(true);
        }}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown" && items.length) {
            e.preventDefault();
            setOpen(true);
            setHighlight((h) => Math.min(h + 1, items.length - 1));
          } else if (e.key === "ArrowUp" && items.length) {
            e.preventDefault();
            setHighlight((h) => Math.max(h - 1, 0));
          } else if (e.key === "Enter" && open && highlight >= 0 && items[highlight]) {
            e.preventDefault();
            pick(items[highlight]);
          } else if (e.key === "Escape") {
            close();
          }
        }}
        placeholder={placeholder}
        className={className}
      />
      {trailing}
      {open && items.length > 0 ? (
        <ul
          id={listboxId}
          role="listbox"
          aria-label="Confirm your search"
          className="absolute inset-x-0 top-full z-40 mt-1 overflow-hidden rounded-lg border border-field-900/20 bg-cream text-left shadow-card"
        >
          {items.map((item, i) => {
            const label = item.kind === "place" ? item.candidate.label : item.label;
            const detail = item.kind === "place" ? item.candidate.detail : item.detail;
            const icon = item.kind === "place" ? "📍" : item.icon ?? "🏢";
            return (
              <li
                key={`${item.kind}-${label}-${i}`}
                role="option"
                aria-selected={i === highlight}
                id={`${listboxId}-${i}`}
              >
                <button
                  type="button"
                  onPointerDown={(e) => { e.preventDefault(); pick(item); }}
                  onMouseEnter={() => setHighlight(i)}
                  className={`block min-h-[2.75rem] w-full px-3 py-2.5 text-left ${
                    i === highlight ? "bg-field-50" : "bg-cream"
                  }`}
                >
                  <span className="block text-sm font-semibold text-field-900">
                    {icon} {label}
                  </span>
                  {detail ? (
                    <span className="block text-xs text-field-900/55">{detail}</span>
                  ) : null}
                </button>
              </li>
            );
          })}
        </ul>
      ) : null}
    </span>
  );
}
