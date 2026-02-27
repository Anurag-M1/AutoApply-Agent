import csv
import os
from datetime import datetime, timedelta
from time import sleep
from urllib.parse import quote_plus, urlparse, urlunparse

from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys

from modules.helpers import make_directories, print_lg, truncate_for_csv


REFERRAL_HEADERS = [
    "Record ID",
    "Created At",
    "Updated At",
    "Job ID",
    "Job Title",
    "Company",
    "Job Link",
    "Date Applied",
    "Candidate Name",
    "Candidate Link",
    "Candidate Headline",
    "Search Keywords",
    "Connection Status",
    "Connection Sent At",
    "Accepted At",
    "Followup Due At",
    "Followup Sent",
    "Followup Sent At",
    "Last Action",
    "Last Error",
]


def _now() -> datetime:
    return datetime.now()


def _fmt(dt: datetime | None) -> str:
    return dt.strftime("%Y-%m-%d %H:%M:%S") if dt else ""


def _parse_dt(value: str) -> datetime | None:
    raw = (value or "").strip()
    if not raw:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M:%S.%f"):
        try:
            return datetime.strptime(raw, fmt)
        except Exception:
            pass
    return None


def _normalize_profile_url(url: str) -> str:
    raw = (url or "").strip()
    if not raw:
        return ""
    parsed = urlparse(raw)
    if not parsed.scheme:
        return raw.split("?")[0]
    cleaned = parsed._replace(query="", fragment="")
    base = urlunparse(cleaned)
    if base.endswith("/"):
        base = base[:-1]
    return base


def _first_name(name: str) -> str:
    clean = (name or "").strip()
    if not clean:
        return "there"
    return clean.split()[0]


def _safe_text(element) -> str:
    try:
        return (element.text or "").strip()
    except Exception:
        return ""


def _find_first(driver, by: str, value: str):
    try:
        elems = driver.find_elements(by, value)
    except Exception:
        return None
    for elem in elems:
        try:
            if elem.is_displayed():
                return elem
        except Exception:
            continue
    return None


def _safe_click(element) -> bool:
    try:
        element.click()
        return True
    except Exception:
        return False


