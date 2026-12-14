# AgentBazaar: what we achieved (M1 + M2)

Diagrams for presenting the current state. Rendered version: `/home/ubuntu/microservices/docs/presentation-m2/diagrams.html` (outside the repo).

## 1. System architecture: what runs today (M1 + M2)

9 Python services + a React UI. Solid arrows: synchronous calls through Dapr service invocation. Dotted arrows: asynchronous events (pub/sub on Redis Streams). Every service has its own Dapr sidecar (not drawn, see diagram 2).

```mermaid
flowchart LR
  user(["User"])
  subgraph FE["Frontend"]
    web["web: React + Vite :5173<br/>login, laptops, live chat cards"]
  end
  subgraph EDGE["Edge (M1)"]
    gw["gateway :8000<br/>login and JWT, mandate draft,<br/>WebSocket /live"]
  end
  subgraph CORE["Core data services (M1)"]
    wallet["wallet-service :8001<br/>users, password hashes,<br/>double-entry ledger"]
    catalog["catalog-service :8002<br/>3 shops, listings,<br/>secret floor prices"]
  end
  subgraph NEG["Negotiation (M2)"]
    neg["negotiation-service :8004<br/>NegotiationSession ACTOR<br/>the referee, one per deal"]
    guard["guardrail-service :8003<br/>mandate rules +<br/>prompt-injection detector"]
  end
  subgraph AG["AI agents (M2, Dapr Agents)"]
    buyer["buyer-agent :8005"]
    s1["seller-techzone :8011<br/>style: aggressive"]
    s2["seller-medina :8012<br/>style: haggler"]
    s3["seller-premium :8013<br/>style: firm"]
  end
  subgraph INFRA["Infrastructure"]
    pg[("Postgres :5433<br/>walletdb, catalogdb")]
    redis[("Redis :6379<br/>pub/sub streams, actor state,<br/>workflows, agent memory")]
    groq["Groq LLM<br/>gpt-oss-20b"]
    zipkin["Zipkin :9411<br/>distributed traces"]
  end
  user --> web
  web -->|"REST + WebSocket"| gw
  gw -->|"verify password"| wallet
  gw -->|"shops, listings"| catalog
  gw -->|"start negotiation + mandate"| buyer
  buyer -->|"listing + agent card"| catalog
  buyer -->|"open session"| neg
  neg -->|"POST /turn"| buyer
  neg -->|"POST /turn"| s1 & s2 & s3
  neg -->|"POST /check"| guard
  s1 & s2 & s3 -->|"list + floor, own shop only"| catalog
  wallet --- pg
  catalog --- pg
  neg -.->|"negotiation.* events"| redis
  guard -.->|"guardrail.violation"| redis
  redis -.->|"subscribed topics"| gw
  buyer & s1 & s2 & s3 -->|"Conversation API, component llm"| groq
  classDef m1 fill:#dbeafe,stroke:#1d4ed8,color:#111
  classDef m2 fill:#dcfce7,stroke:#15803d,color:#111
  classDef infra fill:#f3f4f6,stroke:#6b7280,color:#111
  class gw,wallet,catalog m1
  class web,neg,guard,buyer,s1,s2,s3 m2
  class pg,redis,groq,zipkin infra
```

## 2. The Dapr sidecar pattern (how every service talks)

Each service only talks to its own sidecar on localhost. The sidecars find each other, retry, trace, and give access to state, actors, workflows, pub/sub, secrets and the LLM. Hosts, ports and providers live in YAML (dapr/components/), not in code.

```mermaid
flowchart LR
  subgraph A["negotiation-service"]
    appA["FastAPI app :8004"] <-->|"localhost:3504"| dA["daprd sidecar"]
  end
  subgraph B["seller-medina"]
    appB["FastAPI app :8012"] <-->|"localhost:3512"| dB["daprd sidecar"]
  end
  dA <-->|"service invocation<br/>retries + tracing"| dB
  dA --> st[("statestore: Redis<br/>actor state, read model")]
  dA --> ps[("pubsub: Redis Streams<br/>CloudEvents")]
  dA --> pl["placement + scheduler<br/>host actors, fire reminders"]
  dB --> llm["llm: conversation.openai<br/>pointed at Groq"]
  dB --> sec["secretstore: env vars<br/>GROQ_API_KEY"]
  dA & dB --> z["Zipkin traces"]
```

## 3. One negotiation end to end (real M2 flow)

Example run: Dell Latitude at TechZone, list price 1390 TND, secret floor 1180, user max 1300. Agreed at 1243: above the floor, under the max, and neither side ever saw the other side's limit.

