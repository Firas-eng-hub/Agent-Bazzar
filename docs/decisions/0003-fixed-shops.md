# ADR 0003: Keep 3 fixed shops (real sellers rejected)

- **Status:** accepted
- **Date:** 2026-11-29

## Context
A jury will ask: "in real life, who creates the seller agents?" We considered replacing the 3 fixed shops (TechZone, Medina, Premium) with an open marketplace where anyone posts a listing, ticks *"let an agent negotiate for me"* and sets a min price, with one multi-tenant seller-agent run by the platform.

## Decision
Keep **3 fixed shops**, each with a persona and a seller-agent deployment (ARCHITECTURE §3).

## Why real sellers was rejected
- **The course grades Dapr, Kubernetes and CI/CD, not the business model.** The Dapr design is about the same either way.
- **Scope creep for 2 people:** a "Sell an item" page, listing lifecycle, ratings, suggested min prices and concurrent reservations are plain CRUD that shows no Dapr.
- **It doesn't really solve the chicken-and-egg problem:** it needs many buyers *and* sellers in a market where classifieds sites already have everyone. A few committed shops are an easier start.
- **Used items are hard to compare:** free-text listings make matching and choosing the "best deal" an NLP problem, so the buyer agent becomes less reliable and harder to test in CI. Shops have structured catalogs.
- **Real people want the final say** before an agent sells their own item, which breaks the automatic flow.
- **Escrow and shipping fit B2C better;** used goods in Tunisia usually change hands in person for cash.
- **Demo risk:** posting a listing live adds failure points.

## Consequences
- `+` Simpler to build, test and demo; structured catalogs; distinct personas that are fun on stage.
- `−` Weaker answer to "who creates the agents?". Our answer: *the shop configures its agent once (persona, floor prices), like eBay sellers set auto-accept/auto-decline thresholds or Amazon sellers use repricers. We show an agent can negotiate safely within a seller's limits; we don't solve marketplace adoption.*
