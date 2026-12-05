"""Real service worker, offline reload/edit/create and reconnect replay."""
import json
import sys
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from playwright.sync_api import expect, sync_playwright
from werkzeug.security import generate_password_hash
from werkzeug.serving import make_server
from cadence import create_app
from cadence.db import migrate, tx


def run():
    with tempfile.TemporaryDirectory(prefix="cadence-offline-") as tmp:
        app = create_app({"DATABASE": str(Path(tmp) / "test.sqlite"), "COOKIE_SECURE": False,
                          "CLOCK": lambda: datetime(2026, 12, 7, 4, tzinfo=timezone.utc)})
        with app.app_context():
            migrate()
            with tx() as db:
                db.execute("INSERT INTO users(id,slot,name,pw_hash,ct) VALUES ('smoke',1,'smoke',?,'2026-12-07')", (generate_password_hash("offline test password", method=app.config["PASSWORD_METHOD"]),))
                db.execute("INSERT INTO settings(uid,ct,ut) VALUES ('smoke','2026-12-07','2026-12-07')")
        server = make_server("127.0.0.1", 0, app, threaded=True)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with sync_playwright() as p:
                browser=p.chromium.launch()
                ctx=browser.new_context(viewport={"width":390,"height":844})
                page=ctx.new_page()
                errors=[]
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.goto("http://127.0.0.1:"+str(server.server_port)+"/login")
                page.get_by_label("Username").fill("smoke")
                page.get_by_label("Password",exact=True).fill("offline test password")
                page.get_by_role("button",name="Sign in",exact=True).click()
                expect(page.locator("#summary")).to_contain_text("No tasks")
                page.get_by_role("button",name="+ Add task",exact=True).click()
                page.locator("#task-form").get_by_label("Title",exact=True).fill("Offline revision")
                page.get_by_role("button",name="Save task",exact=True).click()
                expect(page.locator(".task-title")).to_have_text("Offline revision")
                page.evaluate("async()=>{await navigator.serviceWorker.ready;}")
                page.wait_for_function("!!navigator.serviceWorker.controller")
                manifest=page.evaluate("async()=> (await (await fetch('/manifest.webmanifest')).json())")
                assert [x["sizes"] for x in manifest["icons"]] == ["192x192","512x512"]
                ctx.set_offline(True)
                page.reload()
                expect(page.locator(".task-title")).to_have_text("Offline revision")
                page.locator(".task-title input").check()
                expect(page.locator("#summary")).to_have_text("1 of 1 active tasks complete")
                page.reload()
                expect(page.locator(".task-title input")).to_be_checked()
                page.locator(".task-title input").uncheck()
                expect(page.locator("#summary")).to_have_text("0 of 1 active tasks complete")
                page.locator(".task-actions summary").click()
                page.get_by_role("button",name="Edit",exact=True).click()
                page.locator("#task-form").get_by_label("Title",exact=True).fill("Edited while offline")
                page.get_by_role("button",name="Save task",exact=True).click()
                expect(page.locator(".task-title")).to_have_text("Edited while offline")
                page.get_by_role("button",name="+ Add task",exact=True).click()
                page.locator("#task-form").get_by_label("Title",exact=True).fill("Created while offline")
                page.get_by_role("button",name="Save task",exact=True).click()
                expect(page.locator(".task-title")).to_have_count(2)
                expect(page.locator("#sync-state")).to_contain_text("4 pending")
                page.screenshot(path="output/cadence-offline-mobile.png",full_page=True)
                ctx.set_offline(False)
                expect(page.locator("#sync-state")).to_contain_text("0 pending")
                expect(page.locator(".task-title").filter(has_text="Edited while offline")).to_be_visible()
                expect(page.locator(".task-title").filter(has_text="Created while offline")).to_be_visible()
                page.reload()
                expect(page.locator(".task-title")).to_have_count(2)
                expect(page.locator("#quick-section")).to_be_visible()
                ctx.set_offline(True)
                first=page.locator(".task").filter(has_text="Edited while offline")
                first.locator("summary").click()
                first.get_by_role("button",name="Move",exact=True).click()
                page.locator('#move-form input[name="plan_date"]').fill("2026-12-08")
                page.get_by_role("button",name="Move task",exact=True).click()
                expect(page.locator(".task-title")).to_have_count(1)
                page.get_by_role("button",name="⌕ Filters",exact=True).click()
                page.locator("#date").fill("2026-12-08")
                expect(page.locator(".task-title")).to_have_text("Edited while offline")
                ctx.set_offline(False)
                expect(page.locator("#sync-state")).to_contain_text("0 pending")
                expect(page.locator(".task-title")).to_have_text("Edited while offline")
                assert not errors, errors
                browser.close()
        finally:
            server.shutdown()
            thread.join(timeout=5)
        print(json.dumps({"result":"passed","checks":["manifest icons","service worker active","offline reload","offline complete/undo","outbox persists reload","offline edit/create","ordered reconnect replay","offline move between cached days","no page errors"]}))


if __name__ == "__main__":
    run()
