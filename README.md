# Agent-L: a personal job-application agent

A self-hosted agent that **finds jobs, ranks them against your resume, shortlists the best,
writes a tailored note for each, and applies by email or through simple Greenhouse / Lever forms**,
with a web dashboard and **WhatsApp control**.

You stay in charge:

- **Nothing is submitted until you approve the day's batch** (in the web UI or by replying `approve` on WhatsApp).
- **Terms, consent and certification boxes, account sign-ups and CAPTCHAs are always left to you.** The agent fills the rest,
  stops, and sends you the link.
- **LinkedIn and Naukri are never automated** (they ban bots). Jobs from those sites can be tracked, but you apply yourself.
- It starts in **dry-run mode**: forms are filled and checked and emails are built, but nothing is sent until you set `SUBMIT_ENABLED=true`.

---

## How it works

```
 ┌────────── daily at DAILY_RUN_HOUR (or "Find jobs now" / WhatsApp "run") ──────────┐
 │                                                                                     │
 │  1. Scrape     Greenhouse boards · Lever boards · RemoteOK · Remotive  (public APIs) │
 │  2. Score      TF-IDF similarity to your resume + keyword / title / location rules   │
 │                (+ optional Claude re-rank of the top candidates)                     │
 │  3. Shortlist  top N above your min score                                            │
 │  4. Draft      a tailored note per job (Claude, or a keyword-aware template)         │
 │  5. Batch      saved as PENDING  →  summary sent to you on WhatsApp                  │
 └─────────────────────────────────────────────────────────────────────────────────────┘
                     │  you review, edit notes, untick jobs, then approve
                     ▼
  6. Apply   email (SMTP + resume attached) · Greenhouse / Lever form (Playwright)
             stops with "needs you" on: terms/consent boxes, sign-up/login, CAPTCHA,
             custom questions it can't answer from your profile, LinkedIn/Naukri links
  7. Report  results + "needs you" links sent to WhatsApp and shown in the UI
```

## Features

| | |
|---|---|
| **Web UI** | Dashboard, today's batch (edit notes, pick jobs, approve or reject), all jobs, application history, profile and resume upload |
| **Sources** | Greenhouse Job Board API, Lever Postings API, RemoteOK, Remotive, plus jobs you add by hand |
| **Matching** | Pure-Python TF-IDF + must-have keywords, title/location/exclude filters; optional Claude fit score |
| **Notes** | Claude-written (only facts from your resume) or a template fallback; editable before approval |
| **Apply** | Email over SMTP, Greenhouse and Lever forms via headless Chromium |
| **WhatsApp** | Twilio webhook: `run`, `batch`, `note 3`, `approve`, `approve 1 4`, `skip 2`, `reject`, `needs`, `status`, `pause`, `resume` |
| **Guard rails** | Approval gate, dry-run by default, daily cap, delay between submissions, owner-only WhatsApp with signature check, basic-auth UI |

---

## Setup

