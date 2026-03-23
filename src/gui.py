"""
Smart Bot Dashboard — Production GUI
=====================================
Notion-inspired task dashboard with smart course names, pagination,
stats bar, progress meter, .ics calendar export, and due-soon alerts.
"""

import os
import subprocess
import threading
import time
import webbrowser
import math
import re
import customtkinter as ctk
import psutil

from paths import ensure_dirs
ensure_dirs()  # Create config/ and data/ on first run

from auth import get_credentials
from lemida_scraper import (
    check_login_status, manual_login, scrape_tasks,
    update_task_field, get_saved_token, logout as lemida_logout,
    load_tasks, get_unique_courses, _days_left_str, _compute_priority
)
from version import __version__
from updater import check_for_updates, apply_update

# ── Appearance ────────────────────────────────────────────────────────────
ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")

# ── Design Tokens ─────────────────────────────────────────────────────────
_FG        = "#e0e0e0"
_FG_DIM    = "#808090"
_FG_MUTED  = "#505060"
_BG_ROW    = ("#f5f5f7", "#1f1f28")
_BG_ALT    = ("#ecedf2", "#24242e")
_BG_HEAD   = ("#dddde5", "#17171f")
_BG_SURF   = ("#ffffff", "#18181f")
_BG_CARD   = ("#f0f0f5", "#1c1c25")
_ACCENT    = "#5b8def"
_RED       = "#ef5350"
_ORANGE    = "#ffa726"
_YELLOW    = "#ffee58"
_GREEN     = "#66bb6a"
_BLUE_SOFT = "#7aa2f7"

PRI_DOT    = {"urgent": _RED, "high": _ORANGE, "medium": _YELLOW, "low": _GREEN}
STATUS_D   = {"not_started": "Not Started", "in_progress": "In Progress", "done": "Done"}
STATUS_R   = {v: k for k, v in STATUS_D.items()}
STATUS_OPTS = list(STATUS_D.values())
PRI_OPTS   = ["Auto", "Urgent", "High", "Medium", "Low"]
PRI_DISP   = {"urgent": "Urgent", "high": "High", "medium": "Medium", "low": "Low"}

SORT_OPTS  = ["Due Date", "Task", "Course", "Semester", "Priority", "Status", "Uploaded"]
SORT_KEYS  = {"Due Date": "due_timestamp", "Task": "title", "Course": "course",
              "Semester": "semester", "Priority": "_pri", "Status": "_sts", "Uploaded": "uploaded_timestamp"}
PRI_ORD    = {"urgent": 0, "high": 1, "medium": 2, "low": 3}
STS_ORD    = {"not_started": 0, "in_progress": 1, "done": 2}

PER_PAGE   = 10

# ══════════════════════════════════════════════════════════════════════════
#  SMART COURSE NAME PARSER
# ══════════════════════════════════════════════════════════════════════════

# Known course name patterns → clean display names
# ORDER MATTERS — more specific patterns must come first!
_COURSE_RULES = [
    # Specific first: "Integral and Differential" = Calculus, NOT ODE
    ("integral and differential",  "Calculus"),
    ("differential and integral",  "Calculus"),
    ("חשבון דיפרנציאלי",           "Calculus"),
    # ODE must come after Calculus patterns
    ("ordinary differential",      "ODE"),
    ("משוואות דיפרנציאליות",       "ODE"),
    # Core courses
    ("linear algebra",             "Linear Algebra"),
    ("אלגברה לינארית",             "Linear Algebra"),
    ("combinatorics",              "Combinatorics"),
    ("קומבינטוריקה",               "Combinatorics"),
    ("physics",                    "Physics"),
    ("פיזיקה",                     "Physics"),
    ("data structures",            "Data Structures & Algo"),
    ("מבני נתונים",                "Data Structures & Algo"),
    ("set theory",                 "Set Theory & Logic"),
    ("תורת הקבוצות",              "Set Theory & Logic"),
    ("overview of engineering",    "Overview of Engineering"),
    ("אשנב למדעי",                "Overview of Engineering"),
    ("workshop in python",         "Python Workshop"),
    ("תכנות פייתון",              "Python Workshop"),
    ("python programming",         "Python Workshop"),
    ("software engineering",       "Intro to Software Eng."),
    ("introduction to software",   "Intro to Software Eng."),
    ("מבוא להנדסת תוכנה",         "Intro to Software Eng."),
    ("departmental",               "Departmental Hours"),
    ("שעות מחלקה",                "Departmental Hours"),
    # General / future-proof
    ("probability",                "Probability"),
    ("discrete math",              "Discrete Math"),
    ("introduction to cs",         "Intro to CS"),
    ("computer science",           "Computer Science"),
    ("numerical analysis",         "Numerical Analysis"),
    ("operating system",           "Operating Systems"),
    ("machine learning",           "Machine Learning"),
    ("artificial intelligence",    "AI"),
    ("algorithms",                 "Algorithms"),
    ("database",                   "Databases"),
    ("networks",                   "Networks"),
    ("statistics",                 "Statistics"),
    ("graph theory",               "Graph Theory"),
]

