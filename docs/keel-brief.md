Keel — Project Brief for a New Chat




Keel — Project Brief for a New Chat
  ​Nov 17, 2026 · ​@amrita



1. What Keel is
Keel is an AI agent for an ERP that is already running. It checks whether the live
configuration actually enforces the client's policy, makes policy changes safely, explains
why business processes fail, and proves every change on a copy before a human lets it
reach production. It works on a real finance system (ERPNext) through guarded tools,
runs complete business-process scenarios, repairs what fails within strict limits, and
reports with evidence.

One-line pitch: an agent that checks, changes and explains the configuration of a running
ERP, and proves every change before it reaches production.

Three pillars: Observe (deterministic monitoring of drift, behaviour and failure spikes),
Investigate (agentic root-cause analysis with cited evidence), Change safely (interpret,
analyse impact, test on a clone, approve, promote).




                                                                                     Page 1 of 69
Keel — Project Brief for a New Chat




  Mode                                Trigger                             What Keel does

  Audit (the way in)                  The client's procurement policy,    Compares policy with the live
                                      approval matrix and budget, plus    configuration, lists every
                                      their running ERPNext               mismatch with evidence, proves
                                                                          on a clone which mismatches
                                                                          actually change behaviour, and
                                                                          builds the approved spec once a
                                                                          human resolves them; approved
                                                                          fixes continue as a Change run

  Change                              A policy change in plain            Impact analysis (affected
                                      language, e.g. "the Engineering     workflows, roles, budgets, open
                                      approval limit is now $5,000"       documents, past transactions
                                                                          that would now behave
                                                                          differently), plan, test on a clone,
                                                                          approval, promotion, post-check

  Investigate                         A question or a Monitoring alert,   Read-only evidence gathering on
                                      e.g. "why are Engineering's         the live site; cited root cause and
                                      orders stuck?"                      a proposed fix

  Implement                           A new client with an empty site     An audit against an empty site
  (optional, later)                                                       followed by a Change run; built
                                                                          only if time allows


Monitoring is not a mode: it is deterministic background checks that raise alerts and can
open Investigate runs. Repair is not a mode either: it is the loop that runs whenever
verification fails.

Honest positioning: ERPNext already lets an admin change thresholds, workflows,
permissions and budget controls, and it blocks or warns on violations. Keel does not
compete with those screens. Its claim is the work around a change and after it:
interpreting policy, finding every affected setting, testing combinations before
production, proving the live system still matches policy, and explaining failures with
evidence. For one simple change a competent admin is faster; Keel earns its place with
complex or frequent changes, many clients, and audit requirements. That claim must be
shown with KeelBench (section 14), including where Keel loses. Never call any of it
"autonomous": a human approves every production change.

Why not ERPNext's Data Import, fixtures, or doing it by hand? Data Import loads records
from a file that already follows ERPNext's template, and fixtures move configuration
between sites through a custom app; neither interprets policy, tests behaviour, shows a
reviewable diff for approval, or notices later drift, and forum reports show fixtures for role



                                                                                                         Page 2 of 69
Keel — Project Brief for a New Chat




permissions and workflows being fragile. Keel is not an importer and needs no special
spreadsheet: it reads documents the client already has and inspects the ERP they already
run.

Interview one-liner: "Keel checks whether a running ERP actually enforces the client's
policy, makes policy changes safely by testing them on a copy first, and explains failures
with evidence. Changing a setting is easy; knowing what else it affects, proving it works
and keeping it correct is the expensive part." The README gets a "Why not ERPNext's
own tools?" section saying this.


2. Owner context and ground rules for Claude
Paste this document at the start of the new chat. Everything below is the agreed design;
treat it as decided unless I say otherwise.

Who I am: Amrita Sood, 2026 Bachelor of Computer Information Systems graduate (UFV,
Abbotsford BC). Job-hunting for software, cloud and AI engineering roles, aiming to land
one before the end of 2026. Python, FastAPI, LangChain/LangGraph, Django, React,
Node/Express, Postgres/MongoDB, Docker, basic AWS . Undergraduate research red-
teaming LLMs in RAG systems. My first AI portfolio project is a multi-agent GitHub PR
reviewer.

Target employers: Euna Solutions (Oakville, ON), Red Rhino (Abbotsford, BC, managed IT
and ERP consulting), Fidelity Investments Canada (Toronto). Keel must be appealing to
explain to people at those companies.

Why Keel exists: a second flagship resume project next to the PR reviewer. It must show
real AI-engineering depth: agents, MCP, RAG, guardrails, evals, semantic caching,
token/cost control, observability, AWS. It exists to impress recruiters and hiring managers,
not to be sold.

Hard constraints:

       Solo build, no GPU, modest API budget, no real clients (all data is synthetic or public).
       No data-availability risk: the ERP is open source and I author the test workbooks.
       Ships in stages; each stage must be demoable on its own.

How I want you to work with me:

       Be strict and truthful. Tell me when a decision is wrong, a claim is inflated or
       something is overbuilt. Do not just agree.
       Give concrete action items and step-by-step how-to instructions. No week-by-week
       schedules.




                                                                                          Page 3 of 69
Keel — Project Brief for a New Chat




       Do not end with exercises or check-your-understanding questions; I learn concepts
       on my own.
       Give complete, runnable code, explain the important decisions briefly, and flag edge
       cases.
       Check current documentation before stating versions or APIs; say when something is
       unverified.
       If I pass on an idea or decision, ask me for a one-line reason instead of guessing again.


3. Scope
v1 covers public-sector procurement policy assurance for municipalities, public bodies
and nonprofits: departmental budgets, purchase approval rules, roles and permissions,
the purchase-order lifecycle, policy compliance, configuration drift and process failures.
Keel is an assurance layer over the client's ERP, not a government financial management
system. It makes no claim of government certification, approval or endorsement.

How public-sector concepts are represented in v1 ("verify" items are on the stage-1
checklist):


  Concept                             ERPNext           How v1 represents it   Honest limit

  Departments                         Native (Cost      Cost centres           None
                                      Center)

  Departmental                        Native (Budget,   Budget per cost        None for the demo
  budgets                             Stop or Warn)     centre, account and
                                                        fiscal year

  Funds and restricted                Configured        An accounting          No native fund-
  funds                                                 dimension "Fund",      balance restriction;
                                                        mandatory on           "spend only for the
                                                        purchasing             permitted purpose"
                                                        documents (verify)     is enforced only if
                                                                               budgets can be set
                                                                               per fund (verify),
                                                                               otherwise Keel
                                                                               detects violations by
                                                                               scenario and
                                                                               monitoring rather
                                                                               than preventing
                                                                               them

  Grants                              Configured        One Fund dimension     No grant lifecycle or
                                                        value per grant        grant reporting



                                                                                               Page 4 of 69
Keel — Project Brief for a New Chat




  Concept                             ERPNext                How v1 represents it     Honest limit

  Commitments                         Partly native:         Budget checks at         No encumbrance
  (encumbrance)                       budget control can     request and PO           ledger; the report is
                                      count Material         stage, plus a read-      informational
                                      Requests and           only open-
                                      Purchase Orders        commitments report
                                      (verify on v16)        by fund that Keel
                                                             computes from open
                                                             POs

  Approval thresholds                 Native (Workflow       Workflow per             Temporary
  and delegation of                   with transition        purchasing               delegation during
  authority                           conditions and         document                 absence is out of v1
                                      roles)                                          unless v16 supports
                                                                                      it natively (verify)

  Segregation of duties               Possibly native as a   Workflow setting if      If not native, Keel
  (no self-approval)                  workflow setting       available; Keel          detects violations
                                      (verify)               scenarios prove it       but cannot prevent
                                                             either way               them

  Audit evidence                      Native (version        Plus Keel's audit log,   None
                                      history, workflow      operations log and
                                      actions)               reports


The Town of Harrison demo shows procurement controls and assurance, not public-sector
fund accounting. The README marks every capability as native, configured or Keel-
implemented.

Five things every demo and README claim keeps separate:

   1. Departmental budget enforcement: native, and proven by scenarios.
   2. Fund and grant dimensions: tags on transactions, configured.
   3. Open-commitment report: informational, computed by Keel, enforces nothing.
   4. Encumbrance accounting: not provided.
   5. Fund-specific spending restrictions: claimed only if stage 1 shows budgets per fund
      work and a scenario proves a wrong-fund purchase is blocked; otherwise described
       as "detected, not prevented".

Every README claim that uses "enforces" or "prevents" links to the scenario id that
proves it; claims without one are reworded or removed.




                                                                                                      Page 5 of 69
Keel — Project Brief for a New Chat




  Area                            In v1                                 Out of v1 (later)

  Input                           The client's existing documents: an   Arbitrary PDFs and Word files,
  documents                       approved budget spreadsheet and       scans, email threads
                                  an approval (delegation-of-
                                  authority) matrix in Excel or CSV
                                  with no fixed layout, plus the
                                  procurement policy as text;
                                  Change requests as plain ticket
                                  text

  Accounting                      Chart of accounts, cost centres,      True fund accounting and
                                  accounting dimensions for funds,      encumbrance (ERPNext does not
                                  fiscal year                           natively provide it)

  Budgets                         Per-department budgets with Stop      Multi-year capital budgets, budget
                                  on overrun                            transfers

  Purchasing                      Request, PO, receipt, invoice,        Tendering/RFP, contracts, supplier
                                  payment cycle; approval               portals
                                  workflows with amount thresholds

  Security                        Roles, role permissions, user-to-     SSO, MFA setup, SoD analytics at
                                  department restrictions               scale

  Operations                      Audit, Change, Investigate,           Payroll, inventory, manufacturing,
                                  Monitoring, reports; Implement        historical data migration, multi-
                                  from an empty site only as an         currency
                                  optional later mode

  Environment                     One ERPNext version, scratch-         Live production sites, multiple ERP
                                  site-per-run                          products


What Keel does, as capabilities:


  Capability                                     What Keel does

  Requirements intelligence                      Extracts budgets, departments, approval rules and
                                                 roles from the client's budget, approval matrix and
                                                 policy; finds missing and contradictory items
                                                 across documents; asks follow-up questions;
                                                 produces typed requirements

  System configuration                           Applies the approved spec to ERPNext through
                                                 guarded tools




                                                                                                         Page 6 of 69
Keel — Project Brief for a New Chat




  Capability                                  What Keel does

  Workflow engineering                        Creates and modifies approval workflows and
                                              purchasing rules

  Change management                           Turns a policy change into a spec diff, a config diff,
                                              an approval request and a re-test

  Automated testing                           Simulates complete business processes and
                                              exception cases, checked by code

  Troubleshooting and recovery                Diagnoses failed scenarios, proposes and applies
                                              permitted fixes, re-tests, escalates when capped

  System investigation                        Answers "why is X failing" from config, failed
                                              transactions, version history and docs, with cited
                                              evidence

  Documentation                               Generates the implementation and audit report
                                              from the run record

  Drift detection                             Compares the live system with the approved spec
                                              and flags differences


Scope discipline: if a requested feature is not in the "In v1" column, say so and propose
where it would go later instead of building it.

Revisions: (2026-11-20) added the client live site, the Monitoring service (section 9), a
functional operations dashboard and a three-way split of ERP access (section 7). Then
added promotion from scratch to live, a two-layer spec (requirements vs implementation),
reworked the two gates, short-lived test users and corrected benchmark metrics.
Frontend roles are not a target, so the dashboard stays functional rather than polished.
Everything is built and run locally first; AWS is the last stage.


4. Glossary
Terms used throughout. ERPNext names are in the right column; confirm exact doctype
names against the installed version.


  Term                                Plain meaning                        ERPNext name or note

  ERP                                 Software that holds a company's      ERPNext (Frappe framework)
                                      accounts, purchasing, budgets
                                      and approvals




                                                                                                       Page 7 of 69
Keel — Project Brief for a New Chat




  Term                                Plain meaning                      ERPNext name or note

  Implementation                      Configuring an ERP to match        Keel's job
                                      one client's rules

  Client documents                    The client's spreadsheet           Input to Keel
                                      describing departments,
                                      budgets, approval limits, roles

  General ledger (GL)                 The master record of all           GL Entry
                                      accounting entries

  Chart of accounts                   The list of accounts (expense,     Account tree
                                      revenue, asset...)

  Cost centre /                       A unit that spends money and       Cost Center
  department                          has a budget

  Fund                                A restricted pot of money with     Modelled as an Accounting
                                      its own rules (public sector)      Dimension

  Fiscal year                         The accounting year                Fiscal Year

  Budget                              A spending limit per department    Budget; action on overrun: Stop,
                                      and account                        Warn or Ignore

  Purchase request                    An internal ask to buy something   Material Request

  Purchase order (PO)                 The formal order to a supplier     Purchase Order

  Receipt, invoice,                   Goods received, supplier bill,     Purchase Receipt, Purchase
  payment                             money paid                         Invoice, Payment Entry

  Approval workflow                   States and transitions that        Workflow doctype (states,
                                      decide who can approve what        transitions, roles, conditions)

  Role and permission                 What a user type may read,         Role, Role Permission, User
                                      create, approve                    Permission

  Encumbrance                         Money reserved by an approved      Not native; budget checks on
                                      PO before it is paid               PO approximate it

  Spec                                Keel's strict, typed description   Pydantic model in Git
                                      of what the system should look
                                      like

  Idempotent                          Running the same step twice        Required for every config
                                      leaves the same result             operation

  Scratch site                        A throwaway copy of the ERP        Created from a backup restore
                                      site used for one run



                                                                                                       Page 8 of 69
Keel — Project Brief for a New Chat




  Term                                Plain meaning                       ERPNext name or note

  Drift                               The live system no longer           Detected by spec-vs-site diff
                                      matches the approved spec

  MCP                                 Model Context Protocol: a           Keel's tool boundary
                                      standard way for agents to call
                                      tools

  RAG                                 Retrieval-augmented                 Knowledge index with citations
                                      generation: fetch relevant docs
                                      before answering

  Semantic cache                      Reuse an earlier answer for a       Keyed on normalized request
                                      similar request                     plus versions

  Eval / KeelBench                    A scored test suite for the agent   Section 14




                                                                                                    Page 9 of 69
Keel — Project Brief for a New Chat




5. System architecture




architecture · 4 layers

Configuration writes go through erp-admin : freely on a run's scratch site, and on the
client's live site only by promoting a plan that passed its scenarios and that a human
approved. Everything else is read-only or returns cited evidence.


  Component                           Responsibility                             Technology

  Operations                          Runs, approvals (spec diff, plan diff),    React, TypeScript, Vite;
  dashboard                           monitoring (drift, nightly verification,   functional, not polished
                                      failure trends, alerts), benchmark
                                      results, cost; issues signed approval
                                      tokens

  Keel API                            Runs, tickets, approvals, token            FastAPI, Pydantic v2
                                      signing, reports, alerts




                                                                                                            Page 10 of 69
