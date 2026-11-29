# UML cheat sheet: sequence and state diagrams

Diagrams here use **Mermaid**: GitHub and VS Code render them in Markdown.

## Sequence diagram: *who talks to whom, in what order*
Use it for one scenario (a use case) across several participants.

| Element | Mermaid | Meaning |
|---------|---------|---------|
| Participant | `participant GW as gateway` | a lifeline (vertical line) |
| Actor | `actor U as User` | a human |
| Sync call | `A->>B: msg` | solid arrow: A waits |
| Reply | `B-->>A: result` | dashed arrow: the answer |
| Async message | `A-)B: event` | open arrow: A doesn't wait |
| Activation | `activate B` … `deactivate B` | B is busy |
| Alternatives | `alt ok` … `else fail` … `end` | if / else |
| Optional | `opt` … `end` | if, no else |
| Loop | `loop up to 6 rounds` … `end` | repeat |
| Parallel | `par` … `and` … `end` | at the same time |
| Note | `Note over A,B: text` | comment |

Time goes **down**. Read it top to bottom.

```mermaid
sequenceDiagram
    actor U as User
    participant W as web
    participant GW as gateway
    U->>W: click "Login"
    W->>GW: POST /auth/login {email, password}
    alt valid
        GW-->>W: 200 {jwt}
    else invalid
        GW-->>W: 401
    end
```

## State diagram: *the life of one object*
Use it for an entity with a lifecycle (an order, a session, a mandate).

| Element | Mermaid | Meaning |
|---------|---------|---------|
| Start | `[*] --> Draft` | initial state |
| End | `Done --> [*]` | final state |
| Transition | `A --> B: event [guard] / action` | on *event*, if *guard* is true, do *action*, go to B |
| Composite | `state Active { ... }` | sub-states |
| Note | `note right of A: text` | comment |

Rules: every state must be reachable from start, and every non-final state needs a way out (otherwise objects get stuck forever: add a timeout).

```mermaid
stateDiagram-v2
    [*] --> Pending: mandate issued
    Pending --> Approved: user approves / sign
    Pending --> Expired: 24h elapsed
    Approved --> Consumed: escrow uses it
    Approved --> Expired: 24h elapsed
    Consumed --> [*]
    Expired --> [*]
```
*(This is the mandate lifecycle.)*

## Which one?
- "What happens, step by step, when the user buys a laptop?" → **sequence**.
- "What can happen to an escrow, and when?" → **state**.
