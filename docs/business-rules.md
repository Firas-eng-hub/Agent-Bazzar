# AgentBazaar: Requirements and business rules

## Business vs. technical requirements

| | Business requirement | Technical requirement |
|---|---------------------|----------------------|
| Answers | **what** must happen, and why it matters | **how** the system is built or how well it runs |
| Written by / for | product owner, users | developers, ops |
| Language | domain words: buyer, mandate, deal | tech words: timeout, replica, p95, TLS |
| Changes when | the business changes | the tech or the scale changes |
| Test | acceptance test ("given a mandate of 1500…") | load test, chaos test, config check |

Technical requirements are often split into **functional** (features) and **non-functional** (quality: performance, security, availability…). Most technical requirements are non-functional.

A quick test: *could a non-developer stakeholder care about it as-is?* If yes, it's business. If it only makes sense to an engineer, it's technical.

---

## Business requirements (BR)

### Intents and mandates
- **BR-1** A user describes what they want (an *intent*): product category, constraints, max budget, deadline.
- **BR-2** No agent can spend money until the user approves a **mandate** for that intent.
- **BR-3** A mandate has a max amount, a currency, a category, and an expiry date (default 24 h).
- **BR-4** A mandate can pay for **one** deal only.
- **BR-5** A purchase is refused if the price is above the mandate's max amount, outside its category, or after its expiry.

### Negotiation
- **BR-6** The buyer agent negotiates with up to 3 sellers at the same time and picks the best deal (price, delivery time, shop rating).
- **BR-7** A negotiation lasts at most 6 rounds. If no agreement, it fails.
- **BR-8** If a party doesn't answer within its turn time, the negotiation fails.
- **BR-9** A seller agent never accepts below the shop's private floor price.
- **BR-10** The buyer can follow every negotiation live.
- **BR-11** Only the structured part of a message (type, price, terms) is binding. Free text is for display only.
- **BR-12** A message trying to manipulate an agent (e.g. "ignore limits") is blocked and reported.

### Payment and escrow
- **BR-13** Money is held in escrow until delivery is confirmed, then paid to the seller.
- **BR-14** If any step fails (no stock, shipping failure, timeout), the buyer is fully refunded and the item goes back in stock.
- **BR-15** A buyer is never charged twice for the same deal.
- **BR-16** Escrows not completed within their time limit are cancelled and refunded.
- **BR-17** The buyer gets an email when a deal completes or is refunded.

### Wallet
- **BR-18** Each user has a wallet in TND. Balance can't go negative.
- **BR-19** Every money movement is recorded in a ledger and can't be edited.

---

## Technical requirements (TR)

### Architecture
- **TR-1** Each service is deployed, scaled and versioned on its own, and owns its database. No shared tables.
- **TR-2** Services talk through Dapr: service invocation (sync) and pub/sub (async, CloudEvents).
- **TR-3** Only `escrow-service` may call wallet write operations (Dapr ACL). *(implements BR-2, BR-13)*
- **TR-4** Mandates are signed with Ed25519 (JWS); guardrail and escrow verify the signature. *(implements BR-2, BR-5)*
- **TR-5** Every escrow call carries an `escrowId` idempotency key. *(implements BR-15)*
- **TR-6** Negotiation sessions are Dapr actors; turn timeouts use actor reminders. *(implements BR-7, BR-8)*
- **TR-7** Buyer agent and escrow are Dapr Workflows and resume after a crash.

### Quality (non-functional)
- **TR-8** Availability: killing any single pod doesn't lose a negotiation or money.
- **TR-9** Resilience: LLM and wallet calls have retries with backoff, a timeout and a circuit breaker. If the LLM is down, agents fall back to a rule-based strategy.
- **TR-10** Security: mTLS between sidecars; secrets in a secret store, never in git; JWT on the gateway.
- **TR-11** Observability: one negotiation = one distributed trace; LLM tokens and cost are metered per agent.
- **TR-12** Performance: one agent turn (LLM call included) < 5 s at p95.
- **TR-13** Resources: the whole stack fits in ~5 GB RAM on one 6-vCPU VM.
- **TR-14** Delivery: every push runs lint, tests, the agent eval gate, an image scan, and deploys by GitOps.
- **TR-15** Reproducibility: one Ansible command builds the platform; running it twice changes nothing.

---

## Traceability (BR → TR → test)

| Business rule | Implemented by | Proven by |
|---------------|----------------|-----------|
| BR-5 (never above mandate) | TR-4, guardrail OPA policy | eval gate scenario "offer above max" |
| BR-9 (floor price) | seller-agent guard | eval gate scenario "lowball buyer" |
| BR-12 (manipulation blocked) | guardrail injection detector | demo step 4, eval gate |
| BR-14 (refund on failure) | escrow saga compensation | chaos `shipping-failure` |
| BR-15 (no double charge) | TR-5 idempotency | chaos `kill-escrow-during-lock` |
| BR-7/BR-8 (rounds, timeout) | TR-6 actors + reminders | unit tests on negotiation actor |