def _ensure_tracker(path: str) -> None:
    make_directories([path])
    if not os.path.exists(path):
        with open(path, "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=REFERRAL_HEADERS)
            writer.writeheader()
        return

    try:
        with open(path, "r", encoding="utf-8") as f:
            first_line = (f.readline() or "").strip()
        expected = ",".join(REFERRAL_HEADERS)
        if first_line != expected:
            backup = f"{path}.bak_{_now().strftime('%Y%m%d_%H%M%S')}"
            os.replace(path, backup)
            print_lg(f"Referral tracker schema changed. Backed up old file to '{backup}'.")
            with open(path, "w", encoding="utf-8", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=REFERRAL_HEADERS)
                writer.writeheader()
    except Exception as e:
        print_lg(f"Failed validating referral tracker schema for '{path}'", e)


def _read_tracker(path: str) -> list[dict]:
    _ensure_tracker(path)
    try:
        with open(path, "r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            rows = []
            for row in reader:
                normalized = {h: str(row.get(h, "")) for h in REFERRAL_HEADERS}
                rows.append(normalized)
            return rows
    except Exception as e:
        print_lg(f"Failed reading referral tracker '{path}'", e)
        return []


def _write_tracker(path: str, rows: list[dict]) -> bool:
    _ensure_tracker(path)
    try:
        with open(path, "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=REFERRAL_HEADERS)
            writer.writeheader()
            writer.writerows(rows)
        return True
    except Exception as e:
        print_lg(f"Failed writing referral tracker '{path}'", e)
        return False


def _connection_note(candidate_name: str, job_title: str, company: str, sender_name: str) -> str:
    return (
        f"Hi {_first_name(candidate_name)}, I just applied for {job_title} at {company}. "
        f"I would like to connect and learn from your experience. Thanks, {sender_name}"
    )[:295]


def _followup_message(row: dict, sender_name: str) -> str:
    candidate_name = row.get("Candidate Name", "")
    job_title = row.get("Job Title", "this role")
    company = row.get("Company", "your company")
    job_id = row.get("Job ID", "")
    job_link = row.get("Job Link", "")
    return (
        f"Hi {_first_name(candidate_name)}, thank you for connecting. "
        f"I recently applied for {job_title} at {company} (Job ID: {job_id}). "
        f"If possible, could you please consider referring me? Job link: {job_link}. "
        f"Thank you, {sender_name}."
    )


def _with_temp_tab(driver, url: str, callback):
    original_handles = set(driver.window_handles)
    original_handle = driver.current_window_handle
    new_handle = None
    try:
        driver.switch_to.new_window("tab")
        new_handle = driver.current_window_handle
        driver.get(url)
        sleep(2)
        return callback()
    finally:
        try:
            if new_handle and new_handle in driver.window_handles:
                driver.close()
        except Exception:
            pass
        try:
            remaining = driver.window_handles
            if original_handle in remaining:
                driver.switch_to.window(original_handle)
            elif remaining:
                for h in remaining:
                    if h in original_handles:
                        driver.switch_to.window(h)
                        break
        except Exception:
            pass


def _detect_connection_state_on_profile(driver) -> str:
    message_btn = _find_first(
        driver,
        By.XPATH,
        "//button[contains(@aria-label,'Message') or .//span[normalize-space()='Message']]",
    )
    if message_btn:
        return "accepted"

    pending_btn = _find_first(
        driver,
        By.XPATH,
        "//button[contains(@aria-label,'Pending') or .//span[normalize-space()='Pending']]",
    )
    if pending_btn:
        return "pending"

    connect_btn = _find_first(
        driver,
        By.XPATH,
        "//button[contains(@aria-label,'Connect') or .//span[normalize-space()='Connect']]",
    )
    if connect_btn:
        return "not_connected"

    return "unknown"


def _send_followup_on_profile(driver, message: str) -> tuple[bool, str]:
    message_btn = _find_first(
        driver,
        By.XPATH,
        "//button[contains(@aria-label,'Message') or .//span[normalize-space()='Message']]",
    )
    if not message_btn:
        return False, "Message button not found on profile"
    if not _safe_click(message_btn):
        return False, "Failed clicking Message button"
    sleep(1)

    message_box = _find_first(
        driver,
        By.XPATH,
        "//div[@role='textbox' or contains(@aria-label,'Write a message') or contains(@class,'msg-form__contenteditable')]",
    )
    if not message_box:
        return False, "Message textbox not found"

    try:
        message_box.click()
        sleep(0.2)
        message_box.send_keys(message)
        message_box.send_keys(Keys.ENTER)
        return True, ""
    except Exception as e:
        return False, str(e)


def _open_more_actions_and_click_connect(driver) -> bool:
    more_btn = _find_first(
        driver,
        By.XPATH,
        "//button[contains(@aria-label,'More actions') or .//span[normalize-space()='More']]",
    )
    if not more_btn:
        return False
    if not _safe_click(more_btn):
        return False
    sleep(0.6)

    connect_btn = _find_first(
        driver,
        By.XPATH,
        (
            "//div[@role='menu']//span[normalize-space()='Connect']/ancestor::*[@role='menuitem' or self::button][1]"
            " | //span[normalize-space()='Connect']/ancestor::div[@role='button'][1]"
            " | //button[.//span[normalize-space()='Connect']]"
        ),
    )
    if not connect_btn:
        return False
    return _safe_click(connect_btn)


def _send_connection_from_profile(driver, note: str) -> tuple[str, str, str]:
    current_state = _detect_connection_state_on_profile(driver)
    if current_state == "accepted":
        return "accepted", "Already connected (Message visible)", ""
    if current_state == "pending":
        return "pending", "Invitation already pending", ""

    connect_btn = _find_first(
        driver,
        By.XPATH,
        "//button[contains(@aria-label,'Invite') or contains(@aria-label,'Connect') or .//span[normalize-space()='Connect']]",
    )
    clicked_connect = False
    if connect_btn:
        clicked_connect = _safe_click(connect_btn)
        sleep(0.6)
    if not clicked_connect:
        clicked_connect = _open_more_actions_and_click_connect(driver)
        sleep(0.6)
    if not clicked_connect:
        return "failed", "Connect action not available on profile", ""

    add_note_btn = _find_first(driver, By.XPATH, "//button[normalize-space()='Add a note']")
    if add_note_btn:
        _safe_click(add_note_btn)
        sleep(0.4)
        textarea = _find_first(driver, By.XPATH, "//textarea")
        if textarea:
            try:
                textarea.click()
                textarea.send_keys(note)
            except Exception:
                pass

    send_btn = _find_first(
        driver,
        By.XPATH,
        (
            "//button[normalize-space()='Send']"
            " | //button[normalize-space()='Send now']"
            " | //button[contains(translate(., 'SEND INVITATION', 'send invitation'), 'send invitation')]"
            " | //button[contains(@aria-label,'Send invitation')]"
        ),
    )
    if send_btn and _safe_click(send_btn):
        sleep(0.6)
        return "sent", "Invitation sent", ""

    dismiss_btn = _find_first(driver, By.XPATH, "//button[@aria-label='Dismiss' or @aria-label='Close']")
    if dismiss_btn:
        _safe_click(dismiss_btn)
    return "failed", "Could not submit invitation modal", ""


def _collect_people_candidates_from_current_page(driver) -> list[dict]:
    candidates: list[dict] = []
    cards = driver.find_elements(
        By.XPATH,
        (
            "//li[contains(@class,'reusable-search__result-container')]"
            " | //div[contains(@class,'entity-result__item')]"
            " | //li[.//a[contains(@href,'/in/')]]"
        ),
    )
    for card in cards:
        try:
            links = card.find_elements(By.XPATH, ".//a[contains(@href,'/in/')]")
        except Exception:
            links = []
        profile_link = ""
        for link in links:
            href = _normalize_profile_url(link.get_attribute("href") or "")
            if "/in/" in href:
                profile_link = href
                break
        if not profile_link:
            continue

        name_elem = _find_first(card, By.XPATH, ".//*[contains(@class,'entity-result__title-text')]")
        candidate_name = _safe_text(name_elem) if name_elem else ""
        if not candidate_name and links:
            candidate_name = _safe_text(links[0])
        if not candidate_name and links:
            candidate_name = (links[0].get_attribute("aria-label") or "").strip()
        if not candidate_name:
            candidate_name = "LinkedIn Member"

        headline_elem = _find_first(card, By.XPATH, ".//*[contains(@class,'entity-result__primary-subtitle')]")
        candidate_headline = _safe_text(headline_elem) if headline_elem else ""

        candidates.append(
            {
                "name": candidate_name,
                "link": profile_link,
                "headline": candidate_headline,
            }
        )
    return candidates


def queue_referral_candidates_for_job(
    driver,
    tracker_file: str,
    job_id: str,
    job_title: str,
    company: str,
    job_link: str,
    date_applied,
    max_candidates: int,
    followup_days: int,
    sender_first_name: str,
    sender_profile_link: str,
) -> str:
    company_name = (company or "").strip()
    if not company_name:
        return "Referral skipped: company not available"

    rows = _read_tracker(tracker_file)
    existing_links = {
        _normalize_profile_url(row.get("Candidate Link", ""))
        for row in rows
        if row.get("Candidate Link", "")
    }

    query_variants = [
        f"{company_name} recruiter hiring manager talent acquisition",
        f"{company_name} hiring manager",
        f"{company_name} employees",
    ]
    created: list[dict] = []
    discovered: list[dict] = []
    now = _now()
    sender_profile_normalized = _normalize_profile_url(sender_profile_link)

    def collect_for_query(query_text: str) -> None:
        search_url = f"https://www.linkedin.com/search/results/people/?keywords={quote_plus(query_text)}"

        def _collect_callback():
            sleep(2)
            for _ in range(3):
                page_candidates = _collect_people_candidates_from_current_page(driver)
                for cand in page_candidates:
                    if len(discovered) >= max_candidates:
                        return
                    candidate_link = _normalize_profile_url(cand.get("link", ""))
                    if not candidate_link:
                        continue
                    if sender_profile_normalized and candidate_link == sender_profile_normalized:
                        continue
                    if candidate_link in existing_links:
                        continue
                    if any(_normalize_profile_url(c.get("link", "")) == candidate_link for c in discovered):
                        continue
                    discovered.append(cand)
                try:
                    driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
                except Exception:
                    pass
                sleep(1)

        _with_temp_tab(driver, search_url, _collect_callback)

    for query in query_variants:
        if len(discovered) >= max_candidates:
            break
        try:
            collect_for_query(query)
            print_lg(f"[referral] query='{query}' discovered={len(discovered)}")
        except Exception as e:
            print_lg(f"[referral] Failed collecting candidates for query '{query}'", e)

    if not discovered:
        return "Queued referral candidates: 0"

    for cand in discovered[:max_candidates]:
        candidate_name = cand.get("name", "LinkedIn Member")
        candidate_link = _normalize_profile_url(cand.get("link", ""))
        candidate_headline = cand.get("headline", "")
        note = _connection_note(candidate_name, job_title, company_name, sender_first_name)

        def _connect_callback():
            return _send_connection_from_profile(driver, note)

        try:
            status, action, err = _with_temp_tab(driver, candidate_link, _connect_callback)
        except Exception as connect_error:
            status = "failed"
            action = "Connection request flow failed on profile"
            err = str(connect_error)

        accepted_at = ""
        followup_due_at = ""
        connection_sent_at = ""
        if status in {"accepted", "already_connected"}:
            accepted_at = _fmt(now)
            followup_due_at = _fmt(now + timedelta(days=followup_days))
        elif status in {"sent", "pending"}:
            connection_sent_at = _fmt(now)

        record = {
            "Record ID": f"{job_id}-{len(rows)+len(created)+1}",
            "Created At": _fmt(now),
            "Updated At": _fmt(now),
            "Job ID": truncate_for_csv(job_id),
            "Job Title": truncate_for_csv(job_title),
            "Company": truncate_for_csv(company_name),
            "Job Link": truncate_for_csv(job_link),
            "Date Applied": truncate_for_csv(date_applied),
            "Candidate Name": truncate_for_csv(candidate_name),
            "Candidate Link": truncate_for_csv(candidate_link),
            "Candidate Headline": truncate_for_csv(candidate_headline),
            "Search Keywords": truncate_for_csv(" | ".join(query_variants)),
            "Connection Status": status,
            "Connection Sent At": connection_sent_at,
            "Accepted At": accepted_at,
            "Followup Due At": followup_due_at,
            "Followup Sent": "False",
            "Followup Sent At": "",
            "Last Action": truncate_for_csv(action),
            "Last Error": truncate_for_csv(err),
        }
        created.append(record)
        existing_links.add(candidate_link)
        print_lg(f"[referral] queued {candidate_name} ({status}) for {company_name} job_id={job_id}")

    if created:
        rows.extend(created)
        _write_tracker(tracker_file, rows)
    return f"Queued referral candidates: {len(created)}"


def process_referral_followups(
    driver,
    tracker_file: str,
    max_checks: int,
    followup_days: int,
    sender_first_name: str,
) -> dict:
    rows = _read_tracker(tracker_file)
    if not rows:
        return {"checked": 0, "accepted": 0, "followups_sent": 0, "updated": 0}

    now = _now()
    checked = 0
    accepted = 0
    followups_sent = 0
    updated = 0

    for row in rows:
        followup_sent = str(row.get("Followup Sent", "")).strip().lower() == "true"
        if followup_sent:
            continue
        if checked >= max_checks:
            break

        candidate_link = _normalize_profile_url(row.get("Candidate Link", ""))
        if not candidate_link:
            continue

        status = str(row.get("Connection Status", "unknown")).strip().lower()

        if status in {"sent", "pending", "unknown", "failed", "not_found", "not_connected"}:
            checked += 1

            def check_state():
                return _detect_connection_state_on_profile(driver)

            try:
                state = _with_temp_tab(driver, candidate_link, check_state)
            except Exception as e:
                row["Last Error"] = truncate_for_csv(str(e))
                continue

            if state == "accepted":
                accepted += 1
                row["Connection Status"] = "accepted"
                if not row.get("Accepted At"):
                    row["Accepted At"] = _fmt(now)
                accepted_at = _parse_dt(row.get("Accepted At", "")) or now
                row["Followup Due At"] = _fmt(accepted_at + timedelta(days=followup_days))
                row["Last Action"] = "Connection accepted"
                row["Updated At"] = _fmt(now)
                updated += 1
            elif state in {"pending", "not_connected", "unknown"}:
                row["Connection Status"] = state
                row["Last Action"] = f"Connection state check: {state}"
                row["Updated At"] = _fmt(now)
                updated += 1

        status = str(row.get("Connection Status", "unknown")).strip().lower()
        if status in {"accepted", "already_connected"}:
            if not row.get("Accepted At"):
                row["Accepted At"] = _fmt(now)
            accepted_at = _parse_dt(row.get("Accepted At", "")) or now
            due_at = _parse_dt(row.get("Followup Due At", "")) or (accepted_at + timedelta(days=followup_days))
            row["Followup Due At"] = _fmt(due_at)

            if now >= due_at and str(row.get("Followup Sent", "")).strip().lower() != "true":
                checked += 1
                message = _followup_message(row, sender_first_name)

                def send_followup():
                    return _send_followup_on_profile(driver, message)

                ok, err = _with_temp_tab(driver, candidate_link, send_followup)
                if ok:
                    followups_sent += 1
                    row["Followup Sent"] = "True"
                    row["Followup Sent At"] = _fmt(now)
                    row["Last Action"] = "Referral followup sent"
                    row["Last Error"] = ""
                    row["Updated At"] = _fmt(now)
                    updated += 1
                    print_lg(
                        f"[referral] followup sent to {row.get('Candidate Name','Unknown')} for job_id={row.get('Job ID','')}"
                    )
                else:
                    row["Last Action"] = "Followup send failed"
                    row["Last Error"] = truncate_for_csv(err)
                    row["Updated At"] = _fmt(now)
                    updated += 1

            if checked >= max_checks:
                break

    _write_tracker(tracker_file, rows)
    return {
        "checked": checked,
        "accepted": accepted,
        "followups_sent": followups_sent,
        "updated": updated,
    }
