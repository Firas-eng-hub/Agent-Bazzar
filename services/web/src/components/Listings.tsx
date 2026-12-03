import { useEffect, useState } from "react";
import { listings } from "../api";
import { shopName } from "../shops";
import type { Listing } from "../types";

/** What the three shops have in stock (browse only: the agent picks for you). */
export function Listings({ refresh }: { refresh: unknown }) {
  const [items, setItems] = useState<Listing[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    listings("laptops").then(setItems, () => setError("Could not load listings."));
  }, [refresh]);

  return (
    <section className="panel listings">
      <h2>In the shops</h2>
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
            <span className="price">{Number(l.price.amount).toFixed(0)} TND</span>
          </li>
        ))}
      </ul>
    </section>
  );
}
