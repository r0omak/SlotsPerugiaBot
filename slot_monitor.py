"""Перевіряє сторінку запису Google Calendar і пише в Telegram, коли є вільний час.

Встановлення:
    pip install playwright
    python -m playwright install chromium
Запуск:
    python slot_monitor.py
"""
import os
import random
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime

from playwright.sync_api import sync_playwright

URL = os.environ.get("TEST_URL") or ("https://calendar.google.com/calendar/u/0/appointments/schedules/"
       "AcZssZ0wPD87IOKi86QcACg7h5trijkU1oxi6eFayrVSkBP2lI6ke0tzc6AMGdZBfd1PtknWNJMnbGuw")

MAX_STEPS = 30  # скільки разів гортати календар вперед
TIME_RE = re.compile(r"^\s*\d{1,2}:\d{2}\s*([ap]\.?m\.?)?\s*$", re.I)


def notify(text):
    data = urllib.parse.urlencode(
        {"chat_id": os.environ["TG_CHAT"], "text": text + "\n" + URL}
    ).encode()
    urllib.request.urlopen(
        f"https://api.telegram.org/bot{os.environ['TG_TOKEN']}/sendMessage",
        data=data, timeout=20)


def send_photo(path):
    subprocess.run(
        ["curl", "-sS", "--fail", "-F", f"chat_id={os.environ['TG_CHAT']}",
         "-F", f"document=@{path}",
         f"https://api.telegram.org/bot{os.environ['TG_TOKEN']}/sendDocument"],
        check=True, stdout=subprocess.DEVNULL, timeout=60)


def find_slots(page):
    page.goto(URL, wait_until="networkidle", timeout=60000)
    page.wait_for_timeout(4000)

    for step in range(MAX_STEPS):
        buttons = page.get_by_role("button").filter(has_text=TIME_RE)
        if buttons.count():
            page.screenshot(path="last_check.png", full_page=True)
            return [x.get_attribute("aria-label") or x.inner_text()
                    for x in buttons.all()]
        jump = page.get_by_role("button", name=re.compile("next bookable", re.I))
        nxt = page.get_by_role("button", name=re.compile("next (month|week)", re.I))
        if jump.count():
            jump.first.click()
        elif nxt.count() and nxt.first.is_enabled():
            nxt.first.click()
        else:
            break
        page.wait_for_timeout(3000)

    page.screenshot(path="last_check.png", full_page=True)
    return []


def check_once():
    if os.environ.get("MANUAL") == "workflow_dispatch":
        notify("✅ Зв'язок з Telegram працює")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        slots = find_slots(browser.new_page(locale="en-US", timezone_id="Europe/Rome"))
        print("знайдено:", len(slots), slots[:5])
        if slots:
            notify("Є вільний час:\n" + "\n".join(slots[:8]))
            send_photo("last_check.png")


def main():
    notify("Моніторинг запущено")
    last, errors = [], 0
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        while True:
            page = browser.new_page(locale="en-US", timezone_id="Europe/Rome")
            try:
                slots = find_slots(page)
                errors = 0
                print(datetime.now(), f"знайдено: {len(slots)}", slots[:5])
                if slots and slots != last:
                    notify("Є вільний час:\n" + "\n".join(slots[:8]))
                    send_photo("last_check.png")
                last = slots
            except Exception as e:
                errors += 1
                print(datetime.now(), "помилка:", e)
                if errors == 3:
                    notify("Моніторинг 3 рази поспіль видав помилку, перевір комп'ютер")
            finally:
                page.close()
            time.sleep(random.randint(600, 900))  # 10-15 хв


if __name__ == "__main__":
    check_once() if "--once" in sys.argv else main()
