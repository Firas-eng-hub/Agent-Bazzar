# M4 progress log — platform (Ansible → k3s + Dapr + ArgoCD, CI)

Evidence log for milestone M4. Every command that was run is recorded with its result.
`!` = run by the student in the terminal (sudo commands are always run by the student).

---

## Step 0 — VM preflight (2026-12-09)

### 0.1 Check the VM
```bash
df -h /            # 50G total, 34G used, 14G free (72%)
free -h            # 7.2Gi RAM, 4.7Gi available, 3.8Gi swap
nproc              # 9 (6 vCPU budgeted)
which kubectl helm ansible k3s   # none installed
ss -ltn | grep -E ':(6443|80|443) '   # port 80 already in use
```
Two blockers found: **port 80 in use** (k3s Traefik needs 80/443) and **only 14 GB of disk free**.

### 0.2 Who owns port 80?
```bash
ss -ltnp 'sport = :80'
systemctl list-units --type=service --state=running | grep -Ei 'nginx|apache|httpd|caddy|traefik|haproxy'
curl -sI http://localhost:80
ls -la /var/www/html; ls /etc/apache2/sites-enabled
```
Result: `apache2.service` running, `Server: Apache/2.4.66 (Ubuntu)`, only the default Ubuntu page
(`index.html`, 10672 bytes, unchanged) and the `000-default.conf` site → safe to disable.

### 0.3 Free disk space (caches only, no project data)
```bash
docker system df                 # build cache 2.964GB, images 2.753GB
docker builder prune -af         # Total: 2.964GB reclaimed
uv cache prune
rm -rf ~/.cache/pip
docker image prune -f            # nothing dangling
npm cache clean --force
df -h /                          # 50G total, 31G used, 17G free (65%)
```
Result: **14 GB → 17 GB free.**

### 0.4 Disable Apache (student, sudo)
```bash
! sudo systemctl disable --now apache2
! ss -ltn | grep -E ':(80|443) ' || echo "80/443 free"
```
Verification:
```
$ ss -ltn | grep -E ':(80|443) ' || echo "80/443 free"
80/443 free
$ systemctl is-active apache2; systemctl is-enabled apache2
inactive
disabled
```
Undo if ever needed: `sudo systemctl enable --now apache2`.

---

## Step 1 — Install Ansible

