# Job Hunter AI

A local, private job-search assistant that you set up for **your** field and **your** region.

Every day it can:

- **collect** new vacancies from job boards, employers and research institutes;
- **filter out** the irrelevant ones, for free;
- **evaluate** the rest against your profile with your chosen AI provider;
- **write** a tailored CV and cover letter for very good matches;
- **email** you a short report.

You decide everything that matters. **Nothing is ever sent to an employer**: you review the documents, apply yourself, and record it.

Everything runs on your own computer. Your CV, profile, documents and database never leave it, apart from the job texts and profile facts sent to the configured AI provider for evaluation and writing.

More detail: [docs/SPECIFICATION.md](docs/SPECIFICATION.md) (requirements) · [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) (design).

---

## Contents

1. [What you need](#1-what-you-need)
2. [Getting started](#2-getting-started)
3. [Daily use in 5 minutes](#3-daily-use-in-5-minutes)
4. [Where jobs come from](#4-where-jobs-come-from)
5. [How jobs are matched to you](#5-how-jobs-are-matched-to-you)
6. [CVs and cover letters](#6-cvs-and-cover-letters)
7. [Tracking applications and giving feedback](#7-tracking-applications-and-giving-feedback)
8. [The dashboard](#8-the-dashboard)
9. [The automatic daily run and email](#9-the-automatic-daily-run-and-email)
10. [What controls what (configuration)](#10-what-controls-what-configuration)
11. [Privacy and safety](#11-privacy-and-safety)
12. [Troubleshooting](#12-troubleshooting)
13. [Tests, structure, license](#13-tests-structure-license)

---

## 1. What you need

- **Windows 10 or 11** or **Linux** (Ubuntu 24.04, Debian 13, Fedora and similar), with **Python 3.12 or newer** and **Git**.
  - On macOS the daily scheduler and the desktop icon are not supported yet. Ask Claude Code to adapt them.
- For PDFs: **Microsoft Word** on Windows, **LibreOffice Writer** and the **Carlito** font on Linux (see [On Linux](#on-linux-run-setupsh)). Without them you still get Word files.
- **An eligible ChatGPT plan**, or **a Claude subscription** (Pro or Max) with [Claude Code](https://claude.com/claude-code) installed. Alternatively, an Anthropic API key, which is billed per use.
- Optional: a Gmail (or other) account for the morning email.

---

## 2. Getting started

### The easiest way: double-click `Setup.bat` (about 15 minutes)

1. Download this folder (on GitHub: **Code → Download ZIP**), unzip it, for example on your Desktop.
2. Double-click **`Setup.bat`**. It:
   - checks Python and offers to install it if it is missing;
   - installs Job Hunter in the folder;
   - offers to install Claude Code if it is missing;
   - puts a **Job Hunter AI** icon on your Desktop;
   - opens the **setup wizard** in your browser.
3. The wizard has six short steps:
   1. **AI connection and your CV:** choose your AI provider and sign in, then upload your CV and, if you want, a photo.
   2. **Your profile:** The AI reads your CV into your profile. You check it and choose your **honest language levels**. Nothing is invented: unclear points become questions.
   3. **Your search:** country, home city, cities to search and the kind of job you want, in your own words. The AI drafts search terms, location filters and CV styles for you.
   4. **Email reports:** where to send the report, and the account to send it from. For Gmail you paste an *app password*; the wizard shows where to get it. A test email checks it.
   5. **Schedule:** every day, weekdays, Mon/Wed/Fri, twice a week or once a week, at the time you choose.
   6. **Finish:** the first search starts in its own window, and the Desktop icon is created.

Everything can be changed later on the dashboard's **Settings** page. No files to edit.

### On Linux: run `setup.sh`

The same installer and wizard as `Setup.bat`, for Linux. In a terminal, in the Job Hunter folder:

```bash
bash setup.sh
```

It checks Python (3.12 or newer), installs Job Hunter in `.venv`, offers to install Claude Code, checks LibreOffice and the Carlito font, adds a **Job Hunter AI** icon to the applications menu (and to the Desktop, if yours has one) and opens the wizard. It never uses `sudo` itself: if a system package is missing it prints the command, for example on Ubuntu/Debian:

```bash
sudo apt install python3-venv libreoffice-writer fonts-crosextra-carlito
```

(Fedora: `sudo dnf install libreoffice-writer google-carlito-fonts`; Arch: `sudo pacman -S libreoffice-fresh ttf-carlito`.)

Differences from Windows, all automatic:

- **Database:** `~/.local/share/job-hunter/vjh.db` (or `$XDG_DATA_HOME/job-hunter/`) instead of `%LOCALAPPDATA%`. The same `config/settings.yaml` works on both.
- **PDFs:** LibreOffice instead of Word. Carlito has the same measurements as Calibri, so pages break as in Word; the layout is very close to Word's, not identical, so look at your first CV and letter.
- **Daily run:** a systemd user timer instead of the Windows Task Scheduler (section 9).
- **Sign in to Claude:** the wizard shows the command `claude auth login` to run in a terminal.
- **Runs started from the dashboard** run in the background (log in `data/logs/`), so closing the dashboard does not stop them.

Not recommended: WSL (Windows Subsystem for Linux). Its timer does not run while WSL is shut down; on a Windows PC use the Windows version.
On a server without a desktop, open the dashboard through an SSH tunnel (`ssh -L 8501:127.0.0.1:8501 <server>`); never make it listen on other addresses, it shows personal data.

### With Claude Code (adds job sources for your area)

The wizard sets up LinkedIn, Indeed and Glassdoor for your city. To also add company career pages, university job boards and other sources for your field, open the folder in Claude Code and say **"find more job sources for my area"**. You can also do the whole setup this way:

1. Put this folder somewhere on your computer (for example on your Desktop).
2. Put your **CV** (PDF or Word) and, if you want, a **photo** into a new folder named `cv` inside it.
3. Open the folder in Claude Code and say: **"Set me up"**.

Claude Code follows the *New user setup* in `CLAUDE.md`, step by step:

- installs everything;
- builds your profile from your CV and **asks you** about every gap. It never invents facts or language levels;
- sets your region, field, languages and CV style;
- researches and checks job sources for your area;
- runs a first small test with you.

### By hand

```powershell
cd "<the folder where you put Job Hunter>"
```

```powershell
python -m venv .venv
```

```powershell
.\.venv\Scripts\Activate.ps1
```

> If PowerShell says *"running scripts is disabled"*, run this once and activate again:
> `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`

```powershell
python -m pip install -e ".[dev]"
```

Then:

1. Copy `examples\master_profile.example.yaml` to `personal\master_profile.yaml` and replace the example person with **your** facts. Copy `examples\home_location.example.yaml` to `personal\home_location.yaml`.
2. Edit `config\settings.yaml`: the `candidate:` and `preferences:` sections (country, cities, salary, career focus, CV strategies, CV conventions).
3. Edit `config\search_terms.yaml` (words for your field) and `config\sources.yaml` (sources for your region).
4. Log Claude Code in:

   ```powershell
   claude auth login
   ```

5. Create the database and check everything. `vjh status` should end with `Overall: OK`:

   ```powershell
   vjh init
   ```

   ```powershell
   vjh status
   ```

6. Optionally install the daily task (section 9):

   ```powershell
   vjh schedule install
   ```

---

## 3. Daily use in 5 minutes

**Every new PowerShell window first needs these two commands**: go to the folder, then activate the environment. The prompt then starts with `(.venv)`.

```powershell
cd "<the folder where you put Job Hunter>"
```

```powershell
.\.venv\Scripts\Activate.ps1
```

Then:

1. **Read the morning email** (or `data\reports\daily-<date>.html`).
2. **Open the dashboard** to look at the good matches:

   ```powershell
   vjh dashboard
   ```

3. For a job you like:
   - read its evaluation;
   - create (or read) the CV and cover letter;
   - approve them.
4. **Apply yourself**, then record it. This also sets a follow-up reminder 10 days later:

   ```powershell
   vjh track set 44 applied --note "sent via the careers portal"
   ```

5. For jobs that are **not** for you, say why. This teaches the search what you want:

   ```powershell
   vjh track dismiss 41 "Requires a driving licence"
   ```

All commands: `vjh --help`.

---

## 4. Where jobs come from

| How | Examples |
|---|---|
| **Automatic** | Career pages with structured job data, PDF job notices, Personio/SmartRecruiters feeds, RSS |
| **Your job-alert emails** | Any job board that can email you new jobs |
| **Manual import** | Any other site: a web address, pasted text, or a file |
| **JobSpy (on)** | LinkedIn, Indeed, Glassdoor (see below) |

`config\sources.yaml` holds example entries. Replace them with sources for your area. Then check them; this only reads:

```powershell
vjh sources check
```

Only sources whose robots.txt allows it, and that offer usable job data, should be collected automatically. Claude Code can do this research with you.

Collect now (the daily run does this for you):

```powershell
vjh collect
```

**Job-alert emails.** On each job board, create a saved search / job alert. Save the alert emails as `.eml` files into `data\imports\alerts\`:

- **Gmail:** ⋮ menu → *Download message*.
- **Outlook:** drag the email into the folder.

The next collection turns each job link into a job, without opening the links.

**Manual import** (also in the dashboard):

```powershell
vjh import-url "https://example.org/jobs/123"
```

```powershell
vjh import-file "C:\Users\me\Downloads\job.pdf" --title "Lab Technician" --employer "Example Ltd"
```

**JobSpy (LinkedIn, Indeed, Glassdoor) is switched on.** It is the quickest way to get many jobs, but you should know that:

- these sites **forbid automated collection in their terms of use**;
- they may **temporarily block your internet connection** if they notice it;
- JobSpy **never logs in**, so your accounts are not involved.

Before the first run, set the `location` of the JobSpy entries in `config\sources.yaml` to **your** city. Their search words are the `core_queries` in `config\search_terms.yaml`.

To stop using it, set `collection.allow_jobspy: false` in `config\settings.yaml`.

Source monitoring:

```powershell
vjh sources list
```

---

## 5. How jobs are matched to you

**Stage 1: free filter (no AI)**

```powershell
vjh filter
```

Each new job becomes one of these:

- **relevant**: goes to the AI.
- **filtered_out**: set aside, with a reason. Possible reasons:
  - not related to your field;
  - the title needs a degree you don't have;
  - deadline passed or found too long ago;
  - outside your region;
  - the advertised **maximum** salary is below your minimum. An unknown salary is never rejected.
- **duplicate**: the same job on another site.
- **needs_text**: only a title is known.

Nothing is deleted: `vjh jobs --status filtered_out` shows the reasons.

**Stage 2: AI evaluation**

```powershell
vjh evaluate
```

- Claude labels **every requirement** of the ad (met, partially met, not met, unknown), with the quote from the ad and evidence from your profile.
- **Python computes the score.** An unmet **mandatory** requirement marks the job *potentially ineligible*. *Unknown* never counts as met.
- **Your language levels are the limit.** A requirement above your level counts as not met.
- **Only newly found jobs use the AI.** After changing your profile, re-check older jobs with `vjh evaluate --refresh`.

**How the AI is reached** (`llm.backend`):

- **`claude_code` (default):** your subscription through Claude Code. No extra bill; at most 40 jobs a day (`subscription_daily_max_jobs`).
- **`openai_oauth`:** sign in with an eligible ChatGPT plan. In the setup wizard or **Settings → AI and documents**, select **ChatGPT plan**, click **Switch AI provider**, then **Continue with ChatGPT**. From the terminal, set `llm.backend: openai_oauth` in `config/settings.yaml` and run `vjh openai login`. The two `openai_*_model` settings control the OpenAI models used for ratings and writing.
- **`api`:** your own Anthropic key in `.env`, billed per call, with a daily cost cap.

For ChatGPT, Job Hunter saves renewable credentials in your OS user data folder, outside the project. Use `vjh openai accounts` to see saved registrations and `vjh openai logout` to disconnect the active session. Use `vjh openai login --new` to connect another account. Plan usage is subject to your ChatGPT allowance.

Results, best first:

```powershell
vjh jobs
```

One job in detail:

```powershell
vjh job 44
```

---

## 6. CVs and cover letters

Created automatically for very good new matches (score ≥ 80, at most 2 a day), or on request. For a German version, add `--lang de`; for only the CV, add `--type cv`:

```powershell
vjh docs generate 44
```

**Kept truthful**

- **Python** writes every fact from your profile: name, contact details, photo, employers, titles, dates, degrees, language levels. Which personal details appear follows `candidate.cv_conventions`.
- **The AI** only chooses and rephrases evidence-backed bullets and drafts the letter. Anything without evidence is removed before the document is created.
- **Your most relevant experience for each job gets the detail.** Other roles are kept short but listed, and everything stays newest first.
- Your private notes are never used.

**Natural-sounding cover letters:**

- **One thread:** the letter tells one or two experiences in depth, as a short story of what you did and why it matters to this team, instead of a tour of everything. The CV carries the full list of skills.
- **Key terms:** the 6 most important skills from the ad that you really have are woven into those sentences, in the ad's wording, each once. They never appear as a list.
- **Plain, formal style:**
  - varied sentences, with few starting with "I";
  - no echoing the ad ("Your ad asks for…");
  - no stock or machine-sounding phrases ("I am excited", "proven track record", "delve", "mit großem Interesse", …).
- **Editing pass:** a second AI call edits the draft for natural wording without adding facts, and the evidence check runs again. Switch it off with `letter_revision: false` in `config\settings.yaml`, which saves one AI call per letter.
- **Style warnings:** the QA report warns about leftover stock phrases, ad echoes, list-like sentences, too many "I" openings, and letters that leave out most key terms.

**Quality check.** A document is marked `qa_passed` only if both checks find no errors:

- **Python** checks language levels against your profile, pronouns, employers and dates, and page limits.
- **An independent AI reviewer** looks for unsupported claims, grammar, ATS problems, CV/letter consistency, wording that sounds machine-written or keyword-stuffed, and wording that is hard to defend.

Files go into `data\documents\<job>-<employer>\` as `.docx`, `.pdf` and `_qa.json`, named after you, the document and the job, e.g. `Anna_Muster_CV_Lab_Technician.docx` (German: `…_Lebenslauf_…`; letters: `…_Cover_Letter_…` / `…_Anschreiben_…`). New runs add `_v2`, `_v3`, …; nothing is overwritten.

List documents and read a report:

```powershell
vjh docs list
```

```powershell
vjh docs show 3
```

After reading a document yourself, approve it:

```powershell
vjh docs approve 3
```

---

## 7. Tracking applications and giving feedback

Statuses: `new → recommended → under_review → documents_generated → approved → applied → interview → offer`, plus `rejected` and `archived`.

- Job Hunter prepares applications up to `approved`. **You** mark them as `applied`. Later stages can be managed manually or through Gmail reply tracking.
- The history can never be edited or deleted.

```powershell
vjh track set 44 interview --interview "2026-11-25 10:00"
```

```powershell
vjh track list
```

```powershell
vjh track due
```

**Feedback:**

```powershell
vjh feedback add 44 --good "exactly the kind of lab work I want"
```

```powershell
vjh feedback report
```

The report suggests changes, for example titles to exclude or a different threshold. **It never changes anything by itself.**

---

### Gmail reply tracking

Connect Gmail to check for application acknowledgements, interview invitations, offers, and rejections. Job Hunter suggests a match using your submitted jobs and confirmed Gmail threads. Review, link, or ignore replies on the **Application replies** page. Linked replies appear on the job's page with a link back to Gmail.

1. In [Google Cloud Console](https://console.cloud.google.com/), enable the Gmail API, configure the OAuth consent screen, and create a **Desktop app** OAuth client. If the OAuth app is in Testing, add your Gmail account as a test user. Google usually expires test-app refresh tokens after seven days.
2. Set `GMAIL_OAUTH_CLIENT_ID` and `GMAIL_OAUTH_CLIENT_SECRET` in your private `.env`. Run `vjh replies connect` from the Job Hunter folder and approve read-only Gmail access in your browser.
3. Run `vjh init` to upgrade an existing installation. Use **Application replies → Check Gmail now** or `vjh replies check`. Enable **Check Gmail during each daily run** to include reply counts in your daily report.

By default, you confirm each link and any suggested status change. The optional automatic status setting applies to clear stage changes from a sender you have already linked in the same thread. Job Hunter never infers that you submitted an application.

Matching runs locally. The app reads messages through Google's read-only Gmail API, keeps reply metadata in the local database, and stores the Gmail OAuth session in your OS user data folder. It does not store full message bodies or send them to an AI provider. Run `vjh replies disconnect` to end the connection.

Workflow inspired by [JobOps post-application tracking](https://jobops.dakheera47.com/docs/features/post-application-tracking).

## 8. The dashboard

```powershell
vjh dashboard
```

It opens at http://127.0.0.1:8501 and works **only on this computer** (usage statistics off). Keep the window open while you use it; **Ctrl+C** stops it. If it is already running, `vjh dashboard` just opens the browser again.

**Settings page:** everything the setup wizard asked can be changed here, no files to edit:
- **Profile and CV:** new CV or photo, your language levels, open questions, *Rebuild my profile from the CV*.
- **Search:** cities, salary floor, score thresholds, document languages, LinkedIn/Indeed/Glassdoor on or off, the search terms, and *Redo the search setup with Claude*.
- **Email:** where reports go, with a test email.
- **Schedule:** how often and when, plus *Run now*.
- **AI and documents:** models, jobs rated per day, automatic CV and letter, the extra letter-editing pass.
- **Dashboard:** name, weekly goal, port.

Settings are saved into `config\settings.yaml` with its explanations kept, and checked before saving. Email goes into `.env`; a saved password is never shown again.

**Desktop icon (Windows):** `vjh shortcut` puts a **Job Hunter AI** icon on your Desktop. Double-click it to open the dashboard (it runs in a minimised window; close that window to stop it). Remove it with `vjh shortcut --remove`. On Linux the same command adds the icon to the applications menu (and the Desktop, if there is one); the dashboard runs in a terminal window, close it to stop the dashboard.

**Look and layout:** the colours, corners and fonts are set in `.streamlit/config.toml` (a calm green theme, no external fonts, so the dashboard stays fully local). The **Overview** opens with **Next steps**: overdue dates, documents waiting for approval or with a failed check, recommended jobs to rate, how far you are from the weekly goal, and failing sources, each with an **Open** button.

**ATS keyword match:** on a job's page, above its documents, a box shows how many of the ad's skills that you really have are actually written in the newest CV (for example "5 of 6"), with the missing ones in grey. Applicant tracking systems rank CVs by such keywords. The same check adds a *warning* (never an error) to the CV's quality report. It works without the AI, so it costs nothing.

**Things to check about an ad (free, no AI):** on a job's page, a box lists warning signs: posted more than 30 days ago, the same title from the same employer seen again after 3+ weeks (often reposted), deadline passed, no pay stated (Austrian ads must state the minimum pay, GlBG §9), a very short ad, or a recruiting agency with an unnamed employer. The first three also appear next to good matches in the daily email. They are hints, not proof.

**Interview and follow-up:** on a job's page, *Interview preparation* writes a private Word file (`..._Interview_Prep_<job>.docx`, in the job's document folder): likely questions with answer outlines built only from your real experience (each shows what it is based on), honest answers for your gaps, questions to ask, German tips at your real level and a checklist. *Email drafts* writes a short follow-up (no answer yet) or thank-you (after the interview) to copy into your own email; nothing is sent. Each uses one AI call from your Claude plan.

**Applied jobs** are marked **✅ Applied 18.11.2026** (the date you sent it) in every table, on the job's page and in the daily email. The mark stays after an interview, offer or rejection. The **posted** column is the date the job was published; it is empty when the source did not give one (those jobs go to the end when you sort by date).

**Job titles are links:** click a title in any table or card to open the job ad (where you apply). A 🔎 in front means no link is stored, so it opens a web search for that job instead.

**Two people on one computer:** use two separate copies of this folder. Each copy needs its own `dashboard: port` (e.g. 8501 and 8502) and `dashboard: title` (this also names the Desktop icon), its own `database: path` and its own `automation: task_name` in `config/settings.yaml`.

**Quick actions:** in the job and application tables, tick one or more rows at the left edge. Buttons appear to open the job, rate it (👍 good match / 👎 not for me, with a reason), mark it as applied (only after you really sent it; a follow-up reminder is set) or change its status.

Pages:

- **Overview**, with this week's application goal
- **Progress**: applications this week vs. your goal (`progress: weekly_application_goal` in `config/settings.yaml`), weeks in a row on goal, response and interview rates, found → recommended → applied → interview → offer, the last 12 weeks
- **Jobs**, with filters, **Sort by** (posting date, date found, deadline, score) and **Hide jobs I already applied to**
- **Job details**: eligibility, score, skills, salary, documents (open PDF or Word, download, open folder, approve; a "documents ready" badge jumps there), warning signs about the ad, interview preparation, follow-up and thank-you email drafts, status, feedback
- **Applications**: a board (To review → Documents ready → Applied → Interview → Offer) or a table with quick actions
- **Documents**: QA reports, downloads, approve or reject
- **Sources**
- **Logs & errors**
- **Feedback**
- **Settings** (see above)
- **Import a job**

---

## 9. The automatic daily run and email

```powershell
vjh run-daily
```

Steps, each isolated so that one failure doesn't stop the rest:

1. collect;
2. filter;
3. evaluate (new jobs only);
4. documents for top matches;
5. housekeeping (old logs and backups);
6. report;
7. email.

**Daily task:**

```powershell
vjh schedule install
```

- Runs every day at 07:30. Change it with `--time 08:15`, or choose the days and time on the dashboard's **Settings → Schedule** (`automation: run_days` in `config/settings.yaml`).
- Runs as you, only while you are logged in, without administrator rights.
- Missed runs start when the PC is on again.
- No window opens. The log is in `data\logs\`.
- **On Linux** it is a systemd user timer (`~/.config/systemd/user/job-hunter-daily.timer`) with the same rules: only while you are logged in, missed runs catch up, never two at once, stopped after 2 hours. Also check it with `systemctl --user list-timers`. Systems without systemd: run `vjh run-daily` from your own scheduler.

```powershell
vjh schedule status
```

```powershell
vjh schedule remove
```

**Email** goes only to you. It is encrypted, has no attachments, and is skipped on quiet days. Copy `.env.example` to `.env` and fill in your mail settings. For Gmail, use an **app password** (https://myaccount.google.com/apppasswords), written **without spaces**. Then test:

```powershell
vjh notify test
```

---

## 10. What controls what (configuration)

| File | Controls |
|---|---|
| `config\settings.yaml` → `candidate` | Country, career focus, city names, location filter, CV strategies, CV conventions, language names |
| `config\settings.yaml` → `preferences`, `thresholds`, `scoring` | Cities, salary floor and currency, commute limit, thresholds, scoring weights |
| `config\settings.yaml` → `llm`, `collection`, `automation` | AI route and limits, JobSpy switch, daily time, auto documents, email, housekeeping |
| `config\search_terms.yaml` | Search queries; relevance words; excluded titles |
| `config\sources.yaml` | Your sources and how each is collected |
| `personal\master_profile.yaml` | Your facts and evidence (private) |
| `personal\home_location.yaml` | Your address (private) |
| `.env` | Mail settings, optional API key (private) |

---

## 11. Privacy and safety

- **Nothing is ever sent to an employer.** Documents need your approval, and `applied` is your own action.
- **Private and never committed to Git**: `cv/`, `personal/`, `data/`, `.env`.
- **What the AI never receives**: your address, phone number, email, date of birth or private notes.
- **Job ads are untrusted.**
  - Instructions inside them are ignored.
  - Their text is escaped in reports and emails.
  - Only normal web links become clickable.
- **Your stated language levels are the maximum**, and every claim needs evidence.
- **The database is protected**: it is backed up before every upgrade, and application history is append-only.
- **Tests can never** read your `.env`, send email or use your Claude account.

---

## 12. Troubleshooting

| You see | What to do |
|---|---|
| `vjh` is not recognised | Run the two commands at the top of [section 3](#3-daily-use-in-5-minutes), or use the full path: `& ".\.venv\Scripts\vjh.exe" status` |
| `running scripts is disabled` | Run once: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` |
| `Database missing or out of date` | Run `vjh init` (makes a backup first). If you use Claude Code: run database commands in your own terminal, not in Claude's sandbox (see `CLAUDE.md`). |
| ChatGPT is not connected | Run `vjh openai login` on the computer running Job Hunter. |
| `Claude Code is not logged in` | Run `claude auth login`, then `claude auth status`. |
| Evaluation stops with a usage limit | Your AI plan's limit was reached; the rest waits for the next run. Lower `subscription_daily_max_jobs` if it happens often. |
| Email: `almost ready…` or `Username and Password not accepted` | Put a Gmail **app password**, without spaces, after `SMTP_PASSWORD=` in `.env`, and save the file. |
| A source is *failing* or *stale* | `vjh sources list` shows the error; re-check with `vjh sources check`. Websites change. |
| No PDF was created | Microsoft Word must be installed and not blocked by a dialog. The `.docx` is always there. On Linux: LibreOffice Writer must be installed (the run's notes say what failed). |
| Linux: PDF pages differ from Word | Install the Carlito font (`fonts-crosextra-carlito`), which has the same measurements as Calibri. |
| Linux: the daily run cannot find Claude | Reinstall the timer after installing Claude Code: `vjh schedule install` (it records where `claude` is). |
| The daily task did not run | `vjh schedule status`; read the newest `data\logs\daily-*.log`. It only runs while you are logged in. |
| `database is locked` | Close the dashboard and try again. |

---

## 13. Tests, structure, license

```powershell
python -m pytest
```

All tests should pass. They use a fake profile, temporary databases, a fake internet, a fake Claude and a fake Word.

Check the code:

```powershell
ruff check src tests
```

```
config/      settings, search terms, sources (examples - make them yours)
examples/    example profile and address (fictional)
docs/        specification and architecture
personal/    your profile and address (private, created by you)
cv/          your CV and photo (private, read-only)
data/        documents, reports, logs, imports (private)
src/vjh/     the program
tests/       automated tests
```

License: MIT (see `LICENSE`).