_COURSE_CACHE = {}

def smart_course_name(raw: str) -> str:
    """Parse messy Moodle course names into clean display names."""
    if not raw:
        return "Unknown"
    if raw in _COURSE_CACHE:
        return _COURSE_CACHE[raw]

    result = _parse_course(raw)
    _COURSE_CACHE[raw] = result
    return result

def _parse_course(raw: str) -> str:
    # Step 1: Try known patterns (order matters for priority)
    low = raw.lower()
    for pattern, clean in _COURSE_RULES:
        if pattern in low:
            # Extract trailing number if present (e.g. "Linear Algebra 1")
            num = _extract_course_number(raw)
            if num and num not in clean:
                return f"{clean} {num}"
            return clean

    # Step 2: Try to extract the English portion
    english = _extract_english(raw)
    if english and len(english) > 3:
        return english.strip()

    # Step 3: Try to extract the Hebrew portion
    hebrew = _extract_hebrew(raw)
    if hebrew and len(hebrew) > 2:
        return hebrew.strip()

    # Fallback: return truncated original
    return raw[:35].strip()

def _extract_english(text: str) -> str:
    """Extract the English words from a mixed Hebrew/English string."""
    # Find sequences of latin characters, digits, spaces, and common punctuation
    parts = re.findall(r'[A-Za-z][A-Za-z0-9 &.,\-\']+', text)
    if parts:
        # Take the longest English segment
        best = max(parts, key=len).strip()
        # Clean up: remove trailing numbers that are course IDs
        best = re.sub(r'^\d+', '', best).strip()
        if best:
            return best
    return ""

def _extract_hebrew(text: str) -> str:
    """Extract the Hebrew words from a mixed string."""
    parts = re.findall(r'[\u0590-\u05FF\s"״\']+', text)
    if parts:
        return max(parts, key=len).strip()
    return ""

def _extract_course_number(text: str) -> str:
    """Extract course number (1, 2, I, II) from the name."""
    m = re.search(r'(\d)\s*$', text) or re.search(r'\b(\d)\b', text)
    if m:
        return m.group(1)
    m = re.search(r'\b(I{1,3}|IV)\b', text)
    if m:
        return m.group(1)
    return ""


# ══════════════════════════════════════════════════════════════════════════
#  .ICS CALENDAR EXPORT
# ══════════════════════════════════════════════════════════════════════════

def export_to_ics(tasks: list, filepath: str):
    """Export tasks with due dates to an .ics calendar file."""
    from datetime import datetime, timezone
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//SmartBot//LemidaTasks//EN",
        "CALSCALE:GREGORIAN",
    ]
    for t in tasks:
        due_ts = t.get("due_timestamp", 0)
        if not due_ts:
            continue
        dt = datetime.fromtimestamp(due_ts, tz=timezone.utc)
        uid = f"lemida-{t['id']}@smartbot"
        lines += [
            "BEGIN:VEVENT",
            f"UID:{uid}",
            f"DTSTART:{dt.strftime('%Y%m%dT%H%M%SZ')}",
            f"DTEND:{dt.strftime('%Y%m%dT%H%M%SZ')}",
            f"SUMMARY:📝 {t.get('title', 'Task')}",
            f"DESCRIPTION:Course: {t.get('course', '')}",
            f"URL:{t.get('link', '')}",
            "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")

    with open(filepath, "w", encoding="utf-8") as f:
        f.write("\r\n".join(lines))


# ══════════════════════════════════════════════════════════════════════════
#  MAIN APP
# ══════════════════════════════════════════════════════════════════════════

class GmailBotApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("BIU Smart Bot")
        self.geometry("460x410")
        self.resizable(False, False)
        self.update_idletasks()
        self.geometry(f"+{self.winfo_screenwidth()//2-230}+{self.winfo_screenheight()//2-205}")

        self.bot_process = None
        self.bot_is_running = False
        self.lemida_logged_in = False

        self._build_ui()
        self._init_bot()
        self.after(2500, self._tick)
        threading.Thread(target=self._init_lemida, daemon=True).start()

    def _build_ui(self):
        root = ctk.CTkFrame(self, corner_radius=14, fg_color="transparent")
        root.pack(pady=15, padx=20, fill="both", expand=True)

        # Title row with version
        hdr = ctk.CTkFrame(root, fg_color="transparent")
        hdr.pack(fill="x", pady=(0, 14))
        ctk.CTkLabel(hdr, text="BIU Smart Bot", font=ctk.CTkFont(size=24, weight="bold")).pack(side="left")
        ctk.CTkLabel(hdr, text=f"v{__version__}", font=ctk.CTkFont(size=11), text_color=_FG_MUTED).pack(side="left", padx=(8, 0), pady=(6, 0))
        self.upd_btn = ctk.CTkButton(hdr, text="🔄 Updates", width=90, height=28, corner_radius=5,
            font=ctk.CTkFont(size=11), fg_color=("#ccc", "#333"), hover_color=("#bbb", "#444"),
            text_color=("#333", "#ddd"), command=self._check_update)
        self.upd_btn.pack(side="right")

        # Gmail
        gf = ctk.CTkFrame(root, corner_radius=10); gf.pack(fill="x", pady=(0, 14), ipady=4)
        gh = ctk.CTkFrame(gf, fg_color="transparent"); gh.pack(fill="x", padx=14, pady=(14, 4))
        ctk.CTkLabel(gh, text="📧 Gmail Summary Bot", font=ctk.CTkFont(size=15, weight="bold")).pack(side="left")
        self.bot_lbl = ctk.CTkLabel(gh, text="Stopped", font=ctk.CTkFont(size=12), text_color=_FG_DIM); self.bot_lbl.pack(side="right")
        self.bot_sw = ctk.CTkSwitch(gf, text="Activate Background Bot", font=ctk.CTkFont(size=13), command=self._on_bot)
        self.bot_sw.pack(pady=(4, 14), padx=14, anchor="w")

        # Lemida
        lf = ctk.CTkFrame(root, corner_radius=10, fg_color=("#e4e4e4", "#212128")); lf.pack(fill="x", ipady=4)
        lh = ctk.CTkFrame(lf, fg_color="transparent"); lh.pack(fill="x", padx=14, pady=(14, 0))
        ctk.CTkLabel(lh, text="🎓 Lemida Scanner", font=ctk.CTkFont(size=15, weight="bold")).pack(side="left")
        self.lem_badge = ctk.CTkLabel(lh, text="…", font=ctk.CTkFont(size=10, weight="bold"), fg_color="gray", text_color="white", corner_radius=4)
        self.lem_badge.pack(side="right")
        ctk.CTkLabel(lf, text="Track your Lemida assignments.", font=ctk.CTkFont(size=12), text_color=_FG_DIM).pack(pady=(4, 8), padx=14, anchor="w")
        bf = ctk.CTkFrame(lf, fg_color="transparent"); bf.pack(fill="x", padx=14, pady=(0, 14))
        self.lem_btn = ctk.CTkButton(bf, text="…", state="disabled", command=self._on_lem); self.lem_btn.pack(side="left")
        self.out_btn = ctk.CTkButton(bf, text="🚪 Log Out", width=85, fg_color="#555", hover_color="#666", command=self._on_out)

    # ── Bot logic ─────────────────────────────────────────────────────────
    def _find_bot(self):
        for p in psutil.process_iter(['name', 'cmdline']):
            try:
                n = (p.info.get('name') or '').lower(); cl = p.info.get('cmdline') or []
                if n in ('pythonw.exe', 'python.exe') and any("gmail_bot" in a.lower() and "main.py" in a.lower() for a in cl):
                    return p
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess): pass

    def _init_bot(self):
        p = self._find_bot()
        if p: self.bot_process, self.bot_is_running = p, True; self.bot_sw.select()
        self._set_bot_ui(self.bot_is_running)

    def _tick(self):
        if self.bot_is_running and not self._find_bot():
            self.bot_is_running = False; self.bot_sw.deselect(); self._set_bot_ui(False)
        self.after(2500, self._tick)

    def _set_bot_ui(self, on):
        self.bot_lbl.configure(text="Active" if on else "Stopped", text_color=_GREEN if on else _FG_DIM)

    def _on_bot(self):
        w = self.bot_sw.get() == 1
        if w and not self.bot_is_running: self._start_bot()
        elif not w and self.bot_is_running: self._stop_bot()

    def _start_bot(self):
        d = os.path.dirname(os.path.abspath(__file__))
        try:
            subprocess.Popen(["pythonw.exe", os.path.join(d, "main.py")], cwd=d, creationflags=subprocess.CREATE_NO_WINDOW)
            time.sleep(1)
            p = self._find_bot()
            if p: self.bot_process, self.bot_is_running = p, True
            else: self.bot_sw.deselect()
        except Exception: self.bot_sw.deselect()
        self._set_bot_ui(self.bot_is_running)

    def _stop_bot(self):
        if self.bot_process:
            try: self.bot_process.terminate(); self.bot_process.wait(timeout=3)
            except Exception: pass
        p = self._find_bot()
        while p:
            try: p.terminate()
            except Exception: pass
            p = self._find_bot()
        self.bot_process, self.bot_is_running = None, False; self._set_bot_ui(False)

    # ── Lemida logic ──────────────────────────────────────────────────────
    def _init_lemida(self):
        try:
            result = check_login_status()
        except Exception:
            result = False
        self.after(0, self._set_lem_ui, result)

    def _set_lem_ui(self, ok):
        self.lemida_logged_in = ok
        if ok:
            self.lem_badge.configure(text="ACTIVE", fg_color=_GREEN)
            self.lem_btn.configure(text="Run Scan & View Results", state="normal")
            self.out_btn.pack(side="left", padx=(10, 0))
        else:
            self.lem_badge.configure(text="LOGIN REQUIRED", fg_color=_RED)
            self.lem_btn.configure(text="Log In to Lemida", state="normal")
            self.out_btn.pack_forget()

    def _on_lem(self):
        if not self.lemida_logged_in: self._login_dlg()
        else:
            self.lem_btn.configure(text="Scanning…", state="disabled"); self.update_idletasks()
            threading.Thread(target=self._scan, daemon=True).start()

    def _on_out(self): lemida_logout(); self._set_lem_ui(False)

    def _login_dlg(self):
        d = ctk.CTkToplevel(self); d.title("Lemida Login"); d.geometry("400x370")
        d.resizable(False, False); d.transient(self); d.grab_set(); d.update_idletasks()
        d.geometry(f"+{self.winfo_x()+self.winfo_width()//2-200}+{self.winfo_y()+self.winfo_height()//2-185}")

        ctk.CTkLabel(d, text="🔐 Lemida Login", font=ctk.CTkFont(size=20, weight="bold")).pack(pady=(20, 5))
        ctk.CTkLabel(d, text="Enter your BIU credentials\n(same as your Lemida / Office 365 login)", font=ctk.CTkFont(size=12), text_color="gray").pack(pady=(0, 14))

        ctk.CTkLabel(d, text="ID Number:", font=ctk.CTkFont(size=13), anchor="w").pack(padx=30, anchor="w")
        id_e = ctk.CTkEntry(d, width=340, placeholder_text="e.g. 123456789"); id_e.pack(padx=30, pady=(2, 9))
        ctk.CTkLabel(d, text="Password:", font=ctk.CTkFont(size=13), anchor="w").pack(padx=30, anchor="w")
        pw_e = ctk.CTkEntry(d, width=340, placeholder_text="Your password", show="•"); pw_e.pack(padx=30, pady=(2, 9))
        sv = ctk.BooleanVar()
        ctk.CTkCheckBox(d, text="Show password", variable=sv, command=lambda: pw_e.configure(show="" if sv.get() else "•"),
            font=ctk.CTkFont(size=12), checkbox_width=18, checkbox_height=18).pack(padx=30, anchor="w", pady=(0,4))
        el = ctk.CTkLabel(d, text="", font=ctk.CTkFont(size=12), text_color=_RED); el.pack(pady=(2,4))

        def go():
            u, p = id_e.get().strip(), pw_e.get().strip()
            if not u or not p: el.configure(text="Please fill in both fields."); return
            btn.configure(text="Logging in…", state="disabled"); el.configure(text=""); d.update_idletasks()
            threading.Thread(target=lambda: d.after(0, _d, manual_login(u, p)), daemon=True).start()

        def _d(r):
            if r["success"]: d.destroy(); self._set_lem_ui(True)
            else: el.configure(text=(r.get("error") or "Login failed.")[:80]); btn.configure(text="Log In", state="normal")

        btn = ctk.CTkButton(d, text="Log In", width=340, height=38, command=go); btn.pack(padx=30, pady=(5,14))
        id_e.focus()

    def _scan(self):
        try:
            t = scrape_tasks(); self.after(0, self._open, t)
        except PermissionError as e: self.after(0, self._set_lem_ui, False); self.after(100, lambda: self._open([], str(e)))
        except Exception as e: self.after(0, self._open, [], f"Error:\n{e}")

    # ── Update logic ──────────────────────────────────────────────────────
    def _check_update(self):
        self.upd_btn.configure(text="Checking…", state="disabled")
        self.update_idletasks()
        threading.Thread(target=self._check_update_bg, daemon=True).start()

    def _check_update_bg(self):
        result = check_for_updates()
        self.after(0, self._show_update_result, result)

    def _show_update_result(self, r):
        self.upd_btn.configure(text="🔄 Updates", state="normal")
        d = ctk.CTkToplevel(self); d.title("Software Update"); d.geometry("380x220")
        d.resizable(False, False); d.transient(self); d.grab_set(); d.update_idletasks()
        d.geometry(f"+{self.winfo_x()+40}+{self.winfo_y()+80}")

        if r.get("error"):
            ctk.CTkLabel(d, text="⚠️ Update Check Failed", font=ctk.CTkFont(size=16, weight="bold")).pack(pady=(20, 5))
            ctk.CTkLabel(d, text=r["error"][:120], font=ctk.CTkFont(size=11), text_color=_RED, wraplength=340).pack(padx=20, pady=5)
            ctk.CTkButton(d, text="Close", width=100, command=d.destroy).pack(pady=15)
        elif r.get("available"):
            ctk.CTkLabel(d, text="🎉 Update Available!", font=ctk.CTkFont(size=16, weight="bold")).pack(pady=(20, 5))
            ctk.CTkLabel(d, text=f"Current: {r['current']}  →  Latest: {r['latest']}",
                font=ctk.CTkFont(size=12), text_color=_BLUE_SOFT).pack(pady=5)
            if r.get("notes"):
                ctk.CTkLabel(d, text=r["notes"][:150], font=ctk.CTkFont(size=11),
                    text_color=_FG_DIM, wraplength=340).pack(padx=20, pady=5)
            bf = ctk.CTkFrame(d, fg_color="transparent"); bf.pack(pady=10)
            st = ctk.CTkLabel(d, text="", font=ctk.CTkFont(size=11), text_color=_GREEN)
            st.pack(pady=(0, 5))
            ctk.CTkButton(bf, text="⬇️ Install Update", width=140, fg_color=_GREEN, hover_color="#4caf50",
                text_color="white", command=lambda: self._do_update(r["url"], st, d)).pack(side="left", padx=5)
            ctk.CTkButton(bf, text="Later", width=80, fg_color="#555", hover_color="#666",
                command=d.destroy).pack(side="left", padx=5)
        else:
            ctk.CTkLabel(d, text="✅ You're Up to Date", font=ctk.CTkFont(size=16, weight="bold")).pack(pady=(20, 5))
            ctk.CTkLabel(d, text=f"Version {r['current']}", font=ctk.CTkFont(size=12), text_color=_FG_DIM).pack(pady=5)
            ctk.CTkButton(d, text="OK", width=100, command=d.destroy).pack(pady=20)

    def _do_update(self, url, status_lbl, dialog):
        def _bg():
            def _cb(msg):
                dialog.after(0, lambda: status_lbl.configure(text=msg))
            result = apply_update(url, progress_cb=_cb)
            if not result["success"]:
                dialog.after(0, lambda: status_lbl.configure(text=f"❌ {result['error']}", text_color=_RED))
        threading.Thread(target=_bg, daemon=True).start()


    def _open(self, tasks, err=None):
        self.lem_btn.configure(text="Run Scan & View Results", state="normal")
        TaskDashboard(self, tasks, err)


