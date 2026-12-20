import { useEffect, useReducer } from "react";
import { liveUrl } from "./api";
import type { Escrow, Intent, LiveEvent, Market, Message, Session, Violation } from "./types";

export type Blocked = { party: string; violations: Violation[]; text: string };
/** knew: the competing offer the sender of a message knew about (strategic mode), by messageKey. */
export type Tracked = Session & { blocked?: Blocked; knew?: Record<string, string> };
export type Live = {
  sessions: Record<string, Tracked>;
  intents: Record<string, Intent>;
  escrows: Record<string, Escrow>;
  markets: Record<string, Market>;
};

type Action = { kind: "intent"; intent: Intent } | { kind: "event"; event: LiveEvent };

const EMPTY: Live = { sessions: {}, intents: {}, escrows: {}, markets: {} };

export const messageKey = (m: Message) => `${m.round}-${m.from}-${m.type}`;

function upsertSession(state: Live, session: Session): Live {
  const prev = state.sessions[session.sessionId];
  const sessions = { ...state.sessions, [session.sessionId]: { ...session, blocked: prev?.blocked, knew: prev?.knew } };
  return { ...state, sessions };
}

function reduce(state: Live, action: Action): Live {
  if (action.kind === "intent") {
    return { ...state, intents: { ...state.intents, [action.intent.intentId]: action.intent } };
  }
  const ev = action.event;
  if (ev.topic === "intent.updated") return reduce(state, { kind: "intent", intent: ev.data.intent });
  if (ev.topic.startsWith("escrow.")) {
    const e = (ev.data as { escrow: Escrow }).escrow;
    const prev = state.escrows[e.escrowId];
    if (prev && prev.done.length > e.done.length && e.status === "RUNNING") return state; // late event
    return { ...state, escrows: { ...state.escrows, [e.escrowId]: e } };
  }
  if ("market" in ev.data) {
    const m = ev.data.market;
    const prev = state.markets[m.marketId];
    if (prev && prev.revision >= m.revision) return state; // late event
    return { ...state, markets: { ...state.markets, [m.marketId]: m } };
  }
  if (ev.topic === "negotiation.message") {
    const s = state.sessions[ev.data.sessionId];
    if (!s) return state;
    const m = ev.data.message;
    if (s.messages.some((x) => messageKey(x) === messageKey(m))) return state;
    const knew = ev.data.bestOther ? { ...s.knew, [messageKey(m)]: ev.data.bestOther.amount } : s.knew;
    // The event carries only the message: whose turn it is now, and the round, follow from it.
    const open = s.status === "BUYER_TURN" || s.status === "SELLER_TURN";
    const fromBuyer = m.from.startsWith("buyer:");
    const status = open ? (fromBuyer ? "SELLER_TURN" : "BUYER_TURN") : s.status;
    const round = fromBuyer ? m.round : Math.min(m.round + 1, 6);
    const next = { ...s, status, round, knew, messages: [...s.messages, m] };
    return { ...state, sessions: { ...state.sessions, [s.sessionId]: next } };
  }
  if (ev.topic === "guardrail.violation") {
    const s = state.sessions[ev.data.sessionId];
    if (!s) return state;
    const { party, violations, text } = ev.data;
    const sessions = { ...state.sessions, [s.sessionId]: { ...s, blocked: { party, violations, text } } };
    return { ...state, sessions };
  }
  if ("session" in ev.data) return upsertSession(state, ev.data.session);
  return state;
}

/** Live state of the user's intents, their negotiations and escrows, pushed over a WebSocket. */
export function useLive(token: string) {
  const [live, dispatch] = useReducer(reduce, EMPTY);

  useEffect(() => {
    let ws: WebSocket | null = null;
    let retry = 0;
    let stopped = false;
    const connect = () => {
      ws = new WebSocket(liveUrl(token));
      ws.onopen = () => (retry = 0);
      ws.onmessage = (e) => dispatch({ kind: "event", event: JSON.parse(e.data) as LiveEvent });
      ws.onclose = () => {
        if (!stopped) setTimeout(connect, Math.min(1000 * 2 ** retry++, 10000));
      };
    };
    connect();
    return () => {
      stopped = true;
      ws?.close();
    };
  }, [token]);

  const trackIntent = (intent: Intent) => dispatch({ kind: "intent", intent });
  return { live, trackIntent };
}
