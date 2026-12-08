# Job Hunter AI as a paid service: market and feasibility research

Research date: 8 December 2026. Prices and terms change; re-check anything marked ⚠️ before relying on it.

## 1. Bottom line

The idea is viable, but only if three things in today's app change:

1. **Job data must come from sources we are allowed to use commercially.** The local app's default JobSpy collector scrapes LinkedIn/Indeed/Glassdoor against their terms. That is tolerable for one person on their own PC; it is not tolerable for a company charging money. LinkedIn sues scrapers and wins or forces settlements.
2. **AI must run on our own Anthropic API key.** The current "use your Claude subscription" and "sign in with ChatGPT" backends cannot be used to power a commercial service. Anthropic explicitly forbids third-party products routing users' requests through Free/Pro/Max credentials.
3. **The product must not auto-apply.** The auto-apply category (LazyApply, LoopCV, JobCopilot, the original Sonara) has poor reviews, account bans and spam-flag risk. Our "human approves every application" rule is a selling point, not a limitation.

At €5/month the margin is thin but positive (≈€2/user/month before hosting, see §6) if AI usage is capped and job collection is shared across users rather than run per user.

## 2. Competitors

| Product | What it is | Price (as reported late 2026) | Takeaway |
|---|---|---|---|
| Simplify | Free autofill + tracker; paid AI tailoring and "Autopilot" | Free; Simplify+ $19.99/wk, $39.99/mo, $89.99/3 mo | Free tier is the bar for tracking/autofill |
| Teal | Tracker + resume builder + match score | Free; Teal+ $13/wk, $29/mo, $79/quarter | Strong free tracker |
| Huntr | Visual tracker, contacts, autofill | Free (100 jobs); Pro $40/mo | |
| Jobright | Daily matched-job feed, AI agent, tailoring | Free with daily limits; paid tiers ~$18/wk | Closest to our core idea, US-centric |
| LoopCV (EU) | Auto-apply "loops" across ~20–30 boards | Free (10 apps/mo); paid from €9.99 | European; low review scores and delivery complaints |
| LazyApply / AIApply / JobCopilot | Mass auto-apply | ~$19+/mo | Trustpilot ~2/5, LinkedIn bans reported, ATS spam marking |
| Sonara | Auto-apply | Shut down Feb 2024 (lost funding, users lost data); brand later bought by BOLD | Lesson: data export and honest shutdown policy matter |
| Kickresume (SK), Enhancv (BG) | EU resume builders with AI | Freemium | Strong on document design; weak on discovery |

