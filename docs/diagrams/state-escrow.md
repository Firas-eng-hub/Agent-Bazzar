# State: escrow (settlement saga)

Owned by the Dapr Workflow in `escrow-service`. Implements BR-13 to BR-16.
Every step uses `escrowId` as an idempotency key, so a retry after a crash never charges twice.

```mermaid
stateDiagram-v2
    [*] --> Started: start escrow(deal, mandate)
    Started --> Verified: mandate valid
    Started --> Aborted: mandate invalid / expired / already used

    Verified --> FundsLocked: lock funds OK
    Verified --> Aborted: insufficient balance

    FundsLocked --> ItemReserved: reserve OK
    FundsLocked --> Refunding: out of stock

    ItemReserved --> Shipped: ship OK
    ItemReserved --> Refunding: shipping failed

    Shipped --> Delivered: delivery confirmed
    Shipped --> Refunding: delivery timeout (cron)

    Delivered --> Completed: release funds to seller

    state Refunding {
        [*] --> Unreserve
        Unreserve --> UnlockFunds
        UnlockFunds --> [*]
    }
    Refunding --> Refunded

    Completed --> [*]: escrow.completed + email
    Refunded --> [*]: escrow.refunded + email
    Aborted --> [*]
```

**Compensation** = undo completed steps in reverse order: release the item, then unlock the money.
`Refunding` skips `Unreserve` if the item was never reserved.
