"""Check phone navigation and Today guidance against disposable account data."""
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
                expect(page.locator('#agenda-count')).to_have_text('No tasks scheduled')
                expect(page.locator('#next-task')).to_have_count(0)
                expect(page.locator('.nav-note')).to_have_count(0)
                expect(page.get_by_text('ONE STEP AT A TIME',exact=True)).to_have_count(0)
                page.evaluate("""async () => {
                    const csrf=(await (await fetch('/api/v1/auth/csrf')).json()).data.csrf_token;
                    const tasks=[['Read a chapter','08:00','normal','2026-12-07',20],['Physics practice','14:00','high','2026-12-07',30],['Evening walk','18:00','normal','2026-12-07',20],['Review yesterday',null,'normal','2026-12-06',10]];
                    for(const [title,due_time,priority,date,est_min] of tasks){
                        const res=await fetch('/api/v1/tasks',{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':csrf},body:JSON.stringify({title,due_time,priority,est_min,rule:{kind:'none',anchor_date:date}})});
                        if(!res.ok)throw Error(await res.text());
                    }
                }""")
                page.reload()
                expect(page.locator('#agenda-count')).to_have_text('0 of 3 complete')
                expect(page.locator('.task')).to_have_count(4)
                routines=page.locator('.navigation a[href="/routines"]')
                task=page.locator('.task').filter(has_text='Physics practice')
                more=task.locator('.task-more')
                sheet=page.locator('#task-action-dialog')
                for width in [320,390,760,768,1024,1365,1920]:
                    page.set_viewport_size({'width':width,'height':900})
                    expect(routines).to_be_visible()
                    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),width
                    assert page.locator('.agenda-heading').bounding_box()['y'] < page.locator('#week-strip').bounding_box()['y'] < page.locator('#tasks').bounding_box()['y']
                    if width<=760:
                        assert page.locator('#today-progress').bounding_box()['y'] > page.locator('#tasks').bounding_box()['y']
                    for control in page.locator('#week-strip button, .navigation a').all():
                        bounds=control.bounding_box()
                        assert bounds['width']>=44 and bounds['height']>=44,(width,bounds)
                    for control in task.locator('.task-primary-actions button').all():
                        bounds=control.bounding_box()
                        assert bounds['width']>=44 and bounds['height']>=44,(width,bounds)
                    more.click()
                    expect(sheet).to_be_visible()
                    expect(page.locator('#task-action-title')).to_have_text('Physics practice')
                    assert sheet.evaluate('n=>n.scrollWidth<=n.clientWidth'),width
                    if width<=760:
                        bounds=sheet.bounding_box()
                        assert abs(bounds['y']+bounds['height']-900)<2
                    for label in ['Reminders','History','Skip','Remove']:
                        control=sheet.get_by_role('button',name=label,exact=True)
                        expect(control).to_be_visible()
                        assert control.bounding_box()['height']>=44
                    page.keyboard.press('Escape')
                    expect(sheet).to_be_hidden()
                    expect(more).to_be_focused()
                page.set_viewport_size({'width':390,'height':844})
                page.locator('.task').filter(has_text='Read a chapter').locator('.task-title input').check()
                expect(page.locator('#agenda-count')).to_have_text('1 of 3 complete')
                expect(page.locator('#remaining-count')).to_have_text('2')
                overdue=page.locator('.overdue-group .task')
                overdue.locator('.task-more').click()
                expect(sheet.get_by_role('button',name='Carry to today',exact=True)).to_be_visible()
                page.keyboard.press('Escape')
                # Keyboard activation and native focus containment.
                more.focus();page.keyboard.press('Enter')
                expect(sheet).to_be_visible()
                sheet.get_by_role('button',name='Remove',exact=True).focus()
                page.keyboard.press('Tab')
                expect(sheet.get_by_role('button',name='Close task actions')).to_be_focused()
                page.keyboard.press('Shift+Tab')
                expect(sheet.get_by_role('button',name='Remove',exact=True)).to_be_focused()
                page.keyboard.press('Escape')
                more.click();sheet.get_by_role('button',name='History',exact=True).click()
                expect(page.locator('#history-dialog')).to_be_visible()
                page.locator('#history-dialog button').click()
                more.click();sheet.get_by_role('button',name='Reminders',exact=True).click()
                expect(page.locator('#reminder-dialog')).to_be_visible()
                page.locator('#reminder-dialog button[data-close]').click()
                # A failed history request keeps the task unchanged and can be retried.
                page.route('**/api/v1/occurrences/*/history?**',lambda route:route.fulfill(status=500,content_type='application/json',body=json.dumps({'error':{'message':'Could not load history. Try again.'}})))
                more.click();sheet.get_by_role('button',name='History',exact=True).click()
                expect(page.locator('#notice')).to_have_text('Could not load history. Try again.')
                expect(task).to_have_attribute('data-status','pending')
                expect(more).to_be_enabled()
                page.unroute('**/api/v1/occurrences/*/history?**')
                more.click();sheet.get_by_role('button',name='Skip',exact=True).click()
                expect(task).to_have_attribute('data-status','skipped')
                expect(more).to_be_focused()
                more.click()
                expect(sheet.get_by_role('button',name='Skip',exact=True)).to_have_count(0)
                sheet.get_by_role('button',name='Undo skip',exact=True).click()
                expect(task).to_have_attribute('data-status','pending')
                more.click();sheet.get_by_role('button',name='Remove',exact=True).click()
                expect(page.locator('#delete-dialog')).to_be_visible()
                expect(page.locator('#delete-name')).to_have_text('Physics practice')
                page.locator('#delete-dialog').get_by_role('button',name='Cancel',exact=True).click()
                expect(task).to_have_count(1)
                # Backdrop and explicit Close both restore the card control.
                more.click();page.mouse.click(5,5)
                expect(sheet).to_be_hidden();expect(more).to_be_focused()
                more.click();sheet.get_by_role('button',name='Close task actions').click()
                expect(sheet).to_be_hidden();expect(more).to_be_focused()
                page.locator('#search').fill('no matches here')
                expect(page.get_by_role('heading',name='No matching tasks.',exact=True)).to_be_visible()
                page.locator('#tasks').get_by_role('button',name='Clear filters',exact=True).click()
                expect(page.locator('#agenda-count')).to_have_text('1 of 3 complete')
                page.route('**/api/v1/views/today?**',lambda route:route.fulfill(status=500,content_type='application/json',body=json.dumps({'error':{'message':'Could not load.'}})))
                page.locator('#date').fill('2026-12-08')
                expect(page.locator('#agenda-count')).to_have_text('Could not load this day')
                page.unroute('**/api/v1/views/today?**')
                page.get_by_role('button',name='Try again',exact=True).click()
                expect(page.locator('#agenda-count')).to_have_text('No tasks scheduled')
                page.locator('#date').fill('2026-12-07')
                expect(page.locator('#agenda-count')).to_have_text('1 of 3 complete')
                Path('output').mkdir(exist_ok=True)
                for theme in ['light','dark']:
                    page.evaluate("(theme)=>{document.activeElement.blur();document.documentElement.dataset.theme=theme;document.getElementById('notice').textContent='';scrollTo(0,0)}",theme)
                    page.screenshot(path='output/cadence-today-'+theme+'-mobile.png',full_page=True)
                    more.click()
                    page.screenshot(path='output/cadence-task-actions-'+theme+'-mobile.png')
                    page.keyboard.press('Escape')
                page.set_viewport_size({'width':1365,'height':900})
                page.evaluate("document.activeElement.blur();document.documentElement.dataset.theme='light';scrollTo(0,0)")
                page.screenshot(path='output/cadence-today-desktop.png',full_page=True)
                more.click();page.screenshot(path='output/cadence-task-actions-desktop.png');page.keyboard.press('Escape')
                # Shared card actions remain available in Week and Month.
                for view in ['week','month']:
                    page.goto(root+'/'+view)
                    if view=='month':page.locator('.month-cell').nth(6).click()
                    target=page.locator('.task').filter(has_text='Physics practice')
                    target.locator('.task-more').click()
                    expect(page.locator('#task-action-title')).to_have_text('Physics practice')
                    page.keyboard.press('Escape')
                    target.get_by_role('button',name='Edit',exact=True).click()
                    expect(page.locator('#editor')).to_be_visible()
                    page.keyboard.press('Escape')
                for view in ['today','week','month','stats','routines','settings']:
                    page.goto(root+'/'+view)
                    expect(page.locator('#tasks')).to_have_attribute('aria-busy','false')
                    expect(page.locator('#theme')).to_have_count(0)
                    expect(page.get_by_role('button',name='Focus',exact=True)).to_have_count(0)
                    expect(page.locator('#focus-strip')).to_have_count(0)
                    expect(page.locator('#theme-setting')).to_be_visible() if view=='settings' else expect(page.locator('#theme-setting')).to_be_hidden()
                page.locator('#theme-setting').select_option('dark')
                page.goto(root+'/today')
                expect(page.locator('html')).to_have_attribute('data-theme','dark')
                # Carry and removal run only against this disposable account.
                overdue=page.locator('.overdue-group .task')
                overdue.locator('.task-more').click()
                page.locator('#task-action-dialog').get_by_role('button',name='Carry to today',exact=True).click()
                expect(page.locator('.overdue-group')).to_have_count(0)
                expect(page.locator('#agenda-count')).to_have_text('1 of 4 complete')
                carried=page.locator('.task').filter(has_text='Review yesterday')
                expect(carried).to_contain_text('Moved from 2026-12-06 to 2026-12-07')
                task.locator('.task-more').click()
                page.locator('#task-action-dialog').get_by_role('button',name='Remove',exact=True).click()
                expect(page.locator('#delete-form select[name=scope]')).to_have_value('occurrence')
                page.locator('#delete-dialog').get_by_role('button',name='Remove',exact=True).click()
                expect(task).to_have_count(0)
                expect(page.locator('#agenda-count')).to_have_text('1 of 3 complete')
                assert not errors,errors
                browser.close()
        finally:
            server.shutdown();thread.join(timeout=5)
    print('Task-first Today, task action sheet, keyboard focus, failure recovery, skip/undo, shared views and responsive layout passed.')


if __name__=='__main__':
    run()
