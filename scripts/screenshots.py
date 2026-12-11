"""Take the README and Compare-page screenshots with Playwright (a dev tool, not needed to run the app).

    pip install playwright && python -m playwright install chromium
    python -m scripts.screenshots

The script starts the engineered app (port 8765) and the AI slop app (port 8766, local only),
logs in with the sample accounts and saves PNGs to docs/screenshots/ and trainer/static/compare/.
"""

import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOTS = os.path.join(BASE_DIR, "docs", "screenshots")
COMPARE = os.path.join(BASE_DIR, "trainer", "static", "compare")
APP_PORT = 8765
SLOP_PORT = 8766
DESKTOP = {"width": 1280, "height": 800}
PHONE = {"width": 390, "height": 844}


def wait_for(url, seconds=60):
    deadline = time.time() + seconds
    while time.time() < deadline:
        try:
            urllib.request.urlopen(url, timeout=2)
            return
        except OSError:
            time.sleep(0.5)
    raise RuntimeError(f"{url} did not start")


def start_servers(folder):
    env = dict(os.environ)
    env.update(
        {
            "TYPETRACK_DATABASE": os.path.join(folder, "shots.sqlite"),
            "TYPETRACK_PIPELINE_OUTPUT": os.path.join(folder, "processed"),
            "TYPETRACK_SEED_SAMPLE": "1",
            "TYPETRACK_PUBLIC_URL": env.get("TYPETRACK_PUBLIC_URL", "https://typetrack.onrender.com"),
        }
    )
    app = subprocess.Popen(
        [sys.executable, "-m", "waitress", f"--listen=127.0.0.1:{APP_PORT}", "app:app"],
        cwd=BASE_DIR, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    slop = subprocess.Popen(
        [sys.executable, "-m", "flask", "--app", "app", "run", "--port", str(SLOP_PORT)],
        cwd=os.path.join(BASE_DIR, "ai-slop"), env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    wait_for(f"http://127.0.0.1:{APP_PORT}/")
    wait_for(f"http://127.0.0.1:{SLOP_PORT}/")
    return app, slop


def login(page, username, password):
    page.goto(f"http://127.0.0.1:{APP_PORT}/auth/login")
    page.fill("#username", username)
    page.fill("input[name=password]", password)
    page.click("form button[type=submit]")
    page.wait_for_load_state("networkidle")


def shot(page, path, url=None, full_page=False):
    if url:
        page.goto(f"http://127.0.0.1:{APP_PORT}{url}")
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(400)
    page.screenshot(path=path, full_page=full_page)


def type_some(page, count=None, mistakes=(7, 19, 33), delay=25):
    target = page.locator("#target-sr").text_content() or ""
    typed = []
    for index, char in enumerate(target if count is None else target[:count]):
        typed.append("x" if index in mistakes and char.isalpha() else char)
    page.click("#typing-input")
    page.keyboard.type("".join(typed), delay=delay)


def main():
    from playwright.sync_api import sync_playwright

    os.makedirs(SHOTS, exist_ok=True)
    os.makedirs(COMPARE, exist_ok=True)
    folder = tempfile.mkdtemp()
    app, slop = start_servers(folder)
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()

            for name, viewport in (("desktop", DESKTOP), ("phone", PHONE)):
                page = browser.new_page(viewport=viewport, device_scale_factor=1)
                page.goto(f"http://127.0.0.1:{SLOP_PORT}/")
                page.wait_for_timeout(500)
                page.screenshot(path=os.path.join(COMPARE, f"before-{name}.png"))
                login(page, "alice", "student123")
                page.goto(f"http://127.0.0.1:{APP_PORT}/test/start?level=beginner&duration=60")
                type_some(page, count=45 if name == "phone" else 70, delay=140)
                page.screenshot(path=os.path.join(COMPARE, f"after-{name}.png"))
                page.close()

            page = browser.new_page(viewport=DESKTOP)
            shot(page, os.path.join(SHOTS, "home.png"), "/")
            login(page, "alice", "student123")
            shot(page, os.path.join(SHOTS, "dashboard.png"), "/dashboard")
            shot(page, os.path.join(SHOTS, "practice.png"), "/practice")
            page.goto(f"http://127.0.0.1:{APP_PORT}/practice/1")
            type_some(page, mistakes=(5, 41, 77, 120, 180), delay=120)
            page.wait_for_url("**/result*/**", timeout=60000)
            shot(page, os.path.join(SHOTS, "result.png"), full_page=True)
            shot(page, os.path.join(SHOTS, "history.png"), "/history")
            shot(page, os.path.join(SHOTS, "leaderboard.png"), "/leaderboard")
            page.goto(f"http://127.0.0.1:{APP_PORT}/race")
            page.click("form[action$='/race/ai'] button[type=submit]")
            page.wait_for_load_state("networkidle")
            shot(page, os.path.join(SHOTS, "race.png"))
            page.close()

            page = browser.new_page(viewport=DESKTOP)
            login(page, "teacher", "teacher123")
            shot(page, os.path.join(SHOTS, "instructor-class.png"), "/instructor/")
            shot(page, os.path.join(SHOTS, "pipeline.png"), "/pipeline", full_page=True)
            shot(page, os.path.join(SHOTS, "architecture.png"), "/architecture")
            page.close()

            dark = browser.new_page(viewport=DESKTOP, color_scheme="dark")
            shot(dark, os.path.join(SHOTS, "architecture-dark.png"), "/architecture")
            dark.close()
            phone = browser.new_page(viewport=PHONE)
            shot(phone, os.path.join(SHOTS, "architecture-phone.png"), "/architecture")
            phone.close()
            browser.close()
    finally:
        app.terminate()
        slop.terminate()
        shutil.rmtree(folder, ignore_errors=True)

    for name in ("before-desktop", "before-phone", "after-desktop", "after-phone"):
        shutil.copy(os.path.join(COMPARE, f"{name}.png"), os.path.join(SHOTS, f"compare-{name}.png"))
    print(f"Saved screenshots to {SHOTS} and {COMPARE}")


if __name__ == "__main__":
    main()
