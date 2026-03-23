"""
Lemida (Moodle) Task Scraper — Moodle REST API Approach
=======================================================
Uses Moodle's built-in Web Services REST API for reliable, authenticated
access to courses and assignments. Falls back to Selenium cookie-injection
if the /login/token.php endpoint is disabled by the university.
"""

import os
import json
import time
import re
import requests
from datetime import datetime
from dotenv import load_dotenv, set_key

from paths import PROJECT_ROOT, PROFILE_DIR, TASKS_FILE, ENV_FILE

load_dotenv(ENV_FILE)

BASE_URL = "https://lemida.biu.ac.il"
TOKEN_ENDPOINT = f"{BASE_URL}/login/token.php"
API_ENDPOINT = f"{BASE_URL}/webservice/rest/server.php"

# Browser-like headers required to bypass BIU's Azure WAF
_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "application/json, text/html, */*",
    "Referer": "https://lemida.biu.ac.il/",
    "Accept-Language": "he-IL,he;q=0.9,en-US;q=0.8,en;q=0.7",
}


# ╔══════════════════════════════════════════════════════════════════════╗
# ║                     TOKEN / AUTH MANAGEMENT                        ║
# ╚══════════════════════════════════════════════════════════════════════╝

def get_saved_token():
    """Return the Moodle API token from .env, or None if not set."""
    load_dotenv(ENV_FILE, override=True)
    token = os.getenv("MOODLE_TOKEN", "").strip()
    return token if token else None


def acquire_token(username: str, password: str) -> dict:
    """
    Acquire a Moodle Web Services token via /login/token.php.
    Returns {"token": "...", "error": None} on success,
    or {"token": None, "error": "reason"} on failure.
    """
    try:
        resp = requests.post(TOKEN_ENDPOINT, data={
            "username": username,
            "password": password,
            "service": "moodle_mobile_app",  # Standard mobile service (most permissive)
        }, headers=_HEADERS, timeout=15, verify=True)

        data = resp.json()

        if "token" in data:
            # Persist token to .env
            save_token(data["token"])
            return {"token": data["token"], "error": None}
        elif "error" in data:
            error_msg = data.get("error", "Unknown error")
            # If the mobile service isn't enabled, try alternative service names
            if "not enabled" in error_msg.lower() or "not available" in error_msg.lower():
                return _try_alternative_services(username, password)
            return {"token": None, "error": error_msg}
        else:
            return {"token": None, "error": f"Unexpected response: {resp.text[:200]}"}
    except requests.exceptions.ConnectionError:
        return {"token": None, "error": "Cannot connect to lemida.biu.ac.il. Check your internet."}
    except Exception as e:
        return {"token": None, "error": str(e)}


def _try_alternative_services(username: str, password: str) -> dict:
    """Try common alternative web-service short-names if moodle_mobile_app is disabled."""
    alternative_services = [
        "moodle_mobile_app",
        "local_mobile",
    ]
    for svc in alternative_services:
        try:
            resp = requests.post(TOKEN_ENDPOINT, data={
                "username": username,
                "password": password,
                "service": svc,
            }, headers=_HEADERS, timeout=15, verify=True)
            data = resp.json()
            if "token" in data:
                save_token(data["token"])
                return {"token": data["token"], "error": None}
        except:
            continue

    return {"token": None, "error": "Web Services appear disabled on this Moodle instance. Falling back to browser login."}


def save_token(token: str):
    """Persist the Moodle token to .env file."""
    set_key(ENV_FILE, "MOODLE_TOKEN", token)


def clear_token():
    """Remove saved token (e.g. on auth failure)."""
    set_key(ENV_FILE, "MOODLE_TOKEN", "")


# ╔══════════════════════════════════════════════════════════════════════╗
# ║                     MOODLE API CALLS                                ║
# ╚══════════════════════════════════════════════════════════════════════╝

