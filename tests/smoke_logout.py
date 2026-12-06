"""Exercise Settings-only logout, failure recovery and personal-cache cleanup."""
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
    with tempfile.TemporaryDirectory(prefix='cadence-logout-') as tmp:
        app = create_app({'DATABASE': str(Path(tmp) / 'test.sqlite'), 'COOKIE_SECURE': False,
                          'CLOCK': lambda: datetime(2026, 12, 7, 4, tzinfo=timezone.utc)})
        with app.app_context():
            migrate()
            with tx() as db:
                db.execute("INSERT INTO users(id,slot,name,pw_hash,ct) VALUES ('smoke',1,'smoke',?,'2026-12-07')", (generate_password_hash('logout test password', method=app.config['PASSWORD_METHOD']),))
                db.execute("INSERT INTO settings(uid,ct,ut) VALUES ('smoke','2026-12-07','2026-12-07')")
        server = make_server('127.0.0.1', 0, app, threaded=True)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch()
                ctx = browser.new_context(viewport={'width':390,'height':844})
                page = ctx.new_page()
                page.set_default_navigation_timeout(15000)
                errors = []
                page.on('pageerror', lambda e: errors.append(str(e)))
                root = 'http://127.0.0.1:' + str(server.server_port)

                def login():
                    page.goto(root + '/login')
                    expect(page.locator('[data-logout]')).to_have_count(0)
                    page.get_by_label('Username').fill('smoke')
                    page.get_by_label('Password',exact=True).fill('logout test password')
                    page.get_by_role('button',name='Sign in',exact=True).click()
                    expect(page.locator('#sync-state')).to_contain_text('0 pending')

                def personal(code):
                    return page.evaluate("async()=>{const {db}=await import(new URL('db.js',document.querySelector('script[type=module]').src));" + code + "}")

                login()
                for route in ['today','week','month','stats','routines','settings']:
                    page.goto(root + '/' + route)
                    expect(page.locator('#sync-state')).to_contain_text('0 pending')
                    for theme in ['light','dark']:
                        page.evaluate("theme=>document.documentElement.dataset.theme=theme", theme)
                        for width in [320,390,768,1365,1920]:
                            page.set_viewport_size({'width':width,'height':900})
                            expect(page.locator('header [data-logout],nav [data-logout]')).to_have_count(0)
                            expect(page.get_by_role('button',name='Log out',exact=True)).to_have_count(0)
                            if route == 'settings':
                                page.get_by_role('tab',name='Account',exact=True).click()
                                button = page.locator('#logout')
                                expect(button).to_be_visible()
                                button.scroll_into_view_if_needed()
                                expect(button).to_be_in_viewport()
                                assert button.bounding_box()['height'] >= 44
                                page.get_by_role('tab',name='General',exact=True).click()
                            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'), (route,width)
                            assert page.evaluate("()=>{const a=document.querySelector('.brand').getBoundingClientRect(),b=document.querySelector('.header-actions').getBoundingClientRect();return innerWidth>760?a.bottom<=b.top:a.right<=b.left;}")
                page.goto(root + '/today')
                expect(page.locator('#sync-state')).to_contain_text('0 pending')
                page.set_viewport_size({'width':390,'height':844})
                page.screenshot(path='output/cadence-settings-only-today.png')
                page.locator('.navigation a[href="/settings"]').click()
                page.get_by_role('tab',name='Account',exact=True).click()
                expect(page.locator('#logout')).to_be_visible()
                page.locator('#logout').scroll_into_view_if_needed()
                page.screenshot(path='output/cadence-logout-phone.png')
                # Pending offline changes stay intact and logout remains available for retry.
                ctx.set_offline(True)
                personal("await db('outbox','put','logout-pending',{id:'logout-pending',order:1,path:'/tasks',method:'POST',body:{title:'Unsynced'}});")
                page.locator('#logout').click()
                expect(page.locator('#notice')).to_contain_text('Sync or resolve')
                assert len(personal("return await db('outbox','getAll');")) == 1
                expect(page.locator('#logout')).to_be_enabled()
                personal("await db('outbox','delete','logout-pending');")
                ctx.set_offline(False)
                expect(page.locator('#sync-state')).to_contain_text('0 pending')
                page.route('**/api/v1/auth/logout', lambda route: route.fulfill(status=503,content_type='application/json',body=json.dumps({'error':{'message':'Logout unavailable. Try again.'}})))
                page.locator('#logout').click()
                expect(page.locator('#notice')).to_have_text('Logout unavailable. Try again.')
                assert personal("return (await db('responses','getAll')).length;") > 0
                page.unroute('**/api/v1/auth/logout')
                page.locator('#logout').focus()
                page.keyboard.press('Enter')
                page.wait_for_url('**/login')
                assert ctx.request.get(root+'/api/v1/auth/me').status == 401
                for store in ['responses','outbox','meta']:
                    assert personal("return (await db('" + store + "','getAll')).length;") == 0
                page.goto(root+'/today')
                page.wait_for_url('**/login')
                # Desktop reaches the same Account control through Settings navigation.
                login()
                page.set_viewport_size({'width':1365,'height':900})
                page.locator('.navigation a[href="/settings"]').click()
                page.get_by_role('tab',name='Account',exact=True).click()
                expect(page.locator('#logout')).to_be_visible()
                page.screenshot(path='output/cadence-logout-desktop.png')
                page.locator('#logout').click()
                page.wait_for_url('**/login')
                assert ctx.request.get(root+'/api/v1/tasks').status == 401
                assert not errors, errors
                browser.close()
        finally:
            server.shutdown()
            thread.join(timeout=5)
        print(json.dumps({'result':'passed','checks':['logout only in Settings Account at 320–1920px in both themes','44px touch targets and no header overlap','pending actions preserved','failed logout and retry','keyboard logout','session revocation and login redirect','personal caches cleared','desktop Account logout','no page errors']}))


if __name__ == '__main__':
    run()