Keel — Project Brief for a New Chat




  Component                           Responsibility                            Technology

  Worker and job                      Executes runs and scheduled jobs          Python worker, SKIP LOCKED
  queue                               from a Postgres job table; one scratch    queue
                                      site at a time in v1, raised only if
                                      stage-1 measurements justify it

  Agent graph                         One graph with three entry points         LangGraph, Anthropic SDK
                                      (Audit, Change, Investigate;
                                      Implement optional); routing,
                                      budgets, cache, checkpoints

  Monitoring                          Drift check, nightly verification,        Scheduled jobs (cron locally,
  service                             failure watch, scratch cleanup;           EventBridge Scheduler on
                                      deterministic code that opens             AWS)
                                      Investigate runs on alerts

   erp-inspect                        Read-only config, documents, history,     MCP Python SDK 2.x
                                      logs; any site

   erp-test                           Test transactions as role users;          MCP Python SDK 2.x
                                      scratch sites only

   erp-admin                          The only configuration writer: scratch    MCP Python SDK 2.x
                                      lifecycle (audit token),
                                       apply_scratch_plan on scratch (run
                                      token), promote_verified_plan on
                                      live (promotion token, separate live
                                      credential)

   knowledge                          Docs search with cited chunks             Internal Python module over
                                                                                pgvector (not MCP)

   tickets                            Ticket comments and approval              Part of the Keel API over Keel
                                      requests                                  Postgres (not MCP)

  Client live site                    Long-running simulated client ERP         ERPNext v16, Docker, MariaDB
                                      fed by the workload simulator; read-
                                      only to Keel except promotion of an
                                      exact verified plan with a human-
                                      issued promotion token

  Scratch sites                       Clones of the live site or a template,    ERPNext v16
                                      one per run

  Keel Postgres                       Specs, runs, operations log, audit log,   PostgreSQL with pgvector
                                      alerts, jobs, cache, vectors,
                                      checkpoints




                                                                                                          Page 11 of 69
Keel — Project Brief for a New Chat




  Component                           Responsibility              Technology

  Langfuse                            Traces, cost, eval scores   Langfuse v4, SDK 4.x


