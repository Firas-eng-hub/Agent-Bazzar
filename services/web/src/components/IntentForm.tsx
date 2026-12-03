import { useState, type FormEvent } from "react";
import { approveIntent, createIntent } from "../api";
import type { Intent, MandateOut } from "../types";

const tnd = (a: string) => `${Number(a).toFixed(0)} TND`;

/** Step 1: describe the intent. Step 2: review the mandate the wallet drafted and approve it. */
export function IntentForm({ token, onApproved }: { token: string; onApproved: (i: Intent) => void }) {
  const [max, setMax] = useState("1500");
  const [ram, setRam] = useState("16");
  const [draft, setDraft] = useState<MandateOut | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const run = async (fn: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try {
      await fn();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const ask = (e: FormEvent) => {
    e.preventDefault();
    run(async () => setDraft(await createIntent(token, max, ram ? Number(ram) : null)));
  };
  const approve = () =>
    run(async () => {
      if (!draft) return;
      onApproved(await approveIntent(token, draft.mandate.intentId));
      setDraft(null);
    });

  if (draft) {
    const m = draft.mandate;
    return (
      <section className="panel mandate">
        <h2>Approve the mandate</h2>
        <p className="muted small">Your agent may spend under these limits, for one deal only.</p>
        <dl>
          <dt>Max amount</dt>
          <dd className="price">{tnd(m.maxAmount)}</dd>
          <dt>Category</dt>
          <dd>{m.category}</dd>
          <dt>Min RAM</dt>
          <dd>{m.constraints.minRamGb ? `${m.constraints.minRamGb} GB` : "any"}</dd>
          <dt>Expires</dt>
          <dd>{new Date(m.exp * 1000).toLocaleString()}</dd>
        </dl>
        {error && <p className="error">{error}</p>}
        <div className="row">
          <button className="link" onClick={() => setDraft(null)} disabled={busy}>
            Cancel
          </button>
          <button onClick={approve} disabled={busy}>
            {busy ? "Signing…" : "Approve and sign"}
          </button>
        </div>
      </section>
    );
  }
  return (
    <form className="panel" onSubmit={ask}>
      <h2>Buy me a laptop</h2>
      <label>
        Max price (TND)
        <input inputMode="decimal" value={max} onChange={(e) => setMax(e.target.value)} />
      </label>
      <label>
        Min RAM (GB)
        <input inputMode="numeric" value={ram} onChange={(e) => setRam(e.target.value)} />
      </label>
      <p className="muted small">Your agent haggles with every shop at once and never offers more than this.</p>
      {error && <p className="error">{error}</p>}
      <button type="submit" disabled={busy}>
        {busy ? "Preparing…" : "Ask my agent"}
      </button>
    </form>
  );
}
