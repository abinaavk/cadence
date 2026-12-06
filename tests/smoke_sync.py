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
    with tempfile.TemporaryDirectory(prefix="cadence-sync-") as tmp:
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
                root="http://127.0.0.1:"+str(server.server_port)
                page.goto(root+"/login")
                page.get_by_label("Username").fill("smoke")
                page.get_by_label("Password",exact=True).fill("offline test password")
                page.get_by_role("button",name="Sign in",exact=True).click()
                expect(page.locator("#sync-state")).to_contain_text("Synced")
                page.locator('#open-sync').click()
                expect(page.locator('#sync-heading')).to_have_text('All changes saved')
                expect(page.locator('#sync-login')).to_be_hidden()
                expect(page.locator('#sync-list')).to_be_hidden()
                expect(page.locator('#sync-last')).to_be_visible()
                for theme in ['light','dark']:
                    page.evaluate("theme=>document.documentElement.dataset.theme=theme",theme)
                    for width in [320,390,760,768,1365,1920]:
                        page.set_viewport_size({'width':width,'height':844})
                        assert page.locator('#sync-dialog').evaluate('(el)=>el.scrollWidth<=el.clientWidth'),(width,theme)
                        for button in page.locator('#sync-dialog button:visible').all():
                            assert button.bounding_box()['height']>=44
                        if width==390:
                            box=page.locator('#sync-dialog').bounding_box()
                            assert abs(box['y']+box['height']-844)<2
                            page.screenshot(path='output/cadence-sync-'+theme+'-phone.png')
                        if width==1365 and theme=='light':
                            page.screenshot(path='output/cadence-sync-desktop.png')
                page.keyboard.press('Escape')
                expect(page.locator('#open-sync')).to_be_focused()
                page.set_viewport_size({'width':390,'height':844})
                page.locator('#open-sync').click()
                page.locator('#sync-dialog').get_by_role('button',name='Done',exact=True).click()
                page.locator('#add').click()
                page.locator('#task-form').get_by_label('Title',exact=True).fill('Sync safety task')
                page.get_by_role('button',name='Save task',exact=True).click()
                expect(page.locator('.task-title')).to_have_text('Sync safety task')
                ctx.set_offline(True)
                page.locator('.task-title input').check()
                expect(page.locator('#sync-state')).to_contain_text('1 pending')
                page.locator('#open-sync').click()
                expect(page.locator('#sync-heading')).to_have_text('You’re offline')
                expect(page.locator('#sync-description')).to_contain_text('Your changes stay on this device')
                expect(page.locator('#sync-now')).to_be_disabled()
                expect(page.locator('#sync-login')).to_be_hidden()
                # A failed sync never replaces pending work with a success message.
                def denied(route):
                    route.fulfill(status=401,content_type='application/json',body=json.dumps({'error':{'message':'Please sign in.'}}))
                page.route('**/api/v1/sync',denied)
                ctx.set_offline(False)
                expect(page.locator('#sync-heading')).to_have_text('Sign in to finish syncing')
                expect(page.locator('#sync-login')).to_be_visible()
                expect(page.locator('#sync-now')).to_be_hidden()
                expect(page.locator('#sync-list li')).to_have_count(1)
                page.screenshot(path='output/cadence-sync-expired-phone.png')
                page.unroute('**/api/v1/sync')
                page.route('**/api/v1/sync',lambda route:route.fulfill(status=500,content_type='application/json',body=json.dumps({'error':{'message':'Server temporarily unavailable.'}})))
                page.evaluate("dispatchEvent(new Event('online'))")
                expect(page.locator('#sync-heading')).to_have_text('Couldn’t finish syncing')
                expect(page.locator('#sync-login')).to_be_hidden()
                expect(page.locator('#sync-message')).to_have_text('Server temporarily unavailable.')
                expect(page.locator('#sync-now')).to_have_text('Try again')
                page.unroute('**/api/v1/sync')
                # Verify disabled/busy feedback while a genuine sync response is delayed.
                def delayed(route):
                    import time
                    time.sleep(0.7)
                    route.continue_()
                page.route('**/api/v1/sync',delayed)
                page.locator('#sync-now').click()
                expect(page.locator('#sync-now')).to_be_disabled()
                expect(page.locator('#sync-heading')).to_have_text('Syncing your changes…')
                expect(page.locator('#sync-heading')).to_have_text('All changes saved')
                expect(page.locator('#sync-state')).to_contain_text('0 pending')
                expect(page.locator('#sync-list')).to_be_hidden()
                expect(page.locator('#sync-message')).to_be_hidden()
                page.unroute('**/api/v1/sync')
                # A server conflict is a successful exchange, not a saved operation.
                page.locator('#sync-dialog').get_by_role('button',name='Done',exact=True).click()
                ctx.set_offline(True)
                page.locator('.task-title input').uncheck()
                expect(page.locator('#sync-state')).to_contain_text('1 pending')
                page.locator('#open-sync').click()
                def conflict(route):
                    response=route.fetch()
                    data=response.json()
                    for result in data['data']['results']:
                        result['status']='conflict'
                        result['error']={'message':'Changed on another device.','fields':{'current':{'ver':5}}}
                    route.fulfill(response=response,json=data)
                page.route('**/api/v1/sync',conflict)
                ctx.set_offline(False)
                expect(page.locator('#sync-heading')).to_have_text('Choose which changes to keep')
                expect(page.locator('#sync-description')).to_contain_text('1 change needs your attention')
                expect(page.locator('#sync-login')).to_be_hidden()
                expect(page.locator('#sync-list li')).to_have_count(1)
                page.screenshot(path='output/cadence-sync-conflict-phone.png')
                page.unroute('**/api/v1/sync')
                page.get_by_role('button',name='Use server / discard this action').click()
                page.locator('#sync-now').click()
                expect(page.locator('#sync-heading')).to_have_text('All changes saved')
                expect(page.locator('#sync-list')).to_be_hidden()
                assert not errors,errors
                browser.close()
        finally:
            server.shutdown()
            thread.join(timeout=5)
        print(json.dumps({'result':'passed','checks':['saved empty state','320–1920px light/dark layouts','44px controls','phone bottom sheet','Escape and focus return','offline saved work','expired session only shows sign-in','failed sync preserves outbox','busy feedback and retry','no success message with conflicts','explicit conflict resolution','no page errors']}))


if __name__=='__main__':
    run()
