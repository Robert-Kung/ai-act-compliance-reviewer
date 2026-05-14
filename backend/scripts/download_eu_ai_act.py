#!/usr/bin/env python3
"""Download the EU AI Act (Regulation 2024/1689) from EUR-Lex.

EUR-Lex has WAF/JS challenge protection, so this script uses
Selenium/Playwright if available, or instructs the user to download manually.

Usage:
    python download_eu_ai_act.py

Output:
    backend/data/eu_ai_act/eu_ai_act_2024_1689.html
"""

import os
import sys
from pathlib import Path

OUTPUT_DIR = Path(__file__).parent.parent / "data" / "eu_ai_act"
OUTPUT_FILE = OUTPUT_DIR / "eu_ai_act_2024_1689.html"
URL = "https://eur-lex.europa.eu/eli/reg/2024/1689/oj/eng"


def download_with_playwright():
    """Attempt download using Playwright (headless browser)."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return False

    print("Using Playwright to download EU AI Act...")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto(URL, wait_until="networkidle", timeout=60000)
        content = page.content()
        browser.close()

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_FILE.write_text(content, encoding="utf-8")
    print(f"Downloaded to {OUTPUT_FILE} ({len(content)} bytes)")
    return True


def main():
    if OUTPUT_FILE.exists() and OUTPUT_FILE.stat().st_size > 10000:
        print(f"EU AI Act already downloaded: {OUTPUT_FILE} ({OUTPUT_FILE.stat().st_size} bytes)")
        return

    if download_with_playwright():
        return

    # Fallback: instruct user
    print(f"""
EUR-Lex requires JavaScript execution to serve the document.

Please download manually:
1. Open in browser: {URL}
2. Save page as HTML to: {OUTPUT_FILE}

Or install Playwright:
    pip install playwright && playwright install chromium
    python {__file__}
""")
    sys.exit(1)


if __name__ == "__main__":
    main()
