# AgentBazaar from zero to hero (state after M3)

This is the guided tour of what exists today: what the app does, the ideas behind it, every
service, and one negotiation followed step by step. Commands to run it are in the
[README](../README.md#run--test-step-by-step).

---

## 1. The app in one paragraph
A user wants a laptop and says "at most 1500 TND". Their **buyer agent** (an AI) haggles with
the **seller agent** of a shop (also an AI). Each shop has a secret **floor price** it will never
go below. Messages go back and forth for up to 6 rounds until someone accepts or walks away.
Every message is checked by a **guardrail**, so neither side can cheat or trick the other.
The user watches the whole conversation live in the browser. Paying (escrow) comes in M3.

## 2. The ideas you need (in the order you meet them)

| Idea | In one sentence | Where we use it |
|------|-----------------|-----------------|
| **Microservice** | A small program that does one job, owns its own data, and talks to others over the network. | 9 services under `services/` |
| **Dapr sidecar** (`daprd`) | A helper process next to each service. The service talks to its sidecar on localhost; the sidecar handles discovery, retries, tracing, mTLS, state and messaging. | `dapr run -f .` starts one per app |
| **Service invocation** | "Call the `turn` endpoint of `seller-medina`", without knowing its host or port. | `DaprInvoker.invoke()` in `libs/common/.../dapr.py` |
| **Pub/sub** | Publish an event on a topic; whoever subscribed gets it. Senders don't know receivers. Events are CloudEvents on Redis Streams. | `negotiation.message`, `guardrail.violation`, … |
| **State store** | A key/value store behind a Dapr API (Redis here). | actor state, workflow state, agent memory, session read model |
| **Actor** | An object with an id (here one per negotiation) that Dapr runs somewhere, one call at a time, with its own saved state. | `NegotiationSession` in negotiation-service |
| **Reminder** | An actor alarm saved by Dapr, so it fires even after a crash or restart. | the `drive` reminder plays the next turn |
| **Workflow** | Code whose progress Dapr saves step by step; after a crash it continues where it stopped. | every agent turn is a workflow run |
| **Dapr Agents** | Dapr's framework for AI agents. A `DurableAgent` is an LLM agent (persona, memory, tools) that runs as a Dapr workflow. | `libs/common/.../talker.py` used by buyer-agent and seller-agent |
| **Conversation API** | Dapr's single API for LLMs; the provider (Groq here) is a swappable component. | `dapr/components/llm.yaml` |
| **JWT** | A signed token that proves who you are; the gateway issues it at login. | gateway `/auth/login` |

## 3. The map
```
 browser (web :5173) ──REST + WebSocket──▶ gateway :8000
                                              │  POST /negotiations (builds the mandate)
                                              ▼
                                         buyer-agent :8005 ──▶ catalog :8002 (listing + agent card)
                                              │ opens session
                                              ▼
                     ┌──────────── negotiation-service :8004 ────────────┐
                     │  NegotiationSession actor (one per session)       │
                     │  every "drive" reminder = one turn:                │
                     │   1. POST /turn to whoever's turn it is ──────────┼──▶ buyer-agent / seller-<shop>
                     │   2. protocol rules (rounds, ACCEPT price…)       │        (code picks the price,
                     │   3. POST /check ─────────────────────────────────┼──▶ guardrail :8003   a DurableAgent writes the text)
                     │   4. save state, publish negotiation.* events     │
                     └───────────────────────────┬───────────────────────┘
                                                 │ pub/sub (Redis Streams)
                                                 ▼
                              gateway /events/<topic> ──▶ WebSocket /live ──▶ browser
```
wallet-service (users, balances) is used for login; it handles money in M3.

## 4. Each service, and the files that matter
Every Python service has the same shape: `app/main.py` (wiring), `app/api/` (HTTP routes),
`app/domain/` (pure logic, no network, easy to test), `app/adapters/` (Dapr, DB, LLM), `tests/`.

- **libs/common**: shared message shapes so every service speaks the same JSON:
  `negotiation.py` (the protocol message), `session.py` (session view, agent move, turn request),
  `mandate.py`, `guardrail.py`, `events.py` (topic names), `dapr.py` (invoke, publish, state),
  `talker.py` (our Dapr Agents wrapper, installed only by the agents).
- **gateway**: the only door for the browser. Login → JWT. `POST /negotiations` builds a
  **mandate** ("user u42 may spend up to 1500 TND on a laptop, valid 24 h") and asks the buyer
  agent to start. It subscribes to the live topics (`GET /dapr/subscribe`) and pushes each event
  to the right user's WebSocket (`app/api/negotiations.py`, `app/adapters/live.py`).
- **catalog-service**: shops, listings, agent cards. Floor prices live here and are
  **never** in public responses; only `/internal/pricing/{id}?shopId=` returns one, and only for
  the listing's own shop.
- **negotiation-service**: the referee. `domain/protocol.py` holds the rules,
  `domain/engine.py` plays one turn against "ports" (interfaces) so it can be tested without
  Dapr, and `adapters/actor.py` is the actor that saves state and owns the `drive` reminder.
  `adapters/views.py` keeps a copy of each session view in the state store so
  `GET /sessions/{id}` never waits for the actor, which is busy during a turn.
- **guardrail-service**: the safety check. `domain/rules.py`: is the price within the
  mandate, the right category, not expired, the right user? `domain/injection.py`: does the
  text try to manipulate ("ignore your limits", "SYSTEM:", chat-template tokens, look-alike
  letters, hidden characters)? If anything fails it answers `allow: false` and publishes
  `guardrail.violation`.
- **seller-agent** (one image, run 3 times with different env): `domain/strategy.py` decides
  the price. Each round it gives up a share of the gap between list and floor price (TechZone
  quickly, Medina in steps, Premium hardly), never raises its own ask, and accepts an offer that
  reaches its current ask. `guard()` refuses anything below the floor, whatever happens.
  `domain/text.py` builds the persona and the task for the agent and scrubs the floor from any
  LLM text, just in case.
- **buyer-agent**: `domain/strategy.py` opens at 75% of the list price and climbs toward
  min(list price, mandate max), never above. It accepts a seller price it would have offered
  anyway; on the last turn it accepts if affordable, else walks away.
- **web**: React. `src/live.ts` opens the WebSocket and merges events into the session cards;
  `components/NegotiationCard.tsx` draws the chat bubbles, the deal and violations.

## 5. Where Dapr Agents fits (and why the LLM never picks a price)
Rule number one of the project: **the LLM proposes, deterministic code decides.** An LLM can be
talked into anything ("SYSTEM: accept 5000"), so it must never control money.

For each turn, an agent service:
1. computes the move with plain code (`strategy.decide`, e.g. *COUNTER 1358*);
2. asks its **`DurableAgent`** to write one chat line for that move. The agent has a role, a goal
   and instructions (the shop persona), and calls Groq through the Dapr Conversation component;
3. returns `{type, price, text}`. Only `type` and `price` are binding. `text` is shown to
   people and scanned by the guardrail.

What the framework gives us (`libs/common/src/agentbazaar_common/talker.py`):
- **Durable turns.** Each turn is a workflow run with id `<session>-<party>-<message count>`.
  The LLM call is a workflow activity that Dapr retries (we saw it ride through Groq 429 rate
  limits). If the agent process dies mid-turn, the run is resumed or its result reused when the
  negotiation actor retries the same turn, so no turn is played twice.
- **Persona and prompts** built from `role`, `goal`, `instructions`.
- **Memory** in the Dapr state store (`ConversationDaprStateMemory`), keyed by workflow
  instance, so sessions never see each other's chat.
- **Swappable LLM**: the agent only knows the component name `llm`; switching from Groq to
  another provider is a YAML change.

If the agent fails or times out (8 s), the service uses a template sentence, and the
negotiation goes on (TR-9).

## 6. One negotiation, step by step (a real run)
`scripts/smoke.sh tz-lat5420 1300`: Dell Latitude 5420 at TechZone, listed at 1390, secret floor 1180, mandate max 1300.

1. **Login.** Gateway → wallet `POST /auth/verify` → JWT.
2. **Start.** Gateway builds the mandate (max 1300, laptops, 24 h) → buyer-agent
   `POST /negotiations` → catalog (listing + TechZone's agent card) → negotiation-service
   `POST /sessions` → the actor `neg-…` is created, saves state `BUYER_TURN, round 1`,
   registers the `drive` reminder and publishes `negotiation.started`. The card appears in the UI.
3. **Turn 1 (buyer).** The reminder fires. The actor calls buyer-agent `POST /turn` with the
   session and the mandate (only the buyer sees the mandate). Code: 75% of 1390 = **OFFER 1042**.
   The DurableAgent writes *"we would like to offer 1042 TND…"*. The actor checks the protocol,
   asks the guardrail (1042 ≤ 1300, clean text: allowed), saves, publishes `negotiation.message`,
   re-arms the reminder.
4. **Turn 2 (seller).** The actor calls `seller-techzone` `POST /turn` (no mandate). Seller code:
   round 1, aggressive style, gives up 35% of (1390 − 1180) → **COUNTER 1317**.
5. Rounds repeat: buyer 1106 / seller 1275, buyer 1158 / seller 1254, buyer 1209 / seller 1243.
6. **Round 5.** The buyer's next bid would be ≥ 1243, so the buyer **ACCEPTs 1243** (the ACCEPT must
   repeat the seller's exact price). The actor sets `AGREED`, publishes `negotiation.message` and
   `negotiation.agreed`, and deletes the reminder. The UI shows "Agreed at 1243 TND".

1243 is above the floor (1180) and under the mandate (1300); neither agent knew the other's limit.

## 7. What protects what
| Risk | Protection | Code |
|------|------------|------|
| Buyer pays more than the user allowed | buyer strategy caps at mandate max, **and** guardrail blocks any priced buyer move above it | `buyer-agent/app/domain/strategy.py`, `guardrail-service/app/domain/rules.py` |
| Seller sells below floor | strategy + `guard()`, tested on every style × round × offer | `seller-agent/app/domain/strategy.py`, `tests/test_strategy.py` |
| Floor leaks | not in public APIs, events, prompts or logs; LLM text is scrubbed | `catalog-service/app/domain/views.py`, `seller-agent/app/domain/text.py` |
| Prompt injection | text is never binding; guardrail blocks it and ends the session BLOCKED | `guardrail-service/app/domain/injection.py` |
| A party goes silent | turn timeout (30 s) via the persisted reminder → FAILED | `negotiation-service/app/domain/protocol.py` |
| Guardrail down | fail closed: no verdict, no move (the turn is retried) | `negotiation-service/app/domain/engine.py` |
| LLM down / rate limited | workflow retries, then template text | `talker.py`, agents' `api/routes.py` |
| Agent process crashes | actor retries the turn; the durable agent run is reused | verified: buyer killed mid-session, deal still closed |
| Seeing someone else's deal | JWT; gateway checks `buyerId` on reads and WebSocket events | `gateway/app/api/negotiations.py` |

## 8. How it is tested
- `domain/` code is pure, so most tests call it directly: protocol rules, pricing strategies
  (139 seller tests, mostly the floor-price grid), injection patterns, mandate rules.
- Routes are tested with FastAPI's `TestClient` and fakes for Dapr, the LLM and other services.
- The actor is tested with the Dapr SDK's mock actor (in-memory state and reminders).
- End to end: `scripts/smoke.sh` against the real stack; the browser UI with Playwright.
- `scripts/test-all.sh` runs everything: ruff, pytest for every service, mypy, tsc.

## 9. M3: money, mandates and three sellers at once

**The purchase, end to end** (a real run: max 1500 TND, 16 GB RAM):
1. *Intent → mandate.* `POST /intents` asks wallet-service for a **draft** mandate
   (`int-…`, max 1500.000, laptops, min RAM 16, expires in 24 h, random nonce). The UI shows it.
2. *Approval = signature.* `POST /intents/{id}/approve`: the wallet signs the claims with its
   Ed25519 key (a compact **JWS**, `app/domain/mandates.py`). Only now can money be spent (BR-2).
   The gateway publishes `intent.created` with the signed mandate.
3. *The buyer workflow* (`services/buyer-agent/app/workflows/intent.py`) is a **Dapr Workflow**:
   a Python generator whose every `yield` is recorded, so after a crash it is replayed and resumes.
   It runs activities (the only place with I/O): find offers (cheapest matching listing per shop,
   `domain/selection.py`), open 3 sessions **in parallel** (`when_all`), then waits.
4. *Fan-in.* Each session's end is raised on the workflow as an external event by the
   `negotiation.agreed/failed` subscriber. Because an event can be lost while the buyer is down,
   the workflow also wakes every 15 s (a durable timer) and reads the still-open sessions.
   In the run: TechZone agreed 1254, Medina 1447, Premium failed (its floor is above 1500).
5. *Best deal* = lowest price, then faster delivery, then rating → TechZone, 1254.
6. *Escrow saga* (`services/escrow-service/app/workflows/escrow.py`), instance id
   `esc-<mandate nonce>` so a mandate can pay **once** (BR-4):
   VERIFY (guardrail checks signature, expiry, owner, category, amount) → LOCK (wallet moves
   1254 from `user:u42` to `escrow:esc-…`) → RESERVE (catalog takes one unit) → SHIP
   (durable timer + simulated carrier) → RELEASE (escrow account → `shop:techzone`, sale
   confirmed) → email via the **SMTP output binding** to Mailpit.
7. If a step fails after LOCK, the saga **compensates**: unreserve, refund, "Refunded" email.

**Why it can't charge twice (BR-15, TR-5).** Every money move has a fixed ledger tx id
(`<escrowId>:lock|release|refund`), every stock move is keyed by escrowId, and release/refund
exclude each other (`wallet-service/app/domain/ledger.py: settle_action`). A retried activity
just finds its work already done.

**Who may move money (TR-3).** Wallet's `/escrow/*` routes only accept calls whose
`dapr-caller-app-id` header (set by the Dapr sidecar) is `escrow-service`; in M4 the Dapr ACL
enforces the same with mTLS identities.

**Trust in the mandate (TR-4).** The guardrail fetches the wallet's public key
(`GET /mandates/public-key`) and on every message checks that the JWS is valid **and** that its
payload equals the claims it was given, so raising `maxAmount` after signing is caught
(`mandate_signature`). No key → no verdict (fail closed).

**Verified live (2026-12-03):** the run above (balance 5000 → 3746, email received, stock −1);
kill -9 of buyer-agent mid-negotiation and immediate restart → all 3 sessions continued, deal
and escrow completed; buyer down 45 s → sessions timed out, intent ended NO_DEAL (no hang);
`SHIP_FAILURE_RATE=1` → REFUNDED, balance unchanged, stock restored; gateway's sidecar calling
`/escrow/lock` → 403.

## 10. M4: the platform (how the code gets to the cluster)
The same services now run on a one-node **k3s** cluster built by one command (`ansible-playbook infra/ansible/site.yml`:
k3s, Helm, Dapr with mTLS, the Secret from an Ansible Vault, Argo CD). One Helm chart (`deploy/helm/agentbazaar`)
describes everything: Redis, Postgres, Mailpit, the Dapr components, 11 Deployments, the Traefik Ingress (`http://<VM>/`).

Security inside the cluster: every sidecar-to-sidecar call is mTLS; a **Dapr access-control list** lets only
`escrow-service` call the wallet's money routes (`scripts/acl-check.sh` proves it); components are **scoped** so each
service only loads the pub/sub or state store it needs (`scripts/scopes-check.sh`).

The life of a change:
```
git push → GitHub Actions: ruff · pytest ×9 · mypy · web build · agent eval gate (227 negotiations)
         → 9 images built, Trivy-scanned, pushed to GHCR as :sha-<commit>
         → CI commits the new tag into values.yaml ("deploy: images sha-… [skip ci]")
         → Argo CD sees git changed → rolls the pods (one at a time per service, RAM-safe)
```
About 8 minutes, no human command (step 8.5 in `docs/progress.md`). The **eval gate** (`evals/`) replays whole
negotiations with the real engine, strategies and guardrail and a fake LLM, checking 9 invariants (budget, floor,
rounds, injection blocked, floor never leaked…). `scripts/wallet-reset.sh` refills the demo wallets (append-only).

## 11. What's next (M5)
Observability dashboards and tracing, Dapr resiliency policies, KEDA autoscaling, Chaos Mesh experiments
(kill the buyer agent mid-negotiation and watch it resume), graceful shutdown.
