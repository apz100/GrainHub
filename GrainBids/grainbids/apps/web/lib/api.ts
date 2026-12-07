export const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";
export const ORG_ID = (process.env.NEXT_PUBLIC_ORG_ID || "").trim();
export const USER_ROLE = (process.env.NEXT_PUBLIC_USER_ROLE || "member").trim().toLowerCase();
export const USER_EMAIL = (process.env.NEXT_PUBLIC_USER_EMAIL || "").trim();

// localStorage keys for the Supabase Auth session (see lib/auth).
// Exported here so buildApiHeaders can read them without importing
// lib/auth (which imports lib/api — a cycle).
export const AUTH_SESSION_KEY = "grainbids.auth.session.v1";
export const AUTH_ORG_KEY = "grainbids.auth.org.v1";

export function getApiConfigError(options?: { requireOrg?: boolean }): string | null {
  const requireOrg = options?.requireOrg ?? true;
  if (!API_BASE.trim()) {
    return "Missing NEXT_PUBLIC_API_URL in web environment.";
  }
  if (requireOrg && !ORG_ID) {
    return "Missing NEXT_PUBLIC_ORG_ID in web environment.";
  }
  return null;
}

export function buildApiHeaders(): HeadersInit {
  const headers: Record<string, string> = {};
  if (ORG_ID) headers["X-Org-Id"] = ORG_ID;
  if (USER_ROLE) headers["X-User-Role"] = USER_ROLE;
  if (USER_EMAIL) headers["X-User-Email"] = USER_EMAIL;
  // Signed-in accounts (browser only): the Bearer token resolves
  // the org on the API and takes precedence over X-Org-Id. Server
  // components have no window, so they keep the env headers only.
  if (typeof window !== "undefined") {
    try {
      const raw = window.localStorage.getItem(AUTH_SESSION_KEY);
      if (raw) {
        const session = JSON.parse(raw) as { accessToken?: string };
        if (session.accessToken) headers["Authorization"] = `Bearer ${session.accessToken}`;
      }
      const orgId = window.localStorage.getItem(AUTH_ORG_KEY);
      if (orgId) headers["X-Org-Id"] = orgId;
    } catch {
      // Corrupt session in storage — fall back to the env headers.
    }
  }
  return headers;
}

export function isAdminRole(role = USER_ROLE): boolean {
  return role === "admin" || role === "owner";
}
