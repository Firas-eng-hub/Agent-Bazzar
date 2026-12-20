import { shopName } from "../shops";
import type { Escrow, EscrowStep, Intent } from "../types";

const STEPS: [EscrowStep, string][] = [
  ["VERIFY", "Mandate verified"],
  ["LOCK", "Funds locked"],
  ["RESERVE", "Item reserved"],
  ["SHIP", "Shipped"],
  ["RELEASE", "Seller paid"],
];
const STATUS: Record<Intent["status"], string> = {
  STARTING: "Starting your agent…",
  NEGOTIATING: "Negotiating with the shops",
  DECIDED: "Best deal picked",
  NO_DEAL: "No deal",
};
const tnd = (a: string) => `${Number(a).toFixed(0)} TND`;

function stepState(e: Escrow, step: EscrowStep): string {
  if (e.done.includes(step)) return "done";
  if (e.failedStep === step) return "failed";
  if (e.status === "RUNNING" && STEPS[e.done.length]?.[0] === step) return "active";
  return "todo";
}

export function IntentPanel({ intent, escrow }: { intent: Intent; escrow?: Escrow }) {
  return (
    <section className={`panel intent intent-${intent.status.toLowerCase()}`}>
      <header className="row">
        <strong>
          Laptop under {tnd(intent.maxAmount.amount)} · {STATUS[intent.status]}
        </strong>
        <span className="muted small">
          {intent.mode === "strategic" && "Strategic negotiation · "}
          {intent.intentId}
        </span>
      </header>
      {intent.deal && (
        <p className="deal">
          {intent.deal.listingTitle} from {shopName(intent.deal.shopId)} at {tnd(intent.deal.price.amount)}{" "}
          <span className="muted small">({intent.deal.deliveryDays}-day delivery)</span>
        </p>
      )}
      {intent.reason && <p className="nodeal small">{intent.reason}</p>}
      {escrow && (
        <>
          <ol className="steps">
            {STEPS.map(([step, label]) => (
              <li key={step} className={stepState(escrow, step)}>
                {label}
              </li>
            ))}
          </ol>
          {escrow.status === "COMPLETED" && <p className="deal">Deal done. Receipt sent by email.</p>}
          {escrow.status === "REFUNDED" && (
            <p className="nodeal small">Refunded in full: {escrow.reason}</p>
          )}
          {escrow.status === "FAILED" && <p className="nodeal small">Stopped: {escrow.reason}</p>}
        </>
      )}
    </section>
  );
}
