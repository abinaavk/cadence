"""Check phone navigation and Today guidance against disposable account data."""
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
    with tempfile.TemporaryDirectory(prefix='cadence-today-') as tmp:
        app = create_app({'DATABASE': str(Path(tmp)/'test.sqlite'), 'COOKIE_SECURE': False,
                          'CLOCK': lambda: datetime(2026,12,7,4,tzinfo=timezone.utc)})
        with app.app_context():
            migrate()
            with tx() as db:
                db.execute("INSERT INTO users(id,slot,name,pw_hash,ct) VALUES('smoke',1,'smoke',?,'2026-12-07')", (generate_password_hash('today disposable password',method=app.config['PASSWORD_METHOD']),))
                db.execute("INSERT INTO settings(uid,ct,ut) VALUES('smoke','2026-12-07','2026-12-07')")
        server=make_server('127.0.0.1',0,app,threaded=True)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        errors=[]
        try:
            with sync_playwright() as p:
                browser=p.chromium.launch()
                page=browser.new_page(viewport={'width':390,'height':844})
                page.on('pageerror',lambda e:errors.append(str(e)))
                root='http://127.0.0.1:'+str(server.server_port)
                page.goto(root+'/login')
                page.get_by_label('Username').fill('smoke')
                page.get_by_label('Password',exact=True).fill('today disposable password')
                page.get_by_role('button',name='Sign in',exact=True).click()
                expect(page.locator('#next-task-title')).to_have_text('What would make this day good?')
                routines=page.locator('.navigation a[href="/routines"]')
                for width in [320,390,760,768,1024,1365,1920]:
                    page.set_viewport_size({'width':width,'height':900})
                    expect(routines).to_be_visible()
                    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),width
                    for link in page.locator('.navigation a').all():
                        bounds=link.bounding_box()
                        assert bounds['width']>=44 and bounds['height']>=44,(width,link.text_content(),bounds)
                    assert page.locator('#today-progress').bounding_box()['y'] < page.locator('.agenda-column').bounding_box()['y']
                page.set_viewport_size({'width':390,'height':844})
                routines.click()
                expect(page.locator('#routine-section')).to_be_visible()
                expect(page.locator('.navigation a[aria-current=page]')).to_have_attribute('href','/routines')
                page.locator('.navigation a[href="/today"]').click()
                page.evaluate("""async () => {
                    const token=(await (await fetch('/api/v1/auth/csrf')).json()).data.csrf_token;
                    const tasks=[['Read a chapter','08:00','normal','2026-12-07',20],['Physics practice','14:00','high','2026-12-07',30],['Evening walk','18:00','normal','2026-12-07',20],['Review yesterday',null,'normal','2026-12-06',10]];
                    for(const [title,due_time,priority,date,est_min] of tasks){
                        const res=await fetch('/api/v1/tasks',{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':token},body:JSON.stringify({title,due_time,priority,est_min,rule:{kind:'none',anchor_date:date}})});
                        if(!res.ok)throw Error(await res.text());
                    }
                }""")
                page.reload()
                expect(page.locator('#next-task-title')).to_have_text('Read a chapter')
                page.get_by_role('button',name='Review 1 overdue',exact=True).click()
                expect(page.locator('.overdue-group .task-title input')).to_be_focused()
                page.get_by_role('button',name='View task',exact=True).click()
                expect(page.locator('.task').filter(has_text='Read a chapter').locator('.task-title input')).to_be_focused()
                page.locator('.task').filter(has_text='Read a chapter').locator('.task-title input').check()
                expect(page.locator('#next-task-title')).to_have_text('Physics practice')
                expect(page.locator('#remaining-count')).to_have_text('2')
                page.get_by_role('button',name='Start focus',exact=True).click()
                expect(page.locator('#focus-title')).to_contain_text('Physics practice')
                page.locator('#focus-stop').click()
                expect(page.locator('#focus-strip')).to_be_hidden()
                page.locator('#search').fill('no matches here')
                expect(page.locator('#next-task-title')).to_have_text('No pending matches')
                expect(page.locator('#today-progress h2')).to_have_text('Filtered progress')
                page.locator('#next-task-actions').get_by_role('button',name='Clear filters',exact=True).click()
                expect(page.locator('#next-task-title')).to_have_text('Physics practice')
                page.locator('#date').fill('2026-12-08')
                expect(page.locator('#next-task-actions').get_by_role('button',name='Start focus')).to_have_count(0)
                page.get_by_role('button',name='Back to today',exact=True).click()
                expect(page.locator('#date')).to_have_value('2026-12-07')
                expect(page.locator('#next-task-title')).to_have_text('Physics practice')
                page.route('**/api/v1/views/today?**',lambda route:route.fulfill(status=500,content_type='application/json',body=json.dumps({'error':{'message':'Could not load.'}})))
                page.locator('#date').fill('2026-12-08')
                expect(page.locator('#next-task-title')).to_have_text('Could not load this day')
                expect(page.get_by_role('button',name='Start focus',exact=True)).to_have_count(0)
                page.unroute('**/api/v1/views/today?**')
                page.get_by_role('button',name='Try again',exact=True).click()
                expect(page.get_by_role('button',name='Back to today',exact=True)).to_be_visible()
                page.get_by_role('button',name='Back to today',exact=True).click()
                expect(page.locator('#next-task-title')).to_have_text('Physics practice')
                page.evaluate("document.getElementById('notice').textContent='';scrollTo(0,0)")
                Path('output').mkdir(exist_ok=True)
                for theme in ['light','dark']:
                    page.evaluate('(theme)=>document.documentElement.dataset.theme=theme',theme)
                    page.screenshot(path='output/cadence-today-'+theme+'-mobile.png',full_page=True)
                page.set_viewport_size({'width':1365,'height':900})
                page.evaluate("document.documentElement.dataset.theme='light';scrollTo(0,0)")
                page.screenshot(path='output/cadence-today-desktop.png',full_page=True)
                for title in ['Physics practice','Evening walk']:
                    page.locator('.task').filter(has_text=title).locator('.task-title input').check()
                expect(page.locator('#next-task-title')).to_have_text('Your plan is complete')
                expect(page.get_by_role('button',name='Review 1 overdue',exact=True)).to_be_visible()
                page.locator('.task').filter(has_text='Evening walk').locator('.task-title input').uncheck()
                expect(page.locator('#next-task-title')).to_have_text('Evening walk')
                assert not errors,errors
                browser.close()
        finally:
            server.shutdown();thread.join(timeout=5)
    print('Today navigation, focus, completion, filters, dates and responsive layout passed.')


if __name__=='__main__':
    run()
