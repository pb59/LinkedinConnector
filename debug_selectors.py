"""Debug script to find LinkedIn's actual UI selectors."""
import os, time
from playwright.sync_api import sync_playwright

PLAYWRIGHT_USER_DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "linkedin_session_data")

with sync_playwright() as p:
    browser = p.chromium.launch_persistent_context(
        user_data_dir=PLAYWRIGHT_USER_DATA,
        headless=False,
        args=["--no-first-run", "--no-default-browser-check", "--disable-extensions", "--disable-notifications"],
    )
    page = browser.pages[0] if browser.pages else browser.new_page()
    page.goto("https://www.linkedin.com/feed/", wait_until="domcontentloaded", timeout=60000)
    time.sleep(8)

    print(f"URL: {page.url}")

    # Look for anything related to creating a post
    print("\n=== Elements with 'post' or 'write' or 'start' text ===")
    els = page.query_selector_all("*")
    for el in els:
        try:
            if not el.is_visible():
                continue
            text = (el.inner_text() or "").strip()
            aria = el.get_attribute("aria-label") or ""
            placeholder = el.get_attribute("placeholder") or ""
            role = el.get_attribute("role") or ""
            tag = el.evaluate("el => el.tagName")
            combined = f"{text} {aria} {placeholder}".lower()
            if any(kw in combined for kw in ["start a post", "create a post", "write", "what do you want", "share"]):
                cls = (el.get_attribute("class") or "")[:60]
                print(f'  TAG={tag} ROLE="{role}" TEXT="{text[:50]}" ARIA="{aria[:50]}" PH="{placeholder[:50]}" CLASS="{cls}"')
        except:
            pass

    # Look for input/textarea elements
    print("\n=== Input/textarea/contenteditable elements ===")
    for sel in ["input", "textarea", "[contenteditable]", "[role='textbox']", "[data-placeholder]"]:
        els = page.query_selector_all(sel)
        for el in els:
            try:
                vis = el.is_visible()
                ph = el.get_attribute("placeholder") or ""
                aria = el.get_attribute("aria-label") or ""
                cls = (el.get_attribute("class") or "")[:60]
                print(f'  SEL="{sel}" VISIBLE={vis} PH="{ph}" ARIA="{aria}" CLASS="{cls}"')
            except:
                pass

    # Look for links that might be the "create post" trigger
    print("\n=== Links with post-related text ===")
    links = page.query_selector_all("a")
    for a in links:
        try:
            if not a.is_visible():
                continue
            href = a.get_attribute("href") or ""
            text = (a.inner_text() or "").strip()[:50]
            if any(kw in f"{href} {text}".lower() for kw in ["post", "share", "create", "write", "compose"]):
                print(f'  HREF="{href}" TEXT="{text}"')
        except:
            pass

    browser.close()
