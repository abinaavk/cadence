"""Repeating definitions, pagination, history preservation and responsive editing."""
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
from cadence.db import get_db, migrate, tx
from cadence.services import tasks


def run():
    with tempfile.TemporaryDirectory(prefix='cadence-routines-') as tmp:
        app = create_app({'DATABASE': str(Path(tmp) / 'test.sqlite'), 'COOKIE_SECURE': False,
                          'PASSWORD_METHOD':'pbkdf2:sha256:1000',
                          'CLOCK': lambda: datetime(2026,12,7,4,tzinfo=timezone.utc)})
        with app.app_context():
            migrate()
            with tx() as db:
                db.execute("INSERT INTO users(id,slot,name,pw_hash,ct) VALUES ('smoke',1,'smoke',?,'2026-12-07')", (generate_password_hash('disposable test password',method=app.config['PASSWORD_METHOD']),))
                db.execute("INSERT INTO settings(uid,ct,ut) VALUES ('smoke','2026-12-07','2026-12-07')")
                # An ordinary organizing label is intentionally independent of repetition.
                rules=[('Daily reading',{'kind':'daily'}),('Wednesday revision',{'kind':'weekdays','weekdays':4}),('Weekly walk',{'kind':'weekly','weekdays':64}),('Every third day',{'kind':'interval','step_days':3}),('Monthly review',{'kind':'monthly','month_day':31}),('Future routine',{'kind':'daily','anchor_date':'2027-01-01'}),('Ended routine',{'kind':'daily','anchor_date':'2026-11-01','end_date':'2026-11-03'})]
                for title,rule in rules:
                    tasks.create(db,{'title':title,'cadence':'once','due_time':'18:00','rule':{'anchor_date':'2026-12-07',**rule}},'smoke')
                for i in range(201):
                    tasks.create(db,{'title':'One-off '+str(i),'cadence':'day','rule':{'kind':'none','anchor_date':'2026-12-07'}},'smoke')
                last=tasks.create(db,{'title':'Last-page routine','rule':{'kind':'daily','anchor_date':'2026-12-07'}},'smoke')
                occ=db.execute('SELECT id FROM occurrences WHERE tid=? LIMIT 1',(last['id'],)).fetchone()
                tasks.mutate_occurrence(db,occ['id'],{'base_ver':1},'smoke','completion')
                db.execute("UPDATE tasks SET ct='2026-12-08' WHERE id=?",(last['id'],))
            before=[tuple(r) for r in get_db().execute('SELECT * FROM occurrences WHERE tid=?',(last['id'],))]
            events=[tuple(r) for r in get_db().execute('SELECT * FROM events')]
        server=make_server('127.0.0.1',0,app,threaded=True)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            with sync_playwright() as p:
                browser=p.chromium.launch()
                ctx=browser.new_context(viewport={'width':390,'height':844})
                page=ctx.new_page();errors=[]
                page.on('pageerror',lambda err:errors.append(str(err)))
                root='http://127.0.0.1:'+str(server.server_port)
                page.goto(root+'/login');page.get_by_label('Username').fill('smoke');page.get_by_label('Password',exact=True).fill('disposable test password');page.get_by_role('button',name='Sign in',exact=True).click()
                page.wait_for_url('**/today')
                page.goto(root+'/routines')
                expect(page.locator('#routine-section')).to_be_visible()
                expect(page.locator('#view-title')).to_have_text('Tasks')
                expect(page.locator('#routines-heading')).to_have_text('Tasks')
                expect(page.locator('#repeating-list article')).to_have_count(8)
                expect(page.locator('#repeating-list')).not_to_contain_text('One-off')
                expect(page.locator('#repeating-list')).to_contain_text('Wed')
                expect(page.locator('#repeating-list')).to_contain_text('Every Sun')
                expect(page.locator('#repeating-list')).to_contain_text('Monthly · day 31')
                expect(page.locator('#repeating-list')).to_contain_text('Ended 2026-11-03')
                expect(page.locator('#repeating-list')).to_contain_text('Starts 2027-01-01')
                with app.app_context():
                    assert events==[tuple(r) for r in get_db().execute('SELECT * FROM events')]
                for theme in ['light','dark']:
                    page.evaluate('t=>document.documentElement.dataset.theme=t',theme)
                    for width in [320,390,768,1365,1920]:
                        page.set_viewport_size({'width':width,'height':900})
                        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),(width,theme)
                        nav=page.get_by_role('navigation').get_by_role('link',name='Tasks',exact=True)
                        expect(nav).to_be_visible()
                        expect(nav).to_have_attribute('aria-current','page')
                        expect(nav).to_have_attribute('href','/routines')
                        for b in page.locator('#repeating-list button').all():
                            assert b.bounding_box()['height']>=44
                        if width in [390,1365]:page.screenshot(path='output/cadence-routines-'+theme+'-'+str(width)+'.png',full_page=True)
                page.get_by_role('button',name='Edit task Future routine',exact=True).click()
                expect(page.locator('#task-form input[name=effective_date]')).to_have_value('2027-01-01')
                page.keyboard.press('Escape')
                page.get_by_label('Find a task').fill('Wednesday')
                expect(page.locator('#repeating-list article')).to_have_count(1)
                page.get_by_role('button',name='Edit task Wednesday revision',exact=True).click()
                expect(page.locator('#scope-label')).to_be_hidden()
                expect(page.locator('#task-form select[name=kind]')).to_have_value('weekdays')
                expect(page.locator('#editor-title')).to_have_text('Edit task')
                expect(page.get_by_role('button',name='Wednesday',exact=True)).to_have_attribute('aria-pressed','true')
                page.locator('#task-form').get_by_label('Title',exact=True).fill('Wednesday science')
                page.get_by_role('button',name='Save task',exact=True).click()
                expect(page.locator('#editor')).to_be_hidden()
                expect(page.locator('#repeating-list')).to_contain_text('Wednesday science')
                page.get_by_label('Find a task').fill('Last-page')
                page.get_by_role('button',name='Edit task Last-page routine',exact=True).click()
                page.locator('#task-form').get_by_label('Title',exact=True).fill('Last-page updated')
                page.get_by_role('button',name='Save task',exact=True).click()
                expect(page.locator('#editor')).to_be_hidden()
                with app.app_context():
                    old=[r for r in before if r[0]==occ['id']][0]
                    row=tuple(get_db().execute('SELECT * FROM occurrences WHERE id=?',(occ['id'],)).fetchone())
                    assert old==row
                page.get_by_label('Find a task').fill('')
                page.locator('#add-routine').click()
                expect(page.locator('#task-form select[name=kind]')).to_have_value('daily')
                expect(page.locator('#editor-title')).to_have_text('Add task')
                page.locator('#task-form').get_by_label('Title',exact=True).fill('New routine')
                page.get_by_role('button',name='Save task',exact=True).click()
                expect(page.locator('#repeating-list article')).to_have_count(9)
                page.get_by_label('Find a task').fill('New routine')
                page.get_by_role('button',name='Edit task New routine',exact=True).click()
                page.locator('#task-form select[name=kind]').select_option('none')
                page.get_by_role('button',name='Save task',exact=True).click()
                expect(page.locator('#repeating-list article')).to_have_count(0)
                expect(page.locator('#repeating-state')).to_have_text('0 of 8 tasks')
                page.get_by_label('Find a task').fill('')
                # Offline listings remain available; failed uncached reads show retry feedback.
                ctx.set_offline(True)
                page.locator('#refresh-routines').click()
                expect(page.locator('#repeating-state')).to_contain_text('8 of 8 tasks · Saved offline')
                ctx.set_offline(False)
                page.route('**/api/v1/tasks?*',lambda r:r.fulfill(status=500,content_type='application/json',body=json.dumps({'error':{'message':'Try again.'}})))
                page.locator('#refresh-routines').click()
                expect(page.locator('#repeating-state')).to_contain_text('Could not load tasks.')
                page.unroute('**/api/v1/tasks?*');page.locator('#refresh-routines').click()
                expect(page.locator('#repeating-list article')).to_have_count(8)
                assert not errors,errors
                browser.close()
        finally:server.shutdown()
    print(json.dumps({'result':'passed','checks':['all repeat kinds','one-off exclusion by rule','pagination','future and ended rules','view is read-only','series edit and completed history','create and convert to one-off','search','offline listing','error/retry','320–1920px light/dark']}))

if __name__=='__main__':run()
