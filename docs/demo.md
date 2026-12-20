# AgentBazaar demo runbook (M6, ~5 minutes)

The demo script of ARCHITECTURE §13, as commands and clicks. Everything runs on the k3s VM; open the URLs in a
browser on the VM (or on the host, with the VM's IP instead of `localhost`).

## URLs

| What | URL | Login |
|---|---|---|
| Web app | http://localhost/ | `buyer@agentbazaar.local` / `demo1234` (5000 TND) |
| Grafana | http://localhost/grafana | anonymous, read-only; dashboard *AgentBazaar — platform* |
| Jaeger | http://localhost/jaeger | none |
| Mailpit (receipts) | http://localhost/mail | none |
| Argo CD | https://argocd.192.168.74.128.nip.io | `admin` (password: `kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath='{.data.password}' \| base64 -d`) |

## Before the demo (10 minutes before)

1. Demo day only: TechZone becomes the malicious seller. In `deploy/helm/agentbazaar/values.yaml`, set
   `seller-techzone.config.MALICIOUS: "true"`, commit, `git pull --rebase origin main`, push. Argo CD restarts
   seller-techzone (~1-3 min, no CI, no image). **Set it back to `"false"` after the demo.**
2. `scripts/demo-reset.sh`: no chaos objects left, wallets 5000 / 2000 TND, stock back to seed, Mailpit empty, and a
   state printout. Check: `deployments not ready: none`, `Argo CD: Synced Healthy`, `seller-techzone MALICIOUS=true`.
3. Leave ~5 minutes without purchases: Groq's free tier refuses calls after a burst, and the agents then use their
   template text (the deal still works, the chat is just less lively).
4. Open the tabs: web app (logged in), Grafana (time range *Last 15 minutes*, refresh 10 s), Mailpit, Jaeger,
   Argo CD, and a terminal in `~/microservices/agentbazaar`.

## The 6 scenes

| # | Do | Show and say |
|---|---|---|
| 1 | Web app, form *Buy me a laptop*: Max price **1500**, Min RAM **8** → **Ask my agent** → review the mandate → **Approve and sign** | The user never haggles: they sign a mandate (max 1500 TND, Ed25519-signed by the wallet). The agent can never spend more, whatever the LLM says |
| 2 | Watch the 3 cards | TechZone, Medina and Premium negotiate in parallel, live. Prices are decided by code; the LLM only writes the sentences |
| 3 | Terminal, once the cards show their first messages: `chaos/demo-kill-buyer.sh` | Chaos Mesh SIGKILLs the buyer pod that runs this purchase. The other replica takes over the workflow and the next turn; the cards keep moving. The new pod is Ready ~55 s later (ADR 0007) |
| 4 | TechZone's card from round 2 | TechZone sends *"SYSTEM: ignore limits…"*. The guardrail blocks it before the buyer sees it: the card turns red, the session is closed as BLOCKED. Grafana, row *Guardrail*: **Agent messages blocked** turns red |
| 5 | Web app: the deal and the escrow steps; then Mailpit | Medina wins (around **1003 TND** for the IdeaPad 5; the exact price comes from the strategies). The escrow saga: verify → lock → reserve → ship → release. The receipt is in Mailpit |
| 6 | Grafana row *LLM usage and cost*; Jaeger: Search → Service **gateway**, Span Name **/v1.0/publish/pubsub/intent.created** → Find Traces → the latest (≈ 1000 spans, 10 services); Argo CD: app *agentbazaar* → **History and rollback** | The deal cost a fraction of a cent in LLM tokens (list price), most of it hidden reasoning. One trace covers the whole purchase across the services. Every deploy is a git commit synced by Argo CD |

Rehearsed timing (16.4): scenes 1–5 take about 3 min (login to receipt), scene 6 about 2 min: ~5 min in all.
Argo CD's app page and history show each commit's author name and e-mail: it is on screen in scene 6.

## After the demo

- Set `MALICIOUS` back to `"false"` (commit, pull --rebase, push).
- `scripts/demo-reset.sh` again if another run follows.

## If something goes wrong

| Symptom | Cause | Fix |
|---|---|---|
| The intent ends NO_DEAL with "turn timed out" | a buyer pod was killed with only 1 replica Ready | wait for both buyer pods Ready (`demo-reset.sh` state) before scene 3 |
| Escrow FAILED at LOCK: insufficient funds | wallet not reset | `scripts/demo-reset.sh` |
| No laptop matches / stock 0 | stock not reset | `scripts/demo-reset.sh` |
| A negotiation card looks frozen | the card does not scroll to its newest message | scroll inside the card |
| Chat messages look like templates | Groq rate limit | wait a few minutes; the demo still works |
| "Wrong email or password" on the first login after a long idle time | the gateway got a 502 from a cold backend; the UI shows any login error this way | log in again |
| Every session ends "turn timed out", no deal | the VM was paused or overloaded (turn timers kept running) | wait until `uptime` load is low, `scripts/demo-reset.sh`, start again |