# ══════════════════════════════════════════════════════════════════════════
#  TASK DASHBOARD
# ══════════════════════════════════════════════════════════════════════════

# Fixed column widths — using absolute pixel widths to prevent shifting
_COL_W = [78, 76, 14, 195, 34, 170, 78, 108, 85, 52]
_COL_LABELS = ["Status", "Priority", "", "Task", "Sem", "Course", "Uploaded", "Due Date", "Time Left", ""]


class TaskDashboard(ctk.CTkToplevel):
    def __init__(self, parent, tasks: list, error: str = None):
        super().__init__(parent)
        self.title("📋 Lemida Task Dashboard")
        self.geometry("1100x720")
        self.minsize(1000, 550)
        self.configure(fg_color=_BG_SURF)
        self.update_idletasks()
        self.geometry(f"+{max(parent.winfo_x()-330,0)}+{max(parent.winfo_y()-160,0)}")

        self._all = tasks or []
        self._filtered = []
        self._page = 0
        self._rows_w = []

        if error:
            ctk.CTkLabel(self, text=error, font=ctk.CTkFont(size=14), text_color=_RED, wraplength=800).pack(pady=40, padx=20)
            return

        self._build_stats_bar()
        self._build_toolbar()
        self._build_header()
        self._table = ctk.CTkFrame(self, fg_color="transparent")
        self._table.pack(fill="both", expand=True, padx=0)
        self._build_footer()
        self._apply_filters()

    # ── STATS BAR ─────────────────────────────────────────────────────────

    def _build_stats_bar(self):
        sf = ctk.CTkFrame(self, corner_radius=0, fg_color=_BG_CARD, height=60)
        sf.pack(fill="x")
        sf.pack_propagate(False)

        now = time.time()
        total = len(self._all)
        done = sum(1 for t in self._all if t.get("status") == "done")
        active = sum(1 for t in self._all if t.get("status") == "in_progress")
        due_week = sum(1 for t in self._all if 0 < t.get("due_timestamp", 0) - now <= 7 * 86400 and t.get("status") != "done")
        overdue = sum(1 for t in self._all if 0 < now - t.get("due_timestamp", now) and t.get("due_timestamp", 0) > 0 and t.get("status") != "done")
        pct = int(done / total * 100) if total else 0

        # Stats cards
        cards = ctk.CTkFrame(sf, fg_color="transparent")
        cards.pack(side="left", padx=14, pady=8)

        self._stat_card(cards, "📊 Total", str(total), _BLUE_SOFT)
        self._stat_card(cards, "✅ Done", str(done), _GREEN)
        self._stat_card(cards, "🔄 Active", str(active), _ORANGE)
        self._stat_card(cards, "📅 Due 7 Days", str(due_week), _YELLOW)
        if overdue > 0:
            self._stat_card(cards, "⚠️ Overdue", str(overdue), _RED)

        # Progress bar
        pf = ctk.CTkFrame(sf, fg_color="transparent")
        pf.pack(side="right", padx=14, pady=8)
        ctk.CTkLabel(pf, text=f"Progress: {pct}%", font=ctk.CTkFont(size=12, weight="bold"), text_color=_FG).pack(anchor="e")
        pb = ctk.CTkProgressBar(pf, width=180, height=10, corner_radius=5)
        pb.set(pct / 100)
        pb.configure(progress_color=_GREEN if pct > 70 else (_ORANGE if pct > 30 else _RED))
        pb.pack(anchor="e", pady=(2, 0))

    def _stat_card(self, parent, label, value, color):
        f = ctk.CTkFrame(parent, fg_color="transparent", width=90)
        f.pack(side="left", padx=(0, 18))
        ctk.CTkLabel(f, text=value, font=ctk.CTkFont(size=20, weight="bold"), text_color=color).pack()
        ctk.CTkLabel(f, text=label, font=ctk.CTkFont(size=10), text_color=_FG_DIM).pack()

    # ── DUE SOON BANNER ──────────────────────────────────────────────────

    def _maybe_show_alert(self):
        now = time.time()
        due_48h = [t for t in self._all if 0 < t.get("due_timestamp", 0) - now <= 48 * 3600 and t.get("status") != "done"]
        if due_48h:
            names = ", ".join(t.get("title", "")[:25] for t in due_48h[:3])
            if len(due_48h) > 3:
                names += f" +{len(due_48h)-3} more"
            af = ctk.CTkFrame(self, corner_radius=0, fg_color=("#fff0e0", "#3d2a18"), height=28)
            af.pack(fill="x")
            af.pack_propagate(False)
            ctk.CTkLabel(af, text=f"🔔 Due within 48h: {names}", font=ctk.CTkFont(size=11, weight="bold"),
                text_color=_ORANGE).pack(side="left", padx=12)

    # ── TOOLBAR ───────────────────────────────────────────────────────────

    def _build_toolbar(self):
        self._maybe_show_alert()

        tb = ctk.CTkFrame(self, corner_radius=0, fg_color=("#eaeaef", "#1a1a22"), height=44)
        tb.pack(fill="x"); tb.pack_propagate(False)

        # Search
        ctk.CTkLabel(tb, text="🔍", font=ctk.CTkFont(size=13)).pack(side="left", padx=(12, 2))
        self._q = ctk.StringVar()
        self._q.trace_add("write", lambda *_: self._apply_filters())
        ctk.CTkEntry(tb, width=145, height=26, placeholder_text="Search…", textvariable=self._q, corner_radius=5).pack(side="left", padx=(0, 8), pady=8)

        # Filters
        self._f_course = self._om(tb, "Course", ["All"] + [smart_course_name(c) for c in get_unique_courses()], 135)
        self._f_status = self._om(tb, "Status", ["All"] + STATUS_OPTS, 105)
        self._f_pri    = self._om(tb, "Priority", ["All", "Urgent", "High", "Medium", "Low"], 92)

        # Hide overdue
        self._hide_od = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(tb, text="Hide overdue", variable=self._hide_od, command=self._apply_filters,
            font=ctk.CTkFont(size=10), checkbox_width=16, checkbox_height=16, corner_radius=3).pack(side="left", padx=(6, 4), pady=8)

        ctk.CTkLabel(tb, text="│", text_color=_FG_MUTED, font=ctk.CTkFont(size=13)).pack(side="left", padx=2)

        # Sort
        ctk.CTkLabel(tb, text="Sort:", font=ctk.CTkFont(size=10), text_color=_FG_DIM).pack(side="left", padx=2)
        self._sort = ctk.CTkOptionMenu(tb, values=SORT_OPTS, width=88, height=24, command=lambda _: self._apply_sort(), font=ctk.CTkFont(size=10))
        self._sort.set("Due Date"); self._sort.pack(side="left", padx=(0, 2), pady=8)
        self._order = ctk.CTkOptionMenu(tb, values=["Ascending", "Descending"], width=96, height=24, command=lambda _: self._apply_sort(), font=ctk.CTkFont(size=10))
        self._order.set("Ascending"); self._order.pack(side="left", padx=(0, 4), pady=8)

        # Export
        ctk.CTkButton(tb, text="📅 Export .ics", width=85, height=24, corner_radius=4,
            font=ctk.CTkFont(size=10), fg_color=("#bbb", "#333"), hover_color=("#aaa", "#444"),
            text_color=("#333", "#ddd"), command=self._export_ics).pack(side="right", padx=(4, 12), pady=8)

        # Count
        self._cnt = ctk.CTkLabel(tb, text="", font=ctk.CTkFont(size=10), text_color=_FG_DIM)
        self._cnt.pack(side="right", padx=6)

    def _om(self, parent, label, vals, width):
        ctk.CTkLabel(parent, text=f"{label}:", font=ctk.CTkFont(size=10), text_color=_FG_DIM).pack(side="left", padx=(3, 1))
        o = ctk.CTkOptionMenu(parent, values=vals, width=width, height=24, command=lambda _: self._apply_filters(), font=ctk.CTkFont(size=10))
        o.set("All"); o.pack(side="left", padx=(0, 5), pady=8)
        return o

    # ── HEADER ────────────────────────────────────────────────────────────

    def _build_header(self):
        hf = ctk.CTkFrame(self, corner_radius=0, fg_color=_BG_HEAD, height=28)
        hf.pack(fill="x"); hf.pack_propagate(False)
        inner = ctk.CTkFrame(hf, fg_color="transparent")
        inner.pack(fill="x", padx=6)
        for i, (label, w) in enumerate(zip(_COL_LABELS, _COL_W)):
            ctk.CTkLabel(inner, text=label, font=ctk.CTkFont(size=10, weight="bold"),
                text_color=("#555", "#888"), width=w, anchor="w").pack(side="left", padx=1)

    # ── FOOTER / PAGINATION ───────────────────────────────────────────────

    def _build_footer(self):
        ft = ctk.CTkFrame(self, corner_radius=0, fg_color=("#eaeaef", "#1a1a22"), height=36)
        ft.pack(fill="x", side="bottom"); ft.pack_propagate(False)

        self._pg_lbl = ctk.CTkLabel(ft, text="", font=ctk.CTkFont(size=11), text_color=_FG_DIM)
        self._pg_lbl.pack(side="left", padx=14)

        nav = ctk.CTkFrame(ft, fg_color="transparent"); nav.pack(side="right", padx=14)
        self._prev = ctk.CTkButton(nav, text="◀", width=32, height=24, corner_radius=4,
            fg_color=("#ccc", "#333"), hover_color=("#bbb", "#444"), text_color=("#333", "#ddd"),
            font=ctk.CTkFont(size=12), command=self._pg_prev)
        self._prev.pack(side="left", padx=2)

        self._pg_num = ctk.CTkLabel(nav, text="1 / 1", font=ctk.CTkFont(size=11, weight="bold"), width=55)
        self._pg_num.pack(side="left", padx=2)

        self._next = ctk.CTkButton(nav, text="▶", width=32, height=24, corner_radius=4,
            fg_color=("#ccc", "#333"), hover_color=("#bbb", "#444"), text_color=("#333", "#ddd"),
            font=ctk.CTkFont(size=12), command=self._pg_next)
        self._next.pack(side="left", padx=2)

    def _total_pg(self): return max(1, math.ceil(len(self._filtered) / PER_PAGE))
    def _pg_prev(self):
        if self._page > 0: self._page -= 1; self._render()
    def _pg_next(self):
        if self._page < self._total_pg() - 1: self._page += 1; self._render()

    # ── FILTER / SORT ─────────────────────────────────────────────────────

    def _apply_filters(self):
        q  = self._q.get().strip().lower()
        fc = self._f_course.get()
        fs = self._f_status.get()
        fp = self._f_pri.get()
        ho = self._hide_od.get()
        now = time.time()

        out = []
        # Pre-build smart course name map for filter matching
        for t in self._all:
            due = t.get("due_timestamp", 0)
            if ho and due and due < now:
                continue
            if q:
                hay = f"{t.get('title','')} {t.get('course','')} {smart_course_name(t.get('course',''))} {t.get('due_date','')}".lower()
                if q not in hay: continue
            if fc != "All" and smart_course_name(t.get("course", "")) != fc: continue
            if fs != "All" and STATUS_D.get(t.get("status", "not_started")) != fs: continue
            if fp != "All":
                p = t.get("user_priority") or t.get("priority", "low")
                if PRI_DISP.get(p, "Low") != fp: continue
            out.append(t)

        self._filtered = out
        self._page = 0
        self._apply_sort()

    def _apply_sort(self):
        key = SORT_KEYS.get(self._sort.get(), "due_timestamp")
        rev = self._order.get() == "Descending"

        def sf(t):
            if key == "_pri": return PRI_ORD.get(t.get("user_priority") or t.get("priority", "low"), 9)
            if key == "_sts": return STS_ORD.get(t.get("status", "not_started"), 9)
            v = t.get(key, "")
            return v.lower() if isinstance(v, str) else (v or 0)

        self._filtered.sort(key=sf, reverse=rev)
        self._render()

    # ── TABLE RENDER ──────────────────────────────────────────────────────

    def _render(self):
        for w in self._rows_w: w.destroy()
        self._rows_w.clear()

        total = len(self._filtered)
        tp = self._total_pg()
        self._cnt.configure(text=f"{total} / {len(self._all)} tasks")
        self._pg_lbl.configure(text=f"Showing {min(total, PER_PAGE)} of {total}")
        self._pg_num.configure(text=f"{self._page+1} / {tp}")
        self._prev.configure(state="normal" if self._page > 0 else "disabled")
        self._next.configure(state="normal" if self._page < tp - 1 else "disabled")

        sl = self._page * PER_PAGE
        page = self._filtered[sl:sl + PER_PAGE]

        if not page:
            lbl = ctk.CTkLabel(self._table, text="No tasks to show.", font=ctk.CTkFont(size=13), text_color=_FG_DIM)
            lbl.pack(pady=30)
            self._rows_w.append(lbl)
            return

        for i, t in enumerate(page):
            self._rows_w.append(self._row(i, t))

    def _row(self, idx: int, t: dict) -> ctk.CTkFrame:
        pri = t.get("user_priority") or t.get("priority", "low")
        sts = t.get("status", "not_started")
        done = sts == "done"
        bg = _BG_ALT if idx % 2 else _BG_ROW

        rf = ctk.CTkFrame(self._table, fg_color=bg, corner_radius=0, height=36)
        rf.pack(fill="x", pady=0)
        rf.pack_propagate(False)

        inner = ctk.CTkFrame(rf, fg_color="transparent")
        inner.pack(fill="x", padx=6, expand=True)

        # Status
        sm = ctk.CTkOptionMenu(inner, values=STATUS_OPTS, width=_COL_W[0], height=22,
            font=ctk.CTkFont(size=10), command=lambda v, tid=t["id"]: self._set_sts(tid, v))
        sm.set(STATUS_D.get(sts, "Not Started"))
        sm.pack(side="left", padx=1, pady=6)

        # Priority
        pm = ctk.CTkOptionMenu(inner, values=PRI_OPTS, width=_COL_W[1], height=22,
            font=ctk.CTkFont(size=10), command=lambda v, tid=t["id"]: self._set_pri(tid, v))
        pm.set(PRI_DISP.get(t.get("user_priority"), "Auto") if t.get("user_priority") else "Auto")
        pm.pack(side="left", padx=1, pady=6)

        # Dot
        ctk.CTkLabel(inner, text="●", font=ctk.CTkFont(size=10), text_color=PRI_DOT.get(pri, _FG_MUTED), width=_COL_W[2]).pack(side="left", padx=0)

        # Task name
        title = t.get("title", "")
        short = (title[:32] + "…") if len(title) > 33 else title
        ctk.CTkLabel(inner, text=short, font=ctk.CTkFont(size=11, weight="normal" if done else "bold"),
            text_color=_FG_DIM if done else _FG, width=_COL_W[3], anchor="w").pack(side="left", padx=3)

        # Semester
        ctk.CTkLabel(inner, text=t.get("semester", "?"), font=ctk.CTkFont(size=11), text_color=_FG,
            width=_COL_W[4], anchor="center").pack(side="left", padx=1)

        # Course — SMART NAME
        course_display = smart_course_name(t.get("course", ""))
        ctk.CTkLabel(inner, text=course_display, font=ctk.CTkFont(size=11, weight="bold"),
            text_color=_BLUE_SOFT, width=_COL_W[5], anchor="w").pack(side="left", padx=3)

        # Uploaded
        ctk.CTkLabel(inner, text=t.get("uploaded_date", ""), font=ctk.CTkFont(size=10),
            text_color=_FG_DIM, width=_COL_W[6], anchor="center").pack(side="left", padx=1)

        # Due date
        dd = t.get("due_date", "")
        dd_c = _RED if pri == "urgent" and not done else _FG
        ctk.CTkLabel(inner, text=dd, font=ctk.CTkFont(size=10, weight="bold"), text_color=dd_c,
            width=_COL_W[7], anchor="center").pack(side="left", padx=1)

        # Time left
        due_ts = t.get("due_timestamp", 0)
        tl = _days_left_str(due_ts) if due_ts else "—"
        tl_c = _RED if "overdue" in tl.lower() else (_FG_DIM if done else _FG)
        ctk.CTkLabel(inner, text=tl, font=ctk.CTkFont(size=10), text_color=tl_c,
            width=_COL_W[8], anchor="center").pack(side="left", padx=1)

        # Link
        link = t.get("link", "")
        if link:
            ctk.CTkButton(inner, text="Open ↗", width=_COL_W[9], height=20, corner_radius=3,
                font=ctk.CTkFont(size=9), fg_color=_ACCENT, hover_color="#4a7cd6",
                command=lambda u=link: webbrowser.open(u)).pack(side="left", padx=2, pady=6)

        return rf

    # ── Callbacks ─────────────────────────────────────────────────────────

    def _set_sts(self, tid, disp):
        v = STATUS_R.get(disp, "not_started"); update_task_field(tid, "status", v)
        for t in self._all:
            if t["id"] == tid: t["status"] = v; break

    def _set_pri(self, tid, disp):
        v = None if disp == "Auto" else disp.lower(); update_task_field(tid, "user_priority", v)
        for t in self._all:
            if t["id"] == tid: t["user_priority"] = v; break

    def _export_ics(self):
        from tkinter import filedialog
        fp = filedialog.asksaveasfilename(defaultextension=".ics", filetypes=[("iCalendar", "*.ics")],
            initialfile="lemida_tasks.ics", parent=self)
        if fp:
            tasks_to_export = [t for t in self._all if t.get("status") != "done"]
            export_to_ics(tasks_to_export, fp)
            # Show brief confirmation
            confirm = ctk.CTkToplevel(self)
            confirm.title("✅ Exported")
            confirm.geometry("300x100")
            confirm.resizable(False, False)
            confirm.transient(self)
            confirm.update_idletasks()
            confirm.geometry(f"+{self.winfo_x()+self.winfo_width()//2-150}+{self.winfo_y()+self.winfo_height()//2-50}")
            ctk.CTkLabel(confirm, text=f"✅ Exported {len(tasks_to_export)} tasks!", font=ctk.CTkFont(size=14, weight="bold")).pack(pady=15)
            ctk.CTkButton(confirm, text="OK", width=80, command=confirm.destroy).pack()
            confirm.after(3000, confirm.destroy)


if __name__ == "__main__":
    GmailBotApp().mainloop()
