"""
Headless Playwright keep-alive ping for Streamlit Community Cloud.

Opens the live Streamlit app URL in Chromium so the WebSocket session hydrates
and resets Community Cloud's inactivity timer. If the app is already asleep,
clicks "Yes, get this app back up!" and waits for recovery.

Usage:
    STREAMLIT_APP_URL=https://your-app.streamlit.app python scripts/keep_alive.py
"""

import os
import sys
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError


WAKE_BUTTON_SELECTORS = [
    'button:has-text("Yes, get this app back up")',
    'button:has-text("get this app back up")',
]
APP_READY_SELECTOR = '[data-testid="stAppViewContainer"], [data-testid="stApp"]'


def wake_and_ping(url: str) -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        page = context.new_page()

        print(f"Opening {url} ...")
        page.goto(url, wait_until="domcontentloaded", timeout=60_000)

        # Give Streamlit / Community Cloud wrapper a moment to render either the app or the sleep screen
        page.wait_for_timeout(5_000)

        woke_from_sleep = False
        for selector in WAKE_BUTTON_SELECTORS:
            btn = page.locator(selector).first
            try:
                if btn.is_visible(timeout=2_000):
                    print("App was asleep — clicking wake button...")
                    btn.click()
                    woke_from_sleep = True
                    break
            except PlaywrightTimeoutError:
                continue

        wait_ms = 120_000 if woke_from_sleep else 45_000
        try:
            page.wait_for_selector(APP_READY_SELECTOR, timeout=wait_ms)
            print("Streamlit app container loaded successfully.")
        except PlaywrightTimeoutError:
            title = page.title()
            raise RuntimeError(f"Timed out waiting for Streamlit app to render (page title: {title!r}).")

        # Keep WebSocket session open briefly so inactivity timer resets
        page.wait_for_timeout(5_000)
        browser.close()
        print("Keep-alive ping complete.")


def main() -> int:
    url = os.environ.get("STREAMLIT_APP_URL", "").strip()
    if not url:
        print(
            "ERROR: STREAMLIT_APP_URL is not set. "
            "Add it under GitHub Repository Settings -> Secrets and variables -> Actions -> Variables.",
            file=sys.stderr,
        )
        return 1

    wake_and_ping(url)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
