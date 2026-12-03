import type { Tracked } from "../live";
import { shopName } from "../shops";
import type { Status } from "../types";

const LABEL: Record<Status, string> = {
  BUYER_TURN: "Your agent is thinking",
  SELLER_TURN: "Seller is thinking",
  AGREED: "Deal",
  FAILED: "No deal",
  BLOCKED: "Blocked",
};

const tnd = (amount: string) => `${Number(amount).toFixed(0)} TND`;

export function NegotiationCard({ session: s, chosen }: { session: Tracked; chosen?: boolean }) {
  const shop = shopName(s.shopId);
  return (
    <article className={`card status-${s.status.toLowerCase()}${chosen ? " chosen" : ""}`}>
      <header>
        <div>
          <strong>{s.listingTitle}</strong>
          <span className="muted small">
            {shop} · listed at {tnd(s.listPrice.amount)} · round {s.round}/6
          </span>
        </div>
        <span className="badge">{LABEL[s.status]}</span>
      </header>
      <ol className="chat">
        {s.messages.map((m) => {
          const mine = m.from.startsWith("buyer:");
          return (
            <li key={`${m.round}-${m.from}-${m.type}`} className={mine ? "mine" : "theirs"}>
              <span className="who small">
                {mine ? "Your agent" : shop} · {m.type}
                {m.price && <b> {tnd(m.price.amount)}</b>}
              </span>
              <p>{m.text}</p>
            </li>
          );
        })}
      </ol>
      {s.blocked && (
        <div className="violation">
          <strong>Guardrail blocked a {s.blocked.party} message</strong>
          <span className="small">{[...new Set(s.blocked.violations.map((v) => v.rule))].join(", ")}</span>
          <q>{s.blocked.text}</q>
        </div>
      )}
      {s.status === "AGREED" && s.agreedPrice && (
        <footer className="deal">
          Agreed at {tnd(s.agreedPrice.amount)}
          {chosen && " · picked by your agent"}
        </footer>
      )}
      {(s.status === "FAILED" || s.status === "BLOCKED") && s.reason && (
        <footer className="nodeal small">{s.reason}</footer>
      )}
    </article>
  );
}
