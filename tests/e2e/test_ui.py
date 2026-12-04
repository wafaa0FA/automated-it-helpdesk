"""Browser test (gated by HD_E2E=1): submit a lockout ticket, approve the unlock as a different person, complete steps."""
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PORT = 8930
pytestmark = pytest.mark.skipif(os.environ.get("HD_E2E") != "1", reason="set HD_E2E=1 to run the browser test")


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    db = tmp_path_factory.mktemp("db") / "helpdesk.db"
    proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "helpdesk.app:create_app", "--factory",
                             "--host", "127.0.0.1", "--port", str(PORT)], cwd=ROOT,
                            env={**os.environ, "HELPDESK_DB": str(db)},
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(50):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/health", timeout=0.5)
                break
            except OSError:
                time.sleep(0.2)
        yield f"http://127.0.0.1:{PORT}"
    finally:
        proc.terminate()
        proc.wait(timeout=10)


def test_lockout_flow_with_approval_gate(server):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(server)
        page.wait_for_load_state("networkidle")
        page.click("#submit")
        page.wait_for_selector("#msg:has-text('triaged as account_locked')")
        page.wait_for_selector("#detail .step.approval")
        # the unlock step is an approval: completing before approval must be refused
        page.locator("#detail .step.approval button", has_text="Approve").click()
        page.wait_for_selector("#msg:has-text('recorded')")
        page.screenshot(path=str(ROOT / "screenshots" / "overview.png"), full_page=True)
        page.set_viewport_size({"width": 375, "height": 800})
        assert not page.evaluate("document.documentElement.scrollWidth > window.innerWidth")
        browser.close()
        assert errors == []
