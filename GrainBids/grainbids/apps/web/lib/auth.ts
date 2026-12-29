/**
 * GrainBids account client — plain REST, no SDK.
 *
 * Sign-up / sign-in (email + password) go to the GrainBids API
 * itself (self-hosted, $0 — Dec 28, 2026, while Supabase Auth is
 * quota-blocked). The access
 * token is stored in localStorage and sent as
 * `Authorization: Bearer <token>`; the API verifies it with the
 * project's JWT secret and resolves the org the account owns.
 * One account = one org.
 *
 * Passwords are hashed server-side (PBKDF2) and never stored in
 * the browser; only the session token is kept in localStorage.
 */

import { API_BASE, AUTH_ORG_KEY, AUTH_SESSION_KEY } from "@/lib/api";


export type AuthSession = {
  accessToken: string;
  refreshToken: string;
  expiresAt: number; // epoch seconds
  email: string | null;
  userId: string | null;
};

const SESSION_KEY = AUTH_SESSION_KEY;
const ORG_KEY = AUTH_ORG_KEY;

export function isAuthConfigured(): boolean {
  return Boolean(API_BASE);
}

function readStorage(key: string): string | null {
  if (typeof window === "undefined") return null;
  try {
    return window.localStorage.getItem(key);
  } catch {
    return null;
  }
}

function writeStorage(key: string, value: string | null): void {
  if (typeof window === "undefined") return;
  try {
    if (value === null) window.localStorage.removeItem(key);
    else window.localStorage.setItem(key, value);
  } catch {
    // Storage unavailable (private mode) — the session just won't persist.
  }
}

export function getSession(): AuthSession | null {
  const raw = readStorage(SESSION_KEY);
  if (!raw) return null;
  try {
    const parsed = JSON.parse(raw) as AuthSession;
    if (!parsed.accessToken) return null;
    return parsed;
  } catch {
    return null;
  }
}

export function saveSession(session: AuthSession): void {
  writeStorage(SESSION_KEY, JSON.stringify(session));
}

export function clearSession(): void {
  writeStorage(SESSION_KEY, null);
  writeStorage(ORG_KEY, null);
}

export function getStoredOrgId(): string | null {
  return readStorage(ORG_KEY);
}

export function saveStoredOrgId(orgId: string): void {
  writeStorage(ORG_KEY, orgId);
}

/** Headers for API calls from the browser: Bearer + the org id. */
export function authHeaders(): Record<string, string> {
  const headers: Record<string, string> = {};
  const session = getSession();
  if (session?.accessToken) headers["Authorization"] = `Bearer ${session.accessToken}`;
  const orgId = getStoredOrgId();
  if (orgId) headers["X-Org-Id"] = orgId;
  return headers;
}

function sessionFromGoTrue(body: Record<string, unknown>): AuthSession | null {
  const accessToken = typeof body.access_token === "string" ? body.access_token : "";
  const refreshToken = typeof body.refresh_token === "string" ? body.refresh_token : "";
  if (!accessToken) return null;
  const expiresIn = typeof body.expires_in === "number" ? body.expires_in : 3600;
  const user = (body.user || {}) as Record<string, unknown>;
  return {
    accessToken,
    refreshToken,
    expiresAt: Math.floor(Date.now() / 1000) + expiresIn,
    email: typeof user.email === "string" ? user.email : null,
    userId: typeof user.id === "string" ? user.id : null,
  };
}

async function apiAuth(path: string, body: Record<string, unknown>): Promise<Record<string, unknown>> {
  const res = await fetch(`${API_BASE}/api/auth/${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = (await res.json().catch(() => ({}))) as Record<string, unknown>;
  if (!res.ok) {
    const message = typeof data.detail === "string" ? data.detail : `Sign-in failed (${res.status})`;
    throw new Error(message);
  }
  return data;
}

/**
 * Sign up with email + password. Signs in immediately — no
 * confirmation email (needsConfirmation stays false).
 */
export async function signUpWithEmail(
  email: string,
  password: string,
  county?: string,
  town?: string,
): Promise<{ session: AuthSession | null; needsConfirmation: boolean }> {
  const data = await apiAuth("signup", { email, password, county: county || undefined, town: town || undefined });
  const session = sessionFromGoTrue(data);
  if (session) saveSession(session);
  return { session, needsConfirmation: session === null };
}

export async function signInWithEmail(email: string, password: string): Promise<AuthSession> {
  const data = await apiAuth("login", { email, password });
  const session = sessionFromGoTrue(data);
  if (!session) throw new Error("Sign-in did not return a session — try again.");
  saveSession(session);
  return session;
}

export async function refreshSession(): Promise<AuthSession | null> {
  const current = getSession();
  if (!current?.refreshToken) return null;
  try {
    const data = await apiAuth("refresh", { refresh_token: current.refreshToken });
    const session = sessionFromGoTrue(data);
    if (session) saveSession(session);
    return session;
  } catch {
    return null;
  }
}

export async function signOut(): Promise<void> {
  clearSession();
}

export type AccountSummary = {
  org_id: string;
  email: string | null;
  role: string | null;
  subscription: {
    status: string;
    bundle: string | null;
    silos: string[];
    alerts_addon: boolean;
    trial_ends_at: string | null;
    current_period_end: string | null;
  };
};

/** Create (or return) the API org for the signed-in account. */
export async function ensureOrg(): Promise<AccountSummary> {
  const res = await fetch(`${API_BASE}/api/auth/ensure-org`, {
    method: "POST",
    headers: { ...authHeaders() },
  });
  if (!res.ok) {
    const data = (await res.json().catch(() => ({}))) as Record<string, unknown>;
    throw new Error(typeof data.detail === "string" ? data.detail : `Could not set up your account (${res.status})`);
  }
  const summary = (await res.json()) as AccountSummary;
  if (summary.org_id) saveStoredOrgId(summary.org_id);
  return summary;
}

export async function fetchAccount(): Promise<AccountSummary> {
  const res = await fetch(`${API_BASE}/api/auth/me`, { headers: { ...authHeaders() } });
  if (!res.ok) {
    const data = (await res.json().catch(() => ({}))) as Record<string, unknown>;
    throw new Error(typeof data.detail === "string" ? data.detail : `Could not load your account (${res.status})`);
  }
  return (await res.json()) as AccountSummary;
}

/** Fetch with the session headers; refresh once on 401 and retry. */
export async function fetchWithAuth(input: string, init?: RequestInit): Promise<Response> {
  const merged = (extra: Record<string, string>): HeadersInit => ({
    ...(init?.headers as Record<string, string> | undefined),
    ...extra,
  });
  const res = await fetch(input, { ...init, headers: merged(authHeaders()) });
  if (res.status !== 401) return res;
  const refreshed = await refreshSession();
  if (!refreshed) return res;
  return fetch(input, { ...init, headers: merged(authHeaders()) });
}
