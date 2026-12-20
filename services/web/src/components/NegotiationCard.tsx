import { useEffect, useRef } from "react";
import { messageKey, type Tracked } from "../live";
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

/** Strategic mode: why a session ended, seen from the buyer's side. */
const REASON: Record<string, string> = {
  "another shop won": "Another shop won this purchase",
  "rejected by buyer": "Your agent walked away from this shop",
};

export function NegotiationCard({ session: s, chosen }: { session: Tracked; chosen?: boolean }) {
  const shop = shopName(s.shopId);
  const strategic = s.mode === "strategic";
  const chat = useRef<HTMLOListElement>(null);
  useEffect(() => {
    chat.current?.scrollTo({ top: chat.current.scrollHeight }); // keep the newest message in view
  }, [s.messages.length]);
  return (
    <article className={`card ${strategic ? "strategic " : ""}status-${s.status.toLowerCase()}${chosen ? " chosen" : ""}`}>
      <header>
        <div>
          <strong>{s.listingTitle}</strong>
          <span className="muted small">
            {shop} · listed at {tnd(s.listPrice.amount)} · round {s.round}/6
          </span>
        </div>
        <span className="badge">{strategic && s.status === "FAILED" ? "Not chosen" : LABEL[s.status]}</span>
      </header>
      <ol className="chat" ref={chat}>
        {s.messages.map((m, i) => {
          const mine = m.from.startsWith("buyer:");
          const knew = s.knew?.[messageKey(m)];
          const before = i > 0 ? s.knew?.[messageKey(s.messages[i - 1])] : undefined;
          return (
            <li key={messageKey(m)} className={mine ? "mine" : "theirs"}>
              <span className="who small">
                {mine ? "Your agent" : shop} · {m.type}
                {m.price && <b> {tnd(m.price.amount)}</b>}
              </span>
              <p>{m.text}</p>
              {knew && knew !== before && (
                <span className="knew small">Knew of a rival offer at {tnd(knew)}</span>
              )}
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
        <footer className="nodeal small">{(strategic && REASON[s.reason]) || s.reason}</footer>
      )}
    </article>
  );
}
