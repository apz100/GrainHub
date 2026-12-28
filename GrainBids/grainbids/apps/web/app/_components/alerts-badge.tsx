"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { API_BASE, buildApiHeaders } from "@/lib/api";

/** In-app alert bell: polls unread count, browser-notifies on new hits. */
export default function AlertsBadge() {
  const [unread, setUnread] = useState(0);
  const seen = useRef<number | null>(null);

  useEffect(() => {
    let cancelled = false;
    async function poll() {
      try {
        const res = await fetch(`${API_BASE}/api/alerts/unread-count`, {
          cache: "no-store",
          headers: buildApiHeaders(),
        });
        if (!res.ok) return; // paywalled/signed out: no badge, no noise
        const json = await res.json();
        const count = Number(json.unread || 0);
        if (cancelled) return;
        if (seen.current !== null && count > seen.current
            && typeof Notification !== "undefined" && Notification.permission === "granted") {
          new Notification("GrainBids price alert", {
            body: "A bid hit one of your targets. Open Alerts to see it.",
            icon: "/icons/icon-192.png",
          });
        }
        seen.current = count;
        setUnread(count);
      } catch { /* offline: keep last count */ }
    }
    void poll();
    const timer = setInterval(poll, 60_000);
    return () => { cancelled = true; clearInterval(timer); };
  }, []);

  return (
    <Link href="/alerts" aria-label={unread ? `Alerts, ${unread} unread` : "Alerts"}
      className="relative inline-flex min-h-[2.5rem] items-center rounded-full px-3 py-2 text-sm font-medium text-cream/85 transition hover:bg-cream/10 hover:text-cream">
      Alerts
      {unread > 0 ? (
        <span className="ml-1.5 inline-flex min-w-[1.25rem] items-center justify-center rounded-full bg-wheat px-1 text-xs font-bold text-field-900">
          {unread > 99 ? "99+" : unread}
        </span>
      ) : null}
    </Link>
  );
}
