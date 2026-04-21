#!/usr/bin/env python
# coding: utf-8

# In[4]:





# In[ ]:


import json
import os
import time
from typing import List, Dict, Set

import requests
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC


URL = "https://brucepower.wd3.myworkdayjobs.com/BrucePower"

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
CHAT_ID = os.getenv("CHAT_ID", "").strip()

DATA_DIR = os.getenv("DATA_DIR", "/data")
STATE_FILE = os.path.join(DATA_DIR, "brucepower_seen_jobs.json")

SEND_NO_TODAY = os.getenv("SEND_NO_TODAY", "true").lower() == "true"
SEED_ON_FIRST_RUN = os.getenv("SEED_ON_FIRST_RUN", "true").lower() == "true"
SEED_COUNT = int(os.getenv("SEED_COUNT", "15"))

CHROME_BIN = os.getenv("CHROME_BIN", "/usr/bin/chromium")
CHROMEDRIVER_PATH = os.getenv("CHROMEDRIVER_PATH", "/usr/bin/chromedriver")


def ensure_data_dir() -> None:
    os.makedirs(DATA_DIR, exist_ok=True)


def load_seen_jobs() -> Set[str]:
    if not os.path.exists(STATE_FILE):
        return set()

    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return set(data.get("seen_job_ids", []))
    except Exception as e:
        print(f"Could not read state file: {e}")
        return set()


def save_seen_jobs(job_ids: Set[str]) -> None:
    ensure_data_dir()
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump({"seen_job_ids": sorted(job_ids)}, f, indent=2)


def send_telegram_message(text: str) -> None:
    if not BOT_TOKEN:
        raise ValueError("BOT_TOKEN is missing")
    if not CHAT_ID:
        raise ValueError("CHAT_ID is missing")

    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": CHAT_ID,
        "text": text,
        "disable_web_page_preview": True,
    }
    resp = requests.post(url, data=payload, timeout=30)
    resp.raise_for_status()


def build_driver() -> webdriver.Chrome:
    chrome_options = Options()
    chrome_options.binary_location = CHROME_BIN
    chrome_options.add_argument("--headless=new")
    chrome_options.add_argument("--window-size=1400,2200")
    chrome_options.add_argument("--disable-blink-features=AutomationControlled")
    chrome_options.add_argument("--no-sandbox")
    chrome_options.add_argument("--disable-dev-shm-usage")

    service = Service(CHROMEDRIVER_PATH)
    return webdriver.Chrome(service=service, options=chrome_options)


def normalize_job_id(title: str, url: str) -> str:
    return f"{title.strip()}|{url.strip()}"


def scrape_jobs() -> List[Dict[str, str]]:
    driver = build_driver()
    jobs = []

    try:
        driver.get(URL)

        wait = WebDriverWait(driver, 30)

        wait.until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, 'section[data-automation-id="jobResults"]')
            )
        )

        wait.until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, 'a[data-automation-id="jobTitle"]')
            )
        )

        time.sleep(2)

        job_links = driver.find_elements(By.CSS_SELECTOR, 'a[data-automation-id="jobTitle"]')

        for link in job_links:
            title = link.text.strip()
            href = link.get_attribute("href")

            if not title or not href:
                continue

            job_id = normalize_job_id(title, href)

            jobs.append({
                "job_id": job_id,
                "title": title,
                "url": href
            })

        deduped = []
        seen = set()

        for job in jobs:
            if job["job_id"] in seen:
                continue
            seen.add(job["job_id"])
            deduped.append(job)

        return deduped

    finally:
        driver.quit()


def first_run_seed(jobs: List[Dict[str, str]], keep_count: int) -> None:
    existing = load_seen_jobs()
    if existing:
        return

    seed_ids = {job["job_id"] for job in jobs[:keep_count]}
    save_seen_jobs(seed_ids)
    print(f"First run complete. Seeded {len(seed_ids)} jobs.")


def find_new_jobs(jobs: List[Dict[str, str]]) -> List[Dict[str, str]]:
    seen = load_seen_jobs()
    return [job for job in jobs if job["job_id"] not in seen]


def update_seen_with_current(jobs: List[Dict[str, str]], max_keep: int = 200) -> None:
    current_ids = [job["job_id"] for job in jobs]
    old_ids = list(load_seen_jobs())

    merged = []
    for job_id in current_ids + old_ids:
        if job_id not in merged:
            merged.append(job_id)

    save_seen_jobs(set(merged[:max_keep]))


def build_new_jobs_message(new_jobs: List[Dict[str, str]]) -> str:
    lines = ["New Bruce Power jobs found:", ""]
    for job in new_jobs:
        lines.append(job["title"])
        lines.append(job["url"])
        lines.append("")
    return "\n".join(lines).strip()


def main() -> None:
    ensure_data_dir()

    print("Checking Bruce Power jobs...")

    jobs = scrape_jobs()
    print(f"Found {len(jobs)} jobs.")

    if not jobs:
        send_telegram_message("no today")
        return

    first_run = not os.path.exists(STATE_FILE)

    if first_run and SEED_ON_FIRST_RUN:
        first_run_seed(jobs, keep_count=SEED_COUNT)
        send_telegram_message("no today")
        return

    new_jobs = find_new_jobs(jobs)

    if new_jobs:
        message = build_new_jobs_message(new_jobs)
        send_telegram_message(message)
        print(f"Sent {len(new_jobs)} new job(s) to Telegram.")
    else:
        if SEND_NO_TODAY:
            send_telegram_message("no today")
        print("No new jobs found.")

    update_seen_with_current(jobs)


if __name__ == "__main__":
    main()


# In[ ]:





# In[ ]:




