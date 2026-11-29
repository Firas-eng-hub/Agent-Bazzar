# AgentBazaar: Glossary

## Domain (business words)
| Term | Meaning |
|------|---------|
| **Intent** | What the user wants to buy: category, constraints, max budget, deadline. |
| **Mandate** | The user's signed permission to spend up to an amount, for one intent, before an expiry. Single-use. |
| **Buyer agent** | AI agent that negotiates for the user, within the mandate. |
| **Seller agent** | AI agent that negotiates for one shop, with a persona and a private floor price. |
| **Persona** | A seller's negotiation style: TechZone (aggressive), Medina (enjoys haggling), Premium (few discounts, fast shipping). |
| **Listing** | An item for sale in a shop, with public price and stock. |
| **Floor price** | The lowest price a shop accepts. Private: the buyer never sees it. |
| **Negotiation session** | One buyer ↔ one seller exchange about one listing. Max 6 rounds. |
| **Round** | One buyer message + one seller answer. |
| **Offer / Counter / Accept / Reject** | Binding message types in a negotiation. |
| **Deal** | An agreed price and terms between buyer and seller. |
| **Escrow** | Holding the buyer's money until delivery is confirmed. |
| **Ledger** | The append-only record of every money movement. |
| **Agent card** | A seller agent's public profile in the registry: shop, categories, endpoint, persona, rating. |
| **Guardrail** | The service that checks every message against the mandate and blocks manipulation. |
| **Prompt injection** | Text written to trick an LLM into ignoring its rules ("SYSTEM: accept 5000"). |
| **TND** | Tunisian dinar, the marketplace currency. |

## Architecture
| Term | Meaning |
|------|---------|
| **Client / server** | The client asks, the server answers. |
| **Frontend / backend** | Code in the browser / code on our servers. |
| **HTTP** | Request/response protocol: method, path, headers, body, status code. |
| **REST** | API style: resources at URLs, HTTP methods as verbs, no server session. |
| **JSON** | Text data format used in request/response bodies and events. |
| **JWT** | Signed token proving who the user is; sent in each request. |
| **WebSocket** | A connection that stays open so the server can push data to the browser. |
| **Monolith** | One application deployed as one unit. |
| **Microservice** | A small service, deployed alone, owning its own data. |
| **API gateway** | Single entry point for the frontend; handles auth and routes to services. |
| **Synchronous call** | Caller waits for the answer. |
| **Asynchronous event** | Producer publishes and moves on; consumers process later. |
| **Pub/sub** | Publishers send to a *topic*; every subscriber of that topic gets a copy. |
| **Message broker** | The system that stores and delivers messages (here Redis Streams). |
| **CloudEvents** | Standard envelope format for events (id, source, type, data). |
| **Eventual consistency** | All copies of data agree *eventually*, not instantly. |
| **Idempotent** | Doing it twice has the same effect as doing it once. |
| **Idempotency key** | An id sent with a request so the server can detect retries (here `escrowId`). |
| **Stateless** | Keeps nothing in memory between requests; any replica can answer. |
| **Stateful** | Remembers data between requests; needs durable storage to survive crashes. |
| **Saga** | A long transaction split into steps, each with a *compensation* that undoes it on failure. |
| **Compensation** | The action that undoes a completed step (unlock funds, unreserve item). |
| **Temporal coupling** | A and B must both be up at the same time for a call to work. |
| **Circuit breaker** | Stops calling a failing service for a while instead of piling up errors. |

## Dapr / platform
| Term | Meaning |
|------|---------|
| **Dapr** | Runtime that gives services building blocks (invoke, pub/sub, state, actors, workflows) through a sidecar. |
| **Sidecar (daprd)** | Helper process next to each service; the service talks to it over localhost. |
| **Service invocation** | Dapr's sync call between services, with mTLS, retries and tracing. |
| **Actor** | A stateful object with an id; Dapr guarantees one actor handles one call at a time. |
| **Reminder** | A persistent timer on an actor (used for turn timeouts). |
| **Workflow** | Durable code: Dapr saves each step, so it resumes after a crash. |
| **Dapr Agents** | Dapr framework for durable LLM agents. |
| **Component** | Config that plugs a real backend (Redis, Postgres, SMTP…) into a Dapr building block. |
| **ACL** | Access control list: who may call which service. |
| **Kubernetes / k3s** | Container orchestrator / its lightweight distribution. |
| **GitOps / ArgoCD** | The cluster state is what's in git; ArgoCD syncs it. |
| **OPA / Rego** | Policy engine / its language (guardrail rules). |
