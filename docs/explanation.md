# M4 explanations

Concepts explained while building M4. The commands and their output are in [progress.md](progress.md).

---

## Helm: what is `values.yaml`?

`values.yaml` is the **settings file** of the Helm chart (`deploy/helm/agentbazaar/`).
The templates are the **forms**, `values.yaml` holds the **answers**, and Helm fills each form with
those answers to produce the real Kubernetes YAML.

### How it relates to the other files

```
values.yaml  ──┐
               ├──►  helm  ──►  final Kubernetes YAML  ──►  cluster
templates/*  ──┘     (fills the {{ }} placeholders)
Chart.yaml   ──►  name + version of the package (not used for filling)
```

A template never holds a hardcoded image, size or setting. It **reads** them from `values.yaml`
with `{{ .Values.something }}`. A real example from our chart:

In **`values.yaml`**:
```yaml
redis:
  image: redis:7-alpine
  storage: 1Gi
```
In **`templates/redis.yaml`**:
```yaml
          image: {{ .Values.redis.image }}
...
        resources: {requests: {storage: {{ .Values.redis.storage }}}}
```
What **Helm sends to the cluster**:
```yaml
          image: redis:7-alpine
...
        resources: {requests: {storage: 1Gi}}
```
To see that result at any time, without installing anything:
```bash
helm template agentbazaar deploy/helm/agentbazaar | less
```

**Why split them:** to change something (a bigger disk for Postgres, a new image tag, making a seller
malicious for the demo), you edit **one line in `values.yaml`** and never touch the templates. In step 8,
CI will change exactly one value, `image.tag`, and ArgoCD redeploys everything.

### Which file reads which part of `values.yaml`

| Section of `values.yaml` | Read by | Purpose |
|---|---|---|
| `secretName` | postgres.yaml, dapr.yaml, services.yaml | Name of the k8s Secret that holds the passwords and keys |
| `storageClass` | redis.yaml, postgres.yaml | Where volumes are created (`local-path` = folders on the VM) |
| `redis` | redis.yaml | Image + disk size |
| `postgres` | postgres.yaml | Image, disk size, **list of databases** (`[wallet, catalog]` → the init script creates one role + DB for each) |
| `mailpit` | mailpit.yaml | Image |
| `dapr` | dapr.yaml + services.yaml | Configuration name, which apps may use the LLM, Groq model/endpoint, email sender |
| `image` | services.yaml | Registry (`agentbazaar`), **tag (`0.4.0`)**, pull policy, shared by all 11 services |
| `resources` | services.yaml | 3 memory/CPU presets: `small`, `agent`, `web` |
| `services` | services.yaml | **One entry per pod**; the loop creates a ConfigMap + Service + Deployment for each |

### The content, section by section

**1. Shared settings**
```yaml
secretName: agentbazaar-secrets   # created with kubectl in 5.1 (by Ansible in step 6), never in git
storageClass: local-path
```

**2. Infrastructure** (step 5.1)
```yaml
redis:    {image: redis:7-alpine, storage: 1Gi}
postgres: {image: postgres:16-alpine, storage: 2Gi, databases: [wallet, catalog]}
mailpit:  {image: axllent/mailpit:latest}
```

**3. Dapr** (step 5.2)
```yaml
dapr:
  config: agentbazaar          # every sidecar uses this Configuration
  agents: [buyer-agent, seller-techzone, seller-medina, seller-premium]   # only these see the LLM
  llm: {model: openai/gpt-oss-20b, endpoint: https://api.groq.com/openai/v1}
  emailFrom: receipts@agentbazaar.local
```

**4. Images and sizes** (step 5.3)
```yaml
image: {registry: agentbazaar, tag: "0.4.0", pullPolicy: IfNotPresent}
resources:
  small: 96Mi reserved → 256Mi max     # most services
  agent: 192Mi reserved → 512Mi max    # buyer + 3 sellers (Dapr Agents is heavier)
  web:   16Mi reserved → 64Mi max      # nginx
```

