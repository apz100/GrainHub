"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { API_BASE, buildApiHeaders } from "@/lib/api";
import { getSession } from "@/lib/auth";

/**
 * Header account slot (Adam, Dec 28): logged out shows Login;
 * logged in shows Account with the unread-alerts badge. Alerts
 * itself stays in the menu (More / mobile menu).
 */
export default function HeaderAccount() {
  const [loggedIn, setLoggedIn] = useState<boolean | null>(null);
  const [unread, setUnread] = useState(0);
  const seen = useRef<number | null>(null);

  useEffect(() => {
    const sync = () => setLoggedIn(Boolean(getSession()?.accessToken));
    sync();
    window.addEventListener("storage", sync);
    window.addEventListener("focus", sync);
    return () => {
      window.removeEventListener("storage", sync);
      window.removeEventListener("focus", sync);
    };
  }, []);

  useEffect(() => {
    if (!loggedIn) return;
    let cancelled = false;
    async function poll() {
      try {
        const res = await fetch(`${API_BASE}/api/alerts/unread-count`, {
          cache: "no-store",
          headers: buildApiHeaders(),
        });
        if (!res.ok) return;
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
  }, [loggedIn]);

  // Reserve the slot while checking so the bar never jumps.
  if (loggedIn === null) {
    return <span aria-hidden="true" className="inline-flex min-h-[2.5rem] w-[4.5rem] shrink-0" />;
  }

  if (!loggedIn) {
    return (
      <Link
        href="/login"
        className="inline-flex min-h-[2.5rem] shrink-0 items-center whitespace-nowrap rounded-full border border-cream/40 bg-cream/10 px-3 py-2 text-sm font-semibold text-cream sm:px-4 transition hover:bg-cream/20"
      >
        Login
      </Link>
    );
  }

  return (
    <Link
      href="/account"
      aria-label={unread ? `Account, ${unread} unread alerts` : "Account"}
      className="relative inline-flex min-h-[2.5rem] shrink-0 items-center whitespace-nowrap rounded-full border border-cream/40 bg-cream/10 px-3 py-2 text-sm font-semibold text-cream sm:px-4 transition hover:bg-cream/20"
    >
      Account
      {unread > 0 ? (
        <span className="ml-1.5 inline-flex min-w-[1.25rem] items-center justify-center rounded-full bg-wheat px-1 text-xs font-bold text-field-900">
          {unread > 99 ? "99+" : unread}
        </span>
      ) : null}
    </Link>
  );
}
