import { useEffect, useReducer } from "react";
import { liveUrl } from "./api";
import type { Escrow, Intent, LiveEvent, Session, Violation } from "./types";

export type Blocked = { party: string; violations: Violation[]; text: string };
export type Tracked = Session & { blocked?: Blocked };
export type Live = {
  sessions: Record<string, Tracked>;
  intents: Record<string, Intent>;
  escrows: Record<string, Escrow>;
};

type Action = { kind: "intent"; intent: Intent } | { kind: "event"; event: LiveEvent };

const EMPTY: Live = { sessions: {}, intents: {}, escrows: {} };

function upsertSession(state: Live, session: Session): Live {
  const prev = state.sessions[session.sessionId];
  const sessions = { ...state.sessions, [session.sessionId]: { ...session, blocked: prev?.blocked } };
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
  if (ev.topic === "negotiation.message") {
    const s = state.sessions[ev.data.sessionId];
    if (!s) return state;
    const m = ev.data.message;
    const dup = s.messages.some((x) => x.round === m.round && x.from === m.from && x.type === m.type);
    return dup ? state : upsertSession(state, { ...s, messages: [...s.messages, m] });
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
