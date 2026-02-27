import csv
import os
import sys
import threading
from datetime import datetime
from time import sleep
from urllib.parse import parse_qs, quote_plus, unquote, urlparse
from pathlib import Path

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import Select

from modules.helpers import make_directories, print_lg


PORTAL_HEADERS = [
    "Date",
    "Portal",
    "Search Term",
    "Location",
    "Job Title",
    "Company",
    "Job Link",
    "Applied",
    "Status",
    "Notes",
]


def _portal_csv_path(portal: str) -> str:
    return f"all excels/{portal}_jobs_history.csv"


def _ensure_csv(path: str) -> None:
    make_directories([path])
    if not os.path.exists(path):
        with open(path, "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=PORTAL_HEADERS)
            writer.writeheader()
        return

    # Migrate old CSV schema to the current header format.
    try:
        with open(path, "r", encoding="utf-8") as f:
            first_line = (f.readline() or "").strip()
        expected_header = ",".join(PORTAL_HEADERS)
        if first_line != expected_header:
            backup_path = f"{path}.bak_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
            os.replace(path, backup_path)
            print_lg(f"Portal CSV schema changed. Backed up old file to '{backup_path}' and created a new CSV.")
            with open(path, "w", encoding="utf-8", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=PORTAL_HEADERS)
                writer.writeheader()
    except Exception as e:
        print_lg(f"Failed validating/migrating portal CSV header for '{path}'", e)


def _load_existing_links(path: str) -> set[str]:
    links: set[str] = set()
    if not os.path.exists(path):
        return links
    try:
        with open(path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                link = (row.get("Job Link") or "").strip()
                if link:
                    links.add(link)
    except Exception as e:
        print_lg(f"Failed reading existing links from '{path}'", e)
    return links


def _append_rows(path: str, rows: list[dict]) -> bool:
    if not rows:
        return True
    try:
        _ensure_csv(path)
        with open(path, "a", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=PORTAL_HEADERS)
            writer.writerows(rows)
        return True
    except Exception as e:
        print_lg(f"Failed appending {len(rows)} row(s) to portal CSV '{path}'", e)
        return False


def _create_worker_driver(headless: bool = True) -> webdriver.Chrome:
    options = Options()
    if headless:
        options.add_argument("--headless=new")
    options.add_argument("--disable-gpu")
    options.add_argument("--start-maximized")
    options.add_argument("--window-size=1400,1000")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--no-sandbox")
    options.add_argument("--no-first-run")
    options.add_argument("--no-default-browser-check")
    options.add_argument("--remote-debugging-port=0")
    if sys.platform == "darwin":
        for candidate in [
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/Applications/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing",
            "/Applications/Chromium.app/Contents/MacOS/Chromium",
        ]:
            if Path(candidate).exists():
                options.binary_location = candidate
                break
    driver = webdriver.Chrome(options=options)
    try:
        driver.maximize_window()
    except Exception:
        pass
    return driver


def _extract_links(driver: webdriver.Chrome, domain_keyword: str) -> list[tuple[str, str, str]]:
    anchors = driver.find_elements(By.TAG_NAME, "a")
    unique_links: set[str] = set()
    jobs: list[tuple[str, str, str]] = []

    for anchor in anchors:
        href = (anchor.get_attribute("href") or "").strip()
        if not href:
            continue

        href_lower = href.lower()
        if domain_keyword not in href_lower:
            continue
        if not any(token in href_lower for token in ("job", "jobs", "vacancy", "apply")):
            continue
        if href in unique_links:
            continue

        title = (anchor.text or anchor.get_attribute("title") or "").strip()
        if len(title) < 6:
            continue

        company = "Unknown"
        try:
            container = anchor.find_element(By.XPATH, "ancestor::*[self::article or self::div][1]")
            company_selectors = [
                ".comp-name",
                ".company",
                "[class*='company']",
                "[class*='employer']",
                "[class*='org']",
            ]
            for selector in company_selectors:
                matches = container.find_elements(By.CSS_SELECTOR, selector)
                for match in matches:
                    text = (match.text or "").strip()
                    if text:
                        company = text
                        break
                if company != "Unknown":
                    break
        except Exception:
            pass

        unique_links.add(href)
        jobs.append((title, company, href))

    return jobs


def _extract_naukri_links(driver: webdriver.Chrome) -> list[tuple[str, str, str]]:
    jobs: list[tuple[str, str, str]] = []
    unique_links: set[str] = set()

    naukri_selectors = [
        "a.title",
        "a[href*='job-listings']",
        "a[href*='naukri.com'][href*='jobs']",
    ]

    for selector in naukri_selectors:
        try:
            anchors = driver.find_elements(By.CSS_SELECTOR, selector)
        except Exception:
            anchors = []
        for anchor in anchors:
            try:
                href = (anchor.get_attribute("href") or "").strip()
                if not href:
                    continue
                href_lower = href.lower()
                if "naukri.com" not in href_lower:
                    continue
                if ("job-listings" not in href_lower) and ("jobs-in-" in href_lower):
                    continue
                if href in unique_links:
                    continue

                title = (anchor.text or anchor.get_attribute("title") or "").strip()
                if len(title) < 3:
                    continue

                company = "Unknown"
                try:
                    container = anchor.find_element(By.XPATH, "ancestor::*[self::article or self::div][1]")
                    for company_selector in [".comp-name", ".companyName", ".subTitle", ".company"]:
                        matches = container.find_elements(By.CSS_SELECTOR, company_selector)
                        for match in matches:
                            text = (match.text or "").strip()
                            if text:
                                company = text
                                break
                        if company != "Unknown":
                            break
                except Exception:
                    pass

                unique_links.add(href)
                jobs.append((title, company, href))
            except Exception:
                continue

    return jobs


def _find_visible_by_css(driver: webdriver.Chrome, selectors: list[str]):
    for selector in selectors:
        try:
            elements = driver.find_elements(By.CSS_SELECTOR, selector)
            for element in elements:
                if element.is_displayed() and element.is_enabled():
                    return element
        except Exception:
            pass
    return None


def _find_visible_by_xpath(driver: webdriver.Chrome, selectors: list[str]):
    for selector in selectors:
        try:
            elements = driver.find_elements(By.XPATH, selector)
            for element in elements:
                if element.is_displayed() and element.is_enabled():
                    return element
        except Exception:
            pass
    return None


def _click_if_available(driver: webdriver.Chrome, css_selectors: list[str] = None, xpath_selectors: list[str] = None) -> bool:
    target = None
    if css_selectors:
        target = _find_visible_by_css(driver, css_selectors)
    if not target and xpath_selectors:
        target = _find_visible_by_xpath(driver, xpath_selectors)
    if not target:
        return False
    try:
        target.click()
        return True
    except Exception:
        try:
            driver.execute_script("arguments[0].click();", target)
            return True
        except Exception:
            return False


def _fill_input(driver: webdriver.Chrome, selectors: list[str], value: str) -> bool:
    if not value:
        return False
    field = _find_visible_by_css(driver, selectors)
    if not field:
        return False
    try:
        select_all = Keys.COMMAND if sys.platform == "darwin" else Keys.CONTROL
        field.send_keys(select_all + "a")
        field.send_keys(value)
        return True
    except Exception:
        try:
            field.clear()
            field.send_keys(value)
            return True
        except Exception:
            return False


def _is_placeholder_credential(username: str, password: str) -> bool:
    return (
        (not username)
        or (not password)
        or username.strip().lower() in ["username@example.com", "example@email.com"]
        or password.strip() in ["example_password", "password"]
    )


def _login_naukri(driver: webdriver.Chrome, username: str, password: str, wait_seconds: int) -> bool:
    if _is_placeholder_credential(username, password):
        print_lg("[naukri] Credentials not configured. Skipping login.")
        return False

    driver.get("https://www.naukri.com/nlogin/login")
    sleep(wait_seconds)

    _click_if_available(driver, css_selectors=["button[aria-label='close']", ".crossIcon", ".nI-gNb-crossIcon"], xpath_selectors=["//button[contains(., 'Close')]"])

    user_ok = _fill_input(
        driver,
        selectors=[
            "input#usernameField",
            "input[type='email']",
            "input[name='email']",
            "input[placeholder*='Email']",
            "input[placeholder*='email']",
        ],
        value=username,
    )
    pass_ok = _fill_input(
        driver,
        selectors=[
            "input#passwordField",
            "input[type='password']",
            "input[name='password']",
            "input[placeholder*='Password']",
            "input[placeholder*='password']",
        ],
        value=password,
    )
    if not user_ok or not pass_ok:
        return False

    clicked = _click_if_available(
        driver,
        css_selectors=["button[type='submit']", "button.loginButton", "button.btn-primary"],
        xpath_selectors=["//button[contains(translate(., 'LOGIN', 'login'), 'login')]"]
    )

    if not clicked:
        return False

    sleep(wait_seconds + 2)
    page_lower = driver.page_source.lower()
    return ("logout" in page_lower) or ("my.naukri.com" in driver.current_url.lower()) or ("naukri.com/mnjuser" in driver.current_url.lower())


def _portal_login(driver: webdriver.Chrome, portal: str, username: str, password: str, wait_seconds: int) -> bool:
    try:
        return _login_naukri(driver, username, password, wait_seconds)
    except Exception as e:
        print_lg(f"[{portal}] Login attempt failed.", e)
        return False


def _naukri_search_url(term: str, location: str, page: int) -> str:
    q = quote_plus(term)
    l = quote_plus(location)
    slug_location = location.strip().lower().replace(" ", "-")
    if page <= 1:
        return f"https://www.naukri.com/jobs-in-{slug_location}?k={q}&l={l}"
    return f"https://www.naukri.com/jobs-in-{slug_location}?k={q}&l={l}&pageNo={page}"


def _internet_search_url(term: str, location: str, page: int) -> str:
    query = quote_plus(f"{term} {location} jobs apply")
    offset = max(0, (page - 1) * 30)
    return f"https://html.duckduckgo.com/html/?q={query}&s={offset}"


def _normalize_search_result_url(href: str) -> str:
    if not href:
        return ""
    href = href.strip()
    if href.startswith("//"):
        href = "https:" + href
    if href.startswith("/l/?") or "duckduckgo.com/l/?" in href:
        parsed = urlparse(href if href.startswith("http") else f"https://duckduckgo.com{href}")
        uddg = parse_qs(parsed.query).get("uddg", [])
        if uddg and uddg[0]:
            return unquote(uddg[0]).strip()
    return href


def _looks_like_job_link(title: str, href: str) -> bool:
    text = f"{title} {href}".lower()
    include_tokens = [
        "job",
        "jobs",
        "career",
        "careers",
        "apply",
        "vacancy",
        "opening",
        "greenhouse",
        "lever.co",
        "workdayjobs",
        "smartrecruiters",
        "ashbyhq",
        "bamboohr",
        "icims",
    ]
    exclude_tokens = [
        "youtube.com",
        "facebook.com",
        "instagram.com",
        "wikipedia.org",
    ]
    if any(token in text for token in exclude_tokens):
        return False
    return any(token in text for token in include_tokens)


def _extract_internet_links(driver: webdriver.Chrome) -> list[tuple[str, str, str]]:
    selectors = [
        "a.result__a",
        "a[data-testid='result-title-a']",
        "h2 a",
    ]
    jobs: list[tuple[str, str, str]] = []
    unique_links: set[str] = set()
    for selector in selectors:
        try:
            anchors = driver.find_elements(By.CSS_SELECTOR, selector)
        except Exception:
            anchors = []
        for anchor in anchors:
            try:
                raw_href = anchor.get_attribute("href") or ""
                href = _normalize_search_result_url(raw_href)
                if not href or not href.startswith("http"):
                    continue
                if href in unique_links:
                    continue
                title = (anchor.text or anchor.get_attribute("title") or "").strip()
                if len(title) < 3:
                    continue
                if not _looks_like_job_link(title, href):
                    continue

                parsed = urlparse(href)
                company = parsed.netloc.replace("www.", "") or "web"
                unique_links.add(href)
                jobs.append((title, company, href))
            except Exception:
                continue
    return jobs


def _has_visible_password_input(driver: webdriver.Chrome) -> bool:
    try:
        password_inputs = driver.find_elements(By.XPATH, "//input[@type='password']")
    except Exception:
        password_inputs = []
    for password_input in password_inputs:
        try:
            if password_input.is_displayed():
                return True
        except Exception:
            continue
    return False


def _has_visible_auth_cta(driver: webdriver.Chrome) -> bool:
    auth_xpaths = [
        "//button[contains(translate(., 'SIGN IN', 'sign in'), 'sign in')]",
        "//button[contains(translate(., 'LOG IN', 'log in'), 'log in')]",
        "//button[contains(translate(., 'LOGIN', 'login'), 'login')]",
        "//button[contains(translate(., 'SIGN UP', 'sign up'), 'sign up')]",
        "//button[contains(translate(., 'REGISTER', 'register'), 'register')]",
        "//a[contains(translate(., 'SIGN IN', 'sign in'), 'sign in')]",
        "//a[contains(translate(., 'LOGIN', 'login'), 'login')]",
        "//a[contains(translate(., 'SIGN UP', 'sign up'), 'sign up')]",
        "//a[contains(translate(., 'REGISTER', 'register'), 'register')]",
    ]
    return _find_visible_by_xpath(driver, auth_xpaths) is not None


def _is_login_gate(driver: webdriver.Chrome) -> bool:
    try:
        current_url = (driver.current_url or "").lower()
    except Exception:
        current_url = ""
    url_gate_tokens = ["/login", "/signin", "/sign-in", "/signup", "/sign-up", "/register", "/auth"]

    if _has_visible_password_input(driver):
        return True
    if any(token in current_url for token in url_gate_tokens) and _has_visible_auth_cta(driver):
        return True
    try:
        page_lower = (driver.page_source or "").lower()
    except Exception:
        page_lower = ""
    login_tokens = [
        "sign in",
        "log in",
        "login with",
        "create account",
        "continue with google",
        "authentication required",
    ]
    if any(token in page_lower for token in login_tokens):
        if "apply" in page_lower and "resume" in page_lower:
            return False
        return True
    return False


def _attempt_internet_auth(
    driver: webdriver.Chrome,
    profile: dict,
    auth_password: str,
    wait_seconds: int,
) -> tuple[bool, str]:
    email = (profile.get("email") or "").strip()
    phone = (profile.get("phone") or "").strip()
    full_name = (profile.get("full_name") or "").strip()
    first_name = (profile.get("first_name") or "").strip()
    last_name = (profile.get("last_name") or "").strip()
    password_value = (auth_password or "").strip()

    if not email:
        return False, "Missing email for internet login/signup"
    if not password_value:
        return False, "Missing password for internet login/signup"

    email_selectors = [
        "input[type='email']",
        "input[name='email']",
        "input[id*='email']",
        "input[autocomplete='email']",
        "input[placeholder*='Email']",
        "input[placeholder*='email']",
        "input[name='username']",
        "input[id*='user']",
    ]
    password_selectors = [
        "input[type='password']",
        "input[name='password']",
        "input[id*='password']",
        "input[autocomplete='current-password']",
        "input[autocomplete='new-password']",
    ]
    confirm_password_selectors = [
        "input[name*='confirm']",
        "input[id*='confirm']",
        "input[placeholder*='Confirm']",
        "input[placeholder*='confirm']",
    ]
    phone_selectors = [
        "input[type='tel']",
        "input[name*='phone']",
        "input[id*='phone']",
        "input[autocomplete='tel']",
    ]
    first_name_selectors = [
        "input[name*='first']",
        "input[id*='first']",
        "input[placeholder*='First']",
        "input[placeholder*='first']",
    ]
    last_name_selectors = [
        "input[name*='last']",
        "input[id*='last']",
        "input[placeholder*='Last']",
        "input[placeholder*='last']",
    ]
    full_name_selectors = [
        "input[name='name']",
        "input[id='name']",
        "input[name*='full']",
        "input[id*='full']",
        "input[autocomplete='name']",
        "input[placeholder*='Full']",
        "input[placeholder*='Name']",
    ]

    for _ in range(3):
        _fill_input(driver, email_selectors, email)
        _fill_input(driver, password_selectors, password_value)
        _fill_input(driver, confirm_password_selectors, password_value)
        _fill_input(driver, phone_selectors, phone)
        _fill_input(driver, first_name_selectors, first_name or full_name)
        _fill_input(driver, last_name_selectors, last_name)
        _fill_input(driver, full_name_selectors, full_name)

        clicked = _click_if_available(
            driver,
            css_selectors=[
                "button[type='submit']",
                "button[name='login']",
                "button[name='signin']",
                "button[name='signup']",
            ],
            xpath_selectors=[
                "//button[contains(translate(., 'SIGN IN', 'sign in'), 'sign in')]",
                "//button[contains(translate(., 'LOG IN', 'log in'), 'log in')]",
                "//button[contains(translate(., 'LOGIN', 'login'), 'login')]",
                "//button[contains(translate(., 'SIGN UP', 'sign up'), 'sign up')]",
                "//button[contains(translate(., 'REGISTER', 'register'), 'register')]",
                "//button[contains(translate(., 'CREATE ACCOUNT', 'create account'), 'create account')]",
                "//button[contains(translate(., 'CONTINUE', 'continue'), 'continue')]",
                "//a[contains(translate(., 'SIGN IN', 'sign in'), 'sign in')]",
                "//a[contains(translate(., 'SIGN UP', 'sign up'), 'sign up')]",
            ],
        )
        if not clicked:
            password_input = _find_visible_by_css(driver, password_selectors)
            if password_input:
                try:
                    password_input.send_keys(Keys.ENTER)
                    clicked = True
                except Exception:
                    pass

        sleep(wait_seconds + 1)
        if not _is_login_gate(driver):
            return True, "Authenticated"

    return False, "Login/signup attempt did not pass auth gate"


def _check_apply_success(driver: webdriver.Chrome) -> tuple[bool, str]:
    page_lower = driver.page_source.lower()
    success_tokens = [
        "applied successfully",
        "application submitted",
        "successfully applied",
        "application received",
        "already applied",
    ]
    for token in success_tokens:
        if token in page_lower:
            return True, token
    return False, ""


def _fill_basic_apply_form(driver: webdriver.Chrome, profile: dict) -> None:
    full_name = (profile.get("full_name") or "").strip()
    first_name = (profile.get("first_name") or "").strip()
    last_name = (profile.get("last_name") or "").strip()
    email = (profile.get("email") or "").strip()
    phone = (profile.get("phone") or "").strip()
    city = (profile.get("city") or "").strip()
    linkedin = (profile.get("linkedin") or "").strip()
    website = (profile.get("website") or "").strip()
    yoe = str(profile.get("years_of_experience") or "").strip()

    inputs = driver.find_elements(By.XPATH, "//input[not(@type='hidden')]")
    textareas = driver.find_elements(By.XPATH, "//textarea")

    for element in inputs + textareas:
        try:
            if not element.is_displayed() or not element.is_enabled():
                continue
            existing = (element.get_attribute("value") or "").strip()
            if existing:
                continue

            descriptor = " ".join([
                element.get_attribute("name") or "",
                element.get_attribute("id") or "",
                element.get_attribute("placeholder") or "",
                element.get_attribute("aria-label") or "",
            ]).lower()

            value = ""
            if "first" in descriptor and "name" in descriptor:
                value = first_name or full_name
            elif "last" in descriptor and "name" in descriptor:
                value = last_name
            elif "name" in descriptor:
                value = full_name
            elif "email" in descriptor:
                value = email
            elif "phone" in descriptor or "mobile" in descriptor or "contact" in descriptor:
                value = phone
            elif "city" in descriptor or "location" in descriptor:
                value = city
            elif "linkedin" in descriptor:
                value = linkedin
            elif "website" in descriptor or "portfolio" in descriptor:
                value = website
            elif "experience" in descriptor or "year" in descriptor:
                value = yoe

            if value:
                element.send_keys(value)
        except Exception:
            pass

    # Try best effort for select fields
    for select_ele in driver.find_elements(By.TAG_NAME, "select"):
        try:
            if not select_ele.is_displayed() or not select_ele.is_enabled():
                continue
            select_obj = Select(select_ele)
            options = [opt.text.strip().lower() for opt in select_obj.options]
            if not options:
                continue
            # Prefer "yes/no" questions around experience/authorization with neutral defaults.
            if any("yes" == opt for opt in options):
                select_obj.select_by_visible_text(next(opt.text for opt in select_obj.options if opt.text.strip().lower() == "yes"))
            elif any("no" == opt for opt in options):
                select_obj.select_by_visible_text(next(opt.text for opt in select_obj.options if opt.text.strip().lower() == "no"))
            else:
                if len(select_obj.options) > 1:
                    select_obj.select_by_index(1)
        except Exception:
            pass


def _upload_resume_if_needed(driver: webdriver.Chrome, resume_path: str) -> bool:
    if not resume_path or not os.path.exists(resume_path):
        return False
    uploaded = False
    file_inputs = driver.find_elements(By.XPATH, "//input[@type='file']")
    for file_input in file_inputs:
        try:
            if file_input.is_displayed() and file_input.is_enabled():
                file_input.send_keys(resume_path)
                uploaded = True
        except Exception:
            pass
    return uploaded


def _find_apply_button(driver: webdriver.Chrome, portal: str):
    portal_css = {
        "naukri": [
            "button.apply-button",
            "button[class*='apply']",
            "a[class*='apply']",
        ],
    }
    generic_xpath = [
        "//button[contains(translate(., 'APPLY', 'apply'), 'apply')]",
        "//a[contains(translate(., 'APPLY', 'apply'), 'apply')]",
        "//button[contains(translate(., 'SUBMIT', 'submit'), 'submit')]",
    ]

    button = _find_visible_by_css(driver, portal_css.get(portal, []))
    if button:
        return button
    return _find_visible_by_xpath(driver, generic_xpath)


def _find_submit_button(driver: webdriver.Chrome):
    return _find_visible_by_xpath(
        driver,
        [
            "//button[contains(translate(., 'SUBMIT APPLICATION', 'submit application'), 'submit')]",
            "//button[contains(translate(., 'APPLY NOW', 'apply now'), 'apply')]",
            "//button[contains(translate(., 'SEND APPLICATION', 'send application'), 'send')]",
            "//input[@type='submit']",
        ],
    )


def _apply_to_portal_job(
    driver: webdriver.Chrome,
    portal: str,
    link: str,
    resume_path: str,
    profile: dict,
    submit_attempts: int,
    wait_seconds: int,
) -> tuple[bool, str, str]:
    try:
        driver.get(link)
        sleep(wait_seconds)

        success, token = _check_apply_success(driver)
        if success:
            return True, "already_applied", token

        initial_handles = set(driver.window_handles)
        apply_button = _find_apply_button(driver, portal)
        if not apply_button:
            return False, "not_found", "Apply button not found"

        try:
            apply_button.click()
        except Exception:
            driver.execute_script("arguments[0].click();", apply_button)

        sleep(wait_seconds)

        # Handle popup/new tab from apply click
        handles_after_click = set(driver.window_handles)
        new_handles = list(handles_after_click - initial_handles)
        if new_handles:
            driver.switch_to.window(new_handles[-1])
            sleep(wait_seconds)

        current_url = (driver.current_url or "").lower()
        if portal not in current_url:
            # external redirection generally means non-automatable flow from portal
            return False, "external", f"Redirected to external apply: {driver.current_url}"

        _upload_resume_if_needed(driver, resume_path)
        _fill_basic_apply_form(driver, profile)

        for _ in range(submit_attempts):
            success, token = _check_apply_success(driver)
            if success:
                return True, "submitted", token

            submit_button = _find_submit_button(driver)
            if not submit_button:
                continue
            try:
                submit_button.click()
            except Exception:
                driver.execute_script("arguments[0].click();", submit_button)
            sleep(wait_seconds)

        success, token = _check_apply_success(driver)
        if success:
            return True, "submitted", token

        return False, "incomplete", "Apply flow started but submit confirmation not detected"
    except Exception as e:
        return False, "error", str(e)


def _apply_to_internet_job(
    driver: webdriver.Chrome,
    link: str,
    resume_path: str,
    profile: dict,
    submit_attempts: int,
    wait_seconds: int,
    allow_auth: bool,
    auth_password: str,
) -> tuple[bool, str, str]:
    try:
        driver.get(link)
        sleep(wait_seconds)

        if _is_login_gate(driver):
            if not allow_auth:
                return False, "login_required", "Login/signup wall detected"
            auth_ok, auth_note = _attempt_internet_auth(
                driver=driver,
                profile=profile,
                auth_password=auth_password,
                wait_seconds=wait_seconds,
            )
            if not auth_ok:
                return False, "login_required", auth_note

        success, token = _check_apply_success(driver)
        if success:
            return True, "already_applied", token

        _upload_resume_if_needed(driver, resume_path)
        _fill_basic_apply_form(driver, profile)

        action_selectors = [
            "//button[contains(translate(., 'APPLY NOW', 'apply now'), 'apply')]",
            "//a[contains(translate(., 'APPLY NOW', 'apply now'), 'apply')]",
            "//button[contains(translate(., 'CONTINUE', 'continue'), 'continue')]",
            "//button[contains(translate(., 'SUBMIT APPLICATION', 'submit application'), 'submit')]",
            "//input[@type='submit']",
        ]

        clicked_any = False
        for _ in range(submit_attempts):
            success, token = _check_apply_success(driver)
            if success:
                return True, "submitted", token

            action_button = _find_visible_by_xpath(driver, action_selectors)
            if not action_button:
                continue
            try:
                action_button.click()
            except Exception:
                driver.execute_script("arguments[0].click();", action_button)
            clicked_any = True
            sleep(wait_seconds)

            if _is_login_gate(driver):
                if not allow_auth:
                    return False, "login_required", "Redirected to login while applying"
                auth_ok, auth_note = _attempt_internet_auth(
                    driver=driver,
                    profile=profile,
                    auth_password=auth_password,
                    wait_seconds=wait_seconds,
                )
                if not auth_ok:
                    return False, "login_required", auth_note

        success, token = _check_apply_success(driver)
        if success:
            return True, "submitted", token
        if clicked_any:
            return False, "incomplete", "Apply actions clicked but no submission confirmation"
        return False, "manual_review", "No automatable apply/submit action found"
    except Exception as e:
        return False, "error", str(e)


def _portal_worker(
    portal: str,
    search_terms: list[str],
    search_location: str,
    max_pages: int,
    max_jobs_per_term: int,
    wait_seconds: int,
    run_headless: bool,
    full_auto_apply: bool,
    submit_attempts: int,
    resume_path: str,
    profile: dict,
    portal_username: str,
    portal_password: str,
) -> None:
    csv_path = _portal_csv_path(portal)
    _ensure_csv(csv_path)
    existing_links = _load_existing_links(csv_path)
    total_saved = 0
    pending_rows: list[dict] = []

    try:
        driver = _create_worker_driver(headless=run_headless)
    except Exception as e:
        print_lg(f"[{portal}] Failed to create worker browser session.", e)
        return

    try:
        print_lg(f"[{portal}] Worker started. terms={len(search_terms)}, location='{search_location}'")
        print_lg(f"[{portal}] Opening website and starting login/apply flow.")

        logged_in = False
        if full_auto_apply:
            logged_in = _portal_login(driver, portal, portal_username, portal_password, wait_seconds)
            print_lg(f"[{portal}] Login status: {logged_in}")

        for term in search_terms:
            term_count = 0
            duplicate_skip_count = 0
            for page in range(1, max_pages + 1):
                url = _naukri_search_url(term, search_location, page)
                domain_keyword = "naukri.com"

                try:
                    driver.get(url)
                    sleep(wait_seconds)
                    jobs = _extract_naukri_links(driver)
                    if not jobs:
                        jobs = _extract_links(driver, domain_keyword)
                    print_lg(f"[{portal}] term='{term}' page={page} extracted_jobs={len(jobs)}")
                except Exception as e:
                    print_lg(f"[{portal}] Failed on term='{term}' page={page}", e)
                    continue

                for title, company, link in jobs:
                    if term_count >= max_jobs_per_term:
                        break
                    if link in existing_links:
                        duplicate_skip_count += 1
                        continue

                    existing_links.add(link)

                    applied = False
                    status = "discovered"
                    notes = ""

                    if full_auto_apply:
                        applied, status, notes = _apply_to_portal_job(
                            driver=driver,
                            portal=portal,
                            link=link,
                            resume_path=resume_path,
                            profile=profile,
                            submit_attempts=submit_attempts,
                            wait_seconds=wait_seconds,
                        )

                    row = {
                        "Date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        "Portal": portal,
                        "Search Term": term,
                        "Location": search_location,
                        "Job Title": title,
                        "Company": company,
                        "Job Link": link,
                        "Applied": str(applied),
                        "Status": status,
                        "Notes": notes,
                    }
                    try:
                        write_ok = _append_rows(csv_path, [row])
                        if not write_ok:
                            pending_rows.append(row)
                            continue
                        total_saved += 1
                    except Exception:
                        pending_rows.append(row)
                    print_lg(
                        f"[{portal}] saved row status={status} applied={applied} total_saved={total_saved}"
                    )
                    term_count += 1

                if term_count >= max_jobs_per_term:
                    break

            print_lg(f"[{portal}] term='{term}' processed={term_count} duplicates_skipped={duplicate_skip_count}")
    finally:
        try:
            driver.quit()
        except Exception:
            pass
        if pending_rows:
            if _append_rows(csv_path, pending_rows):
                total_saved += len(pending_rows)
                pending_rows.clear()
            else:
                print_lg(f"[{portal}] Failed to flush {len(pending_rows)} pending row(s) before shutdown.")
        print_lg(f"[{portal}] Worker completed. total_saved={total_saved} csv='{csv_path}'")


def _internet_worker(
    search_terms: list[str],
    search_location: str,
    search_pages: int,
    max_jobs_per_term: int,
    wait_seconds: int,
    run_headless: bool,
    full_auto_apply: bool,
    submit_attempts: int,
    allow_auth: bool,
    auth_password: str,
    resume_path: str,
    profile: dict,
) -> None:
    portal = "internet"
    csv_path = _portal_csv_path(portal)
    _ensure_csv(csv_path)
    existing_links = _load_existing_links(csv_path)
    total_saved = 0

    try:
        driver = _create_worker_driver(headless=run_headless)
    except Exception as e:
        print_lg("[internet] Failed to create worker browser session.", e)
        return

    try:
        print_lg(f"[internet] Worker started. terms={len(search_terms)}, location='{search_location}'")
        for term in search_terms:
            term_count = 0
            duplicate_skip_count = 0
            for page in range(1, search_pages + 1):
                url = _internet_search_url(term, search_location, page)
                try:
                    driver.get(url)
                    sleep(wait_seconds)
                    jobs = _extract_internet_links(driver)
                    print_lg(f"[internet] term='{term}' page={page} extracted_jobs={len(jobs)}")
                except Exception as e:
                    print_lg(f"[internet] Failed on term='{term}' page={page}", e)
                    continue

                for title, company, link in jobs:
                    if term_count >= max_jobs_per_term:
                        break
                    if link in existing_links:
                        duplicate_skip_count += 1
                        continue
                    existing_links.add(link)

                    applied = False
                    status = "discovered"
                    notes = ""
                    if full_auto_apply:
                        applied, status, notes = _apply_to_internet_job(
                            driver=driver,
                            link=link,
                            resume_path=resume_path,
                            profile=profile,
                            submit_attempts=submit_attempts,
                            wait_seconds=wait_seconds,
                            allow_auth=allow_auth,
                            auth_password=auth_password,
                        )

                    row = {
                        "Date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        "Portal": portal,
                        "Search Term": term,
                        "Location": search_location,
                        "Job Title": title,
                        "Company": company,
                        "Job Link": link,
                        "Applied": str(applied),
                        "Status": status,
                        "Notes": notes,
                    }
                    if _append_rows(csv_path, [row]):
                        total_saved += 1
                    term_count += 1
                    print_lg(f"[internet] saved row status={status} applied={applied} total_saved={total_saved}")

                if term_count >= max_jobs_per_term:
                    break
            print_lg(f"[internet] term='{term}' processed={term_count} duplicates_skipped={duplicate_skip_count}")
    finally:
        try:
            driver.quit()
        except Exception:
            pass
        print_lg(f"[internet] Worker completed. total_saved={total_saved} csv='{csv_path}'")


def start_parallel_portal_workers(
    search_terms: list[str],
    search_location: str,
    enable_naukri: bool,
    enable_internet: bool,
    max_pages: int,
    max_jobs_per_term: int,
    wait_seconds: int,
    run_headless: bool,
    full_auto_apply: bool,
    submit_attempts: int,
    internet_search_pages: int,
    internet_max_jobs_per_term: int,
    internet_allow_auth: bool,
    internet_auth_password: str,
    resume_path: str,
    profile: dict,
    naukri_username: str,
    naukri_password: str,
) -> list[threading.Thread]:
    threads: list[threading.Thread] = []

    if enable_naukri:
        naukri_thread = threading.Thread(
            target=_portal_worker,
            kwargs={
                "portal": "naukri",
                "search_terms": search_terms,
                "search_location": search_location,
                "max_pages": max_pages,
                "max_jobs_per_term": max_jobs_per_term,
                "wait_seconds": wait_seconds,
                "run_headless": run_headless,
                "full_auto_apply": full_auto_apply,
                "submit_attempts": submit_attempts,
                "resume_path": resume_path,
                "profile": profile,
                "portal_username": naukri_username,
                "portal_password": naukri_password,
            },
            daemon=False,
            name="portal-naukri-worker",
        )
        naukri_thread.start()
        threads.append(naukri_thread)

    if enable_internet:
        internet_thread = threading.Thread(
            target=_internet_worker,
            kwargs={
                "search_terms": search_terms,
                "search_location": search_location,
                "search_pages": internet_search_pages,
                "max_jobs_per_term": internet_max_jobs_per_term,
                "wait_seconds": wait_seconds,
                "run_headless": run_headless,
                "full_auto_apply": full_auto_apply,
                "submit_attempts": submit_attempts,
                "allow_auth": internet_allow_auth,
                "auth_password": internet_auth_password,
                "resume_path": resume_path,
                "profile": profile,
            },
            daemon=False,
            name="internet-worker",
        )
        internet_thread.start()
        threads.append(internet_thread)

    return threads
