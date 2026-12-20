// Mirrors libs/common (camelCase JSON). Amounts are strings with up to 3 decimals.
export type Money = { amount: string; currency: "TND" };

export type Listing = {
  id: string;
  shopId: string;
  title: string;
  category: string;
  specs: Record<string, string | number | boolean>;
  price: Money;
  stock: number;
};

export type MessageType = "OFFER" | "COUNTER" | "ACCEPT" | "REJECT" | "QUESTION";

export type Message = {
  sessionId: string;
  round: number;
  from: string;
  type: MessageType;
  price: Money | null;
  text: string;
};

export type Status = "BUYER_TURN" | "SELLER_TURN" | "AGREED" | "FAILED" | "BLOCKED";

export type Mode = "standard" | "strategic";

export type Session = {
  sessionId: string;
  listingId: string;
  listingTitle: string;
  listPrice: Money;
  shopId: string;
  status: Status;
  round: number;
  messages: Message[];
  agreedPrice: Money | null;
  reason: string | null;
  intentId?: string | null;
  mode?: Mode;
};

export type Mandate = {
  sub: string;
  intentId: string;
  maxAmount: string;
  currency: "TND";
  category: string;
  constraints: { minRamGb: number | null; deliverBy: string | null };
  exp: number;
  nonce: string;
};

export type MandateOut = { mandate: Mandate; status: "DRAFT" | "APPROVED"; jws: string | null };

export type Deal = {
  sessionId: string;
  listingId: string;
  listingTitle: string;
  shopId: string;
  price: Money;
  deliveryDays: number;
  shopRating: number;
};

export type Intent = {
  intentId: string;
  buyerId: string;
  category: string;
  maxAmount: Money;
  status: "STARTING" | "NEGOTIATING" | "DECIDED" | "NO_DEAL";
  sessionIds: string[];
  deal: Deal | null;
  escrowId: string | null;
  reason: string | null;
  mode?: Mode;
};

/** Strategic mode: a shop's price, binding until expiresAt (epoch seconds). */
export type FirmOffer = { sessionId: string; shopId: string; price: string; round: number; expiresAt: number };

export type Market = {
  marketId: string; // the intent id
  status: "OPEN" | "WON" | "NO_DEAL";
  offers: FirmOffer[]; // cheapest first
  win: { sessionId: string; price: string; acceptedBy: "buyer" | "seller" } | null;
  revision: number;
};

export type EscrowStep = "VERIFY" | "LOCK" | "RESERVE" | "SHIP" | "RELEASE";

export type Escrow = {
  escrowId: string;
  intentId: string;
  shopId: string;
  listingTitle: string;
  amount: Money;
  status: "RUNNING" | "COMPLETED" | "REFUNDED" | "FAILED";
  done: EscrowStep[];
  failedStep: EscrowStep | null;
  reason: string | null;
};

export type Violation = { rule: string; detail: string };

export type LiveEvent =
  | { topic: "negotiation.started" | "negotiation.agreed" | "negotiation.failed"; data: { session: Session } }
  | { topic: "negotiation.message"; data: { sessionId: string; message: Message; bestOther: Money | null } }
  | { topic: `market.${string}`; data: { market: Market } }
  | {
      topic: "guardrail.violation";
      data: { sessionId: string; party: string; violations: Violation[]; text: string };
    }
  | { topic: "intent.updated"; data: { intent: Intent } }
  | { topic: `escrow.${string}`; data: { escrow: Escrow } };
