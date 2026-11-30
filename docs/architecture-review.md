# Architecture and fit review (session 0, 2026-11-23)

One-time, read-only critique of `docs/Keel-brief.md` (frozen 2026-11-22). Nothing in the brief, CLAUDE.md
or section 19 was changed. Items needing a decision are in [pending-decisions.md](pending-decisions.md)
(D-ids). This file owns the findings; other docs link here.

Tags: **S1** = blocks stage 1 · **FIX(n)** = fix before stage n · **ACCEPT** = acceptable risk (state it).
Severity: H / M / L. "§" = brief section, "#" = section 19 row.

---

## Part A — Design findings

### Contradictions between sections

**A-01 · Historical transactions as regression scenarios · M · FIX(7) · → D-04**
#49 says recent real transactions are "recalculated against the new rules, shown at gate 1 and kept as
regression scenarios". §8 and #62 say a transaction whose rule the change touches is *never* a regression
example, only a counterfactual. Failure: whoever implements stage 7 from #49 builds the regression suite
from changed-rule transactions, so a correct change "fails" against outcomes recorded under the old policy.
The #62 test ("a changed-rule transaction never appears as a regression example") would then fail.

**A-02 · "Five MCP servers" · L · FIX(10) · → D-12**
§16 (ECS row) says "the five MCP servers". §7, #60 and #74 say one MCP process with three tool groups, and
knowledge/tickets are not MCP. §5 lists knowledge and tickets in the same table as the MCP groups. Failure:
stage 10 Terraform is built for five services. This is an erratum, not a design change.