def _api_call(token: str, function: str, params: dict = None) -> dict:
    """Make an authenticated Moodle REST API call."""
    payload = {
        "wstoken": token,
        "wsfunction": function,
        "moodlewsrestformat": "json",
    }
    if params:
        payload.update(params)

    resp = requests.get(API_ENDPOINT, params=payload, headers=_HEADERS, timeout=20, verify=True)
    data = resp.json()

    # Check for API-level errors
    if isinstance(data, dict) and "exception" in data:
        error_msg = data.get("message", data.get("errorcode", "Unknown API error"))
        if "invalidtoken" in str(data.get("errorcode", "")).lower():
            clear_token()
            raise PermissionError(f"Token expired or invalid. Please log in again. ({error_msg})")
        raise RuntimeError(f"Moodle API error: {error_msg}")

    return data


def api_get_site_info(token: str) -> dict:
    """Get the logged-in user's info (userid, fullname, sitename)."""
    return _api_call(token, "core_webservice_get_site_info")


def api_get_courses(token: str, user_id: int) -> list:
    """Get all courses the user is enrolled in."""
    return _api_call(token, "core_enrol_get_users_courses", {"userid": user_id})


def api_get_assignments(token: str, course_ids: list) -> dict:
    """Get assignments for specific courses."""
    params = {}
    for i, cid in enumerate(course_ids):
        params[f"courseids[{i}]"] = cid
    return _api_call(token, "mod_assign_get_assignments", params)

def api_get_submission_status(token: str, assign_id: int) -> str:
    """Check the submission status for a specific assignment."""
    params = {"assignid": assign_id}
    try:
        # פנייה ל-API של Moodle לקבלת סטטוס הגשה
        result = _api_call(token, "mod_assign_get_submission_status", params)
        
        # בדיקה האם יש הגשה בסטטוס 'submitted'
        last_attempt = result.get("lastattempt", {})
        submission = last_attempt.get("submission", {})
        status = submission.get("status", "new")
        
        return status # מחזיר 'submitted', 'draft', או 'new'
    except Exception:
        return "unknown"

def api_get_calendar_events(token: str) -> dict:
    """Get upcoming calendar events (deadlines)."""
    try:
        return _api_call(token, "core_calendar_get_calendar_upcoming_view")
    except RuntimeError:
        return {"events": []}


def api_get_categories(token: str, category_ids: list) -> list:
    """Fetch category details by IDs to determine semester from category names."""
    if not category_ids:
        return []
    params = {}
    for i, cid in enumerate(category_ids):
        params[f"criteria[{i}][key]"] = "id"
        params[f"criteria[{i}][value]"] = str(cid)
    try:
        result = _api_call(token, "core_course_get_categories", params)
        return result if isinstance(result, list) else []
    except RuntimeError:
        return []


# ╔══════════════════════════════════════════════════════════════════════╗
# ║                     SELENIUM FALLBACK                               ║
# ╚══════════════════════════════════════════════════════════════════════╝

def _get_selenium_driver(headless=True):
    """Create a Selenium Chrome driver (used only as fallback)."""
    from selenium import webdriver
    from selenium.webdriver.chrome.service import Service as ChromeService
    from webdriver_manager.chrome import ChromeDriverManager

    options = webdriver.ChromeOptions()
    options.add_argument(f"user-data-dir={PROFILE_DIR}")
    if headless:
        options.add_argument("--headless=new")
    options.add_experimental_option('excludeSwitches', ['enable-logging'])
    return webdriver.Chrome(service=ChromeService(ChromeDriverManager().install()), options=options)