### 1b. Ansible + collections (student)
```bash
! uv tool install ansible-core
! ansible-galaxy collection install kubernetes.core community.general
! ansible --version
```
Result:
```
Installed 10 executables: ansible, ansible-config, ansible-console, ansible-doc, ansible-galaxy,
  ansible-inventory, ansible-playbook, ansible-pull, ansible-test, ansible-vault
kubernetes.core:6.6.0 was installed successfully
community.general:14.1.0 was installed successfully
community.library_inventory_filtering_v1:1.1.5 was installed successfully
ansible [core 2.21.7]
  executable location = /home/ubuntu/.local/bin/ansible
  python version = 3.12.16 (uv tool venv)
  jinja version = 3.1.6
```
Note: the `CryptographyDeprecationWarning: DSA is deprecated` line is harmless (it comes from
ansible-core's SSH agent module importing DSA; we use a local connection, no SSH).
`config file = None` is expected until `infra/ansible/ansible.cfg` exists (step 1c).

### 1c. Ansible folder (student)
```bash
! mkdir -p infra/ansible/roles
```
Files created:
- `infra/ansible/inventory.ini` — one host group `[k3s]` = `localhost` with `ansible_connection=local`
  and `ansible_python_interpreter=/usr/bin/python3`
- `infra/ansible/ansible.cfg` — `inventory = inventory.ini`, `roles_path = roles`, yaml output,
  `become_ask_pass = true`

### 1d. Ping + sudo test (student) — attempt 1
```bash
! cd infra/ansible && ansible --version | grep "config file" && ansible k3s -m ping && ansible k3s -b -m command -a whoami
```
Result:
```
  config file = /home/ubuntu/microservices/agentbazaar/infra/ansible/ansible.cfg   ✅ cfg picked up
localhost | SUCCESS => { "changed": false, "ping": "pong" }                        ✅ Ansible works
localhost | FAILED | rc=-1 >>                                                       ❌ become (sudo)
Task failed: Premature end of stream waiting for become success.
sudo: interactive authentication is required
```
Cause: commands typed with `!` in the Claude Code prompt have **no interactive terminal (TTY)**,
so Ansible cannot show the `BECOME password:` prompt and sudo refuses.
Fix: run every Ansible command that uses `-b` / `become` from a **real terminal** (SSH session or
desktop terminal), not through `!`.

### 1d. attempt 2 (student, real terminal)
```bash
cd ~/microservices/agentbazaar/infra/ansible
export PYTHONWARNINGS="ignore::UserWarning"   # hides the harmless DSA warning
ansible k3s -b -m command -a whoami
```
Result: same `sudo: interactive authentication is required`, no password prompt.
Diagnosis:
```bash
ansible-config dump --only-changed
```
showed no `BECOME_ASK_PASS` line: the `[privilege_escalation]` section was missing from
`ansible.cfg`, so Ansible never asked for the password. Fixed `ansible.cfg`:
```ini
[defaults]
inventory = inventory.ini
roles_path = roles
callback_result_format = yaml     # replaces stdout_callback = yaml (that callback was removed
                                  # from community.general; the default callback does yaml now)
retry_files_enabled = false

[privilege_escalation]
become_ask_pass = true
```

### 1d. attempt 3 (student, real terminal) ✅
```bash
cd ~/microservices/agentbazaar/infra/ansible
ansible k3s -b -m command -a whoami
```
Result:
```
BECOME password:
localhost | CHANGED | rc=0 >>
root
```
**Step 1 done:** Ansible 2.21.7 installed, inventory + config in `infra/ansible/`, local connection
works, privilege escalation (sudo) works with the password prompt.

**Lesson:** Ansible only asks for the sudo password when told to (`become_ask_pass = true` in
`[privilege_escalation]`, or `-K` on the command line), and it needs a real terminal to show the prompt.

---

## Step 2 — Playbook: common + k3s + helm

### 2a–2h. Files (student) — attempt 1
```bash
! mkdir -p infra/ansible/roles/{common,k3s,helm}/{tasks,defaults}
! ansible-galaxy collection install ansible.posix     # ansible.posix 2.2.2 installed
```
Files written: `site.yml`, `roles/common/{tasks,defaults}/main.yml`, `roles/k3s/{tasks,defaults}/main.yml`,
`roles/helm/tasks/main.yml` (contents verified correct).

```bash
cd ~/microservices/agentbazaar/infra/ansible
ansible-playbook site.yml --syntax-check
# [ERROR]: the playbook: site.yml could not be found
```
Cause: the earlier `! cd infra/ansible` (step 1d) left the Claude Code shell **inside**
`infra/ansible`, so the relative `mkdir -p infra/ansible/roles/...` created a nested copy:
`infra/ansible/infra/ansible/{site.yml,roles/}`.
Lesson: `cd` in `!` commands persists between commands; use absolute paths or check `pwd`.

### Fix the nested folder (student)
```bash
cd ~/microservices/agentbazaar/infra/ansible && pwd     # /home/ubuntu/microservices/agentbazaar/infra/ansible
mv infra/ansible/site.yml . && rmdir roles && mv infra/ansible/roles . && rm -r infra   # succeeded
mv infra/ansible/site.yml .   # re-run by mistake → "cannot stat": file already moved (harmless)
find . | sort                 # verification
```
Layout after the fix:
```
./ansible.cfg  ./inventory.ini  ./site.yml
./roles/common/{tasks,defaults}/main.yml
./roles/k3s/{tasks,defaults}/main.yml
./roles/helm/tasks/main.yml
```

### 2i. First playbook run (student, real terminal) ✅
```bash
cd ~/microservices/agentbazaar/infra/ansible
ansible-playbook site.yml --syntax-check
ansible-playbook site.yml
```
![Step 2 — first playbook run](evidence/m4/step2-playbook-first-run.png)

Result (screenshot above, `docs/evidence/m4/step2-playbook-first-run.png`): every task ok/changed, e.g. 4 sysctl items changed, k3s installed, kubeconfig copied, Helm installed.
```
PLAY RECAP
localhost : ok=11  changed=8  unreachable=0  failed=0  skipped=0  rescued=0  ignored=0
```

### 2j. Verification
```bash
k3s --version          # k3s version v1.37.3+k3s1
helm version --short   # v3.22.2+g408a021
cat /etc/sysctl.d/90-agentbazaar.conf   # the 4 settings from roles/common/defaults
ls -l ~/.kube/config   # -rw------- ubuntu
kubectl get nodes      # ❌ permission denied on /etc/rancher/k3s/k3s.yaml
```
Cause: the `kubectl` that k3s installs reads `/etc/rancher/k3s/k3s.yaml` (root only, mode 600) unless
`KUBECONFIG` is set. Our copy in `~/.kube/config` is only used when `KUBECONFIG` points to it.
With `KUBECONFIG=~/.kube/config`:
```
$ kubectl get nodes -o wide
NAME     STATUS   ROLES           VERSION        INTERNAL-IP      OS-IMAGE             CONTAINER-RUNTIME
ubuntu   Ready    control-plane   v1.37.3+k3s1   192.168.74.128   Ubuntu 26.04.1 LTS   containerd://2.3.7-k3s1

$ kubectl get pods -A
kube-system   coredns                   1/1 Running
kube-system   helm-install-gateway-api-crd   Completed
kube-system   helm-install-traefik-crd  Completed
kube-system   helm-install-traefik      Completed   (2 restarts while CRDs were installing: normal)
kube-system   local-path-provisioner    1/1 Running
kube-system   svclb-traefik             2/2 Running   (binds ports 80/443 freed in step 0.4)
kube-system   traefik                   1/1 Running

$ free -h      # used 3.3Gi (was 2.5Gi before k3s) → k3s + system pods ≈ 0.8 GB
$ df -h /      # 15G free
```

### 2k–2l. KUBECONFIG for the user + idempotency proof (student) ✅
Added to `roles/k3s/tasks/main.yml`:
```yaml
- name: Point kubectl/helm at the user kubeconfig
  ansible.builtin.lineinfile:
    path: "/home/{{ kube_user }}/.bashrc"
    line: 'export KUBECONFIG="$HOME/.kube/config"'
    owner: "{{ kube_user }}"
```
```bash
ansible-playbook site.yml   # PLAY RECAP: ok=12 changed=1 failed=0   (only the new .bashrc line)
ansible-playbook site.yml   # PLAY RECAP: ok=12 changed=0 failed=0   ← idempotent
source ~/.bashrc
kubectl get nodes && helm list -A
```
```
NAME     STATUS   ROLES           AGE     VERSION
ubuntu   Ready    control-plane   6m19s   v1.37.3+k3s1
NAME             NAMESPACE    STATUS    CHART                          APP VERSION
gateway-api-crd  kube-system  deployed  gateway-api-crd-1.7.1          v1.7.0
traefik          kube-system  deployed  traefik-42.4.101+up42.4.1      v3.7.19
traefik-crd      kube-system  deployed  traefik-crd-41.6.101+up42.4.1  v3.7.1
```
**Step 2 done:** k3s v1.37.3 + Helm v3.22.2 installed by Ansible, kubectl/helm work without sudo,
a second run changes nothing.

---

## Step 3 — Dapr control plane on k3s

### 3a–3d. Files (student)
```bash
! mkdir -p ~/microservices/agentbazaar/infra/ansible/roles/dapr/{tasks,defaults}
```
- `roles/dapr/defaults/main.yml`: `dapr_version: "1.19.2"` (same runtime as local dev; chart verified with
  `helm show chart dapr --repo https://dapr.github.io/helm-charts --version 1.19.2`), `dapr_namespace: dapr-system`,
  `kubeconfig_path`
- `roles/dapr/tasks/main.yml`: `helm_repository` (dapr repo) → `helm` (release `dapr`, HA off, mTLS on,
  JSON logs, wait) → `k8s_info` (wait until every pod is Ready)
- `site.yml`: roles `common, k3s, helm, dapr`

### 3e. attempt 1 (student, real terminal) ❌
```bash
ansible-playbook site.yml
```
```
TASK [dapr : Install the Dapr control plane]
fatal: [localhost]: FAILED! => msg: an error occurred while trying to read the file
  '/etc/rancher/k3s/k3s.yaml': [Errno 13] Permission denied
PLAY RECAP  localhost : ok=13 changed=1 failed=1     (repo added; install failed)
```
Cause: the `kubernetes.core` modules have an **action plugin** that reads the `kubeconfig` file on the
**controller, as the user who launched Ansible** (ubuntu), before `become` applies. `/etc/rancher/k3s/k3s.yaml`
is root-only (mode 600), so it fails. Fix: point `kubeconfig_path` to the user's copy `~/.kube/config`
(made by the k3s role).

### 3e. attempt 2 (student, real terminal) ✅
Changed `roles/dapr/defaults/main.yml`:
```yaml
kubeconfig_path: "/home/{{ kube_user }}/.kube/config"   # readable by the user (action plugin) and root (module)
```
```bash
ansible-playbook site.yml
```
```
TASK [dapr : Add the Dapr Helm repository]          ok
TASK [dapr : Install the Dapr control plane]        changed
  [DEPRECATION WARNING]: The 'wait_timeout' parameter is deprecated ... Use 'timeout' instead.
TASK [dapr : Every Dapr control-plane pod is Ready] ok
PLAY RECAP  localhost : ok=15 changed=1 unreachable=0 failed=0
```

### 3f. Verification ✅
![Step 3 — Dapr control plane verification](evidence/m4/step3-dapr-verify.png)

Screenshot: `docs/evidence/m4/step3-dapr-verify.png`
```bash
kubectl get pods -n dapr-system
dapr status -k
helm list -n dapr-system
free -h
```
```
NAME                                     READY   STATUS    RESTARTS
dapr-operator-7b48776f7-44bqt            1/1     Running   0
dapr-placement-server-0                  1/1     Running   0
dapr-scheduler-server-0/1/2              1/1     Running   0
dapr-sentry-6f5f77c695-c4k4t             1/1     Running   0
dapr-sidecar-injector-7869645796-58mpd   1/1     Running   0

dapr status -k: sentry, sidecar-injector, placement-server, operator (1 replica each),
                scheduler-server (3 replicas) — all HEALTHY True, Running, version 1.19.2
helm list:      dapr  dapr-system  rev 1  deployed  dapr-1.19.2  app 1.19.2
free -h:        used 3.6Gi (was 3.3Gi) → Dapr control plane ≈ 0.3 GB
```
Notes:
- **3 scheduler replicas although HA is off**: in chart 1.19.2 `replicas: 3` is hard-coded in
  `charts/dapr_scheduler/templates/dapr_scheduler_statefulset.yaml` (embedded etcd needs a quorum).
  Each has a 16Gi PVC on `local-path`; these are host folders, so the 16Gi is not reserved on disk.
- Second run `ansible-playbook site.yml` → **changed=0 (idempotency check passed, reported by the student)**.

**Step 3 done:** Dapr 1.19.2 control plane installed by Ansible + Helm, mTLS on, all pods Ready.

### 3g. Deprecation cleanup (student)
`roles/dapr/tasks/main.yml`: helm task `wait_timeout: 5m` → `timeout: 5m` (new parameter name in kubernetes.core 6.x).

---

## Step 4 — Build the images and load them into k3s

### 4a. `.dockerignore` (Claude)
Appended to `agentbazaar/.dockerignore`:
```
**/node_modules     # web deps: huge, rebuilt inside the image by npm ci
**/dist             # web build output: rebuilt inside the image
**/.dapr            # local dapr run logs
.env                # GROQ_API_KEY: must never be baked into an image
```

### 4b. Web image (student)
- `services/web/Dockerfile`: stage 1 `node:22-alpine` (`npm ci` + `npm run build`), stage 2
  `nginxinc/nginx-unprivileged:1.29-alpine` (non-root, port 8080) with `dist/` + nginx template,
  `ENV GATEWAY_URL=http://gateway:8000`.
- `services/web/nginx.conf.template`: serves the SPA, proxies `/api/` → `${GATEWAY_URL}/` (prefix stripped,
  WebSocket upgrade for `/api/live`).
- Fix: the template had been saved as `nginx.conf.template:` (trailing colon in the file name), which the
  Dockerfile `COPY` would not find → renamed to `nginx.conf.template`.

### 4c. Build the 9 images (student) ✅
```bash
cd ~/microservices/agentbazaar
df -h /
for s in gateway wallet-service catalog-service guardrail-service negotiation-service \
         buyer-agent seller-agent escrow-service web; do
  docker build -f services/$s/Dockerfile -t agentbazaar/$s:0.4.0 . || break
done
docker images | grep agentbazaar
```
![Step 4 — 9 images built](evidence/m4/step4-images-built.png)

Screenshot: `docs/evidence/m4/step4-images-built.png`
```
agentbazaar/buyer-agent:0.4.0          848MB   (Dapr Agents deps)
agentbazaar/seller-agent:0.4.0         848MB   (Dapr Agents deps)
agentbazaar/wallet-service:0.4.0       290MB
agentbazaar/catalog-service:0.4.0      266MB
agentbazaar/escrow-service:0.4.0       265MB
agentbazaar/negotiation-service:0.4.0  265MB
agentbazaar/guardrail-service:0.4.0    230MB
agentbazaar/gateway:0.4.0              208MB
agentbazaar/web:0.4.0                   81.9MB  (nginx + static files, no Node.js)
(+ old :dev images of negotiation, seller, wallet from M1–M3, to delete in 4d)
```
Registry decision: **no push for now.** Images are imported straight into k3s containerd (4d). Pushing to a
registry (GHCR) is the job of the GitHub Actions pipeline (step 8), which ArgoCD will then pull from.

### 4d. Import into k3s + cleanup (student) ✅
```bash
docker save $(docker images --format '{{.Repository}}:{{.Tag}}' | grep 'agentbazaar/.*:0.4.0') \
  | sudo k3s ctr -n k8s.io images import -        # elapsed ≈ 59 s
sudo k3s crictl images | grep agentbazaar
```
![Step 4 — images inside k3s](evidence/m4/step4-k3s-images.png)

Screenshot: `docs/evidence/m4/step4-k3s-images.png` — all 9 images present in k3s as
`docker.io/agentbazaar/<svc>:0.4.0` (crictl shows compressed sizes: agents 187MB, web 23.2MB, others 50–68MB).

```bash
docker image rm agentbazaar/seller-agent:dev agentbazaar/negotiation-service:dev agentbazaar/wallet-service:dev
df -h /                                           # 40G used, 7.2G free (85%) ⚠
```
![Step 4 — old images removed, disk check](evidence/m4/step4-cleanup-df.png)

Screenshot: `docs/evidence/m4/step4-cleanup-df.png`

Disk was low after the builds, so (Claude):
```bash
docker system df            # Build Cache 4.805GB
docker builder prune -af    # Total: 4.805GB
df -h /                     # 36G used, 12G free (77%)
```
**Step 4 done:** 9 images (`0.4.0`) available to Kubernetes without any registry.

---

## Step 5 — Helm chart `deploy/helm/agentbazaar/`

Plan: 5.1 skeleton + Secret + Redis/Postgres/Mailpit · 5.2 Dapr components · 5.3 the 9 services · 5.4 Ingress.

### 5.1 Chart skeleton + infrastructure (files written by Claude)
```
deploy/helm/agentbazaar/
├── Chart.yaml              chart name + version 0.4.0 (= image tag)
├── values.yaml             secretName, storageClass local-path, redis/postgres/mailpit images + sizes
└── templates/
    ├── _helpers.tpl        "ab.labels": app.kubernetes.io/part-of=agentbazaar on every object
    ├── redis.yaml          Service + StatefulSet (appendonly, 1Gi PVC, 64Mi→256Mi)
    ├── postgres.yaml       init ConfigMap (one role + DB per service, passwords from the Secret),
    │                       Service + StatefulSet (2Gi PVC, 128Mi→512Mi, pg_isready probe)
    └── mailpit.yaml        Service (smtp 1025, http 8025) + Deployment (32Mi→128Mi)
```
Checks (Claude):
```bash
helm lint deploy/helm/agentbazaar
# [INFO] Chart.yaml: icon is recommended
# 1 chart(s) linted, 0 chart(s) failed
helm template agentbazaar deploy/helm/agentbazaar | grep -A6 'init.sh'
#   CREATE ROLE wallet LOGIN PASSWORD '$WALLET_DB_PASSWORD';   CREATE DATABASE walletdb OWNER wallet;
#   CREATE ROLE catalog LOGIN PASSWORD '$CATALOG_DB_PASSWORD'; CREATE DATABASE catalogdb OWNER catalog;
```

### 5.1h. Namespace + Secret (student) ✅
```bash
kubectl create namespace agentbazaar                     # namespace/agentbazaar created
kubectl -n agentbazaar create secret generic agentbazaar-secrets \
  --from-literal=JWT_SECRET="$(openssl rand -hex 32)" \
  --from-literal=MANDATE_SIGNING_KEY="$(openssl rand -base64 32)" \
  --from-literal=SEED_USER_PASSWORD=demo1234 \
  --from-literal=POSTGRES_PASSWORD="$(openssl rand -hex 16)" \
  --from-literal=WALLET_DB_PASSWORD="$(openssl rand -hex 16)" \
  --from-literal=CATALOG_DB_PASSWORD="$(openssl rand -hex 16)" \
  --from-literal=GROQ_API_KEY="$(grep '^GROQ_API_KEY=' .env | cut -d= -f2-)"   # secret/agentbazaar-secrets created
kubectl -n agentbazaar get secret agentbazaar-secrets -o jsonpath='{.data}' | tr ',' '\n' | cut -d: -f1
kubectl -n agentbazaar get secret agentbazaar-secrets   # Opaque, DATA 7
helm lint deploy/helm/agentbazaar                       # 0 chart(s) failed
```
![Step 5 — namespace and secret](evidence/m4/step5-namespace-secret.png)
![Step 5 — secret keys and lint](evidence/m4/step5-secret-keys-lint.png)

Screenshots: `docs/evidence/m4/step5-namespace-secret.png`, `docs/evidence/m4/step5-secret-keys-lint.png`.
7 keys: CATALOG_DB_PASSWORD, GROQ_API_KEY, JWT_SECRET, MANDATE_SIGNING_KEY, POSTGRES_PASSWORD,
SEED_USER_PASSWORD, WALLET_DB_PASSWORD. Check (Claude, length only, value never printed):
`kubectl ... jsonpath='{.data.GROQ_API_KEY}' | base64 -d | wc -c` → 56 characters, so the key was read from `.env`.

### 5.1i. Install — attempt 1 (student) ❌
```bash
helm upgrade --install agentbazaar deploy/helm/agentbazaar -n agentbazaar --wait --timeout 5m
# Release "agentbazaar" does not exist. Installing it now.
# Error: context deadline exceeded
```
Diagnosis (Claude):
```bash
kubectl get pods,pvc -n agentbazaar        # mailpit 1/1, redis-0 1/1, postgres-0 0/1 Running; both PVCs Bound
kubectl get events -n agentbazaar          # postgres-0: Readiness probe failed: /run/postgresql:5432 - no response
kubectl logs -n agentbazaar postgres-0     # (empty: the entrypoint never printed anything)
kubectl exec -n agentbazaar postgres-0 -- ps aux
#   PID 1 root 6:19 gosu postgres /usr/local/bin/docker-entrypoint.sh postgres   ← stuck at 100% CPU for 6 min
journalctl -k --since "-15 min" | grep -i apparmor
#   apparmor="DENIED" operation="signal" profile="cri-containerd.apparmor.d" comm="postgres"
#   requested_mask="send" peer="cri-containerd.apparmor.d//&unconfined"
#   info="change_profile unprivileged unconfined converted to stacking"
```
**Root cause:** Ubuntu 26.04's AppArmor stacks k3s's `cri-containerd.apparmor.d` profile with `unconfined`.
The stacked profile denies signals between processes of the same container. Postgres controls its server
processes with signals, so it never starts. (Redis and Mailpit work because they don't do that.)

Tests with a throwaway pod (`kubectl run pgtest ... --overrides=...`, deleted afterwards):
- running as uid 70 (no gosu) → `pg_ctl: could not send stop signal (PID: 28): Permission denied` ❌ same cause
- `securityContext.appArmorProfile: {type: Unconfined}` → `database system is ready to accept connections` ✅

**Fix** in `templates/postgres.yaml` (pod spec): `securityContext: {appArmorProfile: {type: Unconfined}}`
with a comment explaining why. Only this pod drops the profile. `helm lint` → 1 chart(s) linted, 0 chart(s) failed.

### 5.1i. Install — attempt 2 (student) ❌ then fixed (Claude) ✅
```bash
helm upgrade --install agentbazaar deploy/helm/agentbazaar -n agentbazaar --wait --timeout 5m
# Error: UPGRADE FAILED: context deadline exceeded
helm history agentbazaar -n agentbazaar     # rev 1 failed (install), rev 2 failed (upgrade)
kubectl get pod postgres-0 -n agentbazaar -o jsonpath='{.spec.securityContext}'   # {}  ← still the OLD pod
```
Cause: a StatefulSet does not replace a pod that has **never been Ready** during a rolling update (it waits
for it to become Ready first), so the fixed template was never applied. Fix: delete the pod (no data yet):
```bash
kubectl delete pod -n agentbazaar postgres-0
kubectl wait pod/postgres-0 -n agentbazaar --for=condition=Ready --timeout=120s   # condition met (14 s)
kubectl get pod postgres-0 -n agentbazaar -o jsonpath='{.spec.securityContext}'
#   {"appArmorProfile":{"type":"Unconfined"}}
kubectl logs -n agentbazaar postgres-0 | grep -E 'CREATE|init.sh|ready to accept'
#   sourcing /docker-entrypoint-initdb.d/init.sh
#   CREATE ROLE / CREATE DATABASE / CREATE ROLE / CREATE DATABASE
#   database system is ready to accept connections
kubectl exec -n agentbazaar postgres-0 -- psql -U postgres -At -c "select datname||' owner='||pg_get_userbyid(datdba) from pg_database where datname like '%db'"
#   walletdb owner=wallet
#   catalogdb owner=catalog
```

### 5.1j. Release healthy (student) ✅
```bash
helm upgrade --install agentbazaar deploy/helm/agentbazaar -n agentbazaar --wait --timeout 5m   # STATUS: deployed, REVISION: 3
helm history agentbazaar -n agentbazaar     # 1 failed · 2 superseded · 3 deployed "Upgrade complete"
kubectl get pods,pvc,svc -n agentbazaar     # mailpit, postgres-0, redis-0 1/1 Running; 2 PVCs Bound; 3 ClusterIP services
kubectl exec -n agentbazaar redis-0 -- redis-cli ping    # PONG
kubectl exec -n agentbazaar postgres-0 -- psql -U postgres -c '\l'   # catalogdb (owner catalog), walletdb (owner wallet)
```
![Step 5.1 — release deployed, pods, PVCs, services](evidence/m4/step5-1-helm-deployed.png)
![Step 5.1 — databases](evidence/m4/step5-1-databases.png)

Screenshots: `docs/evidence/m4/step5-1-helm-deployed.png`, `docs/evidence/m4/step5-1-databases.png`.
**5.1 done:** infrastructure (Redis, Postgres with one DB per service, Mailpit) runs in k3s from the chart.

### 5.2 Dapr components + Configuration (files written by Claude)
- `values.yaml` + `dapr:` block: config name `agentbazaar`, the 4 agent app-ids (LLM scope), Groq model + endpoint, email sender.
- `templates/dapr.yaml`:
  | Resource | Dev (`dapr/components`) | k8s (chart) |
  |---|---|---|
  | Configuration `agentbazaar` | zipkin on localhost | tracing off until M5; ACL added in step 6 |
  | `pubsub` (pubsub.redis) | localhost:6379 | `redis:6379` (Service) |
  | `statestore` (state.redis, actorStateStore) | localhost:6379 | `redis:6379` |
  | `llm` (conversation.openai → Groq) | key from env via `secretstores.local.env` | key from k8s Secret `agentbazaar-secrets/GROQ_API_KEY` via the built-in `kubernetes` store; scoped to the 4 agents |
  | `smtp` (bindings.smtp) | localhost:1025 | `mailpit:1025`; scoped to escrow-service |
  Same component names as dev, so no code change.
```bash
helm lint deploy/helm/agentbazaar                                   # 0 chart(s) failed
helm template agentbazaar deploy/helm/agentbazaar -s templates/dapr.yaml   # 4 Components + 1 Configuration rendered
```

### 5.2 Install + check (student) ✅
```bash
helm upgrade --install agentbazaar deploy/helm/agentbazaar -n agentbazaar --wait --timeout 5m   # STATUS: deployed, REVISION: 4
kubectl get components,configurations -n agentbazaar      # llm, pubsub, smtp, statestore + configuration agentbazaar
kubectl describe component llm -n agentbazaar | grep -A6 -E 'Scopes|Secret Key Ref'
#   Scopes: buyer-agent, seller-techzone, seller-medina, seller-premium
#   Secret Key Ref: Key GROQ_API_KEY, Name agentbazaar-secrets; model openai/gpt-oss-20b; endpoint https://api.groq.com/openai/v1
```
![Step 5.2 — Dapr components](evidence/m4/step5-2-dapr-components.png)

Screenshot: `docs/evidence/m4/step5-2-dapr-components.png`. **5.2 done** (components are only loaded, and so
really tested, when the sidecars start in 5.3).

### 5.3 The application services (files written by Claude)
- `values.yaml` + `image` (registry `agentbazaar`, tag `0.4.0`, `IfNotPresent`), `resources` presets
  (small 96Mi→256Mi, agent 192Mi→512Mi, web 16Mi→64Mi) and `services:` — 11 Deployments:
  gateway, wallet-service, catalog-service, guardrail-service, negotiation-service, buyer-agent, escrow-service,
  seller-techzone / seller-medina / seller-premium (same image `seller-agent`, 3 settings blocks), web (no sidecar).
- `templates/services.yaml`: one `range` loop → per service an optional ConfigMap `<name>-config` (plain settings:
  seller personas, escrow demo toggles), a Service (port 8000, web 8080) and a Deployment with:
  Dapr annotations (`app-id` = service name, `app-port`, `config: agentbazaar`, small sidecar requests),
  `runAsNonRoot`, env from the Secret (`secretEnv`) then `env` values that use `$(VAR)` (the DB URLs),
  readiness probe on `/health`, a `checksum/values` annotation so a values change restarts the pod.
```bash
helm lint deploy/helm/agentbazaar                                       # 0 chart(s) failed
helm template agentbazaar deploy/helm/agentbazaar -s templates/services.yaml   # 11 Deployments, 4 ConfigMaps
helm template agentbazaar deploy/helm/agentbazaar | kubectl apply --dry-run=server -n agentbazaar -f -   # accepted by the API server
```

### 5.3 Install (student) ❌ attempt 1: images garbage-collected
```bash
helm upgrade --install agentbazaar deploy/helm/agentbazaar -n agentbazaar --wait --timeout 8m
# Error: UPGRADE FAILED: context deadline exceeded
kubectl get pods -n agentbazaar          # all 11 app pods ImagePullBackOff (infra pods still Running)
kubectl get events -n agentbazaar        # Failed to pull "docker.io/agentbazaar/web:0.4.0": repository does not exist
journalctl -u k3s | grep 'Removing image' | wc -l   # 11
journalctl -u k3s | grep image_gc
#   "Disk usage on image filesystem is over the high threshold" usage=85 highThreshold=85 lowThreshold=80
```
**Diagnosis:** the images imported in 4d were not used by any pod yet, so they counted as "unused". When the disk
reached 85 % (kubelet `imageGCHighThresholdPercent`), the kubelet deleted unused images to get back to 80 %,
including all our `agentbazaar/*:0.4.0` images. With `imagePullPolicy: IfNotPresent` k3s then tried Docker Hub,
where these images do not exist. **Fix:** free disk to well below 80 %, re-import, install right away (images used by
running pods are never garbage-collected). Long term: push to GHCR in step 8.

### 5.3b Disk cleanup (Claude) ✅
```bash
df -h /                      # before: 40G used, 7.6G free, 84%
docker builder prune -af     # Total: 2.035GB
docker volume prune -f       # Total reclaimed space: 230.5MB (anonymous volumes only; named volumes kept)
uv cache clean               # Removed 23283 files
npm cache clean --force
df -h /                      # after: 38G used, 9.6G free, 80%
```

### 5.3c Re-import + install (student) ✅
```bash
docker save $(docker images --format '{{.Repository}}:{{.Tag}}' | grep '^agentbazaar/.*:0.4.0$') \
  | sudo k3s ctr -n k8s.io images import -
sudo k3s crictl images | grep agentbazaar      # 9 images (seller-agent 187MB, web 23.2MB, others 50–68MB)
helm upgrade --install agentbazaar deploy/helm/agentbazaar -n agentbazaar --wait --timeout 8m
#   STATUS: deployed, REVISION: 6
kubectl get pods -n agentbazaar                # 10 app pods 2/2 Running, web 1/1, 0 restarts; infra 1/1
df -h / && free -h                             # disk 84% (7.7G free); RAM 4.4Gi used of 7.2Gi, swap 593Mi
```
![Step 5.3 — app pods running](evidence/m4/step5-3-app-pods.png)

Checks (Claude):
```bash
kubectl logs -n agentbazaar deploy/<svc> -c daprd | grep 'Component loaded'
kubectl logs -n agentbazaar deploy/<svc> -c app | grep -iE 'error|exception'
journalctl -k | grep 'apparmor="DENIED"'
```

**Results**

| Check | Result |
|---|---|
| Helm release | revision 6, `STATUS: deployed` |
| Pods | 10 services `2/2` (app + Dapr sidecar), web `1/1` (no sidecar), 0 restarts |
| Infrastructure | redis-0, postgres-0, mailpit `1/1` Running (unchanged since 5.1) |
| App logs (gateway, wallet, catalog, escrow, buyer) | no error, no exception |
| Resources after install | disk 84% (7.7G free) · RAM 4.4Gi used of 7.2Gi · swap 593Mi |

**Dapr components loaded per sidecar** (proves that component scoping works):

| Service | Components loaded | Not loaded (scoped out) |
|---|---|---|
| escrow-service | kubernetes (secret store), pubsub, statestore, **smtp** | llm |
| buyer-agent | kubernetes, pubsub, statestore, **llm** | smtp |
| wallet-service | kubernetes, pubsub, statestore | llm, smtp |

Only the 4 agents can reach the LLM (and so the Groq API key), and only escrow-service can send email.

**AppArmor:** the kernel log shows `operation="signal"` denials (profile `cri-containerd.apparmor.d`) from Go
binaries: daprd, coredns, the Dapr control plane. Unlike Postgres in 5.1, none of these pods failed or restarted,
so no profile change was made.

**5.3 done:** all 11 services run in k3s with their Dapr sidecars, and component scoping is confirmed.
Watch item: disk is back at 84% (kubelet GC starts at 85%); images used by running pods are safe.

### 5.4a End-to-end purchase in k3s (student) ✅
```bash
kubectl port-forward -n agentbazaar svc/gateway 8000:8000          # terminal 1
GATEWAY_URL=http://localhost:8000 scripts/smoke.sh                 # terminal 2
kubectl port-forward -n agentbazaar svc/mailpit 8025:8025          # then http://localhost:8025
```
![Step 5.4a — three negotiations in parallel](evidence/m4/step5-4-smoke-negotiations.png)
![Step 5.4a — decision, escrow saga, balance](evidence/m4/step5-4-smoke-escrow.png)
![Step 5.4a — receipt email in Mailpit](evidence/m4/step5-4-mailpit-email.png)

**Results**

| Check | Result |
|---|---|
| Mandate | intent `int-d0e3b5dc599d`: max 1500.000 TND, laptops, ≥16 GB RAM → approved and signed |
| TechZone (Dell Latitude 5420, list 1390) | 4 rounds, buyer accepts → **AGREED 1254** |
| Medina (HP EliteBook 840 G8, list 1650) | 5 rounds, seller accepts → AGREED 1447 |
| Premium (Dell XPS 13, list 1750) | 6 rounds, seller stops at 1650 (above the mandate) → buyer REJECT → FAILED |
| Buyer decision | `DECIDED`, deal = techzone at 1254 (cheapest of the 2 agreements) |
| Escrow saga | `COMPLETED`, steps VERIFY → LOCK → RESERVE → SHIP → RELEASE, no failed step |
| Wallet | 5000.000 → 3746.000 TND (−1254.000, exactly the deal price) |
| Email | Mailpit: "Deal done: Dell Latitude 5420 (used) for 1254 TND", escrow `esc-952ac00e…` |

This proves the whole M3 flow works inside Kubernetes: service invocation between sidecars, actors (negotiation
sessions, placement), workflows (buyer intent, escrow saga, scheduler), pub/sub on Redis, Postgres per service, and
the SMTP binding to Mailpit.

**LLM note:** buyer-agent logged 50 Groq errors `429 Rate limit ... tokens per minute (TPM): Limit 8000` (3 sessions
in parallel on the free tier). The agent then used its template text. Prices and decisions did not change, because
they come from deterministic code ("the LLM proposes, deterministic code decides"). To fix before the demo: a
higher Groq tier or a lighter model.

### 5.4b Ingress (file written by Claude)
- `templates/ingress.yaml`: one Ingress `agentbazaar`, class `traefik` (k3s built-in, ports 80/443), path `/` → Service
  `web:8080`. The browser only talks to web; nginx in web proxies `/api/` to the gateway, so the gateway and all
  other services stay internal (ClusterIP only).
- `values.yaml` + `ingress: {enabled: true, className: traefik, host: ""}` (empty host = answers on any name/IP).
```bash
helm lint deploy/helm/agentbazaar                                         # 0 chart(s) failed
helm template agentbazaar deploy/helm/agentbazaar -s templates/ingress.yaml | kubectl apply --dry-run=server -n agentbazaar -f -
#   ingress.networking.k8s.io/agentbazaar created (server dry run)
```

### 5.4c Install the Ingress (student) ✅
```bash
helm upgrade --install agentbazaar deploy/helm/agentbazaar -n agentbazaar --wait --timeout 5m   # REVISION: 7, deployed
kubectl get ingress -n agentbazaar
#   agentbazaar   traefik   *   192.168.74.128   80
curl -s -o /dev/null -w '%{http_code}\n' http://localhost/      # 200
curl -s http://localhost/api/health                              # {"status":"ok"}
```
![Step 5.4c — Ingress installed](evidence/m4/step5-4-ingress.png)

**Results**

| Check | Result |
|---|---|
| Helm release | revision 7, `STATUS: deployed` (only the Ingress added) |
| Ingress | class `traefik`, any host (`*`), address 192.168.74.128 (the VM), port 80 |
| `GET /` | 200: the React UI served by web (nginx) through Traefik |
| `GET /api/health` | `{"status":"ok"}`: browser → Traefik → web/nginx → gateway works |

One public entry point (port 80); every backend service is ClusterIP only, reachable only inside the cluster.

### 5.4d Purchase from the browser through the Ingress (student) ✅
Browser at `http://192.168.74.128/` (VM IP, port 80 → Traefik → web): log in, max 1500 TND, ≥16 GB RAM, "Ask my agent".

![UI — start, wallet 3746 TND](evidence/m4/step5-4-ui-start.png)
![UI — three negotiations live](evidence/m4/step5-4-ui-negotiating.png)
![UI — best deal picked, escrow steps lighting up](evidence/m4/step5-4-ui-escrow-steps.png)
![UI — deal done, receipt sent](evidence/m4/step5-4-ui-deal-done.png)

**Results**

| Check | Result |
|---|---|
| UI loads through Traefik | page, login, wallet (3746.000 TND) and catalog shown |
| Live updates | the 3 negotiation cards fill round by round ("Your agent is thinking" → messages) |
| Negotiations (intent `int-bee9ce1dadc3`) | TechZone agreed 1254 (round 4/6) · Medina agreed 1447 (5/6) · Premium no deal (6/6) |
| Decision | "Best deal picked": Dell Latitude 5420 from TechZone at 1254 TND |
| Escrow steps in UI | Mandate verified → Funds locked → Item reserved → Shipped → Seller paid |
| End | "Deal done. Receipt sent by email." · wallet 3746.000 → 2492.000 TND (−1254) |
| Stock | Dell Latitude 5420 (1 left before) disappears from the shop list |

Observations for the report:
- **Same prices as the CLI run in 5.4a** (1254 / 1447 / no deal): prices come from deterministic strategy code, so
  runs are reproducible; only the free text changes.
- **Text is display only:** Medina round 1 shows type `OFFER 1237` while the LLM-written text says "I accept the
  purchase at 1237 TND". The negotiation used the structured `type`/`price` (an offer), not the text.

**Step 5 done:** the full application (11 services + Redis, Postgres, Mailpit) runs in k3s from one Helm chart and is
used from the browser through a single Ingress.
