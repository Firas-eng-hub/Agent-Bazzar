# AgentBazaar: Foundations

Phase 0: understand what we're building before writing distributed code.
Each section explains a concept and then shows where it shows up in AgentBazaar.
The full design lives in `../../docs/ARCHITECTURE.md`.

---

## 1. Client/server: frontend, backend, HTTP, REST, JSON

**Client/server:** a *client* sends a request and a *server* answers it. The client starts every exchange. The server waits and serves many clients.

- **Frontend:** the code running in the user's browser (HTML/CSS/JS). It draws the UI and calls the backend. It is never trusted: users can change anything it sends.
- **Backend:** the code running on our servers. It holds the data, enforces the rules and talks to other systems.
- **HTTP:** the request/response protocol of the web. A request has a **method** (`GET`, `POST`, `PUT`, `PATCH`, `DELETE`), a **path** (`/listings/42`), **headers** (`Authorization`, `Content-Type`) and an optional **body**. A response has a **status code** and a body.
- **REST:** a style for HTTP APIs. Each thing is a **resource** with a URL; the HTTP method says what to do with it. The server keeps no session between requests (each request carries its own auth token).
- **JSON:** the text format for request and response bodies: `{"amount": 1350, "currency": "TND"}`.

| Status | Meaning | AgentBazaar example |
|--------|---------|---------------------|
| 200 OK | success with a body | `GET /wallet` returns the balance |
| 201 Created | a resource was created | `POST /intents` creates an intent |
| 202 Accepted | accepted, work continues later | starting a negotiation (it takes minutes) |
| 400 Bad Request | invalid input | negative max amount |
| 401 / 403 | not logged in / not allowed | a buyer-agent calling wallet directly (403) |
| 404 Not Found | no such resource | unknown listing id |
| 409 Conflict | state conflict | item already reserved |
| 500 | server bug | — |

**In AgentBazaar:**
```
Browser (web, React) ──HTTPS + JSON──▶ gateway (FastAPI) ──▶ backend services
```
Example REST API on the gateway:

| Method + path | Does |
|---------------|------|
| `POST /auth/login` | returns a JWT |
| `POST /intents` | "buy me a laptop under 1500 TND" |
| `POST /intents/{id}/mandate/approve` | user signs the spending mandate |
| `GET /negotiations?intentId=…` | list sessions and their state |
| `GET /orders/{id}` | order and escrow status |
| `GET /wallet` | balance and ledger |
| `WS /live` | WebSocket: pushes live negotiation messages |

REST alone can't push updates to the browser (the client always asks first). That's why the live negotiation view uses a **WebSocket**.

---

## 2. Monolith vs. microservices

| | Monolith | Microservices |
|---|----------|---------------|
| Shape | one app, one deployable, usually one DB | many small apps, each deployed alone, each owns its data |
| Calls between parts | function calls (fast, can't fail on the network) | network calls (slow, can fail, need retries/timeouts) |
| Transactions | one DB transaction covers everything | no shared transaction → **sagas** + compensation |
| Scaling | scale the whole app | scale only the busy service |
| Failure | one bug can crash everything | failure stays in one service (if designed well) |
| Tech | one language/stack | each service can pick its own |
| Cost | simple to build, test, deploy, debug | needs service discovery, tracing, CI per service, k8s… |

**Rule of thumb:** start with a monolith unless you have a reason. Microservices trade code complexity for operational complexity.

**Why AgentBazaar is microservices anyway** (see `decisions/0001-microservices.md`):
1. It's the course goal (Dapr, Kubernetes, CI/CD).
2. Parts have really different needs: agents are Python + LLM, slow, and need many replicas; the wallet must be strict and must be isolated.
3. Security boundary: only `escrow-service` can touch `wallet-service`. In a monolith any code could call the wallet function.
4. Failure isolation: an LLM outage must not take down the wallet.

**Each service owns its data.** `catalog-service` is the only one that reads/writes the catalog DB. Others must ask it through its API or listen to its events. No shared tables.

---

## 3. Synchronous calls vs. asynchronous events

**Synchronous (request/response):** A calls B and **waits** for the answer.
- `+` simple, you get the result right away (or an error).
- `−` A is stuck while B is slow; if B is down, A fails too (**temporal coupling**). Chains of calls multiply latency and failure risk.

**Asynchronous (events / messages):** A publishes "something happened" to a broker and **moves on**. Whoever cares subscribes.
- `+` A doesn't know or wait for consumers; B can be down and catch up later; easy to add consumers.
- `−` **eventual consistency** (the UI may lag), harder to debug, messages can arrive twice or out of order → consumers must be **idempotent**.

**Choosing:**
- Need an answer to continue? → **sync** (Dapr service invocation).
- Telling others a fact that already happened? → **async** (Dapr pub/sub). Events are named in the past tense: `escrow.completed`.

| Interaction | Style | Why |
|-------------|-------|-----|
| gateway → wallet: issue mandate | sync | the user waits for the mandate to sign |
| buyer-agent → catalog: search | sync | the agent needs the results now |
| negotiation → guardrail: check message | sync | the message can't go through until it's allowed |
| escrow → wallet: lock funds | sync (in a workflow) | the saga must know if it worked |
| negotiation → `negotiation.message` → gateway → UI | async | live feed; UI being slow must not slow the negotiation |
| escrow → `escrow.completed` → catalog, email, gateway | async | many consumers; escrow doesn't care who listens |
| agents → `agent.llm_usage` → metrics | async | fire and forget |

---

## 4. Stateful vs. stateless services

- **Stateless:** keeps nothing in memory between requests. Every request carries what it needs (e.g. a JWT); data lives in a DB. Any replica can serve any request → kill it, restart it, run 10 copies, it doesn't matter.
- **Stateful:** remembers things between requests (a conversation, a game, a counter in memory). Requests must reach the instance that holds the state, and that state is lost if the process dies… unless it's saved somewhere durable.

**Golden rule:** make services stateless and push state into a store (DB, Redis). When you *must* be stateful, use a framework that persists the state for you.

| Service | Kind | Where the state lives |
|---------|------|----------------------|
| web, gateway | stateless | JWT in each request |
| guardrail | stateless | policies loaded from config |
| wallet, catalog | stateless code, stateful data | PostgreSQL |
| negotiation-service | **stateful** (1 actor = 1 session) | Dapr actor state in Redis; Dapr routes each session to one actor |
| buyer-agent, escrow | **stateful** (long workflows) | Dapr Workflow history in Redis → survives pod kills |
| seller-agent | stateful (memory of the chat) | Dapr state store |

This is what makes demo step 3 work: kill the buyer-agent pod, it restarts and **replays its workflow history** from Redis, so it continues the same negotiation.

---

## 5. Business vs. technical requirements

See `business-rules.md`. Short version:
- **Business requirement:** what the system must do for users and the business, in their words. "A buyer never pays more than the mandate's max amount."
- **Technical requirement:** how the system must behave or be built. "Wallet calls time out after 2 s", "runs on a 7 GB VM", "p95 LLM latency < 5 s".

---

## 6. UML diagrams

See `diagrams/`:
- `diagrams/sequence-buy-laptop.md`: sequence diagram of the main flow.
- `diagrams/state-negotiation.md`: state diagram of a negotiation session.
- `diagrams/state-escrow.md`: state diagram of an escrow (the saga).
- `diagrams/uml-cheatsheet.md`: how to read and write both diagram types.
