'''Chrome session bootstrap and fallback handling.'''

import platform
import sys
import os
from datetime import datetime
from pathlib import Path

from selenium import webdriver
from selenium.common.exceptions import SessionNotCreatedException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.support.ui import WebDriverWait

from config.questions import default_resume_path
from config.settings import (
    run_in_background,
    stealth_mode,
    disable_extensions,
    safe_mode,
    file_name,
    failed_file_name,
    logs_folder_path,
    generated_resume_path,
)
from modules.helpers import (
    get_default_temp_profile,
    make_directories,
    find_default_profile_directory,
    critical_error_log,
    print_lg,
)

uc = None
SESSION_TEMP_PROFILE = f"{get_default_temp_profile()}-{os.getpid()}-{datetime.now().strftime('%Y%m%d%H%M%S')}"
is_macos_arm = sys.platform == "darwin" and platform.machine().lower() == "arm64"
if stealth_mode and not is_macos_arm:
    try:
        import undetected_chromedriver as uc
    except Exception as import_error:
        uc = None
        print(f"Failed importing undetected_chromedriver, will use regular Selenium driver instead: {import_error}")
elif stealth_mode and is_macos_arm:
    print_lg("stealth_mode is enabled, but Apple Silicon is detected. Using regular Selenium Chrome driver for compatibility.")

    # Remove stale x86 UC binary if present to avoid repeated bad CPU type errors.
    uc_cached_binary = Path.home() / "Library" / "Application Support" / "undetected_chromedriver" / "undetected_chromedriver"
    try:
        if uc_cached_binary.exists():
            uc_cached_binary.unlink()
            print_lg(f"Removed incompatible cached UC binary: {uc_cached_binary}")
    except Exception as cleanup_error:
        print_lg("Failed to remove cached undetected_chromedriver binary:", cleanup_error)


def _detect_chrome_binary() -> str | None:
    if sys.platform != "darwin":
        return None
    candidates = [
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
    ]
    for candidate in candidates:
        if Path(candidate).exists():
            return candidate
    return None


def _build_chrome_options(
    use_stealth_driver: bool,
    use_headless: bool,
    use_profile: bool,
    profile_dir: str | None,
) -> Options:
    options = uc.ChromeOptions() if use_stealth_driver else Options()
    if use_headless:
        options.add_argument("--headless=new")
    if disable_extensions:
        options.add_argument("--disable-extensions")
    options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--no-first-run")
    options.add_argument("--no-default-browser-check")
    options.add_argument("--disable-notifications")
    options.add_argument("--window-size=1400,1000")
    options.add_argument("--remote-debugging-port=0")

    chrome_binary = _detect_chrome_binary()
    if chrome_binary:
        options.binary_location = chrome_binary

    if use_profile and profile_dir:
        options.add_argument(f"--user-data-dir={profile_dir}")
    else:
        options.add_argument(f"--user-data-dir={SESSION_TEMP_PROFILE}")
    return options


def _create_regular_driver_with_retry(base_options: Options) -> webdriver.Chrome:
    try:
        return webdriver.Chrome(options=base_options)
    except SessionNotCreatedException as e:
        print_lg("Regular Selenium Chrome startup failed; retrying with guest profile.", e)
        fallback_guest_options = _build_chrome_options(
            use_stealth_driver=False,
            use_headless=run_in_background,
            use_profile=False,
            profile_dir=None,
        )
        return webdriver.Chrome(options=fallback_guest_options)


def createChromeSession(isRetry: bool = False):
    make_directories([file_name,failed_file_name,logs_folder_path+"/screenshots",default_resume_path,generated_resume_path+"/temp"])
    use_stealth_driver = stealth_mode and uc is not None
    if stealth_mode and not use_stealth_driver:
        print_lg("stealth_mode=True but undetected_chromedriver is unavailable. Falling back to regular Selenium Chrome driver.")

    # Set up WebDriver with Chrome Profile
    print_lg("IF YOU HAVE MORE THAN 10 TABS OPENED, PLEASE CLOSE OR BOOKMARK THEM! Or it's highly likely that application will just open browser and not do anything!")
    profile_dir = find_default_profile_directory()
    should_use_profile = bool(profile_dir) and not safe_mode

    if safe_mode:
        print_lg("safe_mode=True, using guest Chrome profile mode.")
    elif not profile_dir:
        print_lg("Default Chrome profile not found. Falling back to guest profile mode.")

    if isRetry:
        print_lg("Retrying Chrome startup.")

    options = _build_chrome_options(
        use_stealth_driver=use_stealth_driver,
        use_headless=run_in_background,
        use_profile=bool(should_use_profile),
        profile_dir=profile_dir,
    )

    if use_stealth_driver:
        # try:
        #     driver = uc.Chrome(driver_executable_path="C:\\Program Files\\Google\\Chrome\\chromedriver-win64\\chromedriver.exe", options=options)
        # except (FileNotFoundError, PermissionError) as e:
        #     print_lg("(Undetected Mode) Got '{}' when using pre-installed ChromeDriver.".format(type(e).__name__))
        try:
            print_lg("Downloading Chrome Driver... This may take some time. Undetected mode requires download every run!")
            driver = uc.Chrome(options=options)
        except Exception as e:
            print_lg("Undetected Chrome driver failed to initialize. Falling back to regular Selenium Chrome driver.", e)
            fallback_options = _build_chrome_options(
                use_stealth_driver=False,
                use_headless=run_in_background,
                use_profile=bool(should_use_profile),
                profile_dir=profile_dir,
            )
            driver = _create_regular_driver_with_retry(fallback_options)
    else:
        driver = _create_regular_driver_with_retry(options) #, service=Service(executable_path="C:\\Program Files\\Google\\Chrome\\chromedriver-win64\\chromedriver.exe"))
    try:
        driver.maximize_window()
    except Exception:
        pass
    wait = WebDriverWait(driver, 5)
    actions = ActionChains(driver)
    return options, driver, actions, wait

options, driver, actions, wait = None, None, None, None


def initialize_chrome_session() -> tuple[Options, webdriver.Chrome, ActionChains, WebDriverWait]:
    global options, driver, actions, wait
    if driver is not None:
        return options, driver, actions, wait

    try:
        options, driver, actions, wait = createChromeSession()
        return options, driver, actions, wait
    except SessionNotCreatedException as e:
        msg = "Failed to create Chrome session. Close all Chrome windows and retry."
        print_lg(msg)
        critical_error_log("In Opening Chrome", e)
        from pyautogui import alert
        alert(msg, "Error in opening chrome")
        raise RuntimeError(msg) from e
    except Exception as e:
        msg = "Seems like Google Chrome is outdated or unavailable. Update browser and try again."
        if isinstance(e, TimeoutError):
            msg = "Couldn't download Chrome-driver. Set stealth_mode = False in config."
        print_lg(msg)
        critical_error_log("In Opening Chrome", e)
        from pyautogui import alert
        alert(msg, "Error in opening chrome")
        try:
            if driver:
                driver.quit()
        except Exception:
            pass
        raise RuntimeError(msg) from e
    
