"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import CompanyTown from "@/app/_components/company-town";
import { API_BASE, buildApiHeaders } from "@/lib/api";
import {
  parseSavedLocations,
  parseWatchlist,
  SAVED_LOCATIONS_KEY,
  WATCHLIST_KEY,
  type SavedLocation,
  type WatchItem,
} from "@/lib/saved-places";

type AlertRule = {
  id: string;
  rule_type: string;
  comparison_operator: string;
  threshold_value: number;
  location: string | null;
  is_active: boolean;
  open_alert_count: number;
};
type RecentAlert = {
  id: string;
  triggered_at: string | null;
  status: string;
  message: string;
  location: string | null;
};
type SavedSearch = {
  id: string;
  name: string;
  is_active: boolean;
  filters_json: Record<string, string>;
  target_cash_price_bu: number | null;
};
type Watchlist = { id: string; name: string; is_active: boolean };
type AdvisorPlan = { crop?: string; currency?: string; risk?: string; form?: Record<string, string> };

const RULE_LABELS: Record<string, string> = {
  cash_price_bu: "Cash price",
  basis: "Basis",
  basis_change: "Basis change",
};

function Card({
  eyebrow, title, href, linkLabel, children,
}: {
  eyebrow: string; title: string; href: string; linkLabel: string; children: React.ReactNode;
}) {
  return (
    <section className="min-w-0 rounded-card bg-cream p-5 shadow-card ring-1 ring-field-900/10 sm:p-6">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-xs font-bold uppercase tracking-[0.16em] text-field-700">{eyebrow}</p>
          <h2 className="mt-1.5 text-xl font-semibold tracking-tight text-field-900">{title}</h2>
        </div>
        <Link href={href} className="shrink-0 rounded-full bg-field-50 px-3.5 py-1.5 text-sm font-bold text-field-800 ring-1 ring-field-100 transition hover:bg-field-100">
          {linkLabel} →
        </Link>
      </div>
      <div className="mt-4">{children}</div>
    </section>
  );
}

function Empty({ text, href, cta }: { text: string; href: string; cta: string }) {
  return (
    <div className="rounded-2xl bg-field-50 p-4 ring-1 ring-field-100">
      <p className="text-sm leading-6 text-ink/65">{text}</p>
      <Link href={href} className="mt-2 inline-block text-sm font-bold text-field-700 underline-offset-4 hover:underline">
        {cta} →
      </Link>
    </div>
  );
}

function Row({ children }: { children: React.ReactNode }) {
  return <li className="flex items-center justify-between gap-3 border-b border-field-900/10 py-2.5 last:border-0 last:pb-0 first:pt-0">{children}</li>;
}

