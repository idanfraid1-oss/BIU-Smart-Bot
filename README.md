# 🎓 BIU Smart Bot

A desktop tool built for **Bar-Ilan University** students to track Lemida (Moodle) assignments and summarize Gmail notifications — all from one dashboard.

---

## ✨ Features

| Feature | Description |
|---|---|
| 📋 **Task Dashboard** | Notion-style table with sorting, filtering, pagination, smart course names |
| 📅 **Calendar Export** | Export upcoming deadlines to `.ics` (Google Calendar, Outlook, Apple) |
| 🔔 **Due-Soon Alerts** | Banner notification for tasks due within 48 hours |
| 📊 **Progress Tracker** | Stats bar + progress meter showing your completion rate |
| 📧 **Gmail Summarizer** | Auto-summarizes BIU emails from the last 24 hours (runs in background) |
| 🔐 **Secure Login** | API-based auth — your credentials never leave your machine |

---

## 🚀 Quick Start

### 1. Clone the repo

```bash
git clone https://github.com/YOUR_USERNAME/BIU-Smart-Bot.git
cd BIU-Smart-Bot
```

### 2. Install Python dependencies

> Requires **Python 3.9+** — [download here](https://www.python.org/downloads/)

```bash
pip install -r requirements.txt
```

### 3. Set up your environment

```bash
copy .env.example config\.env
```

Edit `config/.env` and fill in:
- `GEMINI_API_KEY` — get one free at [Google AI Studio](https://aistudio.google.com/apikey)
- `MOODLE_TOKEN` — leave blank, it's auto-filled after your first login

### 4. (Optional) Gmail API setup

To use the Gmail summarizer, you need a `credentials.json` from Google Cloud Console:
1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a project → Enable **Gmail API**
3. Create **OAuth 2.0 credentials** (Desktop app)
4. Download `credentials.json` → place it in `config/`

### 5. Launch

```bash
python src/gui.py
```

Or double-click `scripts/run_app.vbs` for a silent launch (Windows).

---

## 🤝 Contributing

1. Fork the repo
2. Create your feature branch (`git checkout -b feature/cool-thing`)
3. Commit your changes (`git commit -m 'Add cool thing'`)
4. Push to the branch (`git push origin feature/cool-thing`)
5. Open a Pull Request

---

## 📝 License

MIT — free to use, modify, and share.

---

Built for BIU students.
