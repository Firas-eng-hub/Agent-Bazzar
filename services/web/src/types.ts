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
};

export type Violation = { rule: string; detail: string };

export type LiveEvent =
  | { topic: "negotiation.started" | "negotiation.agreed" | "negotiation.failed"; data: { session: Session } }
  | { topic: "negotiation.message"; data: { sessionId: string; message: Message } }
  | {
      topic: "guardrail.violation";
      data: { sessionId: string; party: string; violations: Violation[]; text: string };
    };