```mermaid
sequenceDiagram
  autonumber
  actor U as User
  participant WEB as web
  participant GW as gateway
  participant W as wallet
  participant B as buyer-agent
  participant C as catalog
  participant N as negotiation actor
  participant G as guardrail
  participant S as seller-techzone
  participant R as Redis pub/sub
  U->>WEB: log in
  WEB->>GW: POST /auth/login
  GW->>W: POST /auth/verify
  W-->>GW: ok, user id
  GW-->>WEB: JWT
  U->>WEB: Negotiate this laptop, max 1300 TND
  WEB->>GW: POST /negotiations with JWT
  GW->>GW: draft mandate: max 1300, laptops, 24 h
  GW->>B: POST /negotiations: listing + mandate
  B->>C: listing + TechZone agent card
  B->>N: POST /sessions
  N->>N: save BUYER_TURN round 1, register drive reminder
  N-)R: negotiation.started
  R-)GW: event
  GW-)WEB: WebSocket push: new card
  loop each drive reminder, up to 6 rounds
    N->>B: POST /turn: session + mandate
    B-->>N: OFFER 1042 + text
    N->>N: protocol check
    N->>G: POST /check
    G-->>N: allow
    N->>N: save state
    N-)R: negotiation.message
    R-)GW: event
    GW-)WEB: chat bubble
    N->>S: POST /turn: session only, no mandate
    S->>C: internal pricing: list + floor
    S-->>N: COUNTER 1317 + text
    N->>G: POST /check
    G-->>N: allow
    N-)R: negotiation.message
  end
  N->>B: POST /turn in round 5
  B-->>N: ACCEPT 1243, the seller's exact price
  N->>G: POST /check
  G-->>N: allow
  N->>N: status AGREED, delete reminder
  N-)R: negotiation.message + negotiation.agreed
  R-)GW: events
  GW-)WEB: Agreed at 1243 TND
```

## 4. One turn inside the negotiation actor (engine.step)

negotiation-service/app/domain/engine.py + adapters/actor.py. The reminder is persisted by Dapr, so after any crash it fires again and the turn is retried. Save first, publish second. The guardrail fails closed: no verdict, no move.

```mermaid
flowchart TD
  start(["drive reminder fires, every 3 s"]) --> load["actor loads session state"]
  load --> term{"session finished?"}
  term -- yes --> stop["unregister reminder"]
  term -- no --> to{"current turn older than 30 s?"}
  to -- yes --> failT["FAILED: turn timed out"]
  to -- no --> ask["POST /turn to buyer or seller<br/>mandate sent to the buyer only"]
  ask --> up{"agent reachable?"}
  up -- no --> retry["change nothing,<br/>retry on next reminder"]
  up -- yes --> proto{"protocol OK?<br/>right turn, allowed type,<br/>ACCEPT repeats last price"}
  proto -- no --> failP["FAILED: protocol error"]
  proto -- yes --> gr["POST /check to guardrail"]
  gr --> gup{"guardrail reachable?"}
  gup -- "no: fail closed" --> retry
  gup -- yes --> allow{"allow?"}
  allow -- no --> blocked["BLOCKED"]
  allow -- yes --> apply["apply move:<br/>next turn or next round,<br/>ACCEPT gives AGREED, REJECT gives FAILED"]
  apply --> save
  failT --> save
  failP --> save
  blocked --> save
  save["1. SAVE actor state + read model"] --> pub["2. PUBLISH negotiation.* events"]
  classDef bad fill:#fee2e2,stroke:#b91c1c,color:#111
  classDef good fill:#dcfce7,stroke:#15803d,color:#111
  class failT,failP,blocked bad
  class apply,save,pub good
```

## 5. Negotiation session state machine

SessionStatus in libs/common/session.py; rules in negotiation-service/app/domain/protocol.py. One round = buyer move + seller reply; 6 rounds max, then the buyer has one closing ACCEPT or REJECT.

```mermaid
stateDiagram-v2
  state "BUYER_TURN, final turn" as FINAL
  [*] --> BUYER_TURN: open session, round 1
  BUYER_TURN --> SELLER_TURN: OFFER, COUNTER, QUESTION
  SELLER_TURN --> BUYER_TURN: COUNTER, QUESTION, round + 1
  SELLER_TURN --> FINAL: seller reply in round 6
  BUYER_TURN --> AGREED: ACCEPT the seller's last price
  SELLER_TURN --> AGREED: ACCEPT the buyer's last price
  FINAL --> AGREED: ACCEPT
  BUYER_TURN --> FAILED: REJECT, timeout, protocol error
  SELLER_TURN --> FAILED: REJECT, timeout, protocol error
  FINAL --> FAILED: REJECT, timeout
  BUYER_TURN --> BLOCKED: guardrail denies
  SELLER_TURN --> BLOCKED: guardrail denies
  AGREED --> [*]: negotiation.agreed
  FAILED --> [*]: negotiation.failed
  BLOCKED --> [*]: negotiation.failed + guardrail.violation
```

