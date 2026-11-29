import { useEffect, useState } from "react";
import { listings, startNegotiation } from "../api";
import { shopName } from "../shops";
import type { Listing, Session } from "../types";

export function Listings({ token, onStarted }: { token: string; onStarted: (s: Session) => void }) {
  const [items, setItems] = useState<Listing[]>([]);
  const [max, setMax] = useState("1500");
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    listings("laptops").then(setItems, () => setError("Could not load listings."));
  }, []);

  const negotiate = async (id: string) => {
    setBusy(id);
    setError(null);
    try {
      onStarted(await startNegotiation(token, id, max));
    } catch (e) {
      setError(`Could not start: ${(e as Error).message}`);
    } finally {
      setBusy(null);
    }
  };

  return (
    <section className="listings">
      <h2>Laptops</h2>
      <label className="max">
        My max price (TND)
        <input inputMode="decimal" value={max} onChange={(e) => setMax(e.target.value)} />
      </label>
      <p className="muted small">Your agent can never offer more than this.</p>
      {error && <p className="error">{error}</p>}
      <ul>
        {items.map((l) => (
          <li key={l.id}>
            <div>
              <strong>{l.title}</strong>
              <span className="muted small">
                {shopName(l.shopId)} · {String(l.specs.ramGb ?? "?")} GB RAM · {l.stock} left
              </span>
            </div>
            <div className="row">
              <span className="price">{Number(l.price.amount).toFixed(0)} TND</span>
              <button disabled={busy !== null} onClick={() => negotiate(l.id)}>
                {busy === l.id ? "Starting…" : "Negotiate"}
              </button>
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}
