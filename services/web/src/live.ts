import { useEffect, useReducer } from "react";
import { getNegotiation, liveUrl } from "./api";
import type { LiveEvent, Session, Violation } from "./types";

export type Blocked = { party: string; violations: Violation[]; text: string };
export type Tracked = Session & { blocked?: Blocked };
export type Sessions = Record<string, Tracked>;

type Action = { kind: "upsert"; session: Session } | { kind: "event"; event: LiveEvent };

function reduce(state: Sessions, action: Action): Sessions {
  if (action.kind === "upsert") {
    const prev = state[action.session.sessionId];
    return { ...state, [action.session.sessionId]: { ...action.session, blocked: prev?.blocked } };
  }
  const ev = action.event;
  if (ev.topic === "negotiation.message") {
    const s = state[ev.data.sessionId];
    if (!s) return state;
    const m = ev.data.message;
    const dup = s.messages.some((x) => x.round === m.round && x.from === m.from && x.type === m.type);
    return dup ? state : { ...state, [s.sessionId]: { ...s, messages: [...s.messages, m] } };
  }
  if (ev.topic === "guardrail.violation") {
    const s = state[ev.data.sessionId];
    if (!s) return state;
    const { party, violations, text } = ev.data;
    return { ...state, [s.sessionId]: { ...s, blocked: { party, violations, text } } };
  }
  return reduce(state, { kind: "upsert", session: ev.data.session });
}

/** Live negotiation state: REST for the initial view, WebSocket events afterwards. */
export function useSessions(token: string) {
  const [sessions, dispatch] = useReducer(reduce, {});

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

  const track = (s: Session) => dispatch({ kind: "upsert", session: s });
  const refresh = async (id: string) => track(await getNegotiation(token, id));
  return { sessions, track, refresh };
}
