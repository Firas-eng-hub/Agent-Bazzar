import { useEffect, useState } from "react";
import type { Tracked } from "../live";
import { shopName } from "../shops";
import type { Market } from "../types";

const tnd = (a: string | number) => `${Number(a).toFixed(0)} TND`;

/** Seconds since the epoch, refreshed while the market is open (for the countdowns). */
function useNow(running: boolean): number {
  const [now, setNow] = useState(() => Date.now() / 1000);
  useEffect(() => {
    if (!running) return;
    const id = setInterval(() => setNow(Date.now() / 1000), 500);
    return () => clearInterval(id);
  }, [running]);
  return now;
}

function headline(market: Market, sessions: Tracked[], now: number): string {
  const shop = (id: string) => shopName(sessions.find((s) => s.sessionId === id)?.shopId ?? "a shop");
  if (market.win) return `${shop(market.win.sessionId)} won at ${tnd(market.win.price)}`;
  if (market.status === "NO_DEAL") return "No shop won this purchase";
  const best = market.offers.find((o) => o.expiresAt > now);
  return best ? `Best offer: ${tnd(best.price)} from ${shopName(best.shopId)}` : "Waiting for a firm offer";
}

/** Strategic mode: the three shops side by side, competing for one purchase. */
export function MarketPanel({ market, sessions }: { market: Market; sessions: Tracked[] }) {
  const open = market.status === "OPEN";
  const now = useNow(open);
  const valid = market.offers.filter((o) => o.expiresAt > now);
  const winner = sessions.find((s) => s.sessionId === market.win?.sessionId);

  const standing = (s: Tracked): [string, string] => {
    if (market.win?.sessionId === s.sessionId) return ["won", "Won"];
    if (s.status === "BLOCKED") return ["out", "Blocked"];
    if (!open) return ["out", "Lost"];
    if (s.status === "FAILED") return ["out", "Out"];
    const rank = valid.findIndex((o) => o.sessionId === s.sessionId);
    if (rank === 0) return ["best", "Best offer"];
    return rank > 0 ? ["beaten", "Beaten"] : ["waiting", "No firm offer"];
  };

  return (
    <section className="panel market">
      <h2 aria-live="polite">{headline(market, sessions, now)}</h2>
      <table>
        <thead>
          <tr>
            <th>Shop</th>
            <th>Standing</th>
            <th className="num">Firm price</th>
            <th className="num">Holds for</th>
          </tr>
        </thead>
        <tbody>
          {sessions.map((s) => {
            const [kind, label] = standing(s);
            const offer = valid.find((o) => o.sessionId === s.sessionId);
            const price = kind === "won" ? market.win?.price : open ? offer?.price : undefined;
            return (
              <tr key={s.sessionId} className={kind}>
                <td>{shopName(s.shopId)}</td>
                <td>{label}</td>
                <td className="num">{price ? tnd(price) : "–"}</td>
                <td className="num">{open && offer ? `${Math.ceil(offer.expiresAt - now)} s` : "–"}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
      {winner && market.win && (
        <p className="small">
          {tnd(Number(winner.listPrice.amount) - Number(market.win.price))} under the list price of{" "}
          {tnd(winner.listPrice.amount)}, decided in round {winner.messages.at(-1)?.round ?? winner.round}.
        </p>
      )}
    </section>
  );
}
