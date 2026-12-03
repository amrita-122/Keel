# Setup guide (macOS)

These are the prerequisites by when they are needed. "Manual" means you install or configure it yourself. Claude never creates
accounts, enters payment details, or handles secrets (workflow.md). No prices are quoted here. For paid items, check
the vendor's current pricing page before signing up. Versions get pinned when installed, after checking the release
page (CLAUDE.md).

Machine checked 2026-11-23 (read-only): Apple M5 (arm64), 24 GB RAM, 384 GB free disk, macOS 27.0.
That meets brief §18 (16 GB RAM recommended, about 30 GB free disk).

## Immediate (Phase 1)
| Item | State on this Mac | Cost | Manual? | Notes |
|---|---|---|---|---|
| Homebrew | installed (7.0.16) | free | — | |
| Git | installed (2.56.1) | free | — | |
| GitHub CLI `gh` | installed (2.105.0) | free | sign-in is manual (`gh auth login`) | Needed only when a remote repo exists, and that needs your approval |
| Docker Desktop | installed (Docker 29.9.3) | free for personal use; check Docker's subscription terms | **yes**: set the memory limit in Settings → Resources | ERPNext live bench + scratch bench + Postgres. Start with a generous share of the 24 GB, then adjust from P18's measurement |
| uv | **not installed** | free | **yes**: `brew install uv` | Manages Keel's Python and dependencies |
| Python 3.12 or 3.13 | system has 3.15.2 (outside the stack range) | free | via uv: `uv python install 3.13` | The brief pins 3.12/3.13 for LangGraph compatibility. Check support at pin time |
| frappe_docker + ERPNext v16 images | not present | free (GPL) | Claude prepares the Compose files; you start them | Pin an exact image tag. **arm64 support unverified** (architecture-review A-21) |
| Text editor or IDE | your choice | free | — | |

### Docker socket: what it means here
Locally, Keel's backup helper (ADR index, D-06) and the scratch site manager reach the ERPNext containers through
the Docker socket (`/var/run/docker.sock`), either by `docker exec` or by mounting the socket into a container.
**Anything with Docker-socket access controls every container on this Mac, including the live bench and its
database.** It is effectively root over both benches, whatever ERPNext permissions or Keel tokens say. The design
accepts this locally only because everything is synthetic and runs on your own machine. The helper is kept to one fixed command,
and every call is audit-logged. On AWS the same step is one SSM document limited to that command, with no socket. The
README states this limit too.

## Phase 2 (in place 2026-12-02)
| Item | State | Notes |
|---|---|---|
| PostgreSQL 17 + pgvector 0.8.7 (Docker image, pinned by digest) | running via `compose/keel.sh up -d` | 127.0.0.1:5433 only. `compose/keel.sh` creates `compose/keel/.env` with a random password on first run (never printed) |
| ruff, pyright, pytest, pre-commit (through uv) | root `pyproject.toml` dev group | `uv run pre-commit install` done; pyright downloads a Node.js runtime on first run |

## Upcoming
| Item | Needed by | Cost | Manual? | Notes |
|---|---|---|---|---|
| Anthropic API key with a monthly spend limit | Phase 4 (ADR 0005) | paid, usage-based | **yes**: create it in the Anthropic Console, set the spend limit first, store it only in a local `.env` | Never paste it into chat |
| Node.js LTS | Phase 5 (web/) | free | `brew install node` | |
| Langfuse Cloud (free tier, synthetic data only) | Phase 5 | free tier; check limits | **yes**: sign up and create keys | #25 |
| GitHub repository (public) | when you approve publishing | free | **yes** | workflow.md: never published without approval |
| GitHub Actions | with the remote repo | free tier for public repos; check limits | no | CI from Phase 2 |

## Deployment (Phase 8, brief stage 10)
| Item | Cost | Manual? | Notes |
|---|---|---|---|
| AWS account, with a **budget alarm set before anything else** | paid | **yes** | brief §16: deploy for demos, then `terraform destroy` |
| AWS CLI v2 | free | `brew install awscli` | |
| Terraform | free | `brew install terraform` (or `hashicorp/tap/terraform`) | Pin provider versions |
| GitHub Actions OIDC role in AWS | free | **yes**: you create the IAM trust in your account | No long-lived keys |
| Amazon Bedrock model access (optional alternative to the Anthropic API) | paid | **yes** | §16 |

## Optional
| Item | Cost | Notes |
|---|---|---|
| OrbStack or Colima instead of Docker Desktop | OrbStack: check its licensing terms; Colima: free | Often lighter on memory. Only if P18 shows memory pressure |
| psql or a GUI client such as TablePlus | free tiers | For inspecting Keel's Postgres |
| Claude Code headless for the KeelBench baselines | uses API or plan usage | Stage 9. Whether it fits the budget is an open question in brief §20 |
