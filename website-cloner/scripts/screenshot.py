#!/usr/bin/env python3
"""
screenshot.py — render any URL or local file to a full-page PNG.

Used during the QA / visual-diff pass: screenshot your clone (a local
index.html) at the same width as the original capture, then compare the two
PNGs side by side and fix whatever drifted.

Usage:
    python3 screenshot.py <url-or-path> <out.png> [width]

Examples:
    python3 screenshot.py ./clone/index.html clone-desktop.png 1440
    python3 screenshot.py https://example.com orig-mobile.png 390
"""
import sys, os
from playwright.sync_api import sync_playwright


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    target = sys.argv[1]
    out = os.path.abspath(sys.argv[2])
    width = int(sys.argv[3]) if len(sys.argv) > 3 else 1440
    if not target.startswith("http") and not target.startswith("file:"):
        target = "file://" + os.path.abspath(target)

    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_context(viewport={"width": width, "height": 900},
                             device_scale_factor=2).new_page()
        page.goto(target, wait_until="networkidle", timeout=60000)
        page.evaluate("async()=>{for(let y=0;y<document.body.scrollHeight;y+=600){window.scrollTo(0,y);await new Promise(r=>setTimeout(r,30));}window.scrollTo(0,0);}")
        page.wait_for_timeout(600)
        page.screenshot(path=out, full_page=True)
        b.close()
    print(f"✓ {out} @ {width}px")


if __name__ == "__main__":
    main()
