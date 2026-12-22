"use client";

import { useEffect, useState } from "react";

// Offline banner (PWA part 1, 2026-12-22). Wording is DRAFT copy for
// Adam's approval before merge. The service worker serves last-good
// pages/prices offline so tables never blank; this banner makes sure
// stale data is never presented as live.
export default function OfflineBanner() {
  const [offline, setOffline] = useState(false);

  useEffect(() => {
    const update = () => setOffline(!window.navigator.onLine);
    update();
    window.addEventListener("online", update);
    window.addEventListener("offline", update);
    return () => {
      window.removeEventListener("online", update);
      window.removeEventListener("offline", update);
    };
  }, []);

  if (!offline) return null;

  return (
    <div
      role="status"
      style={{
        background: "#f5c518",
        color: "#123524",
        padding: "8px 16px",
        textAlign: "center",
        fontSize: 14,
        fontWeight: 600,
      }}
    >
      You&rsquo;re offline — showing the last captured board. Prices are
      labelled by capture date and are not live.
    </div>
  );
}
