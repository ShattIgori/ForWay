"""Пакетная съёмка скриншотов платформы ForWay через headless Edge."""
import subprocess
import urllib.parse
from pathlib import Path

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
BASE = "http://127.0.0.1:8000"
OUT = Path(__file__).resolve().parents[1] / "docs" / "screenshots"
OUT.mkdir(parents=True, exist_ok=True)
PROFILE = r"C:\fw-shot-profile"

EMAIL = "alexey.volkov@example.com"
PASSWORD = "pass1234"


def helper_url(to, click=None, delay=1500):
    q = {"email": EMAIL, "password": PASSWORD, "to": to, "delay": str(delay)}
    if click:
        q["click"] = click
    return f"{BASE}/shot.html?{urllib.parse.urlencode(q)}"


SHOTS = [
    ("01-landing", f"{BASE}/", 2700),
    ("02-login", f"{BASE}/login", 940),
    ("03-register", f"{BASE}/register", 1100),
    ("04-dashboard", helper_url("/dashboard"), 1700),
    ("05-communities", helper_url("/communities"), 1700),
    ("06-community", helper_url("/communities/it-bayt"), 1700),
    ("07-members", helper_url("/communities/it-bayt", "Участники"), 2200),
    ("08-chat", helper_url("/communities/it-bayt", "Чат"), 2400),
    ("09-ideas", helper_url("/communities/it-bayt", "Идеи"), 2200),
    ("10-events", helper_url("/communities/it-bayt", "События"), 2000),
    ("11-analytics", helper_url("/communities/it-bayt", "Аналитика"), 2200),
    ("12-activity", helper_url("/communities/it-bayt", "Активность"), 2200),
    ("13-export", helper_url("/communities/it-bayt", "Экспорт"), 1800),
    ("14-kanban", helper_url("/projects/2"), 2200),
    ("15-task-modal", helper_url("/projects/2", "чек-лист", delay=2500), 2200),
    ("16-profile", helper_url("/profile"), 1800),
    ("17-api-docs", f"{BASE}/docs", 1800),
]

for name, url, height in SHOTS:
    png = OUT / f"{name}.png"
    args = [
        EDGE, "--headless=new", "--disable-gpu", "--hide-scrollbars",
        f"--user-data-dir={PROFILE}",
        f"--window-size=1440,{height}",
        "--virtual-time-budget=20000",
        f"--screenshot={png}",
        url,
    ]
    r = subprocess.run(args, capture_output=True, text=True, timeout=120)
    ok = png.exists() and png.stat().st_size > 15000
    print(f"{'OK ' if ok else 'FAIL'} {name}: {png.stat().st_size if png.exists() else 0} bytes")