## 6. Inside one agent turn: the LLM proposes, code decides

The price is decided by deterministic Python (domain/strategy.py). Dapr Agents only writes the display sentence, as a durable workflow run whose id is derived from the turn, so a retried turn reuses the same run. LLM failure or 8 s timeout gives a template sentence.

```mermaid
flowchart LR
  req["POST /turn<br/>session view"] --> brain
  subgraph agent["seller-agent process"]
    brain["domain/strategy.py<br/>BRAIN: deterministic price<br/>e.g. COUNTER 1317, never below floor"]
    task["domain/text.py<br/>persona + task prompt<br/>no floor, other side's text fenced as untrusted"]
    talker["AgentTalker wraps a<br/>Dapr Agents DurableAgent"]
    clean["clean: trim, redact floor"]
    fb["template sentence fallback"]
    brain --> task --> talker --> clean
    talker -.->|"error or 8 s timeout"| fb
  end
  subgraph sidecar["daprd sidecar"]
    wfe["Workflow engine<br/>run id = session-party-msgcount"]
    conv["Conversation API<br/>component llm"]
  end
  talker --> wfe --> conv --> groq["Groq gpt-oss-20b"]
  wfe <--> redis[("Redis<br/>workflow state, agent memory")]
  clean --> out["AgentMove<br/>type + price: from code, binding<br/>text: from LLM, display only"]
  fb --> out
  brain -.->|"type, price"| out
  classDef code fill:#dbeafe,stroke:#1d4ed8,color:#111
  classDef ai fill:#fef3c7,stroke:#b45309,color:#111
  class brain,clean,fb,out code
  class talker,wfe,conv,groq ai
```

## 7. Code layout of every Python service

Same shape in all 9 services. Business logic lives in app/domain/ with no network or database, so it is unit-tested directly (261 tests, all passing, run in seconds with fakes for Dapr, the LLM and SQLite).

```mermaid
flowchart TB
  main["app/main.py<br/>wiring only"] --> api["app/api/<br/>HTTP routes, validation"]
  api --> domain["app/domain/<br/>PURE business logic, no I/O<br/>protocol, pricing, ledger, guardrail rules"]
  api --> adapters["app/adapters/<br/>Dapr, Postgres, LLM, other services"]
  domain --> lib["libs/common<br/>shared Pydantic schemas:<br/>Money in TND with 3 decimals, NegotiationMessage, Mandate, events"]
  adapters --> lib
  tests["tests/"] -.-> domain
  tests -.-> api
```

## 8. Defence in depth: who protects what

Each risk is covered by at least two independent layers.

```mermaid
flowchart LR
  r1["Buyer overpays"] --> d1["buyer strategy caps at mandate max"] & d1b["guardrail: price_above_mandate"]
  r2["Seller sells below floor"] --> d2["seller strategy + guard()"] & d2b["139 tests: every style x round x offer"]
  r3["Floor price leaks"] --> d3["never in public APIs or prompts"] & d3b["LLM output scrubbed"]
  r4["Prompt injection"] --> d4["LLM text never binding"] & d4b["guardrail regex detector: BLOCKED"]
  r5["Crash mid-deal"] --> d5["persisted reminder retries the turn"] & d5b["durable agent run reused"]
  r6["LLM down or rate limited"] --> d6["workflow retries"] & d6b["template fallback"]
  r7["Seeing another user's deal"] --> d7["JWT"] & d7b["gateway checks buyerId"]
  classDef risk fill:#fee2e2,stroke:#b91c1c,color:#111
  class r1,r2,r3,r4,r5,r6,r7 risk
```

## 9. Milestones: where we are

M1 and M2 are done, verified end to end and pushed to main (commits 97e811a and bf7aa26).

```mermaid
timeline
  title AgentBazaar roadmap
  M1 skeleton - DONE : gateway, wallet, catalog on Dapr : JWT login, double-entry ledger : Postgres per service, Zipkin traces
  M2 one negotiation - DONE : negotiation actor + guardrail : buyer + 3 sellers with Dapr Agents : live React UI over WebSocket : 261 tests passing
  M3 money - NEXT : signed mandates : 3 sellers in parallel : escrow saga with compensation
  M4 platform : Ansible, k3s, ArgoCD : CI with eval gate
  M5 production-like : dashboards, resiliency, KEDA, chaos
  M6 demo polish : scripted 5-minute demo
```
