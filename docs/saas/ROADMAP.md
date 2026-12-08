# Roadmap — Job Hunter AI Cloud

Status: draft v1, 8 December 2026. Owner of this file: project lead. Read with `MASTER_PROMPT.md` and `RESEARCH.md`.

## 0. Decisions needed before Milestone 1 (project lead)

| # | Decision | Default if nobody objects |
|---|---|---|
| D1 | Open source or closed SaaS code? The repo is public and MIT. | **Open core:** local edition and `packages/engine` stay MIT here; `apps/*` and `infra/` move to a private repo `job-hunter-cloud` that depends on the engine. |
| D2 | Trial with or without card | **Card required** at trial start via Paddle (higher conversion, less abuse); reminder email 2 days before charge |
| D3 | Auth provider | **Supabase** (Postgres + Auth + Storage, EU region) — ADR-001 |
| D4 | Hosting | API + workers on an EU container host (Fly.io/Render/Hetzner), DB on Supabase EU — ADR-002 |
| D5 | Launch markets | AT, DE, NL, IT, BE, IE in beta; EU-wide at public launch; non-EU later |
| D6 | Pricing | €5/month, €48/year; monthly caps: 30 new evaluations/day, 20 CV+letter sets/month |
| D7 | Name and domain | "Job Hunter AI" is generic and probably not trademarkable — pick a brand before marketing work |
| D8 | Legal entity | Founder registers a Gewerbe (after checking AMS/benefits situation) and signs up for Paddle |

## 1. Milestones

| Milestone | Goal | Exit criteria |
|---|---|---|
| **M0 Foundations** (weeks 1–2) | Everyone can work in parallel | Monorepo layout, CI, contracts v1, dev environment in Docker, staging DB, team skills installed, issue board populated |
| **M1 Engine extraction** (weeks 2–4) | Existing features run as a library, multi-user aware | `packages/engine` has no local-file/Windows assumptions; all current tests pass; profile, settings and DB access injected |
| **M2 Private alpha** (weeks 4–8) | Team + 10 friends use it daily | Sign-up, CV upload → profile, daily matches from ≥3 green sources in AT/DE, evaluations, CV/letter generation, tracker, daily email. No payments yet |
| **M3 Paid beta** (weeks 8–12) | First paying users | Paddle checkout, 7-day trial, entitlements, legal pages, GDPR export/delete, monitoring, 6 beta countries |
| **M4 Public EU launch** (weeks 12–16) | Self-serve growth | All EU countries via EURES (if confirmed) + ATS sources, landing page/SEO, support inbox, status page, cost dashboard |
| **M5 Global** (later) | Non-EU markets | Country packs (sources, CV conventions, language) for UK, CH, US, CA, AU; Adzuna licence if signed |

Weeks are estimates for 3–5 part-time engineers; re-plan after M0.

## 2. Workstreams (parallel lanes)

Each workstream owns folders. Others may read them but change them only through the owner's review.

