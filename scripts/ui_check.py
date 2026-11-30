"""Exercise the running workstation UI using only synthetic accounts and the simulator."""

import json
import os
import secrets
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
from app.domain import docx_bytes

ROOT = Path(__file__).resolve().parents[1]
BASE = os.getenv("UI_TEST_URL", "http://127.0.0.1:8787")
if not BASE.startswith("http://127.0.0.1:"):
    raise RuntimeError("Use a loopback test deployment.")
OUT = ROOT / "evidence"
OUT.mkdir(exist_ok=True)
edge = "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"
options = (
    {"executable_path": os.getenv("BROWSER_EXECUTABLE", edge)}
    if os.getenv("BROWSER_EXECUTABLE") or Path(edge).exists()
    else {}
)


def visit(page, name):
    if page.get_by_role("button", name="Open navigation").is_visible():
        page.get_by_role("button", name="Open navigation").click()
    page.get_by_role("navigation").get_by_role("link", name=name, exact=True).click()
    expect(page.get_by_role("heading", name=name, level=1)).to_be_visible()


def shot(p, name):
    p.screenshot(path=OUT / (name + ".png"), animations="disabled")


def check():
    axe_file = ROOT / "web/node_modules/axe-core/axe.min.js"
    with sync_playwright() as pw:
        browser = pw.chromium.launch(**options)
        p = browser.new_page(
            viewport={"width": 1440, "height": 1000}, device_scale_factor=1
        )
        p.set_default_timeout(15000)
        p.goto(BASE)
        p.get_by_role("button", name="Explore demo").click()
        expect(p.get_by_role("heading", name="Dashboard", exact=True)).to_be_visible()
        shot(p, "dashboard")
        pages = [
            "Discover Jobs",
            "Recommended Matches",
            "Application Queue",
            "Application History",
            "Résumé Manager",
            "Candidate Profile",
            "Answer Library",
            "Browser Sessions",
            "Interview Tracker",
            "Analytics",
            "Notifications",
            "Settings",
            "System Health",
        ]
        audits = {}

        def audit(name):
            p.add_script_tag(path=str(axe_file))
            audits[name] = p.evaluate(
                """async()=> (await axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21aa','wcag22aa']}})).violations.map(x=>({id:x.id,impact:x.impact,nodes:x.nodes.map(n=>n.target)}))"""
            )

        audit("Dashboard")
        for name in pages:
            visit(p, name)
            audit(name)
            shot(p, name.lower().replace("é", "e").replace(" ", "-"))
            if name == "Settings":
                apk = p.get_by_role("link", name="Download Android APK")
                with p.expect_download() as result:
                    apk.click()
                download = result.value
                assert download.suggested_filename == "AutoApply.apk"
                assert (
                    download.path().read_bytes()
                    == (ROOT / "web/public/downloads/AutoApply.apk").read_bytes()
                )
        visit(p, "Dashboard")
        p.get_by_role("button", name="Use dark mode").click()
        shot(p, "dark-dashboard")
        audit("Dark dashboard")
        p.set_viewport_size({"width": 390, "height": 844})
        assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
        shot(p, "mobile-dashboard")
        visit(p, "Discover Jobs")
        assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
        for name in pages:
            visit(p, name)
            assert p.evaluate("document.documentElement.scrollWidth<=innerWidth"), name
        p.keyboard.press("Tab")
        (OUT / "accessibility.json").write_text(json.dumps(audits, indent=2))
        p.close()

        p = browser.new_page(viewport={"width": 1366, "height": 900})
        p.set_default_timeout(20000)
        p.goto(BASE)
        p.get_by_role("button", name="Create an account").click()
        email = "qa-" + secrets.token_hex(4) + "@example.invalid"
        password = secrets.token_urlsafe(22)
        p.get_by_label("Email address").fill(email)
        p.get_by_label("Password", exact=True).fill(password)
        p.get_by_role("button", name="Create account", exact=True).click()
        visit(p, "Candidate Profile")
        p.get_by_label("Name", exact=True).fill("Morgan Example")
        p.get_by_label("Email", exact=True).fill("morgan@example.invalid")
        p.get_by_label("I verified these details").check()
        p.get_by_role("button", name="Save changes").click()
        expect(p.get_by_text("Profile saved", exact=True)).to_be_visible()
        p.get_by_role("button", name="Add About me").click()
        p.get_by_label("About me", exact=True).fill("I design accessible interfaces.")
        p.get_by_label("Use this exact text").check()
        p.get_by_role("button", name="Import background").click()
        expect(
            p.get_by_role("cell", name="I design accessible interfaces.", exact=True)
        ).to_be_visible()
        visit(p, "Answer Library")
        expect(p.get_by_text("Tell us about yourself", exact=True)).to_be_visible()
        visit(p, "Résumé Manager")
        p.locator("input[type=file]").set_input_files(
            {
                "name": "Morgan-Example.docx",
                "mimeType": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                "buffer": docx_bytes("Morgan Example", ["Skills: Python, SQL"]),
            }
        )
        p.get_by_role("button", name="Upload and extract").click()
        expect(p.get_by_text("Morgan-Example.docx", exact=True).first).to_be_visible()
        visit(p, "Candidate Profile")
        p.get_by_role("row").filter(
            has=p.get_by_role("cell", name="Python", exact=True)
        ).get_by_role("button", name="Edit").click()
        p.get_by_label("I verified this fact").check()
        p.get_by_role("dialog").get_by_role("button", name="Save changes").click()
        expect(p.get_by_role("dialog")).to_have_count(0)
        visit(p, "Discover Jobs")
        p.get_by_role("button", name="Preferences", exact=True).click()
        p.get_by_label("Describe the job you want").fill(
            "Find remote application developer positions paying at least $85,000"
        )
        p.get_by_role("button", name="Interpret preferences").click()
        expect(p.get_by_label("Salary min", exact=True)).to_have_value("85000")
        p.get_by_role("button", name="Apply preferences").click()
        expect(p.get_by_role("dialog")).to_have_count(0)
        for _ in range(2):
            p.get_by_role("button", name="Import jobs", exact=True).click()
            p.get_by_label("Import method").select_option("fixtures")
            p.get_by_role("dialog").get_by_role("button", name="Import jobs").click()
            expect(p.get_by_role("dialog")).to_have_count(0)
        expect(p.get_by_text("6 roles", exact=True)).to_be_visible()
        visit(p, "Recommended Matches")
        p.get_by_role("button").filter(
            has=p.get_by_role("heading", name="Application Developer", exact=True)
        ).click()
        p.get_by_role("button", name="Prepare application").click()
        expect(
            p.get_by_role("heading", name="Application Queue", level=1)
        ).to_be_visible()
        visit(p, "Discover Jobs")
        p.get_by_role("button", name="Import jobs", exact=True).click()
        p.get_by_label("Import method").select_option("links")
        example_link = "https://phone-workflow.example.invalid/jobs/17"
        p.get_by_label("Public job links, one per line").fill(example_link)
        p.get_by_role("dialog").get_by_role("button", name="Import jobs").click()
        expect(p.get_by_role("dialog")).to_have_count(0)
        expect(p.get_by_role("link", name=example_link)).to_be_visible()
        # A different browser context signs in on a phone after the initiating window closes.
        p.close()
        p = browser.new_page(
            viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True
        )
        p.set_default_timeout(30000)
        p.goto(BASE + "/#notifications")
        p.get_by_label("Email address").fill(email)
        p.get_by_label("Password", exact=True).fill(password)
        p.get_by_role("button", name="Sign in", exact=True).click()
        desktop = browser.new_page(viewport={"width": 1366, "height": 900})
        desktop.goto(BASE)
        desktop.get_by_label("Email address").fill(email)
        desktop.get_by_label("Password", exact=True).fill(password)
        desktop.get_by_role("button", name="Sign in", exact=True).click()
        confirmed = desktop.locator(".metrics button", has_text="Confirmed").locator(
            "strong"
        )
        expect(confirmed).to_have_text("00")
        p.get_by_role("button", name="Review", exact=True).click()
        p.get_by_label("Your response").fill("Weekday afternoons")
        shot(p, "mobile-review-question")
        p.get_by_role("button", name="Save answer and resume").click()
        expect(
            p.get_by_role("button", name="Approve simulated submission")
        ).to_be_visible(timeout=35000)
        shot(p, "mobile-approval")
        p.get_by_role("button", name="Approve simulated submission").click()
        expect(p.get_by_text("Verified receipt ·", exact=False)).to_be_visible(
            timeout=35000
        )
        p.get_by_role("button", name="Close dialog").click()
        visit(p, "Application History")
        expect(p.get_by_role("cell", name="Submitted", exact=True)).to_be_visible()
        shot(p, "mobile-history")
        visit(p, "Notifications")
        p.get_by_role("button", name="View confirmation", exact=True).click()
        p.get_by_text("Confirmation screenshot", exact=True).click()
        proof = p.get_by_alt_text("Verified simulator confirmation page")
        expect(proof).to_be_visible()
        assert proof.evaluate("img=>img.decode().then(()=>img.naturalWidth>0)")
        shot(p, "mobile-confirmation")
        p.get_by_role("button", name="Close dialog").click()
        visit(p, "Analytics")
        expect(
            p.get_by_text("Submitted", exact=True)
            .locator("..")
            .get_by_text("1", exact=True)
        ).to_be_visible()
        shot(p, "mobile-analytics-recorded")
        visit(p, "Dashboard")
        expect(confirmed).to_have_text("01", timeout=15000)
        expect(
            p.locator(".metrics button", has_text="Confirmed").locator("strong")
        ).to_have_text("01")
        assert (
            desktop.locator(".metrics button").all_inner_texts()
            == p.locator(".metrics button").all_inner_texts()
        )
        visit(desktop, "Application History")
        expect(desktop.get_by_role("cell", name="Submitted", exact=True)).to_have_count(
            1
        )
        desktop.close()
        visit(p, "Discover Jobs")
        pending = p.get_by_role("row").filter(
            has=p.get_by_role("link", name=example_link)
        )
        expect(pending.get_by_role("button", name="Enter details")).to_be_visible(
            timeout=95000
        )
        pending.get_by_role("button", name="Enter details").click()
        dialog = p.get_by_role("dialog")
        dialog.get_by_label("Title", exact=True).fill("Research Developer")
        dialog.get_by_label("Employer", exact=True).fill("Example Studio")
        dialog.get_by_role("button", name="Import jobs").click()
        expect(pending.get_by_role("cell", name="Imported", exact=True)).to_be_visible()
        browser.close()
    print(
        "PASS: APK download, independent phone sign-in, approval, matching desktop and mobile counters, receipt, history, analytics and pasted links. All 14 pages and mobile layouts checked."
    )
    print("Accessibility rules with violations:", sum(len(v) for v in audits.values()))
    if any(audits.values()):
        raise SystemExit(2)


if __name__ == "__main__":
    check()
