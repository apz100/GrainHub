"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { API_BASE, buildApiHeaders } from "@/lib/api";

type Contract = { id: string; grower_name: string; commodity: string; quantity_bushels: number; price_per_bushel: number | null; status: string; delivery_start: string | null; delivery_end: string | null };
type Ticket = { id: string; ticket_number: string; commodity: string; bushels: number; ticket_date: string | null };
type Note = { id: string; grower_name: string; note: string; follow_up_date: string | null };
type Summary = { contracts: number; scale_tickets: number; contracted_bushels: number; delivered_bushels: number; remaining_bushels: number; delivery_percent: number; gross_delivered_value: number; note: string };

async function api(path: string, init?: RequestInit) {
  const res = await fetch(`${API_BASE}${path}`, {
    cache: "no-store",
    ...init,
    headers: { "Content-Type": "application/json", ...buildApiHeaders(), ...(init?.headers || {}) },
  });
  if (!res.ok) throw new Error(`${res.status} ${await res.text()}`);
  return res.json();
}

export default function ElevatorPage() {
  const [contracts, setContracts] = useState<Contract[]>([]);
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [notes, setNotes] = useState<Note[]>([]);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [state, setState] = useState<"loading" | "ok" | "gated" | "failed">("loading");
  const [message, setMessage] = useState("");
  const [contractForm, setContractForm] = useState({ grower_name: "", commodity: "Corn", quantity_bushels: "", price_per_bushel: "" });
  const [ticketForm, setTicketForm] = useState({ ticket_number: "", commodity: "Corn", bushels: "", contract_id: "" });
  const [noteForm, setNoteForm] = useState({ grower_name: "", note: "" });

  const load = useCallback(async () => {
    try {
      const [c, t, n, s] = await Promise.all([
        api("/api/elevator-ops/contracts?limit=50"), api("/api/elevator-ops/scale-tickets?limit=50"),
        api("/api/elevator-ops/crm-notes?limit=50"), api("/api/elevator-ops/summary"),
      ]);
      setContracts(c.rows || []); setTickets(t.rows || []); setNotes(n.rows || []); setSummary(s);
      setState("ok");
    } catch (err) {
      setState(String(err).includes("402") ? "gated" : "failed");
    }
  }, []);
  useEffect(() => { load(); }, [load]);

  const submit = async (label: string, path: string, body: unknown) => {
    try {
      await api(path, { method: "POST", body: JSON.stringify(body) });
      setMessage(`${label} saved.`);
      await load();
    } catch (err) { setMessage(`Could not save ${label.toLowerCase()}: ${String(err)}`); }
  };
  const input = "mt-1 w-full rounded-lg border border-field-900/15 bg-white px-3 py-2 text-base sm:text-sm";

  return (
    <main className="mx-auto max-w-6xl px-4 py-8 sm:py-10">
      <section className="rounded-3xl bg-[#123524] px-6 py-8 text-white sm:px-8">
        <p className="text-xs font-bold uppercase tracking-widest text-[#f5c518]">Elevator</p>
        <h1 className="mt-2 text-3xl font-bold sm:text-4xl">Contracts to delivery, in one place.</h1>
        <p className="mt-3 max-w-3xl text-white/80">
          Grower contracts, scale tickets, delivery progress and follow-up notes beside the live bid board.
          E-signing and settlement payments are not included yet — nothing here sends a document or moves money.
        </p>
        <div className="mt-5 flex flex-wrap gap-3 text-sm">
          <Link href="/portal" className="rounded-full bg-[#f5c518] px-4 py-2 font-semibold text-[#123524]">Grower portal</Link>
          <Link href="/bids" className="rounded-full bg-white/10 px-4 py-2 font-semibold">Live bid board</Link>
          <Link href="/pricing" className="rounded-full bg-white/10 px-4 py-2 font-semibold">Elevator pricing</Link>
        </div>
      </section>

      {state === "loading" && <p className="mt-6 text-sm">Loading elevator workspace…</p>}
      {state === "gated" && (
        <section className="mt-6 rounded-2xl border border-field-900/10 bg-white p-6">
          <h2 className="font-bold">Elevator plan required</h2>
          <p className="mt-2 text-sm text-field-900/70">This workspace opens with the Elevator bundle. Checkout is not open yet, so no charge can be made today.</p>
          <Link href="/pricing" className="mt-4 inline-block font-semibold underline">See pricing</Link>
        </section>
      )}
      {state === "failed" && <p className="mt-6 rounded-xl border border-amber-300 bg-amber-50 p-4 text-sm">Elevator workspace could not load. No data is invented — try again when the API is back.</p>}

      {state === "ok" && summary && (
        <>
          <section className="mt-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {[
              ["Contracts", summary.contracts.toLocaleString()],
              ["Delivered", `${summary.delivered_bushels.toLocaleString()} bu`],
              ["Remaining", `${summary.remaining_bushels.toLocaleString()} bu`],
              ["Gross delivered value", `$${summary.gross_delivered_value.toLocaleString(undefined, { maximumFractionDigits: 0 })}`],
            ].map(([label, value]) => (
              <div key={label} className="rounded-2xl border border-field-900/10 bg-white p-4">
                <p className="text-xs font-bold uppercase tracking-wide text-field-900/55">{label}</p>
                <p className="mt-1 text-2xl font-bold">{value}</p>
              </div>
            ))}
          </section>
          <p className="mt-3 text-sm text-field-900/65">
            {summary.delivery_percent.toFixed(1)}% of contracted bushels delivered. {summary.note}
          </p>
          {message ? <p className="mt-3 text-sm font-medium">{message}</p> : null}

          <section className="mt-6 grid gap-6 lg:grid-cols-3">
            <form className="rounded-2xl border border-field-900/10 bg-white p-5" onSubmit={(e) => { e.preventDefault(); submit("Contract", "/api/elevator-ops/contracts", { grower_name: contractForm.grower_name, commodity: contractForm.commodity, quantity_bushels: Number(contractForm.quantity_bushels), price_per_bushel: contractForm.price_per_bushel ? Number(contractForm.price_per_bushel) : null, status: "draft" }); }}>
              <h2 className="font-bold">New contract</h2>
              <label className="mt-3 block text-sm">Grower<input required className={input} value={contractForm.grower_name} onChange={(e) => setContractForm({ ...contractForm, grower_name: e.target.value })} /></label>
              <label className="mt-3 block text-sm">Commodity<input required className={input} value={contractForm.commodity} onChange={(e) => setContractForm({ ...contractForm, commodity: e.target.value })} /></label>
              <label className="mt-3 block text-sm">Bushels<input required type="number" min="1" className={input} value={contractForm.quantity_bushels} onChange={(e) => setContractForm({ ...contractForm, quantity_bushels: e.target.value })} /></label>
              <label className="mt-3 block text-sm">Price ($/bu, optional)<input type="number" step="0.01" min="0" className={input} value={contractForm.price_per_bushel} onChange={(e) => setContractForm({ ...contractForm, price_per_bushel: e.target.value })} /></label>
              <button className="mt-4 rounded-full bg-[#123524] px-4 py-2 text-sm font-semibold text-white">Save contract</button>
            </form>

            <form className="rounded-2xl border border-field-900/10 bg-white p-5" onSubmit={(e) => { e.preventDefault(); submit("Scale ticket", "/api/elevator-ops/scale-tickets", { ticket_number: ticketForm.ticket_number, commodity: ticketForm.commodity, bushels: Number(ticketForm.bushels), ticket_date: new Date().toISOString().slice(0, 10), contract_id: ticketForm.contract_id || null }); }}>
              <h2 className="font-bold">New scale ticket</h2>
              <label className="mt-3 block text-sm">Ticket number<input required className={input} value={ticketForm.ticket_number} onChange={(e) => setTicketForm({ ...ticketForm, ticket_number: e.target.value })} /></label>
              <label className="mt-3 block text-sm">Commodity<input required className={input} value={ticketForm.commodity} onChange={(e) => setTicketForm({ ...ticketForm, commodity: e.target.value })} /></label>
              <label className="mt-3 block text-sm">Bushels<input required type="number" min="1" className={input} value={ticketForm.bushels} onChange={(e) => setTicketForm({ ...ticketForm, bushels: e.target.value })} /></label>
              <label className="mt-3 block text-sm">Contract (optional)
                <select className={input} value={ticketForm.contract_id} onChange={(e) => setTicketForm({ ...ticketForm, contract_id: e.target.value })}>
                  <option value="">No contract</option>
                  {contracts.map((c) => <option key={c.id} value={c.id}>{c.grower_name} — {c.commodity}</option>)}
                </select></label>
              <button className="mt-4 rounded-full bg-[#123524] px-4 py-2 text-sm font-semibold text-white">Save ticket</button>
            </form>

            <form className="rounded-2xl border border-field-900/10 bg-white p-5" onSubmit={(e) => { e.preventDefault(); submit("Note", "/api/elevator-ops/crm-notes", noteForm); }}>
              <h2 className="font-bold">Grower note</h2>
              <label className="mt-3 block text-sm">Grower<input required className={input} value={noteForm.grower_name} onChange={(e) => setNoteForm({ ...noteForm, grower_name: e.target.value })} /></label>
              <label className="mt-3 block text-sm">Note<textarea required className={input} rows={5} value={noteForm.note} onChange={(e) => setNoteForm({ ...noteForm, note: e.target.value })} /></label>
              <button className="mt-4 rounded-full bg-[#123524] px-4 py-2 text-sm font-semibold text-white">Save note</button>
            </form>
          </section>

          <section className="mt-6 grid gap-6 lg:grid-cols-3">
            {[
              ["Contracts", contracts.map((c) => `${c.grower_name} — ${c.commodity} ${c.quantity_bushels.toLocaleString()} bu · ${c.status}`)],
              ["Scale tickets", tickets.map((t) => `${t.ticket_number} — ${t.commodity} ${t.bushels.toLocaleString()} bu${t.ticket_date ? ` · ${t.ticket_date}` : ""}`)],
              ["Notes", notes.map((n) => `${n.grower_name}: ${n.note}`)],
            ].map(([title, rows]) => (
              <div key={title as string} className="rounded-2xl border border-field-900/10 bg-white p-5">
                <h2 className="font-bold">{title}</h2>
                {(rows as string[]).length === 0
                  ? <p className="mt-3 text-sm text-field-900/60">Nothing entered yet.</p>
                  : <ul className="mt-3 space-y-2 text-sm">{(rows as string[]).slice(0, 12).map((r) => <li key={r} className="border-t border-field-900/10 pt-2">{r}</li>)}</ul>}
              </div>
            ))}
          </section>
        </>
      )}
    </main>
  );
}
