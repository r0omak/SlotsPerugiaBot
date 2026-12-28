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
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime

from playwright.sync_api import sync_playwright

URL = os.environ.get("TEST_URL") or ("https://calendar.google.com/calendar/u/0/appointments/schedules/"
       "AcZssZ0wPD87IOKi86QcACg7h5trijkU1oxi6eFayrVSkBP2lI6ke0tzc6AMGdZBfd1PtknWNJMnbGuw")

MONTHS_AHEAD = 2  # скільки разів гортати календар вперед
TIME_RE = re.compile(r"^\s*\d{1,2}:\d{2}\s*([ap]\.?m\.?)?\s*$", re.I)


def notify(text):
    data = urllib.parse.urlencode(
        {"chat_id": os.environ["TG_CHAT"], "text": text + "\n" + URL}
    ).encode()
    urllib.request.urlopen(
        f"https://api.telegram.org/bot{os.environ['TG_TOKEN']}/sendMessage",
        data=data, timeout=20)


def find_slots(page):
    page.goto(URL, wait_until="networkidle", timeout=60000)
    page.wait_for_timeout(4000)

    jump = page.get_by_role("button", name=re.compile("next bookable", re.I))
    if jump.count():
        jump.first.click()
        page.wait_for_timeout(3000)

    for step in range(MONTHS_AHEAD + 1):
        buttons = page.get_by_role("button").filter(has_text=TIME_RE)
        if buttons.count():
            labels = [b.get_attribute("aria-label") or b.inner_text()
                      for b in buttons.all()]
            return labels
        nxt = page.get_by_role("button", name=re.compile("next (month|week)", re.I))
        if step == MONTHS_AHEAD or not nxt.count() or not nxt.first.is_enabled():
            break
        nxt.first.click()
        page.wait_for_timeout(3000)

    page.screenshot(path="last_check.png", full_page=True)
    return []


def check_once():
    if os.environ.get("MANUAL") == "workflow_dispatch":
        notify("✅ Зв'язок з Telegram працює")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        slots = find_slots(browser.new_page(locale="en-US"))
        print("знайдено:", len(slots), slots[:5])
        if slots:
            notify("Є вільний час:\n" + "\n".join(slots[:8]))


def main():
    notify("Моніторинг запущено")
    last, errors = [], 0
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        while True:
            page = browser.new_page(locale="en-US")
            try:
                slots = find_slots(page)
                errors = 0
                print(datetime.now(), f"знайдено: {len(slots)}", slots[:5])
                if slots and slots != last:
                    notify("Є вільний час:\n" + "\n".join(slots[:8]))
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
