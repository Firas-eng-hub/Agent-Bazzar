# ADR 0004: Run CI on GitHub-hosted runners, not a self-hosted runner on the VM

- **Status:** accepted
- **Date:** 2026-12-14
- **Changes:** ARCHITECTURE §9.3 ("GitHub Actions, self-hosted runner on the VM")

## Context
ARCHITECTURE §9.3 planned a GitHub Actions **self-hosted runner on the VM**: the pipeline would lint, test, run the
agent eval gate, build the 9 images and push them, all on the machine that also runs k3s. M4 showed the limits of that
VM (6 vCPU, 7.2 GB RAM, 50 GB disk):
- **Disk:** building the images left ~5 GB of Docker copies and build cache on the VM. At 85 % full the kubelet deleted
  our imported images (step 5.3), and below 15 % free it starts evicting pods (step 7.0).
- **CPU/RAM:** restarting all the services at once froze the VM (step 6c). A parallel image build (Python wheels,
  `npm` for web) would compete with the running app the same way.
- Since step 7 the cluster is deployed by **Argo CD from git** (GitOps): CI no longer needs access to the cluster.

## Decision
Run every CI job on **GitHub-hosted runners** (`ubuntu-latest`). CI pushes images to **GHCR**
(`ghcr.io/firas-eng-hub/agentbazaar-<service>`, public packages) and commits the new image tag to
`deploy/helm/agentbazaar/values.yaml`. Argo CD sees the commit and deploys it; k3s pulls the images from GHCR.
```
git push → GitHub-hosted runner: lint + tests → eval gate → build → Trivy → push GHCR → commit tag
                                                                                          │
VM (k3s):                                          Argo CD sees the commit → sync → pull from GHCR
```

## Alternatives considered
- **Self-hosted runner on the VM** (the original plan): rejected for the disk/CPU/RAM reasons above; it would also
  need a runner service installed and secured (a public repo + self-hosted runner lets forks' pull requests run
  code on the VM unless it is locked down carefully).
- **Self-hosted runner on a second machine:** no second machine in the project budget.
- **Local registry on the VM** instead of GHCR: more disk on the VM, and one more component to run.

## Consequences
- `+` The VM only runs the platform; builds no longer threaten the running app. No Docker build cache on the VM.
- `+` Free: GitHub-hosted runners have no minute limit for public repositories. Clean, reproducible runners.
- `+` Clear GitOps split: CI writes to git and GHCR, Argo CD (inside the cluster) is the only one that deploys.
  No cluster credentials are stored in GitHub.
- `−` CI cannot run tests against the real k3s cluster; end-to-end checks (`scripts/smoke.sh`, `acl-check.sh`,
  `scopes-check.sh`) stay manual on the VM.
- `−` The cluster depends on GHCR being reachable to pull new images (images already pulled keep running).
- `−` Images are public on GHCR. Acceptable: the code is public too and images contain no secrets (secrets come from
  the Kubernetes Secret at runtime, step 6b).
