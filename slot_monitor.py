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


def wait_loaded(page):
    """Чекає (до 60 с), поки з'являться години, кнопка або напис "місць немає"."""
    ready = (page.get_by_role("button").filter(has_text=TIME_RE)
             .or_(page.get_by_role("button", name=re.compile("next bookable", re.I)))
             .or_(page.get_by_text(re.compile(r"no (availab|bookable)", re.I))))
    try:
        ready.first.wait_for(timeout=60000)
    except Exception:
        return  # далі find_slots сам повідомить про помилку
    page.wait_for_timeout(2000)


def find_slots(page):
    page.goto(URL, timeout=60000)
    wait_loaded(page)

    for _ in range(3):
        buttons = page.get_by_role("button").filter(has_text=TIME_RE)
        if buttons.count():
            page.screenshot(path="last_check.png", full_page=True)
            return [x.get_attribute("aria-label") or x.inner_text()
                    for x in buttons.all()]
        jump = page.get_by_role("button", name=re.compile("next bookable", re.I))
        if not jump.count():
            break
        jump.first.click()
        page.wait_for_timeout(2000)
        wait_loaded(page)

    page.screenshot(path="last_check.png", full_page=True)
    # без кнопки, годин і напису "немає місць" сторінка не та: це помилка
    if not page.get_by_text(re.compile(r"no (availab|bookable)", re.I)).count():
        raise RuntimeError("Не вдалося розпізнати сторінку, глянь last_check.png")
    return []


def check_once():
    if os.environ.get("MANUAL") == "workflow_dispatch":
        notify("✅ Зв'язок з Telegram працює")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        slots = find_slots(browser.new_page(locale="en-US", timezone_id="Europe/Rome"))
        print("знайдено:", len(slots), slots[:5])
        if slots:
            notify("Є вільний час (якщо в скріні New York, для Італії +6 год):\n" + "\n".join(slots[:8]))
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
                    notify("Є вільний час (якщо в скріні New York, для Італії +6 год):\n" + "\n".join(slots[:8]))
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