### 1. Requirements
- Python **3.10+**
- (For WhatsApp) a free [Twilio](https://www.twilio.com/) account and a way to expose your server publicly, e.g. [ngrok](https://ngrok.com/)

### 2. Install
```bash
git clone https://github.com/anuragvr7/Agent-L.git
cd Agent-L
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
playwright install chromium        # browser used to fill Greenhouse/Lever forms
```

### 3. Configure
```bash
cp .env.example .env
cp config/profile.example.yaml config/profile.yaml
```
- **`.env`**: set `UI_PASSWORD`, SMTP details, Twilio details (see below). Keep `SUBMIT_ENABLED=false` for now.
- **`config/profile.yaml`**: your name, email, phone, links, target titles, must-have keywords, locations,
  and which company boards to watch:
  - Greenhouse token = the part after `boards.greenhouse.io/` (e.g. `boards.greenhouse.io/stripe` → `stripe`)
  - Lever company = the part after `jobs.lever.co/`

  You can also edit the profile later in the UI (Profile & resume tab).

### 4. Email (SMTP)
For Gmail: turn on 2-step verification, create an **App Password** at <https://myaccount.google.com/apppasswords>,
then set `SMTP_USERNAME=you@gmail.com`, `SMTP_PASSWORD=<app password>`.

### 5. Claude (optional, for better ranking and notes)
Either sign in once with the Anthropic CLI (`ant auth login`) or put an API key from
<https://console.anthropic.com/> in `ANTHROPIC_API_KEY`. Leave `USE_LLM=false` to run without it;
the local scorer and template notes are used instead. The default model is `claude-opus-5-5`.

### 6. Run
```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000
```
Open <http://localhost:8000>, log in with `UI_USERNAME` / `UI_PASSWORD`, **upload your resume**, then click **Find jobs now**.

### 7. WhatsApp (Twilio)
1. In the Twilio console open **Messaging → Try it out → Send a WhatsApp message** and join the sandbox from your phone
   (send the `join <code>` message it shows).
2. Expose your server: `ngrok http 8000` → copy the `https://….ngrok-free.app` URL.
3. In the sandbox settings set **"When a message comes in"** to `https://<your-ngrok-url>/whatsapp/webhook` (method POST).
4. In `.env` set:
   ```
   TWILIO_ACCOUNT_SID=ACxxxxxxxx
   TWILIO_AUTH_TOKEN=xxxxxxxx
   TWILIO_WHATSAPP_FROM=whatsapp:+14155238886      # the sandbox number
   WHATSAPP_OWNER=whatsapp:+91XXXXXXXXXX           # your phone, the only one allowed to command the agent
   PUBLIC_BASE_URL=https://<your-ngrok-url>         # needed to verify Twilio's signature
   ```
5. Restart the server and send `help` on WhatsApp.

For production use, register a WhatsApp sender in Twilio instead of the sandbox (the sandbox needs re-joining every 72 hours).

### 8. Go live
Run a few days in dry run. Check the **Applications** tab: `dry run OK` means the form or email was fully ready.
When you're happy, set `SUBMIT_ENABLED=true` and restart.

---

## Daily use

1. Every morning (at `DAILY_RUN_HOUR`) the agent builds a batch and WhatsApps you something like:
   ```
   Batch #12 (2026-12-12) - PENDING - 6 jobs
   • 1. Backend Engineer @ Acme [86] via greenhouse
   • 2. Python Developer @ Globex [74] via email
   ...
   Reply: 'approve' (all), 'approve 1 3', 'skip 2', 'note 1', or 'reject'.
   ```
2. Read a note with `note 2`, or open **Today's batch** in the UI to edit notes and untick jobs.
3. Reply `approve` (or click **Approve selected & submit**).
4. You get a report. Anything marked **needs you** (terms box, sign-up, CAPTCHA, custom question, LinkedIn/Naukri)
   comes with the link: finish it yourself, then click **I applied** in the Applications tab.

### WhatsApp commands
| Command | What it does |
|---|---|
| `help` | list commands |
| `status` | mode, counts, today's submissions |
| `run` | scrape and shortlist now (never submits) |
| `batch` | show the current batch |
| `note 3` | show the note for item 3 |
| `approve` | approve all drafted items and start submitting |
| `approve 1 4 5` | approve only these; the rest are skipped |
| `skip 2 3` | remove items from the pending batch |
| `reject` | drop the whole batch |
| `needs` | applications waiting on you |
| `pause` / `resume` | stop / restart the daily schedule |

---

## Configuration reference (`.env`)
| Variable | Default | Meaning |
|---|---|---|
| `SUBMIT_ENABLED` | `false` | `false` = dry run: nothing is sent or submitted |
| `MAX_APPLICATIONS_PER_DAY` | `15` | hard daily cap; also caps the batch size |
| `SUBMIT_DELAY_SECONDS` | `45` | pause between two submissions |
| `DAILY_RUN_HOUR` / `TIMEZONE` | `8` / `UTC` | when the daily scrape and shortlist runs |
| `USE_LLM` / `CLAUDE_MODEL` | `true` / `claude-opus-5-5` | Claude ranking and notes (falls back silently if no credentials) |
| `UI_USERNAME` / `UI_PASSWORD` | | basic auth for the dashboard (set this before exposing the server) |
| `HEADLESS` | `true` | set `false` to watch the browser fill forms |
| `CHROMIUM_PATH` | | use a specific Chromium binary |

## Project layout
```
app/
  main.py            FastAPI routes (UI API + /whatsapp/webhook)
  pipeline.py        daily run, batches, approval gate, submission loop
  policy.py          hard rules: blocked sites, consent/sign-up detection
  matcher.py         TF-IDF + rule-based scoring
  llm.py             optional Claude re-rank and note writing
  notes.py           note writer with template fallback
  resume.py          PDF / DOCX / TXT text extraction
  whatsapp.py        Twilio command handler and notifications
  scheduler.py       daily APScheduler job
  scrapers/          greenhouse, lever, remoteok, remotive
  appliers/          email_apply (SMTP), form_apply (Playwright)
  static/            web UI (vanilla HTML/JS/CSS)
config/profile.example.yaml
tests/               unit tests + end-to-end form test against a local mock page
```

## Tests
```bash
pytest -q
```
The browser test runs if Chromium is available (after `playwright install chromium`, set `RUN_BROWSER_TESTS=1`).

## Limitations and responsible use
- Only **simple** Greenhouse and Lever forms are completed automatically. Forms with custom required questions,
  extra file uploads, CAPTCHAs, or consent checkboxes are pre-filled and handed back to you. Some company-hosted
  Greenhouse pages (embedded on their own career site) may need the direct `boards.greenhouse.io` link.
- Respect each source's terms: RemoteOK asks that you link back to them; keep the daily cap modest.
- Read every note before approving. You are the one applying; the agent is a typing assistant.
- Your data (resume, database, profile) stays in `data/` and `config/profile.yaml`, both git-ignored.

## License
MIT
