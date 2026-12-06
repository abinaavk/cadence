"""Exercise the controls highlighted in the user's phone screenshots."""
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
    with tempfile.TemporaryDirectory(prefix='cadence-controls-') as tmp:
        app = create_app({'DATABASE': str(Path(tmp)/'test.sqlite'), 'COOKIE_SECURE': False,
                          'CLOCK': lambda: datetime(2026,12,7,4,tzinfo=timezone.utc)})
        with app.app_context():
            migrate()
            with tx() as db:
                db.execute("INSERT INTO users(id,slot,name,pw_hash,ct) VALUES('smoke',1,'smoke',?,'2026-12-07')", (generate_password_hash('controls test password',method=app.config['PASSWORD_METHOD']),))
                db.execute("INSERT INTO settings(uid,ct,ut) VALUES('smoke','2026-12-07','2026-12-07')")
                for i in range(3):
                    db.execute("INSERT INTO devices(id,uid,name,last_seen_at) VALUES(?,'smoke',?,'2026-12-05T10:00:00+00:00')",('other-'+str(i),'Older browser '+str(i+1)))
        server=make_server('127.0.0.1',0,app,threaded=True)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        errors=[]
        try:
            with sync_playwright() as p:
                browser=p.chromium.launch()
                page=browser.new_page(viewport={'width':390,'height':844},color_scheme='dark')
                page.on('pageerror',lambda e:errors.append(str(e)))
                root='http://127.0.0.1:'+str(server.server_port)
                page.goto(root+'/login')
                page.get_by_label('Username').fill('smoke')
                page.get_by_label('Password',exact=True).fill('controls test password')
                page.get_by_role('button',name='Sign in',exact=True).click()
                page.locator('.navigation a[href="/settings"]').click()
                expect(page.locator('#settings-general')).to_be_visible()
                expect(page.locator('#device-list li')).to_have_count(4)
                # Tabs are keyboard reachable, remember their URL and expose one panel.
                page.get_by_role('tab',name='General',exact=True).focus()
                page.keyboard.press('ArrowRight')
                expect(page.get_by_role('tab',name='Reminders',exact=True)).to_be_focused()
                expect(page.locator('#settings-reminders')).to_be_visible()
                expect(page.locator('#enable-push')).to_be_disabled()
                expect(page.locator('#test-push')).to_be_disabled()
                expect(page.locator('#push-state')).to_contain_text('server')
                page.locator('#quiet-start').fill('22:00')
                page.get_by_role('button',name='Save quiet hours').click()
                expect(page.locator('#quiet-message')).to_contain_text('both')
                page.locator('#quiet-end').fill('07:00')
                page.get_by_role('button',name='Save quiet hours').click()
                expect(page.locator('#quiet-message')).to_have_text('Quiet hours saved.')
                page.evaluate('scrollTo(0,0)')
                page.screenshot(path='output/cadence-controls-reminders-mobile.png')
                page.get_by_role('tab',name='Account',exact=True).click()
                expect(page.locator('#device-list')).to_contain_text('This browser')
                page.get_by_role('button',name='Disconnect Older browser 1',exact=False).click()
                expect(page.locator('#device-message')).to_contain_text('disconnected')
                expect(page.get_by_role('button',name='Disconnect Older browser 1',exact=False)).to_be_hidden()
                page.reload()
                expect(page.locator('#settings-account')).to_be_visible()
                expect(page.locator('#device-list li').filter(has_text='Older browser 1')).to_contain_text('Disconnected')
                page.evaluate('scrollTo(0,0)')
                page.screenshot(path='output/cadence-controls-account-mobile.png')
                page.get_by_role('tab',name='Your data',exact=True).click()
                for link in page.locator('.export-option').all():
                    assert link.bounding_box()['height']>=44
                page.evaluate('scrollTo(0,0)')
                page.screenshot(path='output/cadence-controls-data-mobile.png')
                # A failed save stays on screen, explains the error and permits retry.
                page.get_by_role('tab',name='General',exact=True).click()
                page.locator('#countdown-form input[name=title]').fill('Winter exams')
                page.locator('#countdown-form input[name=target_date]').fill('2027-01-01')
                page.route('**/api/v1/countdowns',lambda route:route.fulfill(status=500,content_type='application/json',body=json.dumps({'error':{'message':'Please try again.'}})) if route.request.method=='POST' else route.continue_())
                page.get_by_role('button',name='Save countdown').click()
                expect(page.locator('#countdown-form .form-message')).to_have_text('Please try again.')
                expect(page.get_by_role('button',name='Save countdown')).to_be_enabled()
                expect(page.locator('#countdown-form input[name=title]')).to_have_value('Winter exams')
                page.unroute('**/api/v1/countdowns')
                page.get_by_role('button',name='Save countdown').click()
                expect(page.locator('#countdown-manage')).to_contain_text('Winter exams')
                # Every section fits narrow phones and a desktop; visible controls retain touch targets.
                for width in [320,390,768,1365,1920]:
                    page.set_viewport_size({'width':width,'height':900})
                    for tab in ['General','Reminders','Your data','Account','Help']:
                        page.get_by_role('tab',name=tab,exact=True).click()
                        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),(width,tab)
                        for b in page.locator('#appearance button:visible, #appearance a.button:visible').all():
                            assert b.bounding_box()['height']>=44,(width,tab,b.text_content())
                    if width==1365:
                        page.get_by_role('tab',name='Your data',exact=True).click()
                        page.evaluate('scrollTo(0,0)')
                        page.evaluate("document.getElementById('notice').textContent=''")
                        page.screenshot(path='output/cadence-controls-data-desktop.png',full_page=True)
                page.set_viewport_size({'width':390,'height':844})
                page.locator('.navigation a[href="/stats"]').click()
                page.get_by_role('button',name='7 days',exact=True).click()
                expect(page.locator('#stats-from')).to_have_value('2026-12-01')
                page.locator('#stats-from').fill('2026-12-09')
                page.get_by_role('button',name='Show stats',exact=True).click()
                expect(page.locator('#stats-error')).to_contain_text('end date')
                page.get_by_role('button',name='This month',exact=True).click()
                expect(page.locator('#stats-error')).to_be_empty()
                expect(page.locator('#tasks')).to_have_attribute('aria-busy','false')
                page.evaluate('scrollTo(0,0)')
                page.screenshot(path='output/cadence-controls-stats-mobile.png')
                for width in [320,390,768,1365,1920]:
                    page.set_viewport_size({'width':width,'height':900})
                    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),width
                # Light theme uses the same control hierarchy.
                page.goto(root+'/settings#data')
                page.get_by_role('tab',name='General',exact=True).click()
                page.locator('#theme-setting').select_option('light')
                expect(page.locator('html')).to_have_attribute('data-theme','light')
                page.get_by_role('tab',name='Your data',exact=True).click()
                page.evaluate('scrollTo(0,0)')
                page.screenshot(path='output/cadence-controls-light-desktop.png',full_page=True)
                assert not errors,errors
                browser.close()
        finally:
            server.shutdown();thread.join(timeout=5)
        print(json.dumps({'result':'passed','checks':['keyboard settings tabs and URL restoration','honest reminder availability','quiet hours validation and persistence','device disconnection','visible download buttons','failed save and retry','7-day and monthly stats ranges','invalid date range','320–1920px layouts and touch targets','dark and light themes','no page errors']}))


if __name__=='__main__':
    run()
