# AutoApply Agent

Automates job search/apply workflows for LinkedIn and Naukri, with a desktop dashboard for run control and reporting.

Designed and Developed by Anurag Singh

## Features

- LinkedIn Easy Apply automation
- Naukri parallel worker (discover + optional apply flow)
- Platform selection: `Ask via popup`, `LinkedIn only`, `Naukri only`, `All (LinkedIn + Naukri)`
- Dashboard UI with:
  - Run / Stop controls
  - Live logs
  - Applied / Failed / Naukri reports
  - Auto-refresh report counts
- Gemini integration for dynamic question answering

## Project Structure

- `runAiBot.py`: main automation entrypoint
- `ui_dashboard.py`: desktop control panel and report viewer
- `modules/open_chrome.py`: Chrome session bootstrap for LinkedIn
- `modules/parallel_portals.py`: Naukri worker logic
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
  - `llm_api_key` (Gemini)
- `config/questions.py`
  - `default_resume_path`
  - question defaults
- `config/search.py`
  - `platform_choice = "ask"` (recommended)
  - `portal_full_auto_apply = True`
  - `portal_run_in_background = False` (visible browser)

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
   - Logs

### CLI

```bash
cd "/Users/anurag/Desktop/AutoApply Agent"
python3 runAiBot.py
```

## Reports

- `all excels/all_applied_applications_history.csv`
- `all excels/all_failed_applications_history.csv`
- `all excels/naukri_jobs_history.csv`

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
