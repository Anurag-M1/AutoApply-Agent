# AutoApply Agent

Automates job search/apply workflows for LinkedIn, Naukri, and internet-discovered openings, with a desktop dashboard for run control and reporting.

<img width="1394" height="895" alt="AutoApply Agent" src="https://github.com/user-attachments/assets/ca5a0622-bf7b-4120-a5a8-c8db555abcd2" />

## Features

- LinkedIn Easy Apply automation
- LinkedIn experience handling: all experience answers are force-filled as `0` (no experience)
- LinkedIn anti-rate-limit pacing: randomized delay, rolling 30-minute attempt cap, and periodic long breaks
- Naukri parallel worker (discover + optional apply flow)
- Internet worker: searches web results and attempts apply flows on discovered job pages
- Internet auth automation: if login/signup is required, bot can try auth using configured email/phone/password
- LinkedIn referral automation:
  - Finds likely referrers at applied company
  - Sends connection requests
  - Checks accepted connections
  - Sends formal referral follow-up after configured delay (default 2 days)
  - Runs only when manually started (`Start Referrals` click in dashboard or env flag)
- Platform selection: `Ask via popup`, `LinkedIn only`, `Naukri only`, `Internet only`, and combinations
- Dashboard UI with:
  - Run / Stop controls
  - Live logs
  - Applied / Failed / Naukri / Internet / Referrals reports
  - Auto-refresh report counts
- Gemini integration for dynamic question answering

## Project Structure

- `runAiBot.py`: main automation entrypoint
- `ui_dashboard.py`: desktop control panel and report viewer
- `modules/open_chrome.py`: Chrome session bootstrap for LinkedIn
- `modules/parallel_portals.py`: Naukri + internet worker logic
- `modules/referral_engine.py`: LinkedIn referrer discovery, tracking, and follow-up messaging
- `config/`: search/settings/secrets/personals/questions
- `all excels/`: CSV reports
- `logs/`: logs and screenshots
- `setup/setup.sh`: macOS setup
- `setup/setup.bat`: Windows setup

## Requirements

- Python 3.10+
- Google Chrome installed
- Stable internet connection
- Valid credentials in `config/secrets.py`

## Setup

### macOS

```bash
cd "/Users/anurag/Desktop/AutoApply Agent"
bash setup/setup.sh
```

### Windows

```bat
cd /d "C:\path\to\AutoApply Agent"
setup\setup.bat
```

## Configuration

Edit before running:

- `config/secrets.py`
  - `username`, `password` (LinkedIn)
  - `naukri_username`, `naukri_password`
  - `internet_account_password` (optional; fallback uses `password`)
  - `llm_api_key` (Gemini)
- `config/questions.py`
  - `default_resume_path`
  - question defaults
  - `years_of_experience` can remain `"0"` (LinkedIn Easy Apply experience inputs are forced to `0`)
- `config/search.py`
  - `platform_choice = "ask"` (recommended)
  - `platform_choice` allowed values:
    - `ask`, `linkedin`, `naukri`, `internet`
    - `linkedin+naukri`, `linkedin+internet`, `naukri+internet`, `all`
  - `portal_full_auto_apply = True`
  - `portal_run_in_background = False` (visible browser)
  - `enable_internet_parallel = True`
  - `internet_allow_auth = True`
  - `internet_search_pages = 1`
  - `internet_max_jobs_per_term = 20`
- `config/settings.py`
  - `enable_linkedin_referrals = True`
  - `referral_candidates_per_job = 3`
  - `referral_followup_days = 2`
  - `referral_max_followup_checks_per_run = 20`
  - `referral_tracker_file = "all excels/linkedin_referral_tracker.csv"`
  - LinkedIn safety pacing (recommended ON):
    - `enable_linkedin_human_delay = True`
    - `linkedin_min_delay_between_applications_sec = 25`
    - `linkedin_max_delay_between_applications_sec = 55`
    - `linkedin_long_break_every_n_applications = 12`
    - `linkedin_long_break_min_sec = 120`
    - `linkedin_long_break_max_sec = 240`
    - `linkedin_max_easy_applies_per_30_min = 15`

## Run

### Recommended (Dashboard)

```bash
cd "/Users/anurag/Desktop/AutoApply Agent"
python3 ui_dashboard.py
```