def selenium_manual_login():
    """
    Fallback: Open browser for manual SSO login. After login, extract the
    MoodleSession cookie and use it for requests-based scraping.
    Returns True if login succeeded.
    """
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support.ui import WebDriverWait

    driver = None
    try:
        driver = _get_selenium_driver(headless=False)
        driver.get(f"{BASE_URL}/login/index.php")

        print("Waiting for user to log in via SSO...")

        def is_logged_in(d):
            url = d.current_url
            if "login" in url or "microsoftonline" in url or "adfs" in url:
                return False
            if "lemida.biu.ac.il" not in url:
                return False
            try:
                body = d.find_element(By.TAG_NAME, "body").text
                if "אורחים" in body or "התחברות דרך חשבון" in body:
                    return False
            except:
                return False
            return True

        WebDriverWait(driver, 300).until(is_logged_in)
        time.sleep(2)

        # Try to extract a web services token via the session
        moodle_cookie = None
        for cookie in driver.get_cookies():
            if cookie["name"] == "MoodleSession":
                moodle_cookie = cookie["value"]
                break

        if moodle_cookie:
            # Try to get a token through the session
            session = requests.Session()
            session.cookies.set("MoodleSession", moodle_cookie, domain="lemida.biu.ac.il")

            # Attempt to get user key via admin token page
            try:
                resp = session.get(f"{BASE_URL}/user/managetoken.php", timeout=10)
                # If we can reach it, at least the cookie works
                print("Session cookie extracted successfully.")
            except:
                pass

        print("Successfully logged in!")
        return True
    except Exception as e:
        print("Manual login failed or timed out:", e)
        return False
    finally:
        if driver:
            driver.quit()


# ╔══════════════════════════════════════════════════════════════════════╗
# ║                     LOGIN STATUS CHECK                              ║
# ╚══════════════════════════════════════════════════════════════════════╝

def check_login_status() -> bool:
    """
    Check if we have a valid Moodle API token.
    Returns True if token exists and is valid.
    """
    token = get_saved_token()
    if not token:
        return False

    try:
        info = api_get_site_info(token)
        if info.get("userid"):
            print(f"Logged in as: {info.get('fullname', 'Unknown')} (ID: {info['userid']})")
            return True
        return False
    except PermissionError:
        return False
    except Exception as e:
        print(f"Token validation error: {e}")
        return False


def manual_login(username: str = None, password: str = None) -> dict:
    """
    Attempt to log in via API token acquisition.
    Returns {"success": bool, "error": str or None, "method": "api"|"selenium"}
    """
    if username and password:
        result = acquire_token(username, password)
        if result["token"]:
            return {"success": True, "error": None, "method": "api"}
        else:
            return {"success": False, "error": result["error"], "method": "api"}

    # No credentials provided — fall back to Selenium
    success = selenium_manual_login()
    return {"success": success, "error": None if success else "Browser login failed", "method": "selenium"}


# ╔══════════════════════════════════════════════════════════════════════╗
# ║                     MAIN SCRAPER                                    ║
# ╚══════════════════════════════════════════════════════════════════════╝

def _compute_priority(due_timestamp: int) -> str:
    """Auto-calculate priority based on days remaining until due."""
    if not due_timestamp:
        return "low"
    now = time.time()
    days_left = (due_timestamp - now) / 86400
    if days_left < 0:
        return "urgent"  # Overdue
    elif days_left < 4:
        return "urgent"
    elif days_left < 7:
        return "high"
    elif days_left < 14:
        return "medium"
    else:
        return "low"


def _determine_semester(course_data: dict, category_name: str = "") -> str:
    """Determine semester from category name, course name, or start date."""
    # Priority 1: Category name (most reliable — set by university)
    for text in (category_name, course_data.get("fullname", ""), course_data.get("shortname", "")):
        if not text:
            continue
        t = text.lower()
        if "סמסטר א" in text or "semester a" in t or "sem a" in t:
            return "A"
        if "סמסטר ב" in text or "semester b" in t or "sem b" in t:
            return "B"
        if "קיץ" in text or "summer" in t:
            return "S"

    # Priority 2: Infer from course start date
    start_ts = course_data.get("startdate", 0)
    if start_ts:
        month = datetime.fromtimestamp(start_ts).month
        return "A" if (month >= 9 or month <= 2) else "B"
    return "?"


def _days_left_str(due_timestamp: int) -> str:
    """Return a human-readable time-left string."""
    if not due_timestamp:
        return "No date"
    now = time.time()
    diff = due_timestamp - now
    if diff < 0:
        days = abs(diff) / 86400
        if days < 1:
            hours = abs(diff) / 3600
            return f"{int(hours)}h overdue"
        return f"{int(days)}d overdue"
    else:
        days = diff / 86400
        if days < 1:
            hours = diff / 3600
            return f"{int(hours)}h left"
        elif days < 2:
            hours = diff / 3600
            return f"1d {int(hours % 24)}h left"
        return f"{int(days)}d left"