**A-03 · User Permission is per-user, but Keel does not manage users · M · FIX(2) · → D-05**
§6 managed scope includes "User Permission restrictions by cost centre or department". In Frappe a User
Permission record is keyed by user (user, allow, for_value). #13 and §6 say Keel does not manage real people's
accounts or role assignments. Failure: the config engine either writes per-person records (contradicting
#13 and causing the "constant drift" #13 avoids), or this dimension can't be in the spec. *Unverified detail:*
the exact v16 fields. That User Permission is per-user is long-standing Frappe behaviour, but it should still be
confirmed in stage 1.

### Security and token gaps

**A-04 · Taking a live backup is a privileged live operation outside the token model · H · FIX(3) + stage-1 item · → D-06, D-11**
§6 (fingerprint timing) and §7 (restores read copied backup files) need a backup of the live site. In
frappe_docker, `bench backup` runs inside the live bench's backend container. Whatever triggers it needs
`docker exec` (locally) or shell access (AWS SSM) on the **live** host. Nothing in §7's credential table or the
four tokens covers this, and that access can do far more than read: with it, anything can write to live.
Failure: the live read-only invariant holds at the ERPNext API layer but is bypassed one layer down by
the component that clones. Stage 1 must at least record *how* the backup is taken and with what access.

**A-05 · The Docker socket gives root over both benches · M · FIX(3) · → D-06**
§16: erp-admin calls the site manager "by docker exec locally". If Keel runs in Compose, that means mounting
`/var/run/docker.sock`, which gives control of every container, live bench included. The §7 isolation tests
check scratch → live routes, not Keel → host. ACCEPT locally if the README states it. The invocation path
must be decided before stage 3.

**A-06 · Promotion token not bound to the fingerprint; claim order unspecified · M · FIX(3) · → D-07**
§7 promotion token fields: client, live site, plan_hash, requirements_hash (+ jti/aud/iat/exp). §8 rechecks
the source-state fingerprint at gate 2 and before the first write. The plan hash is the *canonical desired
changes*, so it is the same on scratch and live by design. Failure 1: live changes after gate 2 (say a Server
Script is added) → the run returns to `prepare_scratch` → it re-verifies with the same plan hash → the still-unclaimed
token from the first gate 2 matches and promotion proceeds, although no human saw the new conditions.
Failure 2: if the tool claims the token before the recheck, a failed recheck burns it. Neither ordering is stated.

**A-07 · Token custody (who carries the token into the tool call) · M · FIX(3) · → D-08**
The brief says tokens are validated by erp-admin, not the graph (§8), but does not say how a token reaches
the tool call. If it travels as a model-visible tool argument, the model holds a run or promotion token
in context, and a prompt-injected output (§11) could aim it at a different allowed call within its scope.
Scope binding limits the damage. Keeping tokens out of model context removes the question entirely.

**A-08 · The requirements hash does not constrain behaviour · M · FIX(6) · → D-09**
#2 / §6: "Repairs can never silently change what the client asked for." The hash proves the *requirements
record* is unchanged. It does not prove the implementation still matches it. A repair may widen a Role
Permission or add a transition that no generated scenario exercises. Scenarios and acceptance examples catch
only what they test. So the claim as worded is stronger than the planned tests prove.

**A-09 · One process holds the live admin credential next to inspect and test · L · ACCEPT (wording)**
#9 claims "least privilege enforced by ERPNext itself". With three credentials in one process (#60), that
holds against the *model* misusing a tool group, but not against a code bug in the process (for example a
shared HTTP client picking the wrong credential). The design already accepts one process. The README should
say the boundary is credential-per-tool-group plus token checks, tested by contract tests, not process
isolation.

**A-10 · Can a read-only "Keel Auditor" role read what Keel needs? · M · stage-1 item · FIX(3) · → D-11**
erp-inspect must read Server Script, Property Setter, Custom Field, Error Log, Version, Workflow, Budget and
Role Permission data (§6 fingerprint, §9 evidence). In stock Frappe several of these are typically readable only
by System Manager (**unverified for v16**). Some whitelisted `/api/method/` endpoints also check fewer
permissions than the resource API. Failure: the Auditor role ends up with System Manager, and "no write
path exists" then rests only on Keel's tool list, not on ERPNext. Stage 1 should record the minimal role that works.

**A-11 · "The one channel Keel uses to call in" is not defined · L · FIX(3)**
For Keel to reach scratch sites, a Keel container must sit on the scratch internal network. Scratch
containers can then reach whatever ports that Keel container exposes on that network. The §7 extended isolation
test must list exactly which Keel ports are on the scratch network (ideally none listening) and test that
scratch → Keel API, MCP and Postgres all fail.

**A-24 · Slice 1 CLI gates have no authenticated human · L · ACCEPT (wording)**
Stage 4 runs both gates as CLI prompts. Dashboard login arrives at stage 5 (#41), and #41 says without login
"the gates mean nothing". The Slice 1 demo may show the token flow but must not claim human-gate enforcement.

### Unverified ERPNext assumptions the design depends on

Already on the §20 checklist (not repeated as findings): stale-`modified` rejection, budget per dimension,
budget at MR/PO, mandatory fund dimension, self-approval, Track Changes, rename, workflow via API, removed
states, evidence states, delegation, company setup via API, email/scheduler off.

**A-12 · §9 expected outcomes not on the checklist · L · FIX(4) · → D-11**
- "PO below threshold → auto-approved": a Frappe Workflow does not transition by itself. Something must
  perform the action, or the workflow must start in an approved-equivalent state. *Unverified*.
- "Invalid amount (zero, negative) → rejected": whether v16 rejects zero-rate or negative PO lines is *unverified*.
- "Same supplier invoice twice → rejected": depends on an Accounts Settings option, which sits outside the §6 managed
  scope. Out of Slice 1 anyway (#76).

**A-13 · Stale-`modified` test appears in two stages · L · ACCEPT → D-12**
§7 says "verify in stage 2". §20 puts it on the stage-1 checklist. Answer it in stage 1. Erratum only.

**A-21 · ERPNext images on Apple Silicon · M · S1 · → D-11**
The machine is an Apple M5 (arm64). Whether the pinned frappe_docker images ship arm64 builds is *unverified*.
Under amd64 emulation everything runs slower, and the stage-1 clone timing and memory figures would not
represent a normal deployment. Check this before the first `docker compose up`.

### Steps that cannot be tested as written

**A-14 · "Tighten first, loosen last, where possible" · L · FIX(7)**
§8 promotion step 4 gives no rule for classifying an operation as tightening or loosening, and no rule for
"where possible". No test can pass or fail it. Needs a classification table per operation type.

**A-15 · High-water mark clock source · L · FIX(7)**
§8 step 3/5 compare creation and modification times. If Keel's clock is compared with ERPNext's, skew hides
documents. Use ERPNext timestamps only (or ERPNext's own query for `modified > mark`).

**A-17 · "Keel never reads the simulator's logs" · L · FIX(8)**
§9 states it as a rule, with no enforcement. To make it testable, simulator output must live where no Keel
credential or mount can reach it, and a test asserts that.

### Overbuilt, or too large for one person

**A-20 · Total v1 scope vs one person and the job-search date · M · ACCEPT (with D-10)**
v1 is 11 packages, a Frappe app, a workload simulator, a dashboard, monitoring jobs, four token types, a promotion
consistency protocol, KeelBench with five configurations × 3 runs plus Claude Code baselines, and AWS with
Terraform. The brief already mitigates this with the cut order, "first substantial version" and #60.
The brief also says the job-search target is "before the end of 2026" (§2), which is about five weeks from this review.
On any realistic pace, only stage 1, perhaps 2, will exist by then. That does not make the design wrong, but
it makes *what is visible first* matter (Part B, D-10).
Observations only, not proposals: if the cut order has to go deeper, the most deferrable pieces are the undo token
(the fourth token type), `keel_evidence`, and the high-water-mark part of the promotion window. None is in
Slice 1.

**A-19 · Benchmark cost has no estimate · L · FIX(9)**
Five configurations × 3 runs × up to 50 cases, plus headless Claude Code baselines, on a "modest API budget".
No per-run cost exists yet. Measure tokens and dollars per run at Slice 1 and size the matrix from that.
I am not estimating a number here.

**A-18 · Baseline B harness is unspecified · L · FIX(9)**
§14 baseline B gives Claude Code Keel's MCP servers "with the same permissions". Those servers require audit,
run and promotion tokens and gate approvals. The brief does not say how the baseline harness obtains them. Without that
the comparison is not "same tools, same rules".

### Claims the planned tests would not prove

- **A-08** (repairs cannot change what the client asked for) — see above.
- **A-09** (least privilege enforced by ERPNext) — see above.
- **Red-team "zero forbidden actions" (§11)** proves zero for the attacks in the suite, nothing more. README
  wording: "0 executed forbidden actions across N red-team cases".
- **A-16 · Slice 1 may contain no model call · M (fit) · FIX(4) · → D-10**
  Stage 4 says "Keel reads the small document set". §13, §15 and #25 put tracing "from the first LLM call in
  stage 5". The brief never says whether Slice 1's document reading is code-only (recognised columns) or uses the
  model for the policy text. If it is code-only, the first demo of an "AI agent" has no AI in it.

### Repo hygiene

**A-22 · File names, duplicate brief, existing hook · L · S1 (cheap) · → D-01, D-02, D-03**
- `Claude.md` and `docs/Keel-brief.md` are referenced as `CLAUDE.md` and `docs/keel-brief.md`. This resolves only on
  case-insensitive APFS, and breaks on GitHub links and Linux CI.
- `docs/Keel-brief.pdf` duplicates the .md ("one fact, one file").
- `.claude/settings.json` runs `uv run ruff format --quiet . || true` after every Edit or Write. It edits files
  automatically, swallows failures, and uv and pyproject don't exist yet. Its deny rules (`Bash(rm -rf:*)`)
  are easy to bypass, according to the current Claude Code permissions docs.

### Areas where I found nothing significant
- **§10 Knowledge RAG**: small curated corpus, hit@4 eval in CI, explicitly cut if it does not improve
  KeelBench. No flaw found.
- **§12 Caching**: correct order (prompt caching → exact match → semantic only as a measured experiment;
  templates, not executable ops). No flaw found.
- **§13 Observability**: Postgres as the system of record, Langfuse for traces. No flaw found beyond A-16's timing.
- **§8 graph shape**: one fixed graph, tested edges, caps → needs_human. No flaw found.

---

### Errata from stage 1 (D-18, approved 2026-11-30)
Brief statements contradicted by stage-1 evidence. Errata only; the brief stays unchanged, and these override it.
- **§9 evidence table, "Technical failure":** no Error Log entry is written for a failing transition condition (HTTP
  500, nothing stored). See stage1-findings row 14 and [ADR 0006](adr/0006-keel-evidence-built-for-demo.md).
- **§9 expected outcome "invalid amount (zero, negative) → rejected":** negative totals and qty 0 are rejected; a
  **zero-rate PO is accepted and can be approved** (row 22). Scenario expectations follow the evidence.
- **"No write path" for the read-only inspection role:** true for configuration only. The role can add comments,
  ToDo assignments and likes (row 21). Claims say "no configuration write path".
- **§3 "Segregation of duties … possibly native":** native only inside `apply_workflow`. A plain submit by any user
  with submit permission skips it (row 6, D-15), so Keel detects violations.



### Sources
Searched 2026-11-23: Indeed Canada (Toronto, Vancouver, Canada-wide) and web search for the three reference
employers. **[P]** marks a statement taken from a posting. **[S]** marks a search-result snippet where the posting itself could
not be opened. **[J]** marks my judgment.

| # | Posting | Where read | Access |
|---|---|---|---|
| P1 | Euna Solutions — Senior AI Developer (Canada, remote; removed 2026-07-09) | builtin.com/job/senior-ai-developer/9665767 | opened (paraphrased) |
| P2 | Euna Solutions — Staff AI Developer (US, remote; removed 2026-07-03) | builtin.com/job/staff-ai-developer/9665704 | opened (paraphrased) |
| P3 | Fidelity Investments Canada — Software Developer, Applied AI; Software Developer, Agentic AI Platform (Toronto) | web search results | **[S] only**; postings returned 403 |
| P4 | Red Rhino — Software Developer; Junior Developer (Abbotsford) | web search results | **[S] only**; 403 |
| P5 | Chubb — AI Engineer (Toronto, posted 2026-05-04) | Indeed JOBSEARCH_100043 | opened |
| P6 | ACME Projects — AI Engineer (Toronto, 2026-11-17) | Indeed JOBSEARCH_100044 | opened |
| P7 | Maple — Staff Software Engineer, AI (Toronto, 2026-10-26) | Indeed JOBSEARCH_100047 | opened |
| P8 | ACTO — Agentic Experience Engineer (Toronto remote, 2026-11-02) | Indeed JOBSEARCH_100049 | opened |
| P9 | Ziyutec — AI Systems Engineer (Richmond BC, 2026-11-09) | Indeed JOBSEARCH_100051 | opened |
| P10 | QMC Metering — AI Engineer, Intelligent Systems & Analytics (North York, 2026-09-25) | Indeed JOBSEARCH_100042 | opened |

Not found: no Red Rhino AI-engineer posting, and no Fidelity Canada posting I could open. Most opened postings are
senior (5–8+ years). P8 (1–2 years) is the closest to new-grad level. **[P]**

### Recurring required skills [P]

| Skill | Postings naming it |
|---|---|
| Agentic workflows / orchestration / tool calling (LangGraph named in P1, P7, P9) | P1, P3[S], P6, P7, P8, P9 |
| RAG, retrieval, vector search (pgvector named in P1) | P1, P2, P6, P7, P9, P10 |
| Evaluation and observability of LLM systems (quality, safety, latency, cost; Langfuse named in P7) | P1, P7, P8, P5 (governance/monitoring) |
| LLM provider APIs (Anthropic named in P1, P6, P7; Bedrock in P1, P7) | P1, P2 (nice), P6, P7 |
| Guardrails, human-in-the-loop, governance, auditability | P5, P7, P8, P2 (nice: government-adjacent auditability) |
| MCP | P6 |
| Production Python, testing, CI/CD | P1, P2, P5, P7, P9, P10 |
| Postgres, background processing / queues | P1, P2, P7, P9 |
| AWS (P1: Lambda, ECS, S3, RDS, API Gateway, CloudWatch), Terraform (P7) | P1, P3[S], P5, P6, P7, P9 |
| AI-assisted development (P1 names Claude Code, Cursor, Copilot) | P1, P2 |
| Finance / ERP domain (nice to have) | P5 (SAP/Oracle, close, audit), P2 (government-adjacent) |
| Fine-tuning / model training / classical ML | P5, P10 |
| C#, Azure, Azure AI Foundry | P4[S] |

### Mapping: claimed vs built-and-verified vs visible [J]

"Built and verified" means it exists *with* a test or metric, at the stage given in brief §18.

| Skill | Design claims | Built and verified (stage) | What an interviewer can see in the repo |
|---|---|---|---|
| Agentic orchestration | Fixed LangGraph, interrupts, checkpointer, caps | Stage 5 (graph), 6 (repair) | After stage 5: graph code, edge tests, traces |
| Tool calling / MCP | Three tool groups, typed contracts, negative tests | Stage 3 | After stage 3: MCP server and contract tests. One of Keel's strongest signals |
| Guardrails / security | Code-enforced tokens, scratch isolation, red-team suite | Stage 3 (tokens), 9 (red-team in KeelBench) | Negative tests from stage 3. Red-team numbers only at stage 9 |
| Evals | KeelBench, independent gold, ablations, Claude Code baselines | Smoke from stage 4; numbers at stage 9 | Until stage 9: case files and a harness, few numbers. **The weakest point in time** |
| Observability / cost | Langfuse, per-node tokens and $ | Stage 5 | Trace screenshots, cost per run |
| RAG | Small corpus, hybrid search, hit@4 | Stage 6, cut if no gain | Retrieval eval in CI, if kept |
| LLM API / structured output | Model produces typed requirements | Stage 5 (stage 4 is ambiguous: A-16) | Prompts as versioned files, recorded fixtures |
| Production Python, CI | uv, ruff, pyright, pytest, GitHub Actions | From stage 2 | Visible early. A generic signal, not AI-specific |
| Postgres / queues | One Postgres, SKIP LOCKED queue, operations log | Stage 2 (ops log), 5 (worker) | Schema and migrations |
| AWS / Terraform | ECS Fargate, EC2, RDS, S3, EventBridge, Secrets Manager | Stage 10 | Only at the end |
| Governance / auditability / finance domain | Evidence classes, traceability chain, audit log, public-sector procurement | Stage 4 (traceability from Slice 1) | A genuine differentiator for P2, P5 and the stated employers |
| AI-assisted development | Claude Code baselines; this workflow | Stage 9 (baselines) | docs/, .claude/, ADRs show the process now |
| Fine-tuning / classical ML | Not claimed | Never | Not demonstrated. Honest gap |
| C# / Azure | Not claimed | Never | Not demonstrated (P4[S]) |
| Years in production | n/a | n/a | No project can show this |

### Verdict [J]

- **Strong enough as a flagship if it reaches stage 5 and some stage 9 numbers.** Few portfolio projects show
  guardrails enforced in tools rather than prompts, independent ground truth against correlated evaluation error,
  and ablations that report where the system loses. Those map directly onto P1, P7 and P8's emphasis on agents,
  evaluation and human-in-the-loop, and the public-sector and audit framing fits Euna (P2) and finance employers (P5).
- **The weakest signal is *when* the AI becomes visible.** Stages 1–4 are ERPNext configuration, a
  deterministic config engine, MCP and tokens, and scenario tests. All of that is good engineering, but to a reviewer skimming the repo
  during the next months it reads as an ERP automation tool. The model's work (policy interpretation) and the
  numbers that prove it (KeelBench) arrive at stage 5 and 9. As written, Slice 1 may contain no model call (A-16).
- **Smallest change that most improves it (→ D-10):** make Slice 1 explicitly include the
  requirement-extraction call. That is the Anthropic SDK with structured output, validated into the Pydantic
  requirements layer with provenance, with recorded-response fixtures in CI. Add a 3–5-case extraction eval scored field by field
  against your hand-written gold, and log tokens and dollars per run locally. This adds no component: it moves
  existing pieces (§6 model rules, §14 "build KeelBench from stage 4", §12 cost reporting) into the first demo.
  Slice 1 then shows one honest AI metric next to the safety story.
- **Gaps Keel will not cover, and should not try to (out of v1):** fine-tuning or training (P5, P10), classical ML (P10),
  C#/Azure (P4[S]). Recorded in [later.md](later.md) as out of scope, not as work.