In dashboard:

1. Choose mode.
2. Keep referrals OFF for apply-only runs (default).
3. Click `Start Referrals` only when you want referral actions in that run.
4. Click `Run Bot`.
5. Monitor:
   - Applied Report
   - Failed Report
   - Naukri Report
   - Internet Report
   - Referrals Report
   - Logs

### CLI

```bash
cd "/Users/anurag/Desktop/AutoApply Agent"
python3 runAiBot.py
```

Optional platform override via env:

```bash
AUTO_PLATFORM_CHOICE=internet python3 runAiBot.py
```

Referral runtime control via env:

```bash
AUTO_START_REFERRALS=1 python3 runAiBot.py
```

Defaults:
- `AUTO_START_REFERRALS` is OFF unless explicitly set to `1` (or enabled via dashboard click)

Supported `AUTO_PLATFORM_CHOICE` values:
- `linkedin`
- `naukri`
- `internet`
- `linkedin+naukri`
- `linkedin+internet`
- `naukri+internet`
- `all`

## Internet Worker Status

Rows in `all excels/internet_jobs_history.csv` include:

- `submitted`: submission confirmation detected
- `already_applied`: site indicates already applied
- `login_required`: auth gate remains even after auth attempt (or auth disabled)
- `manual_review`: apply/submit action not detected automatically
- `incomplete`: bot clicked apply/continue but no final confirmation
- `error`: unexpected exception while processing link

## Reports

- `all excels/all_applied_applications_history.csv`
- `all excels/all_failed_applications_history.csv`
- `all excels/naukri_jobs_history.csv`
- `all excels/internet_jobs_history.csv`
- `all excels/linkedin_referral_tracker.csv`

## Referral Tracker Status

Rows in `all excels/linkedin_referral_tracker.csv` include:

- `Connection Status`: `sent`, `pending`, `accepted`, `not_connected`, `unknown`, `failed`
- `Followup Due At`: when formal referral message becomes eligible
- `Followup Sent`: `True` when final referral request was sent

## Troubleshooting

### LinkedIn not opening

- Run in guest mode (`safe_mode = True` in `config/settings.py`)
- Close all Chrome windows fully, then rerun
- Use `LinkedIn only` mode to isolate issue
- Check `logs/log.txt` for `LinkedIn startup failed`

### Naukri login not happening

- Verify `naukri_username` / `naukri_password` in `config/secrets.py`
- Try `Naukri only` mode
- Confirm account can login manually in normal Chrome

### Internet mode not applying automatically

- Some sites require login/captcha/manual steps and are recorded as `login_required` or `manual_review`
- When `internet_allow_auth = True`, the bot attempts login/signup with your configured info before applying
- 2FA/OTP/captcha/social-login-only flows usually still need manual completion
- Start with small scope first:
  - `internet_search_pages = 1`
  - `internet_max_jobs_per_term = 5`

### Referral outreach not sending

- Referrals run only when manually enabled for that run (`Start Referrals` in dashboard)
- Keep LinkedIn session logged in and avoid closing message popups manually during run
- Some profiles restrict invites/messages unless you are connected or have premium InMail
- Follow-up sends only after `referral_followup_days` from acceptance

### Experience still showing high years in form

- Bot now forces all LinkedIn experience-related answers/inputs to `0`
- If a site outside LinkedIn overrides input after submit, that is portal-side behavior and may need manual check

### LinkedIn shows "applying too fast"

- Keep `enable_linkedin_human_delay = True` in `config/settings.py`
- Increase these values if warning still appears:
  - `linkedin_min_delay_between_applications_sec`
  - `linkedin_max_delay_between_applications_sec`
  - `linkedin_long_break_every_n_applications` (lower value = more frequent breaks)
  - `linkedin_max_easy_applies_per_30_min` (lower value = stricter cap)

### SSL cert error on macOS

```bash
open "/Applications/Python 3.14/Install Certificates.command"
```

Then rerun setup/bot.

## Notes

- Job portal DOM changes can break selectors.
- External-redirect applications may not be fully automatable.
- For stable testing, start with:
  - `portal_max_pages = 1`
  - `portal_max_jobs_per_term = 5`

---

Designed and Developed by Anurag Singh