def scrape_tasks() -> list:
    """
    Fetch courses and assignments via Moodle REST API.
    Returns enriched task dicts with all fields for the dashboard.
    """
    token = get_saved_token()
    if not token:
        raise PermissionError("Not logged in. Please log in first.")

    # Step 1: Get user info
    print("Fetching user info...")
    site_info = api_get_site_info(token)
    user_id = site_info.get("userid")
    user_name = site_info.get("fullname", "Unknown")
    if not user_id:
        raise RuntimeError("Could not determine user ID from site info.")
    print(f"Authenticated as: {user_name} (ID: {user_id})")

    # Step 2: Get enrolled courses
    print("Fetching enrolled courses...")
    courses = api_get_courses(token, user_id)

    if not courses:
        print("No enrolled courses found.")
        return []

    # Filter out hidden courses
    active_courses = [c for c in courses if not c.get("hidden", False)]
    print(f"Found {len(active_courses)} active courses.")

    # Step 2b: Fetch category names for semester detection
    cat_ids = list(set(c.get("category", 0) for c in active_courses if c.get("category")))
    category_map = {}  # category_id -> category_name
    if cat_ids:
        print(f"Fetching {len(cat_ids)} course categories...")
        cats = api_get_categories(token, cat_ids)
        for cat in cats:
            category_map[cat.get("id")] = cat.get("name", "")

    # Build lookup maps
    course_ids = [c["id"] for c in active_courses]
    course_map = {c["id"]: c for c in active_courses}

    tasks_found = []

    # Step 3: Fetch assignments
    print("Fetching assignments...")
    try:
        assign_data = api_get_assignments(token, course_ids)
        api_courses = assign_data.get("courses", [])

        for course_data in api_courses:
            cid = course_data.get("id")
            course_obj = course_map.get(cid, course_data)
            course_name = course_data.get("fullname", course_obj.get("fullname", "Unknown"))
            cat_id = course_obj.get("category", 0)
            cat_name = category_map.get(cat_id, "")
            semester = _determine_semester(course_obj, cat_name)
            assignments = course_data.get("assignments", [])

            for assign in assignments:
                a_id = str(assign.get("id", ""))
                title = assign.get("name", "Untitled")
                due_ts = assign.get("duedate", 0)
                cutoff_ts = assign.get("cutoffdate", 0)
                uploaded_ts = assign.get("timemodified", 0) or assign.get("allowsubmissionsfromdate", 0)

                # Build link
                cmid = assign.get("cmid", "")
                link = f"{BASE_URL}/mod/assign/view.php?id={cmid}" if cmid else ""

                # Format dates
                due_str = datetime.fromtimestamp(due_ts).strftime("%d/%m/%Y %H:%M") if due_ts else ""
                uploaded_str = datetime.fromtimestamp(uploaded_ts).strftime("%d/%m/%Y") if uploaded_ts else ""

                # --- התוספת שלנו מתחילה כאן ---
                # בדיקה האם המטלה הוגשה באתר
                moodle_status = api_get_submission_status(token, assign.get("id"))
                
                # קביעת הסטטוס ההתחלתי
                is_submitted = (moodle_status == "submitted")
                initial_status = "done" if is_submitted else "not_started"
                # ------------------------

                task = {
                    "id": a_id,
                    "title": title,
                    "course": course_name,
                    "semester": semester,
                    "link": link,
                    "due_timestamp": due_ts,
                    "due_date": due_str,
                    "uploaded_timestamp": uploaded_ts,
                    "uploaded_date": uploaded_str,
                    "status": initial_status, # משתמש בסטטוס שזיהינו
                    "is_locked": is_submitted, # שדה חדש לסימון נעילה
                    "priority": _compute_priority(due_ts),
                    "user_priority": None,
                }
                tasks_found.append(task)

        print(f"Found {len(tasks_found)} assignments via API.")
    except RuntimeError as e:
        print(f"Assignment API failed: {e}")

    # Step 4: Calendar events for additional deadlines
    print("Checking calendar events...")
    try:
        cal_data = api_get_calendar_events(token)
        events = cal_data.get("events", [])

        existing_ids = {t["id"] for t in tasks_found}
        for evt in events:
            evt_id = str(evt.get("id", ""))
            if evt_id in existing_ids:
                continue

            module_name = evt.get("modulename", "")
            if module_name not in ("assign", "quiz", "workshop"):
                continue

            evt_name = evt.get("name", "Untitled")
            course_info = evt.get("course", {})
            course_name = course_info.get("fullname", "")
            time_start = evt.get("timestart", 0)
            evt_url = evt.get("url", "")

            task = {
                "id": f"cal_{evt_id}",
                "title": evt_name,
                "course": course_name,
                "semester": "?",
                "link": evt_url,
                "due_timestamp": time_start,
                "due_date": datetime.fromtimestamp(time_start).strftime("%d/%m/%Y %H:%M") if time_start else "",
                "uploaded_timestamp": 0,
                "uploaded_date": "",
                "status": "not_started",
                "priority": _compute_priority(time_start),
                "user_priority": None,
            }
            tasks_found.append(task)

        print(f"Calendar check complete.")
    except Exception as e:
        print(f"Calendar check skipped: {e}")

    # Step 5: Sort by due date (soonest first)
    # Step 4.5: Filter out tasks overdue by more than 30 days
    import time
    current_time = time.time()
    thirty_days_in_seconds = 30 * 24 * 60 * 60 # חישוב 30 ימים בשניות

    filtered_tasks = []
    for t in tasks_found:
        due = t.get("due_timestamp", 0)
        # אם יש תאריך הגשה, והוא עבר ביותר מ-30 ימים - נדלג על המטלה
        if due > 0 and (current_time - due) > thirty_days_in_seconds:
            continue
        filtered_tasks.append(t)
    
    tasks_found = filtered_tasks
    tasks_found.sort(key=lambda t: t.get("due_timestamp", 0) or float('inf'))

    # Step 6: Merge with existing local tracking (preserve status, priority, completion)
    existing_tasks = load_tasks()
    existing_by_id = {}
    existing_by_title = {}
    for t in existing_tasks:
        existing_by_id[t['id']] = t
        existing_by_title[t['title'].strip().lower()] = t

    for t in tasks_found:
        prev = existing_by_id.get(t['id']) or existing_by_title.get(t['title'].strip().lower())
        if prev:
            t['status'] = prev.get('status', t['status'])
            t['user_priority'] = prev.get('user_priority', None)
            # Backwards compat: old 'completed' field
            if prev.get('completed', False) and t['status'] == 'not_started':
                t['status'] = 'done'

    save_tasks(tasks_found)
    print(f"Total tasks saved: {len(tasks_found)}")
    return tasks_found


