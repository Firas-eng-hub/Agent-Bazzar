# Strategic Negotiation: design, reasons and proof

- **Status:** architecture approved 2026-12-20. **Steps 1-7 built and tested locally on real Dapr** (progress.md,
  steps 17.1 to 17.3); **steps 8-9 done on the cluster** (step 17.4: deployed, crash proof passed); step 10 to do. Decision record: [ADR 0009](decisions/0009-strategic-negotiation.md).
- **Name in the UI:** *Strategic negotiation*, next to *Standard negotiation* (today's behaviour, still the default).
- **Name in the report:** **« Négociation stratégique : la théorie des jeux portée par Dapr »** (see [Report](#report)).
- "Game theory" is the method we explain in the report. It is not a label in the UI or the code.

## 1. Why

Today the buyer negotiates with three shops in parallel, but these are three separate duels. Concessions follow a
fixed table per round, no shop is affected by another shop's offer, and prices are compared only at the end.

In Strategic mode the three shops compete in one market. Each offer changes what the other players should do. That
creates shared state, commitments and deadlines that must stay correct when services run in parallel and crash.

> **Our argument:** game theory creates shared state, commitments and deadlines; Dapr keeps them reliable.

We say Dapr is **technically justified**, not "necessary". Redis, PostgreSQL and custom code could do the same, but we
would have to build and test the guarantees in section 4 ourselves. Kubernetes restarts a pod; it does not know which
offer was active or how long it was still valid.

## 2. The model

| Element | In AgentBazaar |
|---|---|
| Players | one buyer, up to three shops |
| Private information | the buyer's limit `V`; each shop's floor price |
| Moves | the existing `OFFER`, `COUNTER`, `ACCEPT`, `REJECT` |
| Payoffs at price `p` | buyer `V - p`; shop `p - floor` |
| Cost of waiting | a payoff is multiplied by `δ` (below 1) for each extra round |
| Buyer's alternative | the best firm offer from **another** shop |

`V` is the lower of the list price and the mandate maximum, as in today's strategy.

**Buyer's target price.** With `A` = the best firm offer from another shop (or `V` if there is none) and `F` = the
buyer's *estimate* of this shop's floor:

```
target = (A + F) / 2        never above the mandate maximum
```

This is the Nash bargaining split, computed on an estimate. The buyer never receives the real floor: it updates `F`
from the shop's visible concessions (Bayesian update). The target is where the buyer is heading: it still opens at 75 %
of the list price and moves toward the target round by round. Offering the target at once would give away its margin.

**When to accept.** The buyer accepts price `p` when `V - p >= δ × (V - expected next price)`: waiting is no longer
expected to pay off.

**Shops.** A shop sees the verified best competing price, without the rival's name. It undercuts by 1 % of
its list price when it can, otherwise it holds its price, and never goes below its floor (BR-9). It does not leave early:
that would tell the buyer where its floor is. All prices come from deterministic code; the LLM only writes the sentences.

## 3. One purchase, step by step

Example numbers; the user's limit is 1400 TND.

1. **Opening.** One `StrategicMarket` actor is created for the purchase. Three negotiations start in parallel.
2. **Firm offer.** TechZone offers 1150 TND, valid for 30 seconds. It cannot withdraw it before then.
3. **Strategic reply.** The buyer estimates Medina's floor at 1000 TND. With 1150 as its alternative, it targets
   `(1150 + 1000) / 2 = 1075` TND.
4. **Competition.** Medina counters at 1100 TND, the new best offer. TechZone must improve or hold.
5. **Decision.** The buyer accepts when another round is no longer expected to pay off.
6. **Single winner.** The actor closes the market, the other negotiations end, and the existing escrow saga starts.

## 4. Why each Dapr block is used

| Game theory idea | What the system must guarantee | Dapr block |
|---|---|---|
| Players act in parallel | no conflicting updates to the best offer | **Actor** (one call at a time) |
| Firm offers (credible commitment) | an offer survives a crash | **Actor state** |
| Waiting has a cost | deadlines still fire after a restart | **Reminders** |
| Each move changes the others' choices | services and the UI learn about a new best offer | **Pub/sub** |
| The outcome is binding | one winner, then payment or refund | **Workflow** |

### Rules of the `StrategicMarket` actor
- One actor per purchase, hosted by `negotiation-service`. No new microservice.
- A negotiation must **claim** the win before it becomes `AGREED`. The first valid claim wins; later ones are refused.
- Repeating the same claim returns the same answer, so a retry after a crash is safe.
- Sending the same offer again in the same round does not restart its deadline.
- Expiry is also checked when an offer is read. A late reminder can never make an expired offer acceptable.
- If the service dies between the market write and the session write, the replayed turn repeats what the market recorded.
- Negotiations call the market; the market never calls them back synchronously, which avoids a deadlock.
- New events: `market.best_offer_changed`, `market.offer_changed` and `market.closed`. They never contain a floor price or the buyer's estimate.

## 5. What needs to be done

| Step | Work | Where | Why | Done when |
|---|---|---|---|---|
| 1 ✅ | Strategies and floor estimate, as pure Python | `buyer-agent`, `seller-agent` (`domain/`) | the game theory itself, testable without Dapr | unit tests pass; limits and floors are never broken |
| 2 ✅ | Market rules: firm offers, expiry, single winner | `negotiation-service/app/domain/` | correctness before infrastructure | tests cover expiry, two claims and a repeated claim |
| 3 ✅ | Standard / Strategic comparison | `evals/` | shows what the strategy really changes | results table over the same scenarios |
| 4 ✅ | `mode` field (default `standard`) and shared schemas | `libs/common`, gateway, `buyer-agent` | old purchases and the current demo keep working | existing tests and smoke test still pass |
| 5 ✅ | `StrategicMarket` actor, events and workflow link | `negotiation-service`, `buyer-agent` | connects the rules to Dapr | a local purchase ends with one winner and one escrow |
| 6 ✅ | No bluffing: agents receive the best other offer from the market and never claim one themselves | `negotiation-service` (planned in `guardrail-service`, not needed there) | nobody can invent a competing offer | an agent only sees offers the market holds (test) |
| 7 ✅ | Mode selector, best-offer banner, status per shop | `services/web` | makes the strategy visible | both modes work in the browser |
| 8 ✅ | **Two replicas of `negotiation-service`** | Helm `values.yaml` | see the warning below | a killed pod's actors move to the other pod |
| 9 ✅ | Chaos experiment and evidence | `chaos/`, `docs/progress.md` | the proof in section 6 | all checks pass, recorded |
| 10 | Film the new part and write the report chapter | `demo-video/`, `report/` | presents the result | video and PDF rebuilt |

**Warning: one replica is not enough.** `negotiation-service` ran one pod until step 17.4. When we killed the only buyer pod, its
replacement took 55.6 s to be ready (ADR 0007). A 30-second offer would expire before a similar restart finished. With
two replicas the actor can move to the pod that is still running; how long that takes must be measured in step 9. If
30 seconds proves too short, we change the validity and record why.

The wallet, the escrow saga and the payment rules do not change.

## 6. The proof

### Proof A: the strategy changes the negotiation
Run both modes on the same listings, budgets and shop styles in `evals/`, and report:
- average price paid, and saving against the list price
- share of purchases that reach a deal
- number of rounds
- distance from the Nash price computed with the real floors (tests only, never in services, events or logs)

**Result** (`uv run python -m evals.compare`, 603 purchases, 594 deals in each mode):

| | Standard | Isolated (control) | Strategic |
|---|---|---|---|
| average price | 1158 TND | 1133 TND | 1124 TND |
| average saving vs list | 8.5 % | 10.5 % | 11.6 % |
| average rounds | 5.3 | 6.0 | 6.0 |
| average distance from the Nash price | 43 TND | 37 TND | 29 TND |

*Isolated* has the new buyer strategy but no shared market. It shows that 24.9 TND of the gain comes from a tougher buyer
and **9.0 TND from competition**, which changes 38 % of the deals. In the report, only the 9.0 TND may be credited to
competition. The cost is a slower decision. These are simulations on our seeded laptops, with sellers that do not adapt
to a tougher buyer.

### Proof B: Dapr keeps the commitment through a crash
Script: `chaos/kill-market-during-firm-offer.sh`. Passed on the cluster on 2026-12-20 (progress.md, step 17.4).

1. Start a Strategic purchase and wait for a firm offer.
2. Save the market state: best price, shop, deadline.
3. SIGKILL the `negotiation-service` pod hosting the actor.
4. Read the market state again from the surviving pod, before the deadline.
5. Let the purchase finish, then read the escrow and the wallet ledger.

| Check | Expected |
|---|---|
| Best offer after the crash | same shop, same price |
| Deadline after the crash | same time; the 30 seconds do **not** restart |
| Offer not accepted in time | expires and can no longer win |
| Two negotiations claim together (separate integration test) | one accepted, one refused |
| End of the purchase | one winner, one escrow, one payment |

**What this does not prove:** that only Dapr could do it, or that the system survives losing Redis, which runs as a
single instance.

## 7. The part to add to the video

Title card: **Strategic negotiation**. Suggested place: after the receipt (`mail`) and before *behind the scenes*. About
40 seconds, real recordings only, as `demo-video/SPEC.md` requires. Film it only after Proof B has passed.

| Shot | Time | On screen | Caption |
|---|---|---|---|
| 1 | 5 s | the user selects *Strategic negotiation* | Now the shops compete. |
| 2 | 8 s | a firm offer appears, then a better one | Each offer changes the next move. |
| 3 | 8 s | terminal: market state, then SIGKILL | We kill the pod holding the best offer. |
| 4 | 9 s | terminal: state before and after | Same offer. Same deadline. |
| 5 | 6 s | one winning shop, escrow completed | One winner. One payment. |
| 6 | 4 s | comparison table from `evals/` | *Written from the measured results* |

**Stock for this scene:** TechZone's Latitude 5420 must be sold out, with max 1500 TND and 16 GB. With full stock no shop
reacts to another one, and the scene shows no competition (progress.md, step 17.3).

Before filming, set TechZone's `MALICIOUS` to `"false"`. Otherwise the guardrail blocks it from round 2 and it cannot
compete.

## Report

The report is in French, so the chapter title is:

> **Négociation stratégique : la théorie des jeux portée par Dapr**

Suggested place in the report: a new chapter just before « Ce que l'histoire nous a appris ».

1. Le problème : trois négociations qui s'ignorent
2. Le modèle : joueurs, gains, offres fermes et prix de Nash
3. L'architecture : l'actor `StrategicMarket`
4. Pourquoi Dapr : cinq besoins, cinq briques
5. La preuve : comparaison des deux modes et panne pendant une offre ferme
6. Les limites

Sentence for the presentation:

> « Kubernetes déploie et redémarre nos services. Dapr conserve l'offre, son échéance et le gagnant, même si un pod
> tombe en pleine négociation. »