export default function DashboardSections() {
  const [rules, setRules] = useState<AlertRule[]>([]);
  const [recent, setRecent] = useState<RecentAlert[]>([]);
  const [savedSearches, setSavedSearches] = useState<SavedSearch[]>([]);
  const [watchlists, setWatchlists] = useState<Watchlist[]>([]);
  const [places, setPlaces] = useState<SavedLocation[]>([]);
  const [watchItems, setWatchItems] = useState<WatchItem[]>([]);
  const [advisor, setAdvisor] = useState<AdvisorPlan | null>(null);
  const [position, setPosition] = useState<{ projectedTonnes?: string; sales?: { tonnes: string; price: string }[] } | null>(null);
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    setPlaces(parseSavedLocations(localStorage.getItem(SAVED_LOCATIONS_KEY)));
    setWatchItems(parseWatchlist(localStorage.getItem(WATCHLIST_KEY)));
    try {
      const plan = JSON.parse(localStorage.getItem("grainbids-advisor-plan-v1") || "null") as AdvisorPlan | null;
      setAdvisor(plan);
      if (plan?.crop && plan?.currency) {
        setPosition(JSON.parse(localStorage.getItem(`grainbids-advisor-position-v1-${plan.crop}-${plan.currency}`) || "null"));
      }
    } catch { /* optional */ }

    const headers = buildApiHeaders();
    const get = async (path: string) => {
      try {
        const res = await fetch(`${API_BASE}${path}`, { cache: "no-store", headers });
        if (!res.ok) return [];
        const data = await res.json();
        return Array.isArray(data) ? data : data.rows ?? data.items ?? [];
      } catch { return []; }
    };
    Promise.all([
      get("/api/alerts/rules"),
      get("/api/alerts/recent?limit=5"),
      get("/api/saved-searches"),
      get("/api/watchlists"),
    ]).then(([r, a, s, w]) => {
      setRules(r); setRecent(a); setSavedSearches(s); setWatchlists(w); setLoaded(true);
    });
  }, []);

  const activeRules = rules.filter((r) => r.is_active);
  const openAlerts = rules.reduce((n, r) => n + (r.open_alert_count || 0), 0);
  const soldTonnes = (position?.sales ?? []).reduce((n, s) => n + (Number(s.tonnes) || 0), 0);
  const projected = Number(position?.projectedTonnes) || 0;

  const stats = [
    { label: "Active alerts", value: loaded ? String(activeRules.length) : "…" },
    { label: "Open alert hits", value: loaded ? String(openAlerts) : "…" },
    { label: "Saved locations", value: String(places.length) },
    { label: "Watching", value: String(watchItems.length + watchlists.length + savedSearches.length) },
  ];

  return (
    <div className="mt-5 min-w-0 space-y-5">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {stats.map((s) => (
          <div key={s.label} className="min-w-0 rounded-card bg-cream px-4 py-3.5 shadow-card ring-1 ring-field-900/10">
            <p className="font-serif text-3xl tracking-tight text-field-900">{s.value}</p>
            <p className="mt-0.5 text-xs font-bold uppercase tracking-[0.12em] text-field-700">{s.label}</p>
          </div>
        ))}
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        <Card eyebrow="Target price alerts" title="Your alerts" href="/alerts" linkLabel="Manage">
          {recent.length > 0 ? (
            <ul className="mb-3 space-y-2">
              {recent.slice(0, 3).map((a) => (
                <li key={a.id} className="rounded-2xl border-l-4 border-field-600 bg-field-50 px-4 py-3 ring-1 ring-field-100">
                  <p className="text-sm font-semibold leading-6 text-field-900">{a.message}</p>
                  {a.triggered_at ? (
                    <p className="mt-0.5 text-xs text-ink/55">
                      {new Date(a.triggered_at).toLocaleDateString("en-CA", { month: "short", day: "numeric" })}
                      {a.status ? ` · ${a.status}` : ""}
                    </p>
                  ) : null}
                </li>
              ))}
            </ul>
          ) : null}
          {activeRules.length > 0 ? (
            <ul>
              {activeRules.slice(0, 5).map((r) => (
                <Row key={r.id}>
                  <span className="min-w-0">
                    <span className="block font-semibold text-field-900">
                      {RULE_LABELS[r.rule_type] ?? r.rule_type} {r.comparison_operator} ${Number(r.threshold_value).toFixed(2)}/bu
                    </span>
                    {r.location ? <span className="block text-[0.92em] font-medium text-field-900/70">{r.location}</span> : null}
                  </span>
                  {r.open_alert_count > 0 ? (
                    <span className="shrink-0 rounded-full bg-wheat px-2.5 py-1 text-xs font-bold text-field-900">{r.open_alert_count} hit{r.open_alert_count === 1 ? "" : "s"}</span>
                  ) : (
                    <span className="shrink-0 text-xs font-bold uppercase tracking-wide text-field-700">Watching</span>
                  )}
                </Row>
              ))}
            </ul>
          ) : (
            <Empty text="No active target price alerts yet. Set a price and we watch every board for you." href="/alerts" cta="Set an alert" />
          )}
        </Card>

        <Card eyebrow="Saved locations" title="Your places" href="/best-bids" linkLabel="Best bids">
          {places.length > 0 ? (
            <ul>
              {places.slice(0, 5).map((p) => (
                <Row key={p.id}>
                  <Link href={`/best-bids?place=${encodeURIComponent(p.label)}&radius=${p.radiusKm}`} className="min-w-0 hover:underline">
                    <span className="block font-semibold text-field-900">{p.name}</span>
                    <span className="block text-[0.92em] font-medium text-field-900/70">
                      {p.label} · {p.radiusKm} km{p.commodities.length ? ` · ${p.commodities.join(", ")}` : ""}
                    </span>
                  </Link>
                  <span aria-hidden="true" className="shrink-0 font-bold text-field-700">→</span>
                </Row>
              ))}
            </ul>
          ) : (
            <Empty text="Save your farm or town once, then see best bids within your haul radius in one tap." href="/best-bids" cta="Find best bids near you" />
          )}
          <p className="mt-3 text-xs leading-5 text-ink/50">Saved in this browser — your location never leaves your device.</p>
        </Card>

        <Card eyebrow="Watchlist & saved searches" title="Buyers you follow" href="/watchlists" linkLabel="Open">
          {watchItems.length + savedSearches.length + watchlists.length > 0 ? (
            <ul>
              {watchItems.slice(0, 4).map((w) => (
                <Row key={w.key}>
                  <CompanyTown label={w.label} />
                  <span className="shrink-0 rounded-full bg-field-100 px-2.5 py-1 text-xs font-bold capitalize text-field-800">{w.commodity}</span>
                </Row>
              ))}
              {savedSearches.slice(0, 3).map((s) => (
                <Row key={s.id}>
                  <span className="min-w-0">
                    <span className="block font-semibold text-field-900">{s.name}</span>
                    <span className="block text-[0.92em] font-medium text-field-900/70">
                      {[s.filters_json?.commodity_name, s.filters_json?.location, s.filters_json?.source_name].filter(Boolean).join(" · ") || "Saved search"}
                      {s.target_cash_price_bu ? ` · target $${Number(s.target_cash_price_bu).toFixed(2)}/bu` : ""}
                    </span>
                  </span>
                  <span className="shrink-0 text-xs font-bold uppercase tracking-wide text-field-700">{s.is_active ? "Active" : "Paused"}</span>
                </Row>
              ))}
              {watchlists.slice(0, 2).map((w) => (
                <Row key={w.id}>
                  <span className="font-semibold text-field-900">{w.name}</span>
                  <span className="shrink-0 text-xs font-bold uppercase tracking-wide text-field-700">{w.is_active ? "Active" : "Paused"}</span>
                </Row>
              ))}
            </ul>
          ) : (
            <Empty text="Follow a buyer or save a search and their bids stay one tap away." href="/companies" cta="Search buyers" />
          )}
        </Card>

        <Card eyebrow="Marketing advisor" title="Your selling plan" href="/advisor" linkLabel="Open plan">
          {advisor?.crop ? (
            <ul>
              <Row>
                <span className="font-semibold capitalize text-field-900">{advisor.crop} · {advisor.currency}</span>
                <span className="shrink-0 text-xs font-bold uppercase tracking-wide text-field-700">{advisor.risk ?? "low"} risk</span>
              </Row>
              {projected > 0 ? (
                <Row>
                  <span className="text-ink/70">Crop position</span>
                  <span className="font-semibold text-field-900">
                    {soldTonnes.toLocaleString()} of {projected.toLocaleString()} MT sold
                    {projected > 0 ? ` (${Math.round((soldTonnes / projected) * 100)}%)` : ""}
                  </span>
                </Row>
              ) : null}
              {advisor.form?.percentSold ? (
                <Row>
                  <span className="text-ink/70">Percent sold (plan)</span>
                  <span className="font-semibold text-field-900">{advisor.form.percentSold}%</span>
                </Row>
              ) : null}
              {advisor.form?.targetCash ? (
                <Row>
                  <span className="text-ink/70">Target cash</span>
                  <span className="font-semibold text-field-900">${advisor.form.targetCash}/bu</span>
                </Row>
              ) : null}
            </ul>
          ) : (
            <Empty text="Build an incremental selling plan — sell into strength, set targets above the market." href="/advisor" cta="Build your plan" />
          )}
          <p className="mt-3 text-xs leading-5 text-ink/50">Plan saved in this browser.</p>
        </Card>
      </div>
    </div>
  );
}