# ╔══════════════════════════════════════════════════════════════════════╗
# ║                     LOCAL TASK PERSISTENCE                          ║
# ╚══════════════════════════════════════════════════════════════════════╝

def load_tasks():
    if os.path.exists(TASKS_FILE):
        with open(TASKS_FILE, 'r', encoding='utf-8') as f:
            try:
                return json.load(f)
            except:
                return []
    return []


def save_tasks(tasks):
    with open(TASKS_FILE, 'w', encoding='utf-8') as f:
        json.dump(tasks, f, ensure_ascii=False, indent=4)


def update_task_status(task_id, is_completed):
    """Legacy compat — update task completion status."""
    tasks = load_tasks()
    for t in tasks:
        if t['id'] == task_id:
            t['status'] = 'done' if is_completed else 'not_started'
            break
    save_tasks(tasks)


def update_task_field(task_id: str, field: str, value):
    """Update any field on a task (status, user_priority, etc.)."""
    tasks = load_tasks()
    for t in tasks:
        if t['id'] == task_id:
            t[field] = value
            break
    save_tasks(tasks)


def logout():
    """Clear the saved token (log out)."""
    clear_token()


def get_unique_courses() -> list:
    """Return a list of unique course names from saved tasks."""
    tasks = load_tasks()
    courses = sorted(set(t.get("course", "") for t in tasks if t.get("course")))
    return courses

