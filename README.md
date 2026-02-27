# AutoApply Agent

Automates job search/apply workflows for LinkedIn, Naukri, and internet-discovered openings, with a desktop dashboard for run control and reporting.

<img width="1394" height="895" alt="AutoApply Agent" src="https://github.com/user-attachments/assets/ca5a0622-bf7b-4120-a5a8-c8db555abcd2" />

## Features

- LinkedIn Easy Apply automation
- Naukri parallel worker (discover + optional apply flow)
- Internet worker: searches web results and attempts apply flows on discovered job pages
- Internet auth automation: if login/signup is required, bot can try auth using configured email/phone/password
- Platform selection: `Ask via popup`, `LinkedIn only`, `Naukri only`, `Internet only`, and combinations
- Dashboard UI with:
  - Run / Stop controls
  - Live logs
  - Applied / Failed / Naukri / Internet reports
  - Auto-refresh report counts
- Gemini integration for dynamic question answering

## Project Structure

- `runAiBot.py`: main automation entrypoint
- `ui_dashboard.py`: desktop control panel and report viewer
- `modules/open_chrome.py`: Chrome session bootstrap for LinkedIn
- `modules/parallel_portals.py`: Naukri + internet worker logic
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

## Run

### Recommended (Dashboard)

```bash
cd "/Users/anurag/Desktop/AutoApply Agent"
python3 ui_dashboard.py
```

In dashboard:

1. Choose mode.
2. Click `Run Bot`.
3. Monitor:
   - Applied Report
   - Failed Report
   - Naukri Report
   - Internet Report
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