**Gap we can own:** nobody combines (a) *daily discovery from official and employer sources* in Europe, (b) *explainable eligibility scoring* (Met / Partially met / Not met / Unknown, with quoted evidence), (c) *country-correct CVs* (e.g. photo + personal block in DACH, none in UK/IE), and (d) *a no-invention guarantee* (every CV claim traceable to the user's own profile), at a price far below the $29–40/month US tools.

**Weakness to accept:** €5 is ~6–8× cheaper than competitors. That wins sign-ups but leaves little room for paid acquisition. Plan for organic/SEO/word-of-mouth growth and test a higher tier later.

## 3. Job data sources (the hardest problem)

| Source | Coverage | Commercial use | Rating |
|---|---|---|---|
| Greenhouse, Lever, Ashby, SmartRecruiters, Workable, Personio, Recruitee public job-board APIs | Thousands of employers worldwide | Published by the ATS vendors for syndication; no auth for GET. Lever's own docs say postings may be scraped by third parties | 🟢 Use |
| Employer career pages with schema.org `JobPosting` (JSON-LD), respecting robots.txt | Any employer | Generally acceptable when robots.txt allows and rate limits are respected ⚠️ per-site check | 🟢/🟡 |
| EURES (EU job mobility portal) | ~2–2.6 M vacancies, 30+ countries (feeds from national PES incl. AMS, BA) | Public search API, no key; robots.txt asks 10 s crawl delay. No explicit commercial licence found ⚠️ ask ELA in writing | 🟡 Strong candidate, confirm |
| Bundesagentur für Arbeit Jobsuche | Germany's biggest board | No *official* API; the commonly used one is reverse-documented by bundesAPI ⚠️ | 🟡 Use only via EURES or with permission |
| Adzuna API | ~19 countries | Free use limited to publishing listings with attribution and personal research; commercial organisations get a 14-day trial, then need a written agreement | 🟡 Negotiate a licence |
| User's own job-alert emails (forwarded to a per-user inbound address) | Anything the user subscribes to, incl. LinkedIn/Indeed/karriere.at alerts | User's own data, user-initiated | 🟢 Use (already built as `email_alert` collector) |
| Manual import (URL / text / file) | Anything | User-initiated | 🟢 Use |
| LinkedIn, Indeed, Glassdoor scraping (JobSpy) | Huge | Against terms; LinkedIn sued Proxycurl (shut down 2025) and ProAPIs (settled Feb 2026) | 🔴 Disable in the SaaS |

Architecture consequence: collect **once per country/region into a shared job index**, then match per user. Per-user scraping multiplies cost, load on sources, and legal exposure.

## 4. Legal and compliance

- **Business:** needs a registered business (in Austria: a free trade, *Gewerbe*, as sole trader). Austrian small-business VAT exemption threshold is €55,000 gross turnover. With a Merchant of Record (MoR), the MoR is the legal seller and handles VAT in every country; you invoice the MoR. ⚠️ If you currently receive AMS benefits, talk to AMS before registering a business or earning income. Get one session with a Steuerberater before launch.
- **Payments:** Paddle (MoR, 5% + $0.50 per transaction, handles global VAT, trials, dunning). Lemon Squeezy is being folded into Stripe Managed Payments (MoR, 3.5% on top of Stripe processing fees; sources put all-in cost above 6%). Stripe direct is cheapest but makes *you* responsible for VAT/OSS registration in the EU and tax elsewhere. **Recommendation: Paddle Billing.**
- **GDPR:** CVs contain personal data, sometimes special categories (photo, nationality, health hints). Needs: privacy policy, DPA with every processor (hosting, Anthropic, Paddle, email), EU data residency, data export, account deletion, retention limits, encryption, breach process. Anthropic API data must not be used for training (default for API) — document it.
- **EU AI Act:** Annex III §4(a) makes AI *used for recruitment or selection* (filtering applications, evaluating candidates, targeting job ads) high-risk. Our tool is used *by the job seeker* to evaluate *jobs*, which the Commission's own examples treat as outside 4(a) when the system is not used to recruit or select people. ⚠️ Get this confirmed by a lawyer before launch and never sell a recruiter-side feature without a full high-risk compliance plan. Transparency obligations (telling users content is AI-generated) still apply.
- **Gmail reply tracking:** reading users' Gmail from our servers needs `gmail.readonly`, a *restricted* scope: Google verification plus an **annual third-party CASA security assessment**. Not affordable at launch → replace with a forwarding address or IMAP-free approach, keep Gmail as a later add-on.
- **Consumer law (EU):** 14-day withdrawal right for digital services unless the user expressly waives it when service starts; clear trial-to-paid disclosure and one-click cancellation (Sonara/BOLD's trial-renewal complaints show the risk).

## 5. Users and retention

- Average job search lasts around six months, and a quarter of seekers search for over a year. Successful users *should* churn — measure "came back for the next search" rather than fighting churn.
- Subscription apps lose a large share of monthly subscribers early; value must land before the first charge → the 7-day trial must deliver a first ranked shortlist and one tailored CV within the first session.

## 6. Unit economics at €5/month (estimate)

Assumptions: 900 job evaluations/user/month on Claude Haiku 5.5 via Batch API (≈3k input + 600 output tokens each) and 20 tailored CV+letter sets/month on Claude Sonnet 5.5 (≈8k in + 4k out each). Anthropic prices (USD/MTok): Haiku 5.5 $0.10/$0.50 (batch $0.05/$0.25); Sonnet 5.5 $2/$10.

| Item | €/user/month |
|---|---|
| Price incl. VAT | 5.00 |
| VAT (≈20% average) | −0.83 |
| Paddle (5% + $0.50) | −0.71 |
| AI evaluations (Haiku batch) | −0.25 |
| AI documents (Sonnet) | −1.03 |
| **Left for hosting, email, support, profit** | **≈2.18** |

Levers: shared job index (evaluate only jobs that pass a cheap per-user pre-filter), cache evaluations by (job hash, profile version, model), cap documents per month, annual plan (one Paddle fee instead of twelve — the fixed $0.50 is the biggest fee item at this price).

## 7. Sources

- Competitor pricing: simplify.jobs/blog/best-ai-job-search-tools-2027; lifeshack.com/best-ai-auto-apply-tools; jobhunter.supermia.ai/blog/best-ai-job-search-tools; resumly.ai/answers/what-happened-to-sonara-ai; scoutify.com/blog/sonara-review; tsenta.com/blog/tsenta-vs-loopcv; resumly.ai/answers/loopcv-review; tealhq.com/post/lazyapply-reviews; resumehog.com (LazyApply/Greenhouse spam)
- Data sources: developer.adzuna.com/docs/terms_of_service; github.com/bundesAPI/jobsuche-api; developers.greenhouse.io/job-board.html; github.com/lever/postings-api; developers.ashbyhq.com/docs/public-job-posting-api; europa.eu/eures
- LinkedIn litigation: Bloomberg Law (Proxycurl, ProAPIs, Feb 2026 settlement); therecord.media
- Anthropic: code.claude.com/docs/en/legal-and-compliance; theregister.com 2026-02-20; platform.claude.com/docs/en/about-claude/pricing
- Payments: paddle.com; resources.rework.com/tools/billing-revenue/paddle-vs-lemon-squeezy; dodopayments.com/blogs/paddle-vs-lemon-squeezy
- AI Act: ai-act-service-desk.ec.europa.eu (employment examples); artificialintelligenceact.eu/annex/3
- Austria: wko.at Kleinunternehmerregelung; usp.gv.at
- Google: developers.google.com/identity/protocols/oauth2/production-readiness/restricted-scope-verification
- Retention: marketplace.org (US search ≈6 months); Monster Research Institute; RevenueCat AI app retention study