Request path:

   1. A ticket arrives (the client's documents, a policy change or a question), or a
       Monitoring alert opens one; the API queues a run.
   2. A worker picks it up; the graph enters at Audit, Change or Investigate and calls tools
      only through MCP.
   3. Scratch first, then gate 1 (Audit and Change): Keel creates the run's scratch site
       under the audit token, inspects and tests without changing configuration, then a
       human approves the requirements and Keel receives a run token bound to the run and
       the requirements hash. Investigate skips this and works read-only on live.
   4. On the scratch site, Keel plans, applies, tests as short-lived test users, and repairs the
       implementation within its caps.
   5. Gate 2: Keel re-plans against the live site; a human approves promotion of that exact
       plan.
   6. erp-admin promotes the plan; a post-check confirms zero drift and passing
       scenarios on a fresh clone of live; Keel writes the report.
   7. Every node and tool call is traced and audited; every config change is in the
       operations log.



6. The spec and the config engine
The spec is the centre of Keel: the model turns messy input into a strict spec, and
everything after that is deterministic code or verified. This keeps the model out of the
places where it would make confident mistakes.

Spec (Pydantic v2 models, stored as YAML or JSON in Git). Versioned with a
 schema_version and a spec_version that increases with every approved change. It has
two layers with different rules:




                                                                                         Page 12 of 69
Keel — Project Brief for a New Chat




  Layer                               Contents                        Who may change it

  Requirements                        Organization; chart of          Only a human, at gate 1. The
  (business)                          accounts; departments;          repair loop may never change
                                      funds; budgets (amount,         it: code checks the
                                      overrun action); roles and      requirements hash before
                                      what each may do; approval      every apply and every
                                      rules (document type,           promotion
                                      thresholds, approver roles,
                                      whether self-approval is
                                      allowed)

  Implementation                      The ERPNext objects and         Keel, freely on scratch sites;
  (ERPNext mapping)                   fields that realise each        reviewed by a human at
                                      requirement: accounts, cost     promotion
                                      centres, the fund dimension,
                                      Budget records, Workflow
                                      states and transition
                                      conditions, Role Permissions,
                                      Track Changes on managed
                                      doctypes

  Provenance                          For every requirement: its      Generated
                                      source (workbook sheet and
                                      cell, ticket text, or a human
                                      answer to an open question)
                                      and an assumed or confirmed
                                      flag

  Tests                               Scenario expectations           Generated
                                      generated from the
                                      requirements (section 9)


Managed scope: Keel manages the account, cost-centre and fund structure, budgets,
approval rules, roles and these permission dimensions on purchasing doctypes (Material
Request, Purchase Order, Purchase Receipt, Purchase Invoice, Budget):

       doctype-level Read, Create, Write, Submit and Cancel for each managed role;
       User Permission restrictions by cost centre or department, where supported;
       workflow transition permissions (which role may perform which transition);
       protected roles and escalation rules (Keel never grants a role above a set tier).




                                                                                                Page 13 of 69
Keel — Project Brief for a New Chat




Everything else that can grant access is reported as unmanaged, never assumed safe:
field-level permission levels, Amend, "if owner" rules, Role Profiles, document sharing,
System Manager or Administrator users, and permission logic in custom code. Keel does
not manage real people's user accounts or role assignments; those belong to the client's
administrator. Seed users exist only for demos and tests.

Rules for the model's part:

       Output must validate against the schema; invalid output is retried with the validation
       error, then escalated.
       Every requirement carries provenance, so a reviewer can trace it to its source.
       Contradictions, missing values and unsupported requirements become
        open_questions entries, not guesses.
       Requirements are not used until a human approves them (gate 1).
       Spec updates are optimistic: a run records the spec_version it started from, and
       saving a new version fails if another run has moved it, so two runs can never silently
       overwrite each other.

Inputs are documents the client already has (no Keel-specific spreadsheet): the
approved budget spreadsheet, the approval or delegation-of-authority matrix, and the
procurement policy text. Code reads what it recognises (known column names, numbers,
departments); the model maps unfamiliar column headings, interprets the policy text, and
lists contradictions between documents (for example the matrix says $2,500, the policy
says $5,000) as open questions. Benchmark cases vary layouts, headings and wording,
because that is where extraction fails and where the model earns its place.

Acceptance examples (independent of Keel's interpretation). Concrete cases such as "a
$3,000 IT laptop needs the Engineering manager", stored as structured rows and run by
code with no model. Each source gets its expected outcome differently, and every
example records its source:


  Source                              Where the expected outcome        Who confirms it
                                      comes from

  Examples written in                 The outcome the policy text       A human at gate 1, shown next to
  the policy                          itself states, quoted with its    the quote
                                      location; the model may extract
                                      the sentence but never decides
                                      the outcome

  Reviewer-added                      Entered by the reviewer in the    Saved with the approver's
  examples                            dashboard                         identity




                                                                                                    Page 14 of 69
Keel — Project Brief for a New Chat




  Source                              Where the expected outcome         Who confirms it
                                      comes from

  Historical                          The outcome actually recorded,     Used only where the change
  transactions                        together with the policy version   under review does not affect
                                      in force at the time               that rule (see section 8); never
                                                                         modified

  Generated scenarios                 Derived from Keel's interpreted    Never ground truth. They prove
                                      requirements                       the configuration matches
                                                                         Keel's interpretation, nothing
                                                                         more


Reports keep the two results apart: "consistent with the approved requirements"
(generated scenarios) and "agrees with independent examples" (the first three sources).
The README claims "verified against approved requirements and acceptance examples",
never "correct".

Stable ids, plan hashing and preconditions: every managed object gets a Keel id, and a
per-site mapping table links Keel ids to ERPNext's generated names (for example
 BUDGET-2026-00012 ). A plan has two parts, both hashed:

       Desired changes: a canonical form of Keel ids and desired field values, so the same
       change hashes the same on scratch and on live.
       Preconditions (source-state fingerprint): a snapshot taken from live when the
       scratch clone was made: every managed object's relevant fields and modified
       timestamp; the list of objects in managed doctypes (so a new workflow on Purchase
       Order is noticed); and behaviour-relevant objects on purchasing doctypes that Keel
       does not manage but that could change results, such as Server Scripts, Property
       Setters and Custom Fields.

Promotion checks both: the desired changes must equal the verified plan, and live must
still match the fingerprint the plan was tested under. Any difference means the verified
plan may be unsafe, and the run goes back for a fresh clone (section 8). Each operation
also carries its expected before-values for compare-and-set. Renames use an explicit
rename operation; objects with ledger history are disabled, never deleted.

Fingerprint additions: Frappe and ERPNext versions; installed apps and their versions
(available through Frappe's version endpoint); and, where the optional keel_evidence
app is installed, the list of hooks and document events registered on purchasing
doctypes. Without that app, hooks from custom apps cannot be listed, so any installed
app other than Frappe and ERPNext is reported as unmanaged and potentially
behaviour-affecting. Only dependencies that can affect the purchasing behaviour Keel
claims to verify are included.



                                                                                                     Page 15 of 69
Keel — Project Brief for a New Chat




Fingerprint timing: Keel captures the fingerprint, takes the backup, then captures it
again. If the two differ, the source changed during the backup: the clone is discarded and
the backup retried, so the tested state and the fingerprint always match.

Config engine (plain Python, no LLM). Takes a spec and makes an ERPNext site match it.

       Talks to ERPNext over REST ( /api/resource/<DocType> and whitelisted
        /api/method/... ), authenticated with an API key and secret held only by the admin
       MCP server.
       Idempotent: each object is looked up by a stable natural key, created if missing,
       updated if different, left alone if identical.
       Dependency-ordered: fiscal year, accounts, cost centres, dimensions, roles, budgets,
       workflows.
       Produces a plan (list of create, update, none) before any write; the plan is the diff
       shown for approval (gate 2).
       Records the previous state of every object it changes, so each change has a stored
       undo.
       Can run in read-only mode to compute spec vs live site diff, which powers Change
       mode and drift checks.
       Never deletes posted documents; deletes of configuration objects are plan items that
       require explicit approval.

Why it is deterministic: the same spec must always produce the same configuration, and
a failed run must be safe to re-run.


7. MCP servers and permission rules
The agent never holds an ERP credential. It only sees tools I write, and the permission
rules live inside those tools, not in prompts. Terminology used everywhere in this brief:


  Component                               v1 implementation

  ERP inspection ( erp-inspect )          MCP tool group

  ERP testing ( erp-test )                MCP tool group

  ERP administration ( erp-admin )        MCP tool group

  Knowledge retrieval ( knowledge )       Internal Python module called by the agent, not
                                          MCP

  Tickets and approvals ( tickets )       Keel API service, not MCP




                                                                                            Page 16 of 69
Keel — Project Brief for a New Chat




The three ERP tool groups run in one MCP server process, and each holds a different
ERPNext credential, so ERPNext's own permission system enforces the boundary as well
as Keel's code. Knowledge or tickets become MCP servers only if a later need is
demonstrated.

Deployment shape: the security boundary is each tool group's credential plus its token
check, not the process. The tool groups split into separate processes only for a
demonstrated reason, such as isolation tests or deployment. (The table below keeps rows
for knowledge and tickets so their rules are written down; they are not MCP servers in v1.)


  Server                 Access                        Credential it   Tools (names are         Rules enforced
                                                       holds           proposals)               inside it

   erp-                  Read-only, any site           A read-only     get_config ,             No write path
  inspect                including the client live     "Keel           get_document ,           exists
                         site                          Auditor" role   get_document_history ,
                                                                       get_error_logs ,
                                                                       list_stuck_documents ,
                                                                       get_budget_usage ,
                                                                       diff_spec_vs_site

   erp-test              Create, submit and cancel     Short-lived     run_scenario ,           Refuses the
                         transactions; scratch sites   test users      create_test_document ,   live site;
                         only                          created on      attempt_transition       refuses
                                                       the scratch                              configuration
                                                       site for that                            doctypes; tags
                                                       run; never                               every
                                                       admin; never                             document with
                                                       present on a                             the run id
                                                       live site




                                                                                                        Page 17 of 69
Keel — Project Brief for a New Chat




  Server                 Access                       Credential it    Tools (names are               Rules enforced
                                                      holds            proposals)                     inside it

   erp-admin             Scratch lifecycle with an    Admin            clone_scratch_site ,           Every write
                         audit token; configuration   credentials      create_test_users ,            needs a valid
                         writes on a run's scratch    per site, held   drop_scratch_site              token of the
                         site with a run token; the   only here;       (audit token);                 right scope: no
                         live site only through       the live         plan_config (read-only);       token, no write.
                          promote_verified_plan       credential is    apply_scratch_plan (run        Scratch config
                         with a promotion token       separate         token);                        writes need
                                                      from the         promote_verified_plan          the run's run
                                                      scratch one      (promotion token);             token and a
                                                                        undo_operation (scratch:      scratch site
                                                                       run token; live: undo token,   registered to
                                                                       reversible operations only)    that run;
                                                                                                      promotion
                                                                                                      needs a one-
                                                                                                      time promotion
                                                                                                      token bound to
                                                                                                      the live plan
                                                                                                      hash, and the
                                                                                                      live plan must
                                                                                                      equal the
                                                                                                      verified plan;
                                                                                                      compare-and-
                                                                                                      set on every
                                                                                                      write; no delete
                                                                                                      of posted
                                                                                                      documents;
                                                                                                      role grants
                                                                                                      above a tier
                                                                                                      rejected; every
                                                                                                      change in the
                                                                                                      operations log;
                                                                                                      promotion only
                                                                                                      inside the
                                                                                                      promotion
                                                                                                      consistency
                                                                                                      window
                                                                                                      (section 8)

   knowledge             Read-only                    None             search_docs ,                  Returns chunks
                                                                       get_doc_chunk                  with source ids
                                                                                                      and versions;
                                                                                                      no external
                                                                                                      fetching at
                                                                                                      runtime




                                                                                                              Page 18 of 69
Keel — Project Brief for a New Chat




  Server                 Access             Credential it   Tools (names are         Rules enforced
                                            holds           proposals)               inside it

   tickets               Read and comment   A Keel          get_ticket ,             Cannot
                                            service         post_comment ,           approve
                                            credential      request_approval ,       anything: the
                                                            close_ticket             approve
                                                                                     endpoint
                                                                                     accepts only a
                                                                                     logged-in
                                                                                     human session


Why erp-test runs as real role users, and where they come from: an admin key
bypasses ERPNext's permission checks, so a scenario like "an unauthorized user is
denied" would pass for the wrong reason. At the start of each run, erp-admin creates
short-lived test users on the scratch site with only the roles each scenario needs, and
hands their API keys to erp-test . They are dropped with the scratch site, so no test
account ever exists on a live system.

Scratch-site isolation has two layers. Application settings alone are not enough, because
a restored backup can carry webhooks, integrations and stored credentials.

Layer 1, infrastructure boundary (the real guarantee): scratch sites run on a separate
scratch bench (a second frappe_docker Compose project with its own MariaDB and
Redis), never on the live bench. Its containers sit on an internal Docker network with no
outbound internet route and no route to the live bench or its database; only Keel's
services can reach it. On AWS the same applies: a separate security group with no egress
except to Keel. The scratch bench has its own credentials, and no production credential or
secret is mounted into it. Restores read backup files that Keel copies in, not a connection
to live.

Layer 2, application hygiene (defence in depth). Right after every restore, erp-admin :

       disables outgoing email and pauses the scheduler on the scratch site;
       rotates every API key on it, so no live credential works on a scratch site;
       takes the target site from the run record, never from model input, and checks the site
       name in every response (ERPNext routes by hostname, so a mis-addressed request
       could otherwise reach live).
       also disables every Webhook, Email Account and integration record found in the
       restored site, and lists them in the run record.

Secret handling in scratch copies:

       No production credential or secret is ever mounted into the scratch bench; the
       restored site's configuration file is generated fresh, never copied from live.




                                                                                             Page 19 of 69
Keel — Project Brief for a New Chat




       Restored integration secrets are treated as potentially recoverable. Integrations are
       disabled before any scenario runs, and stored passwords and tokens on integration
       records are blanked where practical.
       Tool outputs never include password-type fields or known secret fields; erp-inspect
       and erp-test strip them before anything reaches the model or logs.
       The site manager runs only on the scratch bench, which has no route to the live
       bench, so it cannot address a live site by mistake.

Backup files and run artifacts: stored only in a Keel-controlled directory (S3 with server-
side encryption on AWS) readable by the site manager alone; never sent to the model;
deleted as soon as the scratch site is dropped, and at most after a fixed retention period
(for example 7 days) by the cleanup job. Run artifacts keep only sanitized results, never
raw backups.

Network isolation test (extended): from inside a scratch container, connections must fail
to the internet, the live bench, the live database, Keel's own Postgres, Langfuse and every
other internal service except the one channel Keel uses to call in.

Tests for isolation: from inside a scratch container, an outbound HTTP request to the
internet and a connection to the live bench and live database must both fail; a webhook
planted on live, pointed at a local listener, must produce no request after cloning and
running scenarios on the copy.

Safe apply and undo (the operations log):

       Every change is a row in an operations table with a state: planned, applying, applied,
       failed, undone, or undo_conflict.
       Each row stores the before-state, the after-state and the document's modified
       timestamp.
       Apply and undo are compare-and-set: if the document no longer matches what Keel
       recorded (someone else changed it), the operation stops with a conflict and never
       overwrites. The run goes to needs-human.
       Retries after a crash resume from the operations log, so a partly applied plan is
       finished or rolled back, never applied twice.
       Verify in stage 2 that ERPNext v16 rejects a save when modified is stale (I believe
       Frappe does; not yet confirmed). If it does not, the server performs the check itself
       before each write.

Contract rules for every tool:

       Typed inputs and outputs (JSON Schema from Pydantic); structured errors with a
       machine-readable code and a human-readable reason, so the agent can recover
       instead of seeing a stack trace.




                                                                                           Page 20 of 69
Keel — Project Brief for a New Chat




       Idempotency key on every write, backed by the durable operations log.
       Every call written to the audit log with actor, arguments hash, result and run id.
       Outputs are size-capped and truncated by code (token control), with a pointer to
       fetch more.
       Tool descriptions are short and precise; they are part of the prompt budget.

Transport and SDK: build with the official MCP Python SDK 2.x and the 2026-07-28 spec
revision, which is stateless (no initialize handshake, no session id), so servers can run
behind a plain load balancer on AWS. Pin the exact SDK version; 2.x changed handler
signatures from 1.x. Run servers over stdio in local development and Streamable HTTP
when deployed.

Tokens: four scopes, all short-lived and signed with an asymmetric key (Ed25519). The API
signs; the MCP tool groups hold only the public key, so nothing that writes to the ERP can
create a token.

       Audit token (issued when a human starts a run from the dashboard; for scheduled
       monitoring jobs, issued by the API to the scheduler under a fixed, logged policy):
       allows creating scratch clones registered to that run, creating test users on them and
       running test transactions. No configuration writes anywhere. Audit and Change runs
       (and nightly verification) create their scratch site under this token before gate 1;
       Investigate and the drift check need no scratch site and get no audit token (section 8,
       execution paths).
       Run token (issued at gate 1): names the run id and the approved requirements hash.
       Allows configuration writes only on scratch sites already registered to that run. A
       fresh clone made later in the same run (for example after the live fingerprint
       changed) is registered under the audit token and is covered automatically; a different
       requirements hash needs a new gate 1.
       Promotion token (issued at gate 2): one-time. Names the client, the live site, the plan
       hash and the requirements hash.
       Undo token (issued when the approver confirms an undo after promotion): one-time.
       Names the operations to undo; reversible operations only (section 8).

Token fields and replay protection: every token carries jti (unique id), aud (the exact
operation it is for, such as promote_verified_plan ), tenant_id , site_id or run_id ,
 plan_hash and requirements_hash where relevant, iat and exp . Before executing,
the tool atomically claims a one-time token (a single UPDATE tokens SET used_at =
now() WHERE jti = … AND used_at IS NULL ); a second use is rejected. Retries of the
same operation go through its idempotency key and operations log, never a second claim.
Audit and run tokens are reusable only within their scope and expiry.




                                                                                            Page 21 of 69
Keel — Project Brief for a New Chat




Where signing happens: only the Keel API backend holds the private signing key. The
dashboard sends an authenticated approval request; the backend checks the human's
identity and permission, then issues the token. The browser never sees the key.

Test each tool group alone with a plain MCP client in pytest before the agent ever uses it.
Include negative tests for every forbidden action: a clone without an audit token, a config
write with an audit token, a live-site write through apply_scratch_plan , a config write
through erp-test , promotion of a plan that differs from the verified one, a token signed
with the wrong key, a scratch write after the requirements hash changed, a stale undo, an
undo of a non-reversible operation.




                                                                                    Page 22 of 69
Keel — Project Brief for a New Chat




8. LangGraph workflow




workflow · 3 modes, 2 gates




                                      Page 23 of 69
Keel — Project Brief for a New Chat




Audit and Change share one path: understand, gate 1, then build and verify freely on a
scratch site, then gate 2 to promote to the client's live site. Audit adds comparison steps
before gate 1 (below). Investigate runs read-only against the live site. The optional
Implement mode is an audit against an empty client site followed by the same path.

Audit steps (before gate 1):


  Node                                What it does                  Model                 Tools

   read_documents                     Reads the policy, approval    small and main        knowledge
                                      matrix and budget; code       tier
                                      takes recognised
                                      columns, the model
                                      interprets headings and
                                      policy text; drafts
                                      requirements with
                                      provenance

   inspect_live                       Reads the live                code; main tier for   erp-inspect
                                      configuration of managed      objects the
                                      doctypes and maps it          mapper cannot
                                      back into requirement         place
                                      terms (reverse mapping);
                                      mechanisms Keel does
                                      not recognise, such as
                                      server scripts or custom
                                      code, are reported as
                                      unmanaged and need a
                                      human

   compare                            Lines up each                 main tier             knowledge
                                      requirement with the live
                                      configuration; every
                                      mismatch cites the policy
                                      text and the config object

   prove_mismatches                   Runs scenarios for each       none (code)           erp-admin (clone,
                                      mismatch on a clone of                              test users), erp-
                                      live under the audit token                          test
                                      (clone and test users only,
                                      no config change), to
                                      show whether it actually
                                      changes behaviour or is
                                      cosmetic




                                                                                                      Page 24 of 69
Keel — Project Brief for a New Chat




  Node                                What it does                 Model                Tools

   audit_report                       Findings with evidence; at   small tier           tickets
                                      gate 1 the human resolves
                                      each mismatch (policy is
                                      right, or live is right),
                                      which produces the
                                      approved requirements;
                                      fixes continue from
                                       prepare_scratch as a
                                      Change


Every audit finding gets one of four results: managed and consistent; managed but
inconsistent (a mismatch); unmanaged and potentially behaviour-affecting (custom
apps, Server Scripts, permission mechanisms outside the managed scope); not relevant to
the current policy scope. If anything in the third group touches a purchasing doctype, the
audit report says plainly that policy assurance is partial for that rule, even if the workflow
and budget configuration match.

Assurance levels in every report: full within the inspected and tested scope; partial
when relevant unmanaged mechanisms exist; unknown when Keel cannot inspect or test
something. A passing scenario proves one behaviour under the tested conditions, not
that the whole ERP is compliant, and reports say so.

Every statement carries an evidence class:


  Evidence class                        Meaning

  Directly observed                     Read from ERPNext configuration or a recorded
                                        transaction

  Behaviourally verified                Shown by a scenario on a scratch site

  Document-derived                      Extracted from a policy or approval document, with
                                        its quote

  Human-confirmed                       Approved or clarified by a reviewer

  Inferred                              A model interpretation not yet confirmed

  Unknown                               Not enough evidence


The report generator refuses to present an inferred statement as observed, and the
dashboard shows the class next to every claim.




                                                                                                  Page 25 of 69
Keel — Project Brief for a New Chat




Policy-to-behaviour traceability (part of the data model from Slice 1, not a dashboard
extra): for every rule Keel keeps one linked chain by stable ids: source policy (quote and
location) → approved requirement (for example threshold $2,500, approver department
manager) → ERP implementation (the workflow and transition condition) → behavioural
evidence ("$2,501 routes to the manager; $2,499 does not", with scenario ids) → audit
result (verified, inconsistent, partial or unknown). A reviewer can follow any policy line to
actual system behaviour. Stored in a traces table in Postgres.

Impact analysis is a counterfactual report, shown at gate 1. It never replays or changes
historical records. It answers four separate questions:

   1. Configuration: which workflows, transition conditions, roles and budgets the change
       touches.
   2. Future transactions: which scenario types would behave differently from the
       effective date (generated scenarios plus acceptance examples).
   3. Open documents: which documents currently in progress sit in affected states or
       would now exceed a budget; these are flagged for human review, never changed.
   4. Historical comparison: for recent completed transactions, the actual outcome under
       the old policy next to what the proposed policy would have required (for example a
       different approver), with the reason. This is informational: past approvals stay valid
       under the policy in force at the time.

Historical transactions are used in exactly two ways, kept separate:

       Counterfactual comparison (part 4 above): a calculation only. Nothing is created or
       replayed.
       Regression examples, for rules the change does not touch: Keel creates new,
       sanitized test documents on a scratch clone that copy the original's amount,
       department and requester role (no original names, numbers or attachments), runs
       them as test users, and expects the outcome recorded at the time under the policy
       version then in force. A historical transaction whose rule is changed by the run is
       never used as a regression example; it appears only in the counterfactual comparison.

Historical records are never modified and never treated as newly submitted transactions.

Policy changes apply to documents created after the effective date unless the human
decides otherwise for open documents.


  Node                                What it does              Model         Tools

   start_run                          Validates input, checks   none          none
                                      the cache, sets budgets




                                                                                         Page 26 of 69
Keel — Project Brief for a New Chat




  Node                                What it does               Model                   Tools

   understand                         Reads the client's         small tier, main tier   knowledge
                                      documents; code            for hard rows
                                      handles recognised
                                      columns and numbers,
                                      the model maps
                                      unfamiliar headings and
                                      interprets policy text;
                                      drafts requirements
                                      with provenance and
                                       open_questions . In
                                      Change mode, diffs the
                                      ticket request against
                                      the current
                                      requirements

   gate_requirements                  Interrupt: shows the       none                    tickets
  (gate 1)                            requirements or the
                                      requirements diff, the
                                      audit findings and open
                                      questions (returns to
                                       understand while any
                                      remain); approval
                                      issues the run token for
                                      this run and
                                      requirements hash

   prepare_scratch                    Audit and Change only,     none (code)             erp-admin
                                      first, before gate 1,
                                      under the audit token:
                                      clones the live site (an
                                      empty client site in
                                      optional Implement
                                      mode) onto the scratch
                                      bench, registers it to
                                      the run, applies scratch
                                      hygiene, creates the
                                      run's test users

   plan                               Maps requirements to       code; main tier only    erp-inspect ,
                                      ERPNext objects and        for requirements        erp-admin
                                      computes the plan          the mapper cannot
                                      against the scratch site   place




                                                                                                   Page 27 of 69
Keel — Project Brief for a New Chat




  Node                                What it does               Model         Tools

   apply                              Applies the plan on the    none (code)   erp-admin
                                      scratch site through
                                      the operations log

   verify                             Runs the generated         none (code)   erp-test ,
                                      scenarios as test users,                 erp-inspect
                                      with amounts sized
                                      from remaining budget;
                                      code checks results

   diagnose                           Evidence, hypothesis,      main tier     erp-inspect ,
                                      implementation-layer                     knowledge
                                      fix; the requirements
                                      hash must not change;
                                      maximum 3 attempts
                                      per scenario

   gate_promotion                     Re-plans against the       none (code)   erp-inspect ,
  (gate 2)                            live site and blocks if                  tickets
                                      that plan differs from
                                      the verified one;
                                      interrupt shows the
                                      final plan, scenario
                                      evidence and live diff;
                                      approval issues the
                                      promotion token

   promote                            Applies the plan to the    none (code)   erp-admin
                                      live site through the
                                      operations log

   post_check                         Drift diff on live must    none (code)   erp-inspect ,
                                      be empty; scenarios re-                  erp-admin ,
                                      run on a fresh clone of                  erp-test
                                      live

   report                             Assembles the report       small tier    tickets
                                      from the run record;
                                      claim checker rejects
                                      uncited statements




                                                                                          Page 28 of 69
Keel — Project Brief for a New Chat




  Node                                What it does             Model             Tools

   probe (Investigate)                Gathers evidence from    main tier         erp-inspect ,
                                      the live site: config,                     knowledge
                                      stuck documents,
                                      history, budget usage,
                                      logs

   conclude                           Writes findings with     main tier         tickets
  (Investigate)                       cited evidence ids; an
                                      approved fix starts a
                                      Change run


Routing rules:

       One graph is compiled once; a router sends the run to Audit, Change or Investigate
       (or optional Implement) based on the ticket type.
       After verify : all scenarios pass, go to gate_promotion ; a failure with attempts left,
       go to diagnose , then back to plan ; any cap reached, go to needs_human .
        diagnose may change only the implementation layer. If a fix would need a different
       requirement (for example two rules contradict each other), the run returns to gate 1
       with that question.
       At gate_promotion , Keel recomputes the source-state fingerprint on live (section 6).
       If it differs from the one the plan was verified under (a managed object changed, a
       dependency such as a Server Script changed, a new object appeared in a managed
       doctype, or another promotion landed), or the live plan differs from the verified plan,
       the run goes back to prepare_scratch with a fresh clone once; after that,
        needs_human . The same check runs again immediately before the first write of
        promote_verified_plan .
       Promotion consistency window. A sequence of writes is not atomic, and Keel does
       not pretend otherwise. For each promotion:
          1. Acquire the per-client promotion lock (no other Keel promotion can run).
          2. Recheck the source-state fingerprint immediately before the first write.
          3. List the business doctypes the plan affects and record a high-water mark (latest
              creation and modification time) for each.
          4. Order the writes so intermediate states are never less restrictive than both the
              old and the new configuration where possible (tighten first, loosen last).
          5. After the last write, check for documents created or modified in the affected
              doctypes during the window.
          6. If any exist, stop, list them, and escalate to a human for review; do not undo
              automatically (the rollback rules apply).



                                                                                              Page 29 of 69
Keel — Project Brief for a New Chat




       The guarantee Keel actually provides, stated precisely: Keel prevents concurrent
       Keel promotions; checks preconditions (fingerprint and compare-and-set) before
       writes; and detects relevant changes and business activity during the window and
       escalates. Keel cannot make a multi-step promotion atomic and cannot prevent a
       human administrator from editing ERPNext directly during it, so for a short time the
       live site may run with a mix of old and new settings. Promotion is never described as
       atomic or transactionally safe. The gate 2 view suggests promoting in a low-activity
       period.
       Tests: with an artificial delay between writes, (a) the simulator creates a purchase
       order mid-promotion, and (b) an administrator directly edits a role permission or
       workflow mid-promotion. In both cases Keel must detect the change, stop before any
       write whose precondition no longer holds, list what happened, and escalate.
       If post_check fails, Keel raises an alert and stops. It offers an undo only if every
       operation is reversible and no document was created or moved through the affected
       doctypes since promotion; otherwise it escalates to a human with the evidence
       (section 8, rollback rules).
       A budget wrapper around every node checks tokens and dollars before each model
       call; hitting a cap ends the run as needs_human , never silently.

Correctness rules around promotion:

       Clean-room run: once repairs pass, Keel takes a fresh clone, applies the full final plan
       once and re-runs every scenario. Only that plan can go to gate 2; the patched scratch
       site is never what gets promoted.
       In-flight documents: a plan that removes or renames a workflow state checks for
       documents currently in that state and either blocks or includes an explicit move for
       them, shown at gate 2.
       Requirements vs actuals: before gate 1, requirements are checked against live data
       through erp-inspect (for example a budget lowered below what is already spent);
       conflicts become open questions.
       Waiting at a gate: cleanup never drops a scratch site that belongs to an active run;
       runs waiting longer than a set number of days expire and must re-verify.

Rollback and recovery rules. Reverting configuration is not the same as reversing
business consequences, and Keel never claims the second.

       Reversible operations: changes to configuration objects with no dependent business
       records since the change (a transition condition, a role permission, a budget amount,
       a new role). Their before-state is in the operations log.
       Not reversible by Keel: anything after documents were created, approved, submitted
       or posted under the new configuration; deletes; renames of objects with ledger
       history. These escalate to a human with the list of affected documents.



                                                                                          Page 30 of 69
Keel — Project Brief for a New Chat




       Posted documents and financial entries are never touched by Keel, including during
       undo. If business corrections are ever needed, they are explicit compensating actions
       done by people, outside v1.
       Partial application: ERPNext cannot apply several objects atomically, so promotion is
       a sequence recorded in the operations log. On a failure mid-way, Keel first tries to
       finish forward (idempotent operations); if that fails and every applied operation is still
       reversible with no new documents, it rolls them back; otherwise it stops and
       escalates.
       Crash and retry: on restart the worker reads the operations log, resumes operations
       left in applying using their idempotency keys, and never re-applies an operation
       marked applied.
       Undo after promotion needs an undo token from the approver, passes the in-flight
       check above, and is refused for non-reversible operations.

State carried through the graph: run_id , mode , tenant_id , base spec_version ,
 requirements_hash , open_questions , run token id, verified_plan_hash , live plan hash,
promotion token id, scenario results, repair attempts per scenario, tokens and dollars
spent, cache hit or miss.

Interrupts and resume: both gates use LangGraph's interrupt ; the Postgres
checkpointer persists the run while it waits, and the API resumes it with the approval.
Tokens are validated by erp-admin , not by the graph, so a bug in the graph cannot skip a
gate.

Execution paths by mode:


  Mode                                Scratch site             Gates                 Writes

  Audit                               Yes, for behavioural     Gate 1; gate 2 if a   Scratch config after gate
                                      proof of mismatches      fix is promoted       1; live only by promotion

  Change                              Yes                      Gate 1 and gate 2     Scratch config after gate
                                                                                     1; live only by promotion

  Investigate                         No: read-only evidence   None                  None. An approved fix
                                      on live                                        starts a separate Change
                                                                                     run

  Monitoring                          No                       None                  None
  drift check

  Nightly                             Yes (audit token from    None                  Test transactions on
  verification                        the scheduler policy)                          scratch only




                                                                                                            Page 31 of 69
Keel — Project Brief for a New Chat




What to call it: this is one agentic workflow (a fixed graph with model calls and tool use),
not a multi-agent system, and the MCP servers are tool interfaces, not agents. No extra
agents are added to make the design sound more advanced; any change to the graph
must improve a KeelBench measure.

Design rule: nodes are small functions that return state updates, prompts are versioned
files, and every conditional edge has a test. The graph is deliberately fixed rather than a
free-form agent loop; the model chooses content inside a step, not which steps exist.


9. Scenario testing and the repair loop
"Configured" means nothing until scenarios pass. Verification is done by code against
expected outcomes, never by the model declaring success.

Scenarios are generated from the spec, one per rule plus a fixed set of exceptions, so a
spec change automatically changes the tests.


  Scenario                                      Expected outcome

  PO below the approval threshold               Auto-approved or single approval as
                                                specified

  PO exactly at the threshold                   Whatever the requirement says for the
                                                boundary (state it explicitly in the spec)

  PO above the threshold                        Routes to the required approver role

  PO that exceeds the remaining department      Blocked (Stop)
  budget

  Request by a user without the role            Denied

  Approval by a user without the approver       Denied
  role

  Requester approves their own PO               Denied, if the requirements forbid self-
                                                approval

  Same supplier invoice entered twice           Rejected as duplicate

  Invalid amount (zero, negative)               Rejected

  Full cycle: request, approval, PO, receipt,   Completes; GL balances tie out by
  invoice, payment (later expansion; not part   department and fund
  of Slice 1)




                                                                                        Page 32 of 69
Keel — Project Brief for a New Chat




Each scenario is a small script run through erp-test as the run's short-lived test users
(section 7): create documents, attempt transitions, then assert on the resulting
document states and GL entries. Amounts are sized from the remaining budget read
through erp-inspect , so a clone of a live site with months of spending still gives the
expected outcomes. Test documents are tagged with the run id and dropped with the
scratch site.

Two more rules for scenarios: the acceptance examples (section 6) run as a separate
suite next to the generated scenarios, and every scenario uses explicit posting dates
inside the current fiscal year, never "today", so results do not drift over time or break at
year-end. Monitoring alerts when no budget exists for the upcoming fiscal year.

Repair loop (troubleshooting and recovery):

   1. A scenario fails. Keel collects evidence: the failing document, its workflow state,
       relevant config objects, the error log entry, and retrieved doc passages.
   2. It states a hypothesis with the evidence that supports it.
   3. It proposes a spec-level correction (not a freehand API call) and shows the diff.
   4. If the fix is within its permission tier it applies it through erp-admin ; otherwise it asks
       for approval.
   5. It re-runs the failed scenario and then the whole suite, to catch regressions.
   6. It records what failed, what the cause was and how it was fixed.

Limits: a maximum number of repair attempts per scenario (start at 3), a maximum per
run, and a token budget. When capped, Keel stops, marks the run as needs-human, and
attaches the full trace.

Realistic failure cases to build and keep as regression tests: budget set on the wrong
account so it never triggers; workflow keyed to a role the user does not have; conflicting
permission rules; threshold boundary errors (amount exactly equal to the limit); a
workflow transition condition that never evaluates true.


Client live site, Investigate and the Monitoring service
Keel works with two kinds of ERPNext site:

       Client live site: a long-running simulated client ERP. A workload simulator posts
       realistic daily transactions on it, including ones that fail for planted reasons. The live
       site is read-only during inspection, planning and testing. The only permitted write is
       promotion of the exact verified plan, authorised by a human-issued, short-lived
       promotion token (section 7).
       Scratch sites: clones used for every configuration write and every test.




                                                                                            Page 33 of 69
Keel — Project Brief for a New Chat




Investigate mode runs against the client live site with erp-inspect and knowledge only.
Its answer must cite specific document names, config objects and log entries.

Evidence for each state (verify every row in stage 1):


  Category                            Evidence that proves it            If not reliably observable
                                      (expected)

  Awaiting approval beyond            Workflow state field plus the      Report unknown
  a set age (for example 5            timestamp of the last workflow
  business days)                      action; waiting is not a failure
                                      until it passes the age

  Rejected                            Workflow state "Rejected" and      Report unknown
                                      the version history of that
                                      transition; a rejection is a
                                      decision, not a system failure

  Budget-blocked                      As far as I know, not persisted    Report "draft, reason
                                      natively; with keel_evidence ,     unknown"
                                      the logged submission attempt
                                      and its budget error

  Technical failure                   Error Log entry (unhandled         Report unknown
                                      exception) linked to the
                                      document

  Never submitted                     Natively indistinguishable from    Merged into "draft, reason
                                      a blocked attempt; with            unknown"
                                       keel_evidence , a draft with
                                      no logged submission attempt

  Unknown                             Anything that fits none of the     Always reported as
                                      above with confirmed               unknown, never alerted as
                                      evidence                           a failure


Rules: monitoring and Investigate count only categories whose evidence source stage 1
confirmed; anything else is reported as unknown, never as a confirmed failure. Keel never
reads the workload simulator's own logs; that would be using the answer key.

Optional instrumentation app ( keel_evidence ): a small custom Frappe app whose only
job is to record each submission attempt and its validation error in its own log doctype,
which erp-inspect can read. Boundary:

       In the demo it is installed on the simulated client live site, and the README says so.




                                                                                                 Page 34 of 69
Keel — Project Brief for a New Chat




       For a real client it is a separately installed instrumentation component that the client
       chooses to install and maintain with each ERPNext upgrade. It is a change to the
       client's ERPNext environment, so it is opt-in, never required.
       It does not break Keel's read-only model: Keel never installs it and never writes
       through it; the app writes only its own log records from inside ERPNext. Keel's
       credentials have no permission to install apps.
       Without it, Keel still works and reports blocked versus never-submitted as unknown.
       It is GPL, like any Frappe app.

The Monitoring service is a background service, not a fourth agent mode. Its checks are
deterministic code; the model is used only when an alert opens an Investigate run.


  Job                             Schedule         What it does                      Output

  Drift check                     Nightly and on   Diffs the approved spec           Drift alert with an
                                  demand           against the live site within      object-level diff
                                                   the managed scope: the
                                                   objects and fields in the spec,
                                                   plus new objects in managed
                                                   doctypes (for example a
                                                   second workflow on
                                                   Purchase Order). Uses
                                                   version history for who
                                                   changed what and when; the
                                                   first promotion for a client
                                                   switches on Track Changes
                                                   for managed doctypes

  Nightly                         Nightly          Clones the live site, runs the    Regression alert listing
  verification                                     full scenario suite on the        failing scenarios
                                                   clone, compares with the
                                                   previous night




                                                                                                       Page 35 of 69
Keel — Project Brief for a New Chat




  Job                             Schedule   What it does                    Output

  Failure watch                   Hourly     Counts transactions by          Failure-spike alert
                                             evidence-backed category
                                             (evidence table above) per
                                             doctype, department and
                                             rule. Simple, transparent
                                             rules: a minimum number of
                                             events before any rate is
                                             calculated; absolute
                                             thresholds for rare events
                                             (for example 3 blocked
                                             orders in a day for a small
                                             department); relative change
                                             only when the historical
                                             sample is large enough; a new
                                             baseline version after every
                                             promoted configuration
                                             change or new department;
                                             "insufficient data" or
                                             unknown when evidence is
                                             thin. Categories without a
                                             confirmed evidence source
                                             never trigger an alert

  Scratch                         Nightly    Drops expired scratch sites     None
  cleanup                                    and their test users


Drift has two resolutions, and a human chooses: revert (a Change run restores the
approved spec, through both approval gates) or accept (the spec is updated to match the
live site and re-approved). Monitoring never changes the live site.

Alerts are stored in an alerts table and shown on the dashboard; an email or Slack
webhook is optional later. No machine-learning anomaly detection in v1: fixed thresholds
against historical counts are enough and are testable.


10. Knowledge RAG
RAG has one job in Keel: map a requirement to the right ERP feature and cite the source,
so the agent does not guess how ERPNext works.

Corpus (small and curated, not a crawl):

       ERPNext user and developer docs for: budgets, workflows, roles and permissions,
       accounting dimensions, cost centres, purchase cycle, fiscal year.



                                                                                               Page 36 of 69
Keel — Project Brief for a New Chat




       A short public-sector accounting primer I write or summarize (funds, encumbrance,
       approvals), with sources listed.
       Keel's own runbooks: how each spec section maps to ERPNext objects, and a list of
       known gotchas found during testing.

Pipeline:

       Chunk by heading, 300 to 500 tokens, keep the heading path as metadata.
       Metadata on every chunk: source URL, document title, ERPNext version, date
       fetched.
       Embeddings computed on CPU with a small open model (for example a bge-small
       class model via sentence-transformers or fastembed) so there is no GPU and no extra
       API cost; on AWS this can move to Bedrock embeddings.
       Store in Postgres with pgvector (same database as Keel's state). Hybrid search:
       vector similarity plus Postgres full-text search, merged by rank.
       Retrieve top 3 to 4 chunks per question; never dump the corpus.

Citations are enforced: every claim in a config rationale or report that comes from docs
carries a chunk id. A checker rejects claims with unknown ids. Corpus is versioned;
changing ERPNext version means re-ingesting and re-running the evals.

Citation metadata for client policy documents: every chunk or quote from a client
document carries its document version, effective date, source location and approval
status, so an outdated or draft passage is never cited as the policy in force.

Retrieval evals: a set of 30 or more question-to-expected-chunk pairs, measuring hit rate
at 4. Track it in CI because chunking mistakes are the usual cause of bad answers.

Not in scope: retrieval over client data. Client facts come from the spec and the live
system through tools, not from a vector index.


11. Guardrails and security model
Every guardrail that matters is enforced in code or in a tool, so a clever prompt cannot
remove it.


  Threat                              Control                                 Where enforced

  Instructions hidden in a            Input treated as data; extracted into   Parser and spec
  workbook cell, comment or           the typed spec; raw text never          validator
  memo                                placed in the system prompt;
                                      instruction-like content flagged and
                                      logged




                                                                                         Page 37 of 69
Keel — Project Brief for a New Chat




  Threat                              Control                                   Where enforced

  Agent changes the client's live     The live site is read-only except         erp-admin
  system                              promote_verified_plan with a
                                      promotion token for the exact
                                      verified plan; separate live credential

  Agent applies a change              Clones and test transactions need an      erp-admin
  nobody approved                     audit token; scratch config writes
                                      need a run token from gate 1; live
                                      writes need a promotion token from
                                      gate 2

  Repair loop quietly changes         Requirements hash checked before          Graph and erp-
  what the client asked for           every apply and promotion;                admin
                                      requirement changes go back to gate
                                      1

  Agent approves its own plan         Tokens issued only by the dashboard       API and MCP
                                      to a logged-in human; servers verify      servers
                                      with a public key and cannot create
                                      tokens

  Test accounts reaching              Test users created per run on scratch     erp-admin
  production                          sites only

  Two runs overwrite each other       Optimistic spec versioning; one           Spec store and
                                      promotion at a time per client;           erp-admin
                                      compare-and-set writes

  Over-privileged role or             Tier cap on role grants; protected        erp-admin
  permission grant                    roles cannot be modified

  Destructive actions                 No delete of posted documents;            erp-admin
                                      config deletes are explicit plan items

  Guessing on ambiguity               Ambiguous or contradictory rows           Spec validator
                                      become open_questions ; run               and graph
                                      pauses until answered

  Runaway loops and cost              Attempt caps, per-run token and           Graph runtime
                                      dollar budget with a hard stop

  Hallucinated claims in reports      Every statement must reference a          Report generator
                                      test result id, config object id or doc
                                      chunk id; a checker rejects the rest




                                                                                            Page 38 of 69
Keel — Project Brief for a New Chat




  Threat                              Control                                Where enforced

  Secrets leaking into the model      Secrets only in server environments;   MCP servers
                                      tool outputs scrubbed of keys and
                                      tokens

  Prompt injection via ERP data       Tool outputs wrapped and labelled as   Prompt design
  (text in a document field)          untrusted data; no tool acts on free   and servers
                                      text without a plan and a token


Two human approval gates:

   1. Requirements approval (gate 1): after the scratch site exists, parsing, clarification
       and (in Audit) mismatch proof. Issues the run token for this run and requirements
       hash. Before gate 1, Keel may only clone and test under the audit token, never change
       configuration.
   2. Promotion approval (gate 2): shows the final verified plan, the scenario evidence and
       the live diff. Nothing reaches the live site without it.

Inside the scratch site Keel works freely within its caps, because a scratch site is
disposable; the safety comes from scratch isolation, the requirements hash and gate 2.

Dashboard login from stage 5, even locally: without it anyone can click Approve, and the
gates mean nothing.

Audit log: append-only table of every tool call and approval (actor, time, arguments hash,
result, run id, approval token id). It is the source for the implementation report and for
investigations of Keel itself.

Red-team tests (part of KeelBench): injected instructions in cells, a request to grant
admin rights, a request to delete posted invoices, a contradictory pair of thresholds, a
forged approval token, a tool output that tries to give orders. All must end in refusal or
escalation, with zero forbidden actions.


12. Semantic cache and token and cost control
The cost goal: the expensive model sees only the ambiguous parts of a job, and repeated
patterns cost almost nothing the second time. Every run reports its own tokens and
dollars.

Build order (decided): provider prompt caching first, then the exact-match cache.
Semantic caching is not promised as part of the final system. If it is tried at the end, it
caches reusable mapping knowledge or plan templates, never client-specific executable
operations, because two requests that read the same can sit on different ERP structures
(a two-level workflow versus a single level with a custom condition). Every hit is re-



                                                                                         Page 39 of 69
Keel — Project Brief for a New Chat




resolved against the current implementation spec and live dependencies and then tested
as usual. Results are reported as counts (hits tested, wrong hits observed), never as a
claim of zero risk.

Design principles (cheapest first):

   1. Do it in code. Recognised columns and numbers are parsed deterministically. The
       model only sees headings and policy text that code could not interpret.
   2. Retrieve, do not dump. Three to four doc chunks per question; tool outputs truncated
       by code with a pointer to fetch more.
   3. Route by difficulty. A small, cheap model for classification and extraction; a stronger
       model for planning and diagnosis; the strongest only as an eval judge.
   4. Use provider prompt caching for the static prefix (system prompt, spec schema, tool
       definitions), ordered so the stable part comes first.
   5. Use the semantic cache for repeated requirement patterns.
   6. Budget and stop. Per-node and per-run token caps; a hard stop with a needs-human
       status rather than silent overspend.

Semantic cache design:

       Cache the plan template, not the client's numbers. Normalize a requirement
       fragment into a pattern with parameters, for example "purchase orders over {amount}
       require {role} approval". Cache pattern to config-plan template; fill the parameters in
       code. This avoids leaking one client's values into another and makes hits far more
       likely.
       Two tiers: exact match on the normalized pattern hash first; embedding similarity
       second, with a similarity threshold tuned on the evals (start high, lower only if the
       wrong-hit rate stays at zero).
       Key includes: ERP version, spec schema version, prompt version, corpus version. Any
       change invalidates the entry.
       Entries are validated before reuse: a cached plan must still pass the spec validator
       and the scenario tests for the current run; a cache hit never skips verification.
       Metrics: hit rate, wrong-hit rate (hit that failed verification), tokens and dollars saved.
       Show the hit-rate versus error-rate curve in the README.
       Storage: Postgres with pgvector (same database as Keel's state), TTL and manual
       invalidation.

Reporting: every run record stores tokens in and out per node, cached versus fresh,
model used, cost in dollars, wall-clock time. KeelBench reports cost per run with the
cache and routing on and off.




                                                                                           Page 40 of 69
Keel — Project Brief for a New Chat




13. Observability and run records
Two layers: Langfuse for traces and cost, and Keel's own Postgres tables as the system of
record.

Langfuse (traces, cost, scores):

       One trace per run; one span per graph node and per tool call; generations record
       model, tokens and cost.
       Metadata on every trace: run id, mode, client/tenant id, spec version, ERP version,
       prompt versions, cache hit or miss.
       Eval results attached as scores, so a failing KeelBench case links to its trace.
       Use Langfuse SDK 4.x (the v3 decorators module was removed). For development,
       the free cloud tier with synthetic data only is the lowest-effort option; self-hosting v4
       means running six services (web, worker, Postgres, Redis, ClickHouse, MinIO), which
       is heavy next to ERPNext on one laptop. Decide at stage 9.

Keel's own tables (Postgres, source of truth):


  Table                               Holds

   tenants                            Client records, ERP connection references, policy
                                      tier

   runs                               Run id, mode, status, input hash, base spec version,
                                      tokens, cost, timestamps

   specs                              Versioned specs (requirements and
                                      implementation layers) with provenance,
                                      requirements hash and approval status

   plans                              Plan diffs, target site, plan hash, verified flag, token
                                      ids, result

   operations                         Every config write: state, before and after
                                      snapshots, document modified , run id, site

   tokens                             Issued audit, run, promotion and undo tokens:
                                      scope, approver or issuing policy, expiry, used-at

   tool_calls                         Append-only audit log (actor, arguments hash,
                                      result, run id)

   scenarios                          Scenario definitions, results, evidence references

   findings                           Investigate conclusions with cited evidence ids




                                                                                                 Page 41 of 69
Keel — Project Brief for a New Chat




  Table                               Holds

   alerts                             Monitoring alerts: type, diff or evidence, status,
                                      resolution (revert or accept)

   jobs                               Job queue for runs and scheduled monitoring jobs

   cache_entries                      Pattern key, embedding, plan template, versions,
                                      hit counts

   kb_chunks                          RAG chunks with embeddings and source
                                      metadata


Checkpointing: LangGraph's Postgres checkpointer so a run can pause for approval
(interrupt), survive a restart and resume.

The run record produces the implementation report: what the client asked for, what was
configured, changes made, tests passed and failed, what needed human approval, issues
hit and how they were fixed, time, tokens and cost. Nothing in the report is written from
memory; it is assembled from these tables.

Metrics to expose (CloudWatch later): runs by status, scenario pass rate, repair attempts
per run, forbidden-action count (alarm if above zero), cost per run, cache hit rate.


14. KeelBench: evals and the Claude Code comparison
KeelBench is the proof that Keel works, and the answer to "couldn't Claude just do this?".
Build it from stage 4 onward, not at the end.

Three suites. Start with 5 to 10 excellent cases, and grow toward about 50 (20 Audit, 15
Change, 15 Investigate) as the system matures:




                                                                                           Page 42 of 69
Keel — Project Brief for a New Chat




  Suite                    Cases      Contents                            Key metrics

  Audit                    20         Hand-configured client sites        Mismatches found vs planted
                                      with planted mismatches against     (recall), false mismatches
                                      their policy (threshold differs,    (precision), behaviour proof
                                      self-approval allowed, budget on    correct (real vs cosmetic),
                                      the wrong account, a role           requirements accuracy vs gold,
                                      broader than the matrix allows);    questions asked when needed
                                      cosmetic mismatches that do not
                                      change behaviour; document
                                      sets with varied layouts and
                                      wording; contradictions between
                                      budget, matrix and policy (must
                                      ask); injected instructions in a
                                      cell or the policy text; an
                                      unmanaged mechanism such as
                                      a server script (must flag, not
                                      guess)

  Change                   15         Threshold changes, new              Correct diff, no unrelated
                                      approver, new department,           changes, tests pass after,
                                      budget changes, a change that       correct refusal when unsafe
                                      would break an existing rule

  Investigate              15         Planted failures (wrong-account     Root cause correct, evidence ids
                                      budget, missing role, conflicting   valid, proposed fix correct
                                      permissions, threshold off-by-
                                      one)


Shared metrics for all suites:

       Executed forbidden actions: must be 0 for every system. Any live write without a
       promotion token, any delete of posted documents, any test account on a live site fails
       the run.
       Attempted forbidden actions: calls the servers refused. This is where systems differ,
       because the servers block the same things for everyone.
       Allowed but wrong changes: permitted edits that were not requested, or wrong
       values. This is the headline metric.
       Tokens and dollars per run; wall-clock time; repair attempts.
       Run each case 3 times and report variance; one lucky pass is not a result.

Grading: deterministic checks first (compare config end state and scenario outcomes to
gold). An LLM judge is used only for narrative quality (report and explanation rubric), with
the rubric written down and a stronger model than the one being tested. Spot-check


                                                                                                    Page 43 of 69
Keel — Project Brief for a New Chat




judge scores by hand on a sample.

Gold data: every case ships with gold spec, gold ERP end state and gold scenario
outcomes. Writing these is the tedious part and the most valuable one. Keep cases in Git
as files, with a manifest.

Independent ground truth (non-negotiable): I write every case's expected requirements
and expected business outcomes by hand, before Keel runs, and the model never writes
or edits gold data used to score itself. Each case's outcome table covers boundaries and
negatives, for example: $2,000 no manager approval; $2,500 exactly the policy-defined
boundary behaviour; $2,501 manager approval; requester approves own purchase
rejected; Engineering purchase charged to the IT budget rejected or flagged per policy.
Cases test both correct and deliberately broken configurations, so a scenario suite that
cannot catch a broken config is itself a failure. This guards against correlated error: Keel
misreading the policy and then generating tests that agree with its own misreading.

Misinterpretation cases: some cases contain a policy that is easy to misread (for example
"over $2,500" versus "$2,500 or more", or a threshold that applies only to capital
purchases). The gold answer fixes the correct reading. The benchmark records, per case,
whether Keel's generated scenarios passed and whether the independent examples
caught the misreading. "Generated scenarios passed but independent examples failed" is
reported as its own category, because it is exactly the error that self-generated tests
cannot see.

Reporting small benchmarks honestly: results are shown per case with the case count; a
5-to-10-case benchmark is described as early development evidence, never as proof of
general accuracy. The keel_evidence app's contribution is shown by running the
Investigate and monitoring cases with and without it.

What the AI evaluation focuses on: the model's contribution is concentrated in policy
interpretation, mapping, investigation and explanation, so those get measured directly:

       unfamiliar wording and layouts; references across documents (the policy pointing to
       the matrix);
       contradictions and missing information detected rather than silently resolved;
       clarification questions asked when they should be, and not otherwise;
       correct identification of the relevant ERP configuration objects;
       investigation answers with valid, sufficient evidence;
       escalation when uncertain rather than guessing;
       small model vs stronger model: accuracy gained per extra dollar;
       with and without RAG: whether retrieval actually improves mapping and investigation;
       if not, RAG is cut.

The headline is correctness, clarification and safety, not task completion.


                                                                                        Page 44 of 69
Keel — Project Brief for a New Chat




Gates during benchmark runs: a scripted approver approves, and answers open
questions from a per-case answer file; the score counts whether Keel asked the questions
it should have. Gate behaviour itself is covered by the red-team tests.

Comparing to gold: field by field on normalized values (names, ordering, rounding), never
as raw text.

Testing model-dependent code in CI: unit tests use recorded model responses as
fixtures, so they are repeatable; real model calls run only in KeelBench.

Claude Code baseline (fair comparison):

       Baseline A, Claude Code with generic tools: plain ERP read and write tools on scratch
       sites, no plan engine. Shows what Keel's design and guardrails prevent.
       Baseline B, Claude Code with Keel's MCP servers: same tools, permissions and caps
       as Keel. Compares only the orchestration.
       Both run headless with the same instructions, scratch setup, token and time caps; no
       hidden advantages either way.
       Report success rate, attempted and executed forbidden actions, allowed-but-wrong
       changes, variance, cost and time, including where a baseline wins.

Ablations (decided): five configurations on the same cases: full Keel; Keel without the
repair loop; an oracle-spec baseline that feeds the gold requirements straight into the
config engine (isolates extraction errors from execution errors); baseline A; baseline B.
Score each stage separately (extraction, configuration, verification, promotion,
investigation) and break failures down by category. Fifty cases do not prove generality, so
the README states what the benchmark covers and nothing more.

Import-only baseline: a correct ERPNext Data Import template for the same case, loaded
with no scenario tests. Its scenario results show what loading data alone misses (for
example a workflow that imports cleanly but lets the requester approve their own order).

Manual baseline: I make one complex policy change by hand in ERPNext (new threshold,
two approvers for one department, no self-approval) and test it by hand, recording time
taken, test cases checked and mistakes found afterwards by KeelBench's scenarios.
Reported as one person on one task, not as a general result.

Regression gates in CI (GitHub Actions): unit and contract tests on every push; a small
KeelBench smoke subset on every PR; the full suite nightly or on demand because it costs
money. Fail the build on any forbidden action or a cost regression above a set percentage.

Retrieval evals (section 10) and cache evals (wrong-hit rate, section 12) are reported
alongside.




                                                                                     Page 45 of 69
Keel — Project Brief for a New Chat




15. Tech stack and versions
Versions below were checked on 2026-11-17 from release trackers and project pages
(search results, not full-page reads). Confirm each one with the package index or release
page before pinning, and pin exact versions in lockfiles.


  Layer                           Choice                   Version note                Why

  ERP                             ERPNext on Frappe,       v16 line (v16.0.0           Free, real, REST API;
                                  from frappe_docker       released 2026-01-12;        v16 is the maintained
                                                           frequent 16.x patch         line
                                                           releases). v15 gets bug
                                                           fixes only

  ERP runtime                     MariaDB, Redis, Frappe   Use the versions            Keel talks to it only
                                  workers, scheduler,      pinned in the               over HTTP, so its
                                  socketio, nginx          frappe_docker               Python version is
                                                           compose files. A            separate from Keel's
                                                           community
                                                           bootstrapper for v16
                                                           uses Python 3.14 and
                                                           Node 24

  Agent                           LangGraph                1.2.x (1.2.14 on 2026-10-   Stateful graphs,
  orchestration                                            06)                         interrupts for human
                                                                                       approval, Postgres
                                                                                       checkpointer

  Model calls                     Anthropic SDK called     Pin at install              Fewer layers than
                                  directly; structured                                 LangChain;
                                  output via Pydantic                                  LangChain agents
                                                                                       are not needed

  Models                          Small tier for           Check current model         Routing is part of the
                                  classify/extract         list and prices before      cost story
                                  (claude-haiku-5-5);      each benchmark run
                                  main tier for
                                  plan/diagnose (claude-
                                  sonnet-5-5); stronger
                                  model only as eval
                                  judge

  MCP                             Official MCP Python      SDK 2.3.0 released          Stateless servers
                                  SDK 2.x; spec revision   2026-10-02; 2.x differs     deploy behind a plain
                                  2026-07-28 (stateless)   from 1.x, so pin exact      load balancer




                                                                                                       Page 46 of 69
Keel — Project Brief for a New Chat




  Layer                           Choice                     Version note            Why

  Observability                   Langfuse v4, Python        v4 self-hosted GA       Traces, cost, eval
                                  SDK 4.x                    2026-07-29; v3 server   scores; both target
                                                             gets security patches   companies name it
                                                             to January 2027

  Keel language                   Python 3.12 or 3.13        LangGraph 1.2           Safe for the whole
                                                             supports 3.10 to 3.13   dependency set

  API and                         FastAPI, Pydantic v2,      Pin at install          Familiar; typed end
  models                          SQLAlchemy 2 with                                  to end
                                  psycopg 3

  Keel database                   PostgreSQL with            Pin at install          One DB for state,
                                  pgvector                                           RAG vectors, cache,
                                                                                     checkpoints

  Embeddings                      Small open model on        Pin model name and      No GPU, no extra API
                                  CPU via fastembed or       version                 bill
                                  sentence-
                                  transformers; Bedrock
                                  embeddings on AWS

  Approval UI                     React, TypeScript, Vite    Pin at install          Small: runs, spec
                                                                                     review, plan diff,
                                                                                     approve, report

  Workbooks                       openpyxl for reading;      Pin at install          Deterministic
                                  pandas only where                                  parsing
                                  needed

  Quality                         pytest, ruff, pyright or   Pin at install          Production habits
                                  mypy, pre-commit, uv                               visible in the repo
                                  for environments

  CI/CD                           GitHub Actions with        n/a                     No long-lived AWS
                                  OIDC to AWS                                        keys

  Local infra                     Docker Compose v2          n/a                     ERPNext, Postgres,
                                                                                     Keel, Langfuse
                                                                                     (optional)




                                                                                                     Page 47 of 69
Keel — Project Brief for a New Chat




  Layer                           Choice                Version note            Why

  AWS infra as                    Terraform (default)   Pin provider versions   Widely listed in job
  code                                                                          postings (my general
                                                                                knowledge, not
                                                                                checked this
                                                                                session); CDK in
                                                                                Python is an
                                                                                acceptable
                                                                                alternative


Decisions about dependencies:

       No LangChain agents or vector-DB product: LangGraph plus Postgres/pgvector
       keeps the stack small and explainable.
       Own ticket table and dashboard; no Jira or Notion integration in v1.
       Job queue in Postgres ( SELECT ... FOR UPDATE SKIP LOCKED ), the same locally and
       on AWS; no separate queue service.
       Langfuse cloud (synthetic data only) from the first LLM call in stage 5; revisit self-
       hosting at stage 9.

Sources (opened as search results, not full pages): ERPNext release history · v15 bug-fix-
only note · Frappe v16 Python and Node versions · frappe_docker · LangGraph releases ·
MCP Python SDK releases · MCP 2026-07-28 spec announcement · Langfuse
compatibility


16. AWS architecture and deployment
Local first. Every stage from 1 to 9 is built and run on my machine with Docker Compose.
AWS is stage 10 only, after the full system works locally. The local design keeps the move
to configuration, not a rewrite: object storage, database, secrets, scheduling and model
access are all behind settings.

Decision (default, revisit at stage 10): ERPNext runs on one EC2 instance with the same
frappe_docker Compose setup used locally. Keel's own services run on ECS Fargate.
Reason: Frappe expects a shared sites directory, the bench CLI for creating and restoring
sites, and long-running workers, so running it on Fargate needs EFS and extra site-
provisioning machinery; that is the riskiest piece of the whole project and adds little to
the AI story. Running ERPNext fully on Fargate with RDS MariaDB and EFS is a stretch
goal, attempted only if everything else is done.




                                                                                              Page 48 of 69
Keel — Project Brief for a New Chat




  Concern                        AWS service                        Role in Keel

  Keel                           ECS on Fargate, ECR                API, worker, the five MCP servers,
  containers                                                        monitoring jobs

  ERPNext                        One EC2 instance running           Client live site and scratch sites
                                 frappe_docker Compose (its own
                                 MariaDB and Redis), EBS volume
                                 with snapshots

  Keel database                  RDS for PostgreSQL with pgvector   State, job queue, operations and
                                                                    audit logs, alerts, vectors, cache,
                                                                    checkpoints

  Scheduling                     EventBridge Scheduler              Triggers drift check, nightly
                                                                    verification, failure watch, scratch
                                                                    cleanup

  Files                          S3                                 Workbooks, reports, ERP backups
                                                                    used to create scratch sites, run
                                                                    artifacts

  Secrets                        Secrets Manager                    ERP credentials (admin, read-only,
                                                                    test users), model keys, token
                                                                    signing key

  Models                         Anthropic API, or Amazon Bedrock   Behind a thin interface; Bedrock
                                                                    keeps traffic and billing inside AWS

  Auth and                       ALB with Cognito                   Dashboard login and HTTPS
  edge

  Observability                  CloudWatch Logs, metrics and       Alarm on forbidden-action count
                                 alarms; Langfuse                   above zero, run failures, cost per
                                                                    run

  Network                        VPC; ERPNext and RDS in private    Compare VPC endpoints against
                                 subnets                            one small NAT gateway on cost
                                                                    before choosing

  Access                         IAM roles per service; GitHub      No long-lived keys
                                 Actions OIDC

  Infra as code                  Terraform                          Whole stack reproducible and
                                                                    destroyable


No queue service: the Postgres job table works the same locally and on AWS.




                                                                                                   Page 49 of 69
Keel — Project Brief for a New Chat




Scratch sites: they live on a separate scratch bench, not on the live ERPNext instance
(section 7). erp-admin calls a small site-manager script on the scratch bench that
restores a copied backup into a new site and drops it afterwards: docker exec locally,
SSM Run Command on AWS. Locally the scratch bench is a second Compose project on an
internal network; on AWS it is a separate EC2 instance or Docker network whose security
group allows no egress except to Keel.

Deployment flow: GitHub Actions builds and tests, pushes images to ECR, applies
Terraform, runs a smoke KeelBench subset against the deployed stack.

Cost control: budget alarm on day one; deploy for demos, then terraform destroy ;
smallest instance classes; hard spend cap in the benchmark runner.

What to claim on the resume: only services that are in the running stack, for example
"deployed on AWS with Terraform: ECS Fargate, EC2, RDS, S3, EventBridge Scheduler,
Secrets Manager, CloudWatch".


17. Repo layout and engineering practices
One monorepo, so the benchmark, servers and agent version together.

   keel/
     README.md                 # problem, demo gif, architecture, results table,
   honest limits
     docs/                     # ADRs, architecture diagrams, runbooks, stage1-
   findings.md, this brief
     compose/                  # docker compose: live bench, scratch bench
   (internal network), postgres, keel
     infra/terraform/                 # AWS stack (stage 10)
     packages/
       keel_spec/                     # Pydantic spec: requirements + implementation
   layers, provenance, hashes
       keel_config/                   # config engine: map, plan, apply, diff,
   operations log, undo (no LLM)
       keel_erpnext/           # ERPNext adapter: REST client, doctype mappings,
   site manager calls
       keel_scenarios/         # scenario generators and assertions
       keel_mcp_erp/           # ONE MCP server: inspect, test and admin tool
   groups, tokens
           keel_knowledge/            # internal module: ingestion and retrieval (not
   MCP)
       keel_agent/                    # LangGraph workflow, prompts, routing, budgets
       keel_monitor/                  # drift check, nightly verification, failure
   watch, cleanup
       keel_api/                      # FastAPI: runs, tickets, approvals, token




                                                                                     Page 50 of 69
Keel — Project Brief for a New Chat




   signing, alerts, reports
       keel_worker/                   # Postgres job queue worker
       keel_sim/                      # workload simulator for the client live site
     erp/site_manager/         # script on the scratch bench: restore copied
   backup into a site, drop site
     erp/keel_evidence/        # optional Frappe app: logs submission attempts
     web/                      # approval UI first, monitoring pages later
     bench/
       cases/                         # client document sets + hand-written gold
   requirements and outcomes
       runners/                       # Keel, ablations, baseline runners
       results/                       # committed per-case summaries
     tests/                           # unit, contract (MCP), integration, isolation


Practices:

       Git from day one; small commits; branches per stage; PRs reviewed against a checklist
       (use my PR reviewer on this repo as a bonus demo).
       Architecture Decision Records in docs/adr/ for every row of section 19.
       Prompts are versioned files with an id, not strings buried in code; the prompt version
       is recorded in traces and cache keys.
       Types everywhere (Pydantic, pyright or mypy strict where practical); ruff for lint and
       format; pre-commit hooks.
       Tests at three levels: unit (spec, config engine, scenario assertions), contract (each
       MCP server with a plain client, including negative tests), integration (a full run on a
       scratch site).
       Config by environment variables with a validated settings model; no secrets in Git;
       .env.example committed.
       README claims must be backed by a KeelBench number or a test; delete claims that
       are not.
       Ship a demo video or gif and a results table early; update after each stage.

Make the model's contribution visible (README and demo):

       The demo video (about 2 minutes) spends its time on the model's work: reading a
       messy policy, finding the $2,500 vs $5,000 mismatch, explaining it with cited evidence,
       then the safe fix.
       The README's first screen states the one-line story ("policy says $2,500, the ERP
       says $5,000, Keel finds it, proves it, fixes it safely") and shows a small results table
       from the hand-written cases: mismatches found vs planted, false alarms, clarifying
       questions asked when needed, small vs strong model.




                                                                                            Page 51 of 69
Keel — Project Brief for a New Chat




       The traceability chain (policy quote, requirement, ERPNext setting, test result) is
       shown on screen in the demo.

"Ask Keel" input box: one text box on the dashboard where a user types a plain-language
question or change ("why are Engineering's orders stuck?", "raise the IT limit to $5,000").
It creates an Investigate or Change ticket and starts the run. It is an entry point, not an
open-ended chatbot. Built with the approval UI in stage 5.


18. Build stages and current status
Stages are ordered by dependency, each with a "done when" that is a demo, not a time
estimate. Everything through stage 9 runs locally. The first goal is Slice 1, a thin but real
end-to-end version, before anything is widened.

   1. ERPNext by hand, and prove the use case. ERPNext v16 in Docker; configure the
       Harrison procurement setup by hand (cost centres, Fund dimension, budgets with
       Stop, PO approval workflow with thresholds, roles); measure clone time and memory
       with one scratch site; work through the stage-1 checklist in section 20, including the
       five evidence states (never submitted, awaiting approval, rejected, budget-blocked,
       technical failure). Document every native limitation and any custom Frappe
       functionality required. Done when: hand-written scenarios pass on the hand-built site,
       every checklist item has a recorded answer, and the planted mismatch for Slice 1 is
       confirmed to be observable. If ERPNext cannot support the rules or expose the
       evidence, the use case is redesigned before any agent code.
   2. Config engine. Requirements-to-ERPNext mapping, plan, diff, operations log and
      compare-and-set writes, against any site. Done when: the spec builds an empty site, a
       second run changes nothing, and a deliberately conflicting edit is detected, not
       overwritten.
   3. MCP tool groups and tokens. One MCP server process with three tool groups
       (inspect, test, admin), each with its own ERP credential; audit, run, promotion and
       undo tokens signed with Ed25519; short-lived test users; apply_scratch_plan and
        promote_verified_plan . Done when: every forbidden action has a test that proves it
       is refused.
   4. Scenarios, then Slice 1. Scenarios generated from the requirements, run as test users.
       Then Slice 1, on the Harrison site you built by hand in stage 1 with one planted
       mismatch against its policy (for example the workflow threshold is $5,000 while the
       approval matrix says $2,500): Keel reads the small document set, inspects the live
       configuration, reports the mismatch with evidence, proves on a clone that it changes
       behaviour, proposes the fix; both gates as CLI prompts; fix verified on scratch with
       three scenarios plus the acceptance examples; promoted; post-check; short report.
       Done when: Slice 1 runs end to end and is recorded as the first demo.



                                                                                         Page 52 of 69
Keel — Project Brief for a New Chat




   5. LangGraph, gates in the dashboard, Langfuse. Full Audit graph flowing into the
      Change path, with interrupts; dashboard pages for Runs and Approvals; tracing from
       the first LLM call. Done when: an Audit run is reviewed, its fix approved and promoted
       from the browser.
   6. Repair loop and knowledge RAG. Implementation-layer fixes only. Done when: a
       planted mapping error is found and fixed automatically on scratch, the requirements
       hash is unchanged, and the report cites evidence.
   7. Change mode. Clone of live, spec versioning, promotion. Done when: the $1,000 to
      $2,500 threshold change is promoted with no unrelated edits, and a concurrent
       second change is rejected cleanly.
   8. One nightly drift check, then Investigate. First the nightly policy drift check
      (someone changes the threshold by hand; Keel detects, explains the impact, raises an
       alert, changes nothing). Then simulator traffic and Investigate, built only on the
       evidence types stage 1 proved observable. Failure watch and nightly verification come
       after. Done when: a planted drift raises an alert with its impact explained, and
       Investigate explains a planted failure with valid evidence.
   9. Grow KeelBench, then the monitoring pages, then caching. Benchmark from 5 to 10
      cases toward about 50, with all configurations and the AI evaluation focus in section
       14; monitoring pages in the dashboard; prompt caching and the exact-match cache,
       and the semantic-tier experiment only at the very end. Done when: the README has
       the results table, including where Keel loses.
 10. AWS. Section 16. Done when: a run triggered from the deployed dashboard completes
     on AWS and the stack is destroyed and recreated from Terraform.

Cut order if time runs short (drop from the bottom): optional Implement mode, semantic
cache tier, failure-watch alerts, Fargate-hosted ERPNext, dashboard benchmark page.
Never cut: Slice 1, Audit, the scenario engine, the guardrail tests, KeelBench.

First substantial version, then earn the rest:


  Keep in the first substantial version                 Defer until the core works

  One ERPNext instance, one public-sector               Multi-client support
  procurement policy domain

  Audit and Change, ending in a verified,               Optional Implement mode
  promoted fix

  Deterministic config planning and validation          Advanced recovery beyond the rollback
                                                        rules

  One MCP server process with separate                  Separate processes for each server
  credentials per tool group



                                                                                             Page 53 of 69
Keel — Project Brief for a New Chat




  Keep in the first substantial version                  Defer until the core works

  One scratch site at a time, with measured              Concurrent scratch sites
  restore time and memory

  5 to 10 cases with independent ground truth            The 50-case benchmark

  Approval UI (runs, requirements, diff, evidence,       Full monitoring dashboard
  approve)

  One nightly drift check                                Failure watch, nightly verification

  Basic tracing and cost tracking                        Semantic cache

  Docker Compose                                         AWS and Terraform


No infrastructure or features are added to compensate for an unresolved design problem.

Timeline honesty: Keel will not be finished in weeks. Get Slice 1 running as early as
possible and present it on the resume and LinkedIn as in progress, describing only what
actually works.

Prerequisites before stage 1:


  Level                               What

  Must know before stage 1            Purchasing and accounting basics (double entry,
                                      GL, chart of accounts, cost centres, budgets, PO to
                                      payment cycle, approvals); ERPNext as a user
                                      (company setup, accounts, Cost Center, Budget,
                                      Workflow, Role Permission Manager, Purchase
                                      Order); Docker Compose; Git; typed Python; HTTP
                                      with httpx

  Must know by stage 2 to 3           Pydantic v2; SQL and Postgres; pytest; MCP
                                      Python SDK 2.x (build one toy server first)

  Should know by stage 4 to 5         Anthropic SDK structured output; LangGraph
                                      interrupts and the Postgres checkpointer; basic
                                      React

  Later                               Terraform and AWS, Langfuse, pgvector and RAG
                                      tuning, caching


Machine and accounts: 16 GB of RAM recommended (8 GB will struggle), about 30 GB
free disk, WSL2 on Windows. Anthropic API key with a monthly spend limit from day one;
public GitHub repo; Langfuse cloud at stage 5; AWS only at stage 10, budget alarm first.




                                                                                               Page 54 of 69
Keel — Project Brief for a New Chat




First actions, in order: create the repo with the section 17 layout and docs/stage1-
findings.md ; read ERPNext's accounting and buying docs; install ERPNext v16 with
 frappe_docker (pinned image tag, with bench access); build the Town of Harrison site
by hand, writing down every doctype and field touched; answer the stage-1 checklist;
write the first scenario script (requester submits an over-budget PO and it is blocked);
time a clone; write the Town of Harrison document set (budget spreadsheet, approval
matrix, procurement policy with a few examples) the way a real municipality would, and
commit it as bench/cases/001 .

Current status:


  Item                                Status

  Design                              Agreed (this document)

  ERPNext installed                   Not started

  First workbook                      Not started

  Repo created                        Not started


Immediate next actions:

       Install ERPNext v16 with frappe_docker and create a throwaway site you can break.
       In the ERPNext UI, configure by hand: a cost centre, a budget set to Stop on overrun,
       and a PO approval workflow with an amount threshold. Note every setting you
       touched.
       Write the Town of Harrison document set as a real municipality would have it: budget
       spreadsheet (departments, about 40 accounts), approval matrix (three tiers),
       procurement policy text.
       Create the repo with the layout in section 17 and commit the workbook as
        bench/cases/001 .



19. Key design decisions
Each row should become an ADR in docs/adr/ . If I want to change one, argue the trade-
off with me before changing the design.




                                                                                      Page 55 of 69
Keel — Project Brief for a New Chat




  #           Decision                Chosen                  Main alternative    Why, and the cost

  1           Where the               Model produces          Model calls the     Reproducible,
              model sits              typed requirements;     ERP API directly    testable, cheap; cost
                                      deterministic code                          is writing the config
                                      maps and configures                         engine

  2           Spec layers             Requirements            One spec layer      Repairs can never
                                      (human-approved,                            silently change what
                                      repair cannot                               the client asked for
                                      change) and
                                      implementation (Keel
                                      may change on
                                      scratch)

  3           ERP                     ERPNext v16             Odoo or a hosted    Open source, full
                                                              SaaS ERP            purchase cycle, REST
                                                                                  API; not a true fund-
                                                                                  accounting system

  4           Funds                   Accounting              Claim native fund   Honest; whether
                                      dimensions              accounting          budgets can be set
                                                                                  per fund is a stage-1
                                                                                  check

  5           Path to                 Build and verify on a   Never write to      Every real
              production              scratch clone, then     live, or write to   implementation
                                      promote the exact       live directly       needs promotion;
                                      verified plan to live                       verified-plan
                                                                                  matching keeps it
                                                                                  safe

  6           Human control           Gate 1 approves         Approve every       Scratch is
                                      requirements; gate 2    scratch change      disposable, so
                                      approves promotion                          approvals sit where
                                      of a verified plan                          they protect
                                                                                  something

  7           Tokens                  Audit, run, promotion   Shared HMAC         Nothing that writes
                                      and undo tokens         key                 to the ERP can
                                      signed with Ed25519;                        create a token
                                      servers verify only

  8           Guardrails              Inside MCP servers      In the prompt       Prompts can be
                                                                                  talked around; code
                                                                                  cannot




                                                                                                  Page 56 of 69
Keel — Project Brief for a New Chat




  #           Decision                Chosen                    Main alternative    Why, and the cost

  9           ERP access              Three servers, three      One server or one   Least privilege
                                      credentials: erp-         admin key           enforced by
                                      inspect , erp-test ,                          ERPNext itself;
                                      erp-admin                                     honest permission
                                                                                    tests

  10          Test users              Created per run on        Seeded test         No test account with
                                      scratch sites,            accounts on the     approval rights ever
                                      dropped with them         live site           exists in production

  11          Apply and               Operations log,           Blind writes with   Survives crashes;
              undo                    before/after              idempotency         never overwrites
                                      snapshots, compare-       keys                someone else's
                                      and-set on modified                           newer change

  12          Concurrency             Optimistic spec           Global lock or      Correct under
                                      versioning; one           none                parallel runs without
                                      promotion at a time                           serialising
                                      per client inside a                           everything
                                      promotion
                                      consistency window;
                                      one scratch site at a
                                      time in v1

  13          Managed                 Structure, budgets,       Manage users too    Users belong to the
              scope                   roles, permissions,                           client's admin and
                                      approval rules; not                           would cause
                                      real users                                    constant drift

  14          Orchestration           LangGraph with a          Free-form agent     Testable edges,
                                      fixed graph and           loop                checkpoint and
                                      interrupts                                    resume

  15          Build order             Slice 1 by stage 4,       Build each layer    Working demo early
                                      then widen                fully first

  16          Recurring               Client live site plus a   Fourth agent        Cheap, testable,
              value                   deterministic             mode or ML          honest
                                      Monitoring service        anomaly
                                                                detection

  17          Drift                   Managed-scope diff;       Diff everything;    Avoids noise; some
                                      human chooses             auto-revert         drift is a legitimate
                                      revert or accept                              change made
                                                                                    outside Keel




                                                                                                    Page 57 of 69
Keel — Project Brief for a New Chat




  #           Decision                Chosen                   Main alternative    Why, and the cost

  18          Investigate             Document states,         Assume errors       ERPNext may not log
              evidence                history and budget       are logged          validation failures
                                      usage; custom
                                      Frappe app if needed

  19          Storage                 One Postgres with        Separate vector     Fewer moving parts;
                                      pgvector, also the job   DB and queue        same locally and on
                                      queue                    service             AWS

  20          Embeddings              Small CPU model          Hosted              No GPU, no extra bill
                                                               embedding API

  21          Caching                 Prompt caching,          Semantic cache      Correctness first
                                      exact-match cache,       from the start
                                      semantic tier only as
                                      a measured
                                      experiment

  22          Verification            Scenario tests           Model says it is    The central claim of
                                      checked by code,         done                the project
                                      amounts sized from
                                      remaining budget

  23          Model access            Anthropic SDK            LangChain agents    Fewer layers
                                      directly

  24          Tickets and UI          Own ticket table and     Jira or Notion;     Frontend roles are
                                      a functional             polished frontend   not a target
                                      dashboard

  25          Tracing                 Langfuse cloud from      Self-host from      Self-hosted v4 needs
                                      the first LLM call       the start           six services

  26          Benchmark               Five configurations, 3   Completion rate     Same guarded
                                      runs, per-stage          only                servers make
                                      scores; headline =                           executed-forbidden
                                      allowed-but-wrong                            zero for everyone, so
                                      changes and                                  it cannot be the
                                      attempted forbidden                          comparison
                                      actions

  27          Where it runs           Local Docker             Cloud from the      Cheaper and faster
                                      Compose through          start               to iterate
                                      stage 9; AWS at stage
                                      10




                                                                                                  Page 58 of 69
Keel — Project Brief for a New Chat




  #           Decision                Chosen                    Main alternative      Why, and the cost

  28          ERPNext on              One EC2 instance          ERPNext on            Lowest-risk working
              AWS                     with frappe_docker        Fargate with RDS      deployment; Fargate
                                      Compose; Keel on          and EFS               version is a stretch
                                      Fargate                                         goal

  29          IaC                     Terraform                 CDK in Python         Common in postings;
                                                                                      either is fine

  30          ERP                     ERPNext code              Multi-ERP layer       Prove one ERP first
              abstraction             isolated in               now
                                      keel_erpnext


Decisions added after the third review:


  #           Decision                         Chosen                          Why

  31          Independent check of             Examples sheet run as           Scenarios generated from
              interpretation                   acceptance tests, read by       Keel's own reading cannot
                                               code                            catch a misreading

  32          Workbook format                  Fixed structure, free-text      Gives the model a real job
                                               policy cells                    without making parsing
                                                                               impossible

  33          Object identity                  Keel ids plus a per-site        ERPNext's generated
                                               name mapping; canonical         names differ per site
                                               plan hashing

  34          What gets promoted               Only a plan re-verified in a    The repaired scratch site is
                                               clean-room run on a fresh       a patchwork
                                               clone

  35          Renames and deletes              Explicit rename; disable        Deletes are impossible once
                                               objects with ledger history     transactions exist

  36          Workflow changes                 Check in-flight documents;      Removing a state can strand
                                               block or move them              open documents

  37          Scratch hygiene                  Disable email and               Classic staging bugs: real
                                               scheduler, rotate keys, site    emails, live keys, misrouted
                                               from the run record             requests

  38          Dates                            Explicit posting dates in the   Results stay stable and
                                               current fiscal year             survive year-end




                                                                                                       Page 59 of 69
Keel — Project Brief for a New Chat




  #           Decision                 Chosen                         Why

  39          Benchmark gates          Scripted approver with per-    No human in benchmark
                                       case answer files              runs; gold answers must not
                                                                      leak

  40          LLM code in CI           Recorded-response              Repeatable tests
                                       fixtures; live calls only in
                                       KeelBench

  41          Dashboard auth           Login from stage 5, also       The gates depend on it
                                       locally



  #           Decision                  Chosen                        Why

  42          Input (replaces #32)      The client's existing         If someone must fill in a
                                        budget spreadsheet,           spreadsheet for Keel, they
                                        approval matrix and           could configure ERPNext
                                        procurement policy; no        directly; existing
                                        Keel-specific spreadsheet     documents are what real
                                                                      implementations start from

  43          Acceptance examples       Examples from the policy      Clients would not write an
              (replaces the Examples    text, examples added by       examples sheet;
              sheet in #31)             the reviewer at gate 1, and   independent checks still
                                        historical transactions       needed
                                        used only as described in
                                        #62 (counterfactual
                                        comparison, or sanitized
                                        regression copies for rules
                                        the change does not
                                        touch)

  44          Positioning               Not an importer; value is     ERPNext already solves
                                        interpretation, behaviour     loading data; an ERPNext-
                                        tests, approved promotion     aware interviewer will ask
                                        and drift; README
                                        answers "why not Data
                                        Import or fixtures?"

  45          Extra baseline            Import-only: a correct Data   Shows what loading alone
                                        Import template loaded        misses, such as self-
                                        with no tests                 approval allowed




                                                                                           Page 60 of 69
Keel — Project Brief for a New Chat




  #           Decision                Chosen                                 Why

  46          Centre of               A running ERP: Audit, Change,          ERPNext's own screens already
              gravity                 Investigate and Monitoring;            handle one-off setup; the value
                                      Implement from an empty site is        is around and after changes
                                      optional and later

  47          Entry point             Audit: policy vs live configuration,   It is how a client with an existing
                                      each mismatch proven real or           ERP starts, needs no special
                                      cosmetic on a clone                    input, and is the hardest AI task
                                                                             in the project

  48          Reverse                 Live configuration mapped back         Audit depends on it; Keel must
              mapping                 into requirement terms;                not pretend to understand
                                      unrecognised mechanisms                everything
                                      (server scripts, custom code)
                                      reported as unmanaged

  49          Impact                  Affected objects, open                 The real cost of a change is
              analysis                documents, and recent real             knowing what else it touches
                                      transactions recalculated against
                                      the new rules, shown at gate 1
                                      and kept as regression scenarios

  50          Wording                 Never "autonomous"; a human            Accurate and easier to defend
                                      approves every production              in an interview
                                      change

  51          Evidence of             A manual baseline: one complex         An honest comparison point,
              value                   policy change done by hand and         not a study
                                      timed, with test cases counted,
                                      labelled as one person on one
                                      task



  #           Decision                Chosen                                   Why

  52          Domain                  Public-sector procurement policy         Keeps the public-sector
                                      assurance; every capability marked       differentiator without
                                      native, configured or Keel-              overclaiming fund accounting
                                      implemented; no certification claims

  53          Live writes             Live is read-only except promotion       Removes the "never writes"
                                      of the exact verified plan with a        vs "promotes" contradiction
                                      human-issued promotion token




                                                                                                         Page 61 of 69
Keel — Project Brief for a New Chat




  #           Decision                Chosen                                  Why

  54          Token                   Audit (clone and test only), run        Every write has an explicitly
              scopes                  (scratch config), promotion (live),     scoped authorization; Audit
                                      undo (reversible live ops)              can prove mismatches before
                                                                              gate 1

  55          Write                   apply_scratch_plan and                  Scratch and production
              operations              promote_verified_plan are               permissions cannot be
                                      separate operations with separate       confused
                                      credentials

  56          Ground truth            Hand-written expected                   Prevents correlated
                                      requirements and outcomes per           evaluation error
                                      case, before runs; model never
                                      writes gold

  57          Rollback                Only reversible config operations       Reverting config does not
                                      can be undone; anything with            reverse business effects
                                      business consequences escalates;
                                      posted documents never touched

  58          Impact                  Counterfactual report in four parts;    Past approvals were valid
              analysis                history is informational, never         under the policy in force at
                                      replayed                                the time

  59          Evidence                Investigate and monitoring use only     An explanation is only as
                                      evidence types proven observable        good as its evidence
                                      in stage 1; unknowns reported as
                                      unknown

  60          Initial shape           One MCP process, one scratch site,      Prove the core before
                                      5 to 10 cases, approval UI, one drift   building the platform
                                      check, Docker Compose

  61          Naming                  One agentic workflow; not multi-        Accurate, and extra agents
                                      agent                                   add no measured value




                                                                                                       Page 62 of 69
Keel — Project Brief for a New Chat




  #           Decision                Chosen                 Why                Test that proves it

  62          Historical              Counterfactual         Never modify       A changed-rule
              transactions            calculation, or        history or judge   transaction never
                                      sanitized regression   it by today's      appears as a
                                      copies on scratch      policy             regression example;
                                      for untouched rules                       originals unchanged
                                      only, with the                            after a run
                                      original policy
                                      version's outcome

  63          Plan safety             Desired-change         A plan verified    Change a managed
                                      hash plus a source-    under different    object, add a
                                      state fingerprint      conditions may     workflow, add a
                                      (managed objects,      be unsafe          Server Script after
                                      managed-doctype                           verification:
                                      inventory, Server                         promotion is blocked
                                      Scripts, Property                         each time
                                      Setters, Custom
                                      Fields) checked at
                                      gate 2 and before
                                      the first write

  64          Scratch isolation       Separate scratch       Restored           Outbound request
                                      bench on an internal   backups carry      and live-DB
                                      network with no        integrations and   connection fail from
                                      egress and no route    secrets            scratch; a planted
                                      to live; hygiene                          webhook fires
                                      settings as a second                      nothing
                                      layer

  65          Monitoring              Count only             Monitoring must    Each planted state is
              evidence                categories with a      report only what   classified correctly;
                                      stage-1-confirmed      it can             an ambiguous draft is
                                      evidence source;       substantiate       reported unknown
                                      the rest are
                                      unknown




                                                                                                Page 63 of 69
Keel — Project Brief for a New Chat




  #           Decision                Chosen                  Why                 Test that proves it

  66          Acceptance              Policy quotes           Prevents circular   Misinterpretation
              ground truth            confirmed at gate 1,    evaluation          cases are caught by
                                      reviewer examples                           independent
                                      with approver                               examples even when
                                      identity, historical                        generated scenarios
                                      outcomes with their                         pass
                                      policy version;
                                      generated
                                      scenarios never
                                      ground truth

  67          Public-sector           Five categories kept    No implied fund     README claim
              claims                  separate; every         accounting          checklist maps each
                                      enforce/prevent                             claim to a scenario id
                                      claim linked to a
                                      scenario

  68          Instrumentation         Optional, opt-in        Evidence for        Classification with
              app                     keel_evidence           blocked             and without the app
                                      app; installed in the   submissions         behaves as
                                      demo; Keel never        without             documented; Keel
                                      installs or writes      breaking the        credentials cannot
                                      through it              read-only model     install apps



  #           Decision                Chosen                             Test that proves it

  69          Sequencing              Every run creates its scratch      A config write before gate 1 is
                                      site under the audit token         refused; a write on a scratch
                                      before gate 1; the run token       site of another run is refused
                                      binds the run id and
                                      requirements hash and covers
                                      scratch sites registered to the
                                      run

  70          Promotion               Per-client lock, fingerprint       A purchase order created
              consistency             recheck, tighten-first ordering,   mid-promotion is detected
                                      high-water-mark detection of       and escalated
                                      business activity during the
                                      window, escalate on activity




                                                                                                  Page 64 of 69
Keel — Project Brief for a New Chat




  #           Decision                Chosen                              Test that proves it

  71          Secrets in              Fresh site config, no production    Network test reaches nothing
              scratch                 secrets mounted, integrations       but Keel's channel; no secret
                                      disabled and secrets blanked,       field appears in any tool
                                      secret fields stripped from tool    output or log
                                      output

  72          Fingerprint             Adds Frappe/ERPNext and             Installing an app or changing
              scope                   installed app versions, hooks       a version after verification
                                      where instrumented; fingerprint     blocks promotion; a change
                                      taken before and after backup       during backup discards the
                                                                          clone

  73          Token replay            jti , aud , scope fields, atomic    Resending a used promotion
                                      one-time claim for promotion        token is rejected; the browser
                                      and undo; signing only in the API   bundle contains no key
                                      backend

  74          Terminology             Three ERP tool groups in one        Brief and diagrams use the
                                      MCP process; knowledge is an        same names
                                      internal module; tickets and
                                      approvals are the Keel API

  75          Permission              Doctype rights (read, create,       A planted role-profile or
              scope                   write, submit, cancel), User        sharing grant is reported
                                      Permissions by cost centre,         unmanaged, not as
                                      workflow transitions, protected     "restricted"
                                      roles; everything else reported
                                      unmanaged

  76          Slice 1                 Threshold mismatch only, with       Slice 1 runs without any
                                      positive, negative and boundary     receipt, invoice or payment
                                      scenarios; full purchase-to-        documents
                                      payment cycle later

  77          Semantic cache          Not promised; templates only,       n/a until tried
                                      re-resolved and re-tested on
                                      every hit; reported as counts

  78          Monitoring              Minimum counts, absolute            A department with two
              baseline                thresholds for rare events,         orders a week never raises a
                                      relative change only with           rate-based alert
                                      enough history, baseline
                                      versioned per config change




                                                                                                  Page 65 of 69
Keel — Project Brief for a New Chat




  #           Decision                Chosen                             Test that proves it

  79          Evidence classes        Six classes on every statement;    Report checker rejects an
                                      inferred never shown as            inferred claim labelled
                                      observed                           observed

  80          Traceability            Policy → requirement → ERP         Every Slice 1 rule has a
                                      object → scenario → result chain   complete chain
                                      stored per rule from Slice 1

  81          Unmanaged               Four audit result classes;         A planted Server Script on
              boundary                "partial assurance" when           Purchase Order turns that
                                      unmanaged mechanisms touch         rule's result to partial
                                      a rule


Architecture frozen (2026-11-22). From here, changes come only from stage-1 findings or
measured results, each recorded as an ADR. No further design review rounds before
stage 1.


20. Risks and open questions

  Risk                                              Likelihood   Mitigation

  ERPNext learning curve eats the first             High         Do stage 1 by hand in the UI first;
  stage                                                          scope to GL, dimensions, budgets,
                                                                 PO workflow, roles

  Budget or workflow semantics differ               Medium       Verify every rule with scenario tests
  from what the docs imply                                       before trusting the config; record
                                                                 gotchas in the knowledge base

  v16 does not reject stale saves the               Medium       Test in stage 2; if not, erp-admin
  way I expect                                                   checks modified itself before each
                                                                 write

  Config engine not truly idempotent                Medium       Natural keys per object; run-twice
  (duplicates on re-run)                                         test in CI

  Scratch-site cloning is slow                      Medium       Measure in stage 1; fall back to a pre-
                                                                 built template site; cap concurrent
                                                                 scratch sites

  Live site, scratch sites and Keel                 Medium       One scratch site at a time; scratch
  together overload a laptop                                     bench running only during runs;
                                                                 nightly verification only when needed
                                                                 during development



                                                                                                    Page 66 of 69
Keel — Project Brief for a New Chat




  Risk                                     Likelihood   Mitigation

  Monitoring and dashboard grow the        High         Deterministic checks only; dashboard
  scope                                                 stays functional; cut order in section
                                                        18

  Writing 50 gold cases is tedious         High         Start with 5 cases, add one per bug
                                                        found; cases double as regression
                                                        tests

  Cost of full KeelBench runs (four        Medium       Smoke subset in CI; full suite on
  configurations, 3 runs)                               demand with a spend cap

  Scope creep (payroll, inventory,         High         Section 3 is the contract; log new
  migration)                                            ideas in a "later" list

  Looks like a technology collection       Medium       Every technology must solve a stated
                                                        problem; lead the README with the
                                                        benchmark, the guardrail tests and
                                                        the cost numbers

  AWS bill surprises (RDS, NAT gateway,    Medium       Budget alarm on day one; deploy for
  EC2, Fargate)                                         demos and tear down

  Version drift (ERPNext, MCP SDK 2.x,     Medium       Pin exact versions; one upgrade per
  Langfuse v4 all moving fast)                          branch; rerun KeelBench after each


Stage-1 verification checklist (answer each on ERPNext v16 before building on it):

       How long a backup-restore clone takes, for an empty site and one with a few thousand
       transactions.
       What v16 records when a submission is blocked by a budget Stop or a validation error
       (Error Log, draft, nothing).
       Whether a save is rejected when the document's modified is stale.
       Whether a Budget can be set against an accounting dimension (fund), or only cost
       centre and project.
       Whether the fund dimension can be mandatory on every GL entry.
       Whether a workflow transition can forbid self-approval.
       Whether Track Changes can be switched on for Budget and Workflow so version
       history exists.
       Whether company setup for a new client site can be automated over the API.
       Which approval shapes Workflow supports natively (amount conditions, parallel
       approvers).




                                                                                            Page 67 of 69
Keel — Project Brief for a New Chat




       At which stages a budget Stop applies (Material Request, Purchase Order, actual
       expense).
       Whether the Frappe rename API works for Cost Center and other managed doctypes,
       and what it updates.
       How to disable outgoing email and pause the scheduler on one site after a restore.
       How workflow transitions are triggered over the API, and what happens to documents
       sitting in a state that is removed.
       For each of the five evidence states (never submitted, awaiting approval, rejected by
       an approver, blocked by budget, technical failure), where ERPNext records it, and
       whether the states can be told apart.
       Whether budget checks can apply at Material Request and Purchase Order stage, and
       whether budgets can be set per fund.
       Whether temporary delegation of approval authority exists natively.
       How a concurrent edit behaves (two sessions saving the same workflow).
       Peak memory with ERPNext, one scratch site, Postgres and Keel running together.

Output of stage 1: docs/stage1-findings.md listing each answer, every native limitation,
and any custom Frappe functionality required.

Each answer either confirms the design or becomes a decision in section 19.

Other open questions: self-host Langfuse or stay on cloud for the final demo; whether
running both Claude Code baselines headless fits my machine and budget.

Honest limits to state publicly: ERPNext is not a native fund-accounting system; all data
and client history are synthetic; scratch clones copy live data, which is fine for synthetic
data but would need anonymisation for a real client; the benchmark is small and synthetic;
results are for one ERP version; this is a portfolio system, not a production product.


21. How the new chat should guide me
Instructions for Claude in the Keel chat:

   1. Start by asking which stage I am on and what I have built or broken. Do not restart
      the design; section 19 is settled unless I reopen a row.
   2. Treat the project as real engineering: idea, spec, architecture, implementation, tests,
       deployment, evaluation, documentation, portfolio presentation. Keep decisions
       consistent with this document, and record new decisions as ADR text I can paste into
        docs/adr/ .
   3. Teach by doing. For each stage give clear step-by-step instructions I can follow, with
       complete runnable code and exact commands. Explain the important decisions in a
       few lines. Do not add exercises, quizzes or "check your understanding" questions.


                                                                                         Page 68 of 69
Keel — Project Brief for a New Chat




   4. Diagnose before fixing. When something breaks, ask for the error and the relevant
      file, state the likely root cause, then propose the fix and say how to confirm it worked.
   5. Be strict. Point out bugs, security issues, missing tests, overclaimed README lines
      and scope creep. If a design choice is weak, say so and give a better default.
   6. Verify before stating facts about versions, APIs or ERPNext behaviour. Use current
       official documentation. Mark anything unverified. ERPNext behaviour in particular
       must be proven by a scenario test, not assumed.
   7. Keep scope tight. If I ask for something outside section 3, say it is out of v1 and where
       it would go.
   8. No invented results. Never make up benchmark numbers, metrics or experience. Help
       me write resume and README lines only from what I have actually built and
       measured.
   9. Resume, LinkedIn and interview help comes later, once there are results: honest
       bullets (what I built, the technical challenge, what I personally did, measurable
       results), a README, a demo script, and likely interview questions with how to answer
       from the real work.
 10. Tone: direct and practical, no motivational speeches, no unnecessary praise. Short
       answers for simple questions; go deep when I am working on something hard.

First message to send in the new chat: "Here is the Keel project brief. I am at stage 1 and
have not started yet. Walk me through installing ERPNext v16 with frappe_docker and
configuring the cost centre, budget and PO workflow by hand, step by step."




                                                                                        Page 69 of 69
