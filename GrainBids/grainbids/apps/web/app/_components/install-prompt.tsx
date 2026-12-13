"use client";

import { useEffect, useState } from "react";

// Dismissible "Install GrainBids" prompt.
// - Android/Chrome: uses the beforeinstallprompt event for a real install.
// - iOS Safari has no install API, so it shows Add-to-Home-Screen steps.
// Dismissal is remembered for 30 days; installing hides it for good.
const DISMISS_KEY = "grainbids-install-dismissed-at";
const INSTALLED_KEY = "grainbids-installed";
const DISMISS_DAYS = 30;

type BeforeInstallPromptEvent = Event & {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed" }>;
};

function isStandalone(): boolean {
  return (
    window.matchMedia("(display-mode: standalone)").matches ||
    // iOS Safari home-screen apps
    (window.navigator as Navigator & { standalone?: boolean }).standalone === true
  );
}

function isIosSafari(): boolean {
  const ua = window.navigator.userAgent;
  const ios = /iphone|ipad|ipod/i.test(ua);
  const safari = /safari/i.test(ua) && !/crios|fxios|edgios/i.test(ua);
  return ios && safari;
}

function recentlyDismissed(): boolean {
  try {
    if (window.localStorage.getItem(INSTALLED_KEY)) return true;
    const at = Number(window.localStorage.getItem(DISMISS_KEY) || 0);
    return at > 0 && Date.now() - at < DISMISS_DAYS * 24 * 60 * 60 * 1000;
  } catch {
    return false;
  }
}

export default function InstallPrompt() {
  const [deferred, setDeferred] = useState<BeforeInstallPromptEvent | null>(null);
  const [showIosSteps, setShowIosSteps] = useState(false);
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    if (isStandalone() || recentlyDismissed()) return;

    const onBeforeInstall = (event: Event) => {
      event.preventDefault();
      setDeferred(event as BeforeInstallPromptEvent);
      setVisible(true);
    };
    const onInstalled = () => {
      try {
        window.localStorage.setItem(INSTALLED_KEY, "1");
      } catch {
        // storage unavailable; hiding for this session is enough
      }
      setVisible(false);
    };

    window.addEventListener("beforeinstallprompt", onBeforeInstall);
    window.addEventListener("appinstalled", onInstalled);

    let iosTimer: number | undefined;
    if (isIosSafari()) {
      // Give the page a moment to be useful before suggesting install.
      iosTimer = window.setTimeout(() => {
        setShowIosSteps(true);
        setVisible(true);
      }, 4000);
    }

    return () => {
      window.removeEventListener("beforeinstallprompt", onBeforeInstall);
      window.removeEventListener("appinstalled", onInstalled);
      if (iosTimer) window.clearTimeout(iosTimer);
    };
  }, []);

  if (!visible) return null;

  const dismiss = () => {
    try {
      window.localStorage.setItem(DISMISS_KEY, String(Date.now()));
    } catch {
      // ignore; prompt simply may reappear next visit
    }
    setVisible(false);
  };

  const install = async () => {
    if (!deferred) return;
    await deferred.prompt();
    const choice = await deferred.userChoice.catch(() => null);
    if (choice?.outcome === "accepted") {
      try {
        window.localStorage.setItem(INSTALLED_KEY, "1");
      } catch {
        // ignore
      }
    } else {
      dismiss();
      return;
    }
    setVisible(false);
  };

  return (
    <div
      role="dialog"
      aria-label="Install GrainBids"
      style={{
        position: "fixed",
        left: 12,
        right: 12,
        bottom: "calc(12px + env(safe-area-inset-bottom, 0px))",
        zIndex: 50,
        maxWidth: 480,
        margin: "0 auto",
        background: "#121317",
        color: "#fbf7ef",
        borderRadius: 14,
        padding: "14px 16px",
        boxShadow: "0 12px 32px rgba(18, 19, 23, 0.35)",
        display: "flex",
        gap: 12,
        alignItems: "flex-start",
      }}
    >
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        src="/icons/icon-192.png"
        alt=""
        width={44}
        height={44}
        style={{ borderRadius: 10, flexShrink: 0 }}
      />
      <div style={{ flex: 1, minWidth: 0 }}>
        <p style={{ margin: 0, fontWeight: 700 }}>Install GrainBids</p>
        {showIosSteps ? (
          <p style={{ margin: "4px 0 0", fontSize: 14, lineHeight: 1.45, opacity: 0.85 }}>
            Tap the Share button, then “Add to Home Screen” for the daily
            report and prices one tap away.
          </p>
        ) : (
          <p style={{ margin: "4px 0 0", fontSize: 14, lineHeight: 1.45, opacity: 0.85 }}>
            Daily report, articles, and best bids — one tap from your home
            screen, readable offline.
          </p>
        )}
        <div style={{ display: "flex", gap: 8, marginTop: 10 }}>
          {!showIosSteps && deferred ? (
            <button
              type="button"
              onClick={install}
              style={{
                background: "#b88b2a",
                color: "#121317",
                border: "none",
                borderRadius: 8,
                padding: "8px 14px",
                fontWeight: 700,
                cursor: "pointer",
              }}
            >
              Install
            </button>
          ) : null}
          <button
            type="button"
            onClick={dismiss}
            style={{
              background: "transparent",
              color: "#fbf7ef",
              border: "1px solid rgba(251, 247, 239, 0.4)",
              borderRadius: 8,
              padding: "8px 14px",
              cursor: "pointer",
            }}
          >
            Not now
          </button>
        </div>
      </div>
    </div>
  );
}
