import type { Listing, Session } from "./types";

const BASE = "/api";

async function call<T>(path: string, token: string | null, init: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = { "content-type": "application/json" };
  if (token) headers.Authorization = `Bearer ${token}`;
  const res = await fetch(BASE + path, { ...init, headers });
  if (!res.ok) throw new Error(`${res.status} ${(await res.json().catch(() => ({}))).detail ?? ""}`);
  return res.json() as Promise<T>;
}

export async function login(email: string, password: string): Promise<string> {
  const body = JSON.stringify({ email, password });
  const out = await call<{ accessToken: string }>("/auth/login", null, { method: "POST", body });
  return out.accessToken;
}

export const listings = (category: string) =>
  call<Listing[]>(`/listings?category=${encodeURIComponent(category)}`, null);

export const startNegotiation = (token: string, listingId: string, maxAmount: string) =>
  call<Session>("/negotiations", token, {
    method: "POST",
    body: JSON.stringify({ listingId, maxAmount }),
  });

export const getNegotiation = (token: string, id: string) =>
  call<Session>(`/negotiations/${id}`, token);

export function liveUrl(token: string): string {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  return `${proto}://${location.host}${BASE}/live?token=${encodeURIComponent(token)}`;
}