| WS | Name | Owns | Depends on | Main deliverables |
|---|---|---|---|---|
| WS0 | Platform & DevEx | `infra/`, `.github/`, root config, `docker-compose.yml` | — | Monorepo, CI (lint/test/typecheck for Py + TS), preview deploys, staging/prod, secrets, migrations pipeline |
| WS1 | Engine | `packages/engine/` (today's `src/vjh` minus CLI, dashboard, Windows/Linux scheduling) | contracts | Library API: `parse_cv`, `build_profile`, `stage1_filter`, `evaluate`, `score`, `generate_documents`, `qa_check`; remove file-system globals; LLM client = Anthropic API only |
| WS2 | Data & API | `apps/api/`, `infra/db/` migrations, `packages/contracts/openapi` | WS0, contracts | Postgres schema (multi-tenant + RLS), REST endpoints for profile, jobs, matches, documents, applications, feedback, settings |
| WS3 | Job sources | `apps/worker/collectors/`, `config/sources/` | WS1 models, WS2 jobs table | Shared job index; collectors: Greenhouse, Lever, Ashby, SmartRecruiters, Personio, Workable, Recruitee, JSON-LD pages, EURES, per-user inbound alert email, manual import; source health table; dedupe across sources |
| WS4 | Matching & AI pipeline | `apps/worker/pipeline/`, prompt files | WS1, WS3 | Per-user daily run: pre-filter → batch evaluation → scoring → ranking; caching; per-user caps; cost logging; prompt versioning + eval set of 50 labelled job/profile pairs |
| WS5 | Documents | `packages/engine/documents/`, `cv_conventions/` | WS1 | Country conventions registry, DOCX+PDF in container, templates, evidence-traceable generation, QA gate, multilingual output |
| WS6 | Web app | `apps/web/` | contracts (can mock API from day 1) | Onboarding (CV upload, review extracted profile, confirm language levels), dashboard (matches, eligibility breakdown, documents, tracker, feedback, source status), settings, i18n |
| WS7 | Accounts & billing | `apps/api/billing/`, `apps/web/(billing)` | WS2, Paddle account | Auth integration, Paddle checkout + webhooks, trial logic, entitlements, dunning emails, cancellation, invoices via Paddle |
| WS8 | Notifications & tracking | `apps/worker/notify/`, `apps/worker/inbound/` | WS2, WS4 | Daily digest email (transactional provider, EU), per-user inbound address for job alerts and employer replies (replaces Gmail scanning), follow-up reminders |
| WS9 | Trust, legal & ops | `docs/saas/legal/`, `docs/saas/processors.md`, monitoring config | all | Privacy policy, terms, DPA list, AI Act memo, cookie-less analytics, GDPR export/delete jobs, backups, incident runbook, status page |
| WS10 | Growth (non-code, can start now) | `marketing/` | brand decision | Positioning, landing page copy, SEO content per country, launch plan, beta recruitment, pricing tests |

### How the lanes run in parallel

```
Week:      1   2   3   4   5   6   7   8   9  10  11  12
WS0        ███████                                     (then on-call)
contracts  ███                                         (versioned changes after)
WS1          ████████
WS2          ██████████████
WS3              ███████████████████████ (new sources keep coming)
WS4                  ██████████████████
WS5              ████████████████
WS6        ███████████████████████████████████  (mock API until WS2 lands)
WS7                      ██████████████
WS8                      ████████████
WS9        ██        ██████████████████████
WS10       ████████████████████████████████████
```

The key to parallel work is **contracts first** (week 1): once `packages/contracts` defines the job, profile, evaluation, document, application and subscription shapes plus the OpenAPI spec, WS6 builds against a mock server, WS3/WS4 build against the job/evaluation schemas, and WS7 against the entitlements interface.

## 3. Contracts v1 (week 1, owned jointly, frozen at end of M0)

- `Job` (normalized posting: source, external_id, url, title, employer, locations[], country, remote, posted_at, deadline, salary{min,max,currency,period,payments_per_year?}, language, description_text, content_hash)
- `MasterProfile` + `EvidenceItem` (from today's `models/profile.py`), `ProfileVersion`
- `Evaluation` (per requirement classification with quotes, sub-scores, score, category, eligibility flag, model, prompt_version)
- `DocumentSet` (cv/letter, language, country convention, files, evidence map, QA result)
- `Application` + `ApplicationEvent` (append-only)
- `Entitlements` (plan, trial_ends_at, status, caps, usage)
- `SourceHealth`
- OpenAPI spec for all endpoints the web app calls
- Event names for the worker queue (`jobs.collected`, `user.daily_run.requested`, `documents.requested`, `billing.subscription.updated`)

## 4. Ticket starter list (create as GitHub issues, label `ws<N>`, `M<n>`)

**M0** — WS0: monorepo move of `src/vjh` → `packages/engine` with history; CI matrix; Docker dev env; Supabase staging. Contracts: JSON Schemas + OpenAPI v1 + mock server. WS9: processors list; ADR-001..003. WS10: competitor teardown, brand shortlist.

**M1** — WS1: remove `claude_code` and `openai_oauth` backends from engine (keep in local edition); dependency-inject paths/settings; multi-user `profile_id` everywhere; keep all existing tests green. WS5: LibreOffice PDF in Docker; conventions registry for AT/DE/IT/NL/BE/IE.

**M2** — WS2: schema + RLS + isolation tests. WS3: ATS collectors + company registry (start with top employers per beta country), JSON-LD collector, inbound email collector, dedupe, health. WS4: daily per-user run with Batch API, caching, caps, cost log, eval set. WS6: onboarding, matches list/detail, eligibility view, documents, tracker. WS8: daily digest. EURES: written request to ELA about commercial reuse (WS9).

**M3** — WS7: Paddle sandbox → live, trial, webhooks, entitlements, cancellation, emails. WS9: privacy policy/terms (lawyer review), data export/delete, backups, Sentry/uptime, AI Act memo. WS6: billing pages, account deletion. WS10: beta waitlist and onboarding emails.

**M4** — EU-wide sources, landing + SEO pages per country/language, support process, status page, cost/usage admin dashboard, load test (1,000 users daily run).

## 5. Git and collaboration rules

- `main` is protected: PR + 1 review + green CI; squash merge.
- Branches: `ws<N>/<ticket>-<slug>`. One ticket per PR, ideally < 400 changed lines.
- Each AI-assisted session works in its own git worktree so parallel agents never share a working copy.
- Conventional commits (`feat(ws3): add lever collector`).
- `CODEOWNERS` maps folders to workstream owners so reviews route automatically.
- Contract changes: separate PR labelled `contract-change`, version bump, all affected owners approve.
- ADRs for decisions that are expensive to reverse.
- Weekly 30-minute sync: each WS shows a demo or blocker; roadmap updated in the same PR as decisions.

## 6. Definition of done (every ticket)

Tests added and passing; lint/type checks clean; user isolation test for new data; no secrets or personal data in the diff; docs/contract updated; cost impact noted for AI changes; reviewed and merged.

## 7. Shared AI-tool setup (skills)

Vendor a small, pinned set of skills into the private repo's `.claude/skills/` so every collaborator's Claude Code behaves the same. Copy the skill folders at a fixed commit and record the commit in `.claude/skills/SOURCES.md` (MIT-licensed sources; keep their licence files).

| Use | Skill (repo) | Why |
|---|---|---|
| Parallel work | `using-git-worktrees`, `dispatching-parallel-agents`, `writing-plans`, `executing-plans`, `verification-before-completion`, `systematic-debugging` (obra/superpowers) | Isolated workspaces, plans that agents follow, "prove it works before saying done" |
| Planning → issues | `to-spec`, `to-tickets`, `grill-me` (mattpocock/skills) | Turn roadmap sections into specs and dependency-linked tickets |
| Engineering quality | `security-and-hardening`, `api-and-interface-design`, `ci-cd-and-automation`, `observability-and-instrumentation`, `shipping-and-launch` (addyosmani/agent-skills) | Directly match WS2, WS7, WS9 needs |
| Coding behaviour | `karpathy-guidelines` (multica-ai/andrej-karpathy-skills) | Small, surgical changes; surfaced assumptions |
| UI | `ui-ux-pro-max` (nextlevelbuilder) for the app; `design-taste-frontend` (Leonxlnx/taste-skill) for the landing page | Pick one per surface to avoid conflicting styles |
| Anthropic API | `claude-api` (anthropics/skills) | Correct SDK, batch and caching usage for WS4 |
| Codebase map (optional) | `graphify` (Graphify-Labs) | Helps new collaborators navigate the 16k-line engine |

Skipped on purpose: `caveman` (terse output hurts shared PR text), `ponytail` (overlaps karpathy-guidelines), duplicate TDD skills (keep only superpowers' version).

## 8. Risks

| Risk | Impact | Mitigation |
|---|---|---|
| Too few legally usable job sources in some countries | Users see thin results, churn | Be honest per country in the UI; lead with ATS + alert-email forwarding; negotiate EURES/Adzuna; launch only where coverage passes a threshold |
| AI cost above plan | Negative margin | Caps, batch, caching, pre-filter, cost alerts per user |
| Low price limits marketing budget | Slow growth | Organic SEO per country, referral credit, annual plan, later premium tier |
| AI Act classification changes | Compliance work | Lawyer memo in M3; no recruiter-side features |
| CV data breach | Fatal for trust | RLS, encryption, minimal retention, pen-test before public launch |
| Duplicate work across agents | Wasted time | Folder ownership, contracts, worktrees, small tickets |
