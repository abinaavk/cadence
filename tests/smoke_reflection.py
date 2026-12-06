"""Reflection writing, day isolation, failure recovery and responsive dialog checks."""
import json
import re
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
    with tempfile.TemporaryDirectory(prefix="cadence-reflection-") as tmp:
        app = create_app({"DATABASE": str(Path(tmp) / "test.sqlite"), "COOKIE_SECURE": False,
                          "CLOCK": lambda: datetime(2026, 12, 7, 4, tzinfo=timezone.utc)})
        with app.app_context():
            migrate()
            with tx() as db:
                db.execute("INSERT INTO users(id,slot,name,pw_hash,ct) VALUES ('smoke',1,'smoke',?,'2026-12-07')", (generate_password_hash("disposable test password", method=app.config["PASSWORD_METHOD"]),))
                db.execute("INSERT INTO settings(uid,ct,ut) VALUES ('smoke','2026-12-07','2026-12-07')")
        server = make_server("127.0.0.1", 0, app, threaded=True)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch()
                ctx = browser.new_context(viewport={"width":390,"height":844})
                page = ctx.new_page()
                errors = []
                page.on('pageerror',lambda err:errors.append(str(err)))
                root = 'http://127.0.0.1:'+str(server.server_port)
                page.goto(root+'/login')
                page.get_by_label('Username').fill('smoke')
                page.get_by_label('Password',exact=True).fill('disposable test password')
                page.get_by_role('button',name='Sign in',exact=True).click()
                expect(page.locator('#reflection-state')).to_have_text('No note yet')
                page.locator('#review-section').scroll_into_view_if_needed()
                page.screenshot(path='output/cadence-reflection-card-phone.png')
                page.locator('#open-reflection').click()
                expect(page.locator('#review-note')).to_be_focused()
                expect(page.locator('#reflection-dialog-date')).to_have_text('Mon, 7 December')
                page.locator('#review-note').fill('Finished my revision and made time for a walk.\nTomorrow, I’ll start with the hardest task.')
                expect(page.locator('#reflection-editor-state')).to_have_text('Unsaved changes')
                for theme in ['light','dark']:
                    page.evaluate('theme=>document.documentElement.dataset.theme=theme',theme)
                    for width in [320,390,760,768,1365,1920]:
                        page.set_viewport_size({'width':width,'height':844})
                        assert page.locator('#reflection-dialog').evaluate('(el)=>el.scrollWidth<=el.clientWidth'),(width,theme)
                        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),(width,theme)
                        for button in page.locator('#reflection-dialog button:visible').all():
                            assert button.bounding_box()['height']>=44
                        if width in [390,1365]:
                            page.screenshot(path='output/cadence-reflection-'+theme+('-phone.png' if width==390 else '-desktop.png'))
                page.set_viewport_size({'width':390,'height':844})
                page.evaluate("document.documentElement.dataset.theme='light'")
                # A rejected save keeps the exact draft and exposes an inline retry path.
                def rejected(route):
                    if route.request.method=='PUT':
                        route.fulfill(status=500,content_type='application/json',body=json.dumps({'error':{'message':'Try again shortly.'}}))
                    else:
                        route.continue_()
                page.route('**/api/v1/reviews/*',rejected)
                page.locator('#save-reflection').click()
                expect(page.locator('#reflection-error')).to_contain_text('Not saved. Your draft is still here.')
                expect(page.locator('#review-note')).to_have_value(re.compile('Finished my revision'))
                expect(page.locator('#save-reflection')).to_be_enabled()
                page.unroute('**/api/v1/reviews/*')
                page.locator('#save-reflection').click()
                expect(page.locator('#reflection-editor-state')).to_have_text('Reflection saved.')
                expect(page.locator('#reflection-state')).to_have_text('Saved')
                page.keyboard.press('Escape')
                expect(page.locator('#open-reflection')).to_be_focused()
                expect(page.locator('#reflection-preview')).to_contain_text('Finished my revision')
                page.reload()
                expect(page.locator('#reflection-preview')).to_contain_text('Finished my revision')
                page.locator('#open-reflection').click()
                expect(page.locator('#review-note')).to_have_value(re.compile('Tomorrow, I’ll start'))
                # Another browser writes after the editor loaded: no silent overwrite.
                page.evaluate("""async()=>{const csrf=(await (await fetch('/api/v1/auth/csrf')).json()).data.csrf_token;const row=(await (await fetch('/api/v1/reviews/2026-12-07')).json()).data;await fetch('/api/v1/reviews/2026-12-07',{method:'PUT',headers:{'Content-Type':'application/json','X-CSRF-Token':csrf},body:JSON.stringify({note:'A note from another device.',base_ver:row.ver})});}""")
                page.locator('#review-note').fill('My draft stays safe.')
                page.locator('#save-reflection').click()
                expect(page.locator('#reflection-conflict')).to_be_visible()
                expect(page.locator('#reflection-server-note')).to_have_text('A note from another device.')
                expect(page.locator('#review-note')).to_have_value('My draft stays safe.')
                page.locator('#reflection-use-saved').click()
                expect(page.locator('#review-note')).to_have_value('A note from another device.')
                # Explicitly keeping a local version is also available after comparison.
                page.evaluate("""async()=>{const csrf=(await (await fetch('/api/v1/auth/csrf')).json()).data.csrf_token;const row=(await (await fetch('/api/v1/reviews/2026-12-07')).json()).data;await fetch('/api/v1/reviews/2026-12-07',{method:'PUT',headers:{'Content-Type':'application/json','X-CSRF-Token':csrf},body:JSON.stringify({note:'Another update.',base_ver:row.ver})});}""")
                page.locator('#review-note').fill('My final reflection.')
                page.locator('#save-reflection').click()
                expect(page.locator('#reflection-conflict')).to_be_visible()
                page.locator('#reflection-keep-mine').click()
                expect(page.locator('#reflection-editor-state')).to_have_text('Reflection saved.')
                # Rest day stays optional and keeps its separate save operation.
                page.locator('#reflection-details > summary').click()
                page.locator('#rest-day').check()
                page.locator('#rest-reason').fill('A day to recharge')
                page.get_by_role('button',name='Save rest day',exact=True).click()
                expect(page.locator('#rest-form .form-message')).to_have_text('Rest day saved.')
                page.keyboard.press('Escape')
                page.locator('#week-strip button').nth(1).click()
                expect(page.locator('#reflection-date')).to_have_text('Tue, 8 December')
                page.locator('#open-reflection').click()
                expect(page.locator('#review-note')).to_have_value('')
                page.locator('#review-note').fill('Tuesday draft')
                page.keyboard.press('Escape')
                page.locator('#week-strip button').first.click()
                expect(page.locator('#reflection-preview')).to_have_text('My final reflection.')
                page.locator('#open-reflection').click()
                expect(page.locator('#rest-day')).to_be_checked()
                page.locator('#rest-day').uncheck()
                page.get_by_role('button',name='Save rest day',exact=True).click()
                expect(page.locator('#reflection-rest-state')).to_have_text('Optional')
                page.keyboard.press('Escape')
                page.locator('#week-strip button').nth(1).click()
                page.locator('#open-reflection').click()
                expect(page.locator('#review-note')).to_have_value('Tuesday draft')
                ctx.set_offline(True)
                page.locator('#save-reflection').click()
                expect(page.locator('#reflection-error')).to_contain_text('Connect to the internet')
                expect(page.locator('#review-note')).to_have_value('Tuesday draft')
                ctx.set_offline(False)
                page.locator('#save-reflection').click()
                expect(page.locator('#reflection-editor-state')).to_have_text('Reflection saved.')
                page.keyboard.press('Escape')
                page.reload()
                page.locator('#week-strip button').nth(1).click()
                expect(page.locator('#reflection-preview')).to_have_text('Tuesday draft')
                assert not errors,errors
                browser.close()
        finally:
            server.shutdown()
    print(json.dumps({'result':'passed','checks':['320–1920px light/dark','44px controls','keyboard focus and Escape','save/reload','failed save and retry','conflict compare/use saved/keep mine','rest day set/remove','date isolation and retained draft','offline error/retry'],'page_errors':errors}))


if __name__ == '__main__':
    run()
