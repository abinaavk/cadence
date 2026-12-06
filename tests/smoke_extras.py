"""Final feature UI acceptance against a disposable live database."""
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
from cadence.services import tasks


def run():
    with tempfile.TemporaryDirectory(prefix="cadence-extras-") as tmp:
        app=create_app({"DATABASE":str(Path(tmp)/"test.sqlite"),"BACKUP_DIR":str(Path(tmp)/"backups"),"COOKIE_SECURE":False,"CLOCK":lambda:datetime(2026,12,7,4,tzinfo=timezone.utc)})
        with app.app_context():
            migrate()
            with tx() as db:
                db.execute("INSERT INTO users(id,slot,name,pw_hash,ct) VALUES('smoke',1,'smoke',?,'2026-12-07T00:00:00+00:00')",(generate_password_hash("extras test password",method=app.config["PASSWORD_METHOD"]),))
                db.execute("INSERT INTO settings(uid,ct,ut) VALUES('smoke','2026-12-07T00:00:00+00:00','2026-12-07T00:00:00+00:00')")
        server=make_server("127.0.0.1",0,app,threaded=True)
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        errors=[]
        try:
            with sync_playwright() as p:
                browser=p.chromium.launch()
                ctx=browser.new_context(viewport={"width":390,"height":844})
                page=ctx.new_page()
                page.on("pageerror",lambda e:errors.append(str(e)))
                root="http://127.0.0.1:"+str(server.server_port)
                page.goto(root+"/login")
                page.get_by_label("Username").fill("smoke")
                page.get_by_label("Password",exact=True).fill("extras test password")
                page.get_by_role("button",name="Sign in",exact=True).click()
                page.locator("#quick-text").fill("physics revision daily 6pm #study !high")
                page.get_by_role("button",name="Preview task",exact=True).click()
                expect(page.locator('#quick-preview-form input[name="title"]')).to_have_value("Physics revision")
                expect(page.locator('#quick-preview-form input[name="due_time"]')).to_have_value("18:00")
                page.get_by_role("button",name="Create task",exact=True).click()
                expect(page.locator(".task-title")).to_have_text("Physics revision")
                page.locator(".task-actions summary").click()
                page.get_by_role("button",name="Focus",exact=True).click()
                expect(page.locator("#focus-strip")).to_be_visible()
                page.locator('.navigation a[href="/week"]').click()
                expect(page.locator("#focus-strip")).to_be_visible()
                page.get_by_role("button",name="Pause",exact=True).click()
                expect(page.locator("#focus-state")).to_have_text("paused")
                page.reload()
                expect(page.locator("#focus-state")).to_have_text("paused")
                page.get_by_role("button",name="Resume",exact=True).click()
                page.get_by_role("button",name="Finish focus",exact=True).click()
                expect(page.locator("#focus-strip")).to_be_hidden()
                page.locator('.navigation a[href="/today"]').click()
                page.locator("#reflection-details > summary").click()
                page.locator("#review-note").fill("A steady day.")
                page.get_by_role("button",name="Save reflection",exact=True).click()
                expect(page.locator("#notice")).to_have_text("Reflection saved.")
                page.locator("#rest-day").check()
                page.get_by_role("button",name="Save rest day",exact=True).click()
                expect(page.locator("#notice")).to_have_text("Rest day saved.")
                page.reload()
                expect(page.locator("#review-note")).to_have_value("A steady day.")
                expect(page.locator("#rest-day")).to_be_checked()
                page.locator(".task-actions summary").click()
                page.get_by_role("button",name="Reminders",exact=True).click()
                page.locator('#reminder-form input[name="lead_min"]').fill("10")
                page.get_by_role("button",name="Add reminder",exact=True).click()
                expect(page.locator("#reminder-list li")).to_have_count(1)
                page.locator('#reminder-dialog button[data-close]').click()
                # Concurrency is visible and requires the explicit local/server choice.
                ctx.set_offline(True)
                page.get_by_role("button",name="Edit",exact=True).click()
                page.locator('#task-form input[name="title"]').fill("My offline edit")
                page.get_by_role("button",name="Save task",exact=True).click()
                expect(page.locator(".task-title")).to_have_text("My offline edit")
                with app.app_context(),tx() as db:
                    row=dict(db.execute("SELECT * FROM occurrences WHERE orig_date='2026-12-07'").fetchone())
                    tasks.mutate_occurrence(db,row["id"],{"base_ver":row["ver"],"title":"Other device edit"},"smoke","edit")
                ctx.set_offline(False)
                expect(page.locator("#sync-state")).to_contain_text("Needs your attention")
                page.get_by_role("button",name="Sync",exact=True).click()
                page.get_by_role("button",name="Keep my action",exact=True).click()
                page.get_by_role("button",name="Sync now",exact=True).click()
                expect(page.locator("#sync-state")).to_contain_text("0 pending")
                page.locator('#sync-dialog button[data-close]').click()
                expect(page.locator(".task-title")).to_have_text("My offline edit")
                page.locator('.navigation a[href="/settings"]').click()
                form=page.locator("#countdown-form")
                form.locator('input[name="title"]').fill("Winter exam")
                form.locator('input[name="target_date"]').fill("2027-01-01")
                page.get_by_role("button",name="Save countdown",exact=True).click()
                expect(page.locator("#countdown-manage")).to_contain_text("Winter exam")
                page.get_by_role("link",name="Open your routines",exact=False).click()
                page.get_by_role("button",name="Add example routines",exact=True).click()
                expect(page.locator("#routine-list article")).to_have_count(3)
                page.get_by_role("button",name="Preview and apply",exact=True).first.click()
                page.get_by_role("button",name="Preview dates",exact=True).click()
                expect(page.locator("#routine-preview-list li")).to_have_count(2)
                page.get_by_role("button",name="Create these tasks",exact=True).click()
                expect(page.locator("#routine-preview-dialog")).to_be_hidden()
                page.get_by_role("button",name="Edit",exact=True).first.click()
                page.locator('#routine-form input[name="name"]').fill("My school routine")
                page.get_by_role("button",name="Save routine",exact=True).click()
                expect(page.locator("#routine-list")).to_contain_text("My school routine")
                page.screenshot(path="output/cadence-routines-mobile.png",full_page=True)
                page.locator('.navigation a[href="/settings"]').click()
                page.get_by_role("tab",name="Your data",exact=True).click()
                page.get_by_role("button",name="Create backup",exact=True).click()
                expect(page.locator("#backup-list p")).to_have_count(1)
                page.get_by_role("button",name="Download",exact=True).click()
                page.locator('#backup-unlock-form input[name="password"]').fill("extras test password")
                with page.expect_download() as download:
                    page.get_by_role("button",name="Unlock download",exact=True).click()
                assert download.value.suggested_filename == "cadence-backup.sqlite"
                with page.expect_download() as export:
                    page.get_by_role("link",name="Export JSON",exact=True).click()
                target=Path(tmp)/"export.json"
                export.value.save_as(target)
                page.locator("#import-file").set_input_files(str(target))
                page.get_by_role("button",name="Review import",exact=True).click()
                expect(page.locator("#import-dialog")).to_be_visible()
                page.locator("#import-confirm").check()
                page.get_by_role("button",name="Back up and import",exact=True).click()
                expect(page.locator("#import-dialog")).to_be_hidden()
                page.get_by_role("tab",name="Your data",exact=True).click()
                expect(page.locator("#backup-list p")).to_have_count(2)
                page.locator('.navigation a[href="/today"]').click()
                expect(page.locator(".task-title")).to_have_count(3)
                expect(page.locator("#countdown-section")).to_contain_text("Winter exam")
                page.set_viewport_size({"width":1365,"height":900})
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                page.screenshot(path="output/cadence-complete-desktop.png",full_page=True)
                assert not errors,errors
                browser.close()
        finally:
            server.shutdown()
            thread.join(timeout=5)
        print(json.dumps({"result":"passed","checks":["quick add editable preview","focus pause/reload/resume/stop","daily review and rest day","task reminder","concurrent edit conflict and explicit keep","countdown","routine seed/edit/preview/apply","backup password download","JSON export and reviewed import","mobile/desktop","no page errors"]}))


if __name__ == "__main__":
    run()
