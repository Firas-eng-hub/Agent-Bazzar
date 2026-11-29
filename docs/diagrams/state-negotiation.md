# State: negotiation session

Owned by one actor in `negotiation-service`. Implements BR-7, BR-8, BR-12.

```mermaid
stateDiagram-v2
    [*] --> Open: open session
    Open --> BuyerTurn: start
    BuyerTurn --> SellerTurn: OFFER / COUNTER [guardrail allows] / round++
    SellerTurn --> BuyerTurn: COUNTER [guardrail allows]
    BuyerTurn --> Agreed: ACCEPT [guardrail allows]
    SellerTurn --> Agreed: ACCEPT [guardrail allows]
    BuyerTurn --> Failed: REJECT
    SellerTurn --> Failed: REJECT
    BuyerTurn --> Failed: turn timeout (reminder)
    SellerTurn --> Failed: turn timeout (reminder)
    BuyerTurn --> Failed: round > 6
    BuyerTurn --> Blocked: guardrail denies
    SellerTurn --> Blocked: guardrail denies
    Agreed --> [*]: publish negotiation.agreed
    Failed --> [*]: publish negotiation.failed
    Blocked --> [*]: publish guardrail.violation
```

| State | Meaning |
|-------|---------|
| Open | session created, no message yet |
| BuyerTurn / SellerTurn | waiting for that party; a reminder fires if it's too slow |
| Agreed | price and terms accepted by both |
| Failed | rejected, timed out, or too many rounds |
| Blocked | a message broke the mandate or tried to manipulate |

**Implementation notes (M2).** A round is one buyer move plus the seller's reply. After the seller's reply in round 6 the buyer gets one closing move, ACCEPT or REJECT only. An ACCEPT must repeat the other party's last price exactly. Any other protocol error fails the session. The actor drives turns with a persisted `drive` reminder: each firing calls the current party's `POST /turn`. An unreachable agent or guardrail is retried (the guardrail fails closed) until the turn timeout.