**5. The services** (step 5.3): each entry becomes one pod. The possible keys:

| Key | Meaning | Example |
|---|---|---|
| `image` | Which image (combined with registry + tag) | `seller-agent` → `agentbazaar/seller-agent:0.4.0` |
| `size` | Which `resources` preset (default `small`) | `agent` |
| `config` | Plain settings → a **ConfigMap** → env vars | the seller's `PERSONA`, `STYLE` |
| `secretEnv` | env var ← key in the Secret | `JWT_SECRET` |
| `env` | Values that combine secrets | `DATABASE_URL: ...$(WALLET_DB_PASSWORD)@postgres...` |
| `port`, `healthPath`, `noDapr` | Exceptions (only web uses them) | web: port 8080, no sidecar |

For example, the 3 sellers are **the same image** with different `config`:
```yaml
  seller-medina:
    image: seller-agent
    size: agent
    config:
      SHOP_ID: medina
      STYLE: haggler
      PERSONA: Warm, loves banter and a good haggle, like a souk merchant.
      MALICIOUS: "false"     # set "true" + helm upgrade → this seller sends a prompt injection (demo)
```

### Overriding values without editing the file
```bash
helm upgrade agentbazaar deploy/helm/agentbazaar -n agentbazaar \
  --reuse-values --set services.seller-medina.config.MALICIOUS=true
```
`--set` overrides one value for this install only, and `--reuse-values` keeps the settings from the previous
install. The `checksum/values` annotation changes, so only the Medina pod restarts. This is useful for the
demo's injection scenario.

## Dapr access control (step 6a): who may call whom

**The problem.** In Kubernetes every pod can reach every other pod. Without a rule, any service (an agent, a seller)
could call `wallet-service/escrow/release` and move money. Before 6a, only a check *inside* wallet-service protected
these routes: it read the `dapr-caller-app-id` header. A header is just text, though, so a pod that calls
`wallet-service:8000` directly can write it itself and pretend to be escrow-service.

**What Dapr adds.** With mTLS on, Dapr Sentry gives every sidecar a certificate holding its identity
(`spiffe://public/ns/agentbazaar/escrow-service`). When A calls B, B's sidecar reads A's identity from the certificate,
which can't be faked, and checks it against B's **access control policy** before it forwards the call to B's app.

```
buyer-agent ──► buyer sidecar ══mTLS══► wallet sidecar ──X  403 "access control policy has denied access"
escrow-service ► escrow sidecar ═mTLS══► wallet sidecar ───► wallet-service app  (POST /escrow/lock)
```

**Where the rules live.** In a Dapr **Configuration**, on the side that *receives* calls. Each sidecar reads one
Configuration (annotation `dapr.io/config`), so wallet-service gets its own `wallet-service-config`:
```yaml
accessControl:
  defaultAction: deny            # a caller not in the list: denied
  trustDomain: public
  policies:
    - appId: guardrail-service
      defaultAction: deny        # an operation not in its list: denied
      namespace: agentbazaar
      operations:
        - {name: /mandates/public-key, httpVerb: ["GET"], action: allow}
    - appId: escrow-service
      ...
```
`name` is the path called; `*` matches one segment (`/mandates/*/approve`). In the chart these rules are written once
in `values.yaml` (`dapr.acl`), and `templates/dapr.yaml` turns them into the Configuration.

**Allow-list, not block-list.** Everything is denied unless it is listed: gateway gets login, wallet view and
mandates; guardrail only the public key; escrow-service the money routes and the buyer's email. A new service gets
nothing until someone adds it on purpose (principle of least privilege).

**How it is tested.** `scripts/acl-check.sh` runs a call from inside each caller pod through its own sidecar and
prints who answered: `dapr-acl` (stopped by the policy) or `app` (the call reached wallet-service).
