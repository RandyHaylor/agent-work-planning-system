"""Phone check of the live maze demo (user requirement: "playable poc demo on mobile via GitHub pages").
Opens the URL in headless Chrome at a phone viewport with touch, records console errors, checks a canvas renders,
taps the on-screen turn, tilt and walk buttons and compares screenshots before/after each tap (the view must
change). Saves screenshots next to OUT.
Usage: uv run --with playwright python -I scripts/live_maze_phone_check.py URL OUT_DIR"""
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

url, out = sys.argv[1], Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
result = {"url": url, "console_errors": [], "checks": {}}

with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome", headless=True, args=["--use-angle=swiftshader",
                                                                        "--enable-unsafe-swiftshader"])
    context = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True,
                                  has_touch=True)
    page = context.new_page()
    page.on("console", lambda m: result["console_errors"].append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: result["console_errors"].append(str(e)))
    result["failed_requests"] = []
    page.on("response", lambda r: result["failed_requests"].append(f"{r.status} {r.url}") if r.status >= 400 else None)
    page.goto(url, wait_until="networkidle")
    page.wait_for_timeout(3000)
    result["checks"]["canvas_present"] = page.locator("#scene canvas").count() == 1
    shot = lambda name: page.screenshot(path=str(out / f"{name}.png"))
    before = shot("phone-start")
    for label in ("Turn left", "Arrow up", "Turn right", "Arrow down"):
        button = page.get_by_label(label)
        if button.count() == 0:
            result["checks"][f"tap {label}"] = "button missing"
            continue
        button.tap()
        page.wait_for_timeout(1200)
        after = shot(f"phone-after-{label.lower().replace(' ', '-')}")
        result["checks"][f"tap {label} changes the view"] = after != before
        before = after
    # Walls block walking, so try each of the four facings until one walk moves the view.
    walked = False
    for attempt in range(4):
        page.get_by_label("Walk forward").tap()
        page.wait_for_timeout(1200)
        after = shot(f"phone-walk-{attempt}")
        if after != before:
            walked = True
            break
        page.get_by_label("Turn right").tap()
        page.wait_for_timeout(1200)
        before = shot(f"phone-turned-{attempt}")
    result["checks"]["tap Walk forward moves the view (some facing)"] = walked
    browser.close()

blocking_errors = [e for e in result["console_errors"] if "404" not in e] + \
    [f for f in result["failed_requests"] if not f.endswith("/favicon.ico")]
result["passed"] = (not blocking_errors and result["checks"].get("canvas_present") is True
                    and all(v is True for k, v in result["checks"].items() if k.startswith("tap")))
print(json.dumps(result, indent=2))
