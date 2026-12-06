"""Critical editor smoke flow against a disposable live Flask server.

Run manually: .venv/bin/python tests/smoke_browser.py
"""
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
    with tempfile.TemporaryDirectory(prefix="cadence-browser-") as tmp:
        app = create_app({"DATABASE": str(Path(tmp) / "smoke.sqlite"), "COOKIE_SECURE": False,
                          "CLOCK": lambda: datetime(2026, 12, 7, 4, tzinfo=timezone.utc)})
        with app.app_context():
            migrate()
            with tx() as db:
                db.execute("INSERT INTO users(id,slot,name,pw_hash,ct) VALUES ('smoke',1,'smoke',?,'2026-12-07')", (generate_password_hash("disposable smoke password", method=app.config["PASSWORD_METHOD"]),))
                db.execute("INSERT INTO settings(uid,ct,ut) VALUES ('smoke','2026-12-07','2026-12-07')")
        server = make_server("127.0.0.1", 0, app, threaded=True)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        errors = []
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch()
                page = browser.new_page(viewport={"width": 390, "height": 844})
                page.on("pageerror", lambda err: errors.append(str(err)))
                def set_theme(value):
                    previous = page.url
                    page.locator('.navigation a[href="/settings"]').click()
                    page.get_by_role('tab',name='General',exact=True).click()
                    page.locator('#theme-setting').select_option(value)
                    expect(page.locator('html')).to_have_attribute('data-theme',value)
                    page.goto(previous)

                page.goto("http://127.0.0.1:" + str(server.server_port) + "/login")
                page.evaluate("async () => { await document.fonts.ready; }")
                assert page.evaluate("document.fonts.check('15px \"DM Sans Variable\"')")
                page.screenshot(path="output/cadence-folio-login-mobile.png")
                page.get_by_label("Username").fill("smoke")
                page.get_by_label("Password", exact=True).fill("disposable smoke password")
                page.get_by_role("button", name="Sign in", exact=True).click()
                expect(page.get_by_role("heading", name="Today", exact=True)).to_be_visible()
                expect(page.locator('#week-strip button')).to_have_count(7)
                expect(page.locator('#week-strip [aria-pressed="true"]')).to_have_attribute('aria-label','Monday, 7 December')
                page.screenshot(path='output/cadence-redesign-empty-mobile.png')
                page.get_by_role("button", name="Add your first task", exact=True).click()
                assert page.locator('#editor').bounding_box()['height'] == 844
                page.locator("#task-form").get_by_label("Title", exact=True).fill("Physics revision")
                page.locator('#task-form select[name="kind"]').select_option("weekdays")
                page.get_by_role("button", name="Monday", exact=True).click()
                page.get_by_role("button", name="Wednesday", exact=True).click()
                for target in page.locator('.weekdays button').all():
                    assert target.bounding_box()['width'] >= 44
                    assert target.bounding_box()['height'] >= 44
                expect(page.locator("#repeat-summary")).to_have_text("Repeats on Monday and Wednesday only.")
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                Path("output").mkdir(exist_ok=True)
                page.screenshot(path="output/cadence-folio-editor-mobile.png", animations="disabled")
                page.get_by_role("button", name="Save task", exact=True).click()
                expect(page.locator(".task-title")).to_have_text("Physics revision")
                expect(page.locator("#remaining-count")).to_have_text("1")
                expect(page.locator("#search")).to_be_visible()
                page.locator("#search").fill("unmatched search")
                expect(page.get_by_role("heading",name="No matching tasks.",exact=True)).to_be_visible()
                page.locator("#tasks").get_by_role("button",name="Clear filters",exact=True).click()
                expect(page.locator(".task-title")).to_have_text("Physics revision")
                page.locator(".task-title input").check()
                expect(page.locator("#summary")).to_have_text("1 of 1 active tasks complete")
                page.locator(".task-title input").uncheck()
                expect(page.locator("#summary")).to_have_text("0 of 1 active tasks complete")
                page.get_by_role("button",name="Filters",exact=True).click()
                page.locator('#week-strip button').nth(1).click()
                expect(page.locator('#date')).to_have_value('2026-12-08')
                expect(page.locator('#week-strip button').nth(1)).to_be_focused()
                expect(page.locator("#summary")).to_have_text("No tasks scheduled for this day.")
                expect(page.locator(".task")).to_have_count(0)
                page.locator('#week-strip button').nth(2).click()
                expect(page.locator('#date')).to_have_value('2026-12-09')
                expect(page.locator(".task-title")).to_have_text("Physics revision")
                page.set_viewport_size({"width": 1365, "height": 900})
                page.screenshot(path="output/cadence-core-desktop.png", full_page=True)
                # Existing-task editing must expose the explicit scope choice.
                page.get_by_role("button", name="Edit", exact=True).click()
                expect(page.locator("#series-fields")).to_be_hidden()
                page.locator('#task-form select[name="scope"]').select_option("series")
                expect(page.get_by_role("button", name="Monday", exact=True)).to_have_attribute("aria-pressed", "true")
                expect(page.get_by_role("button", name="Wednesday", exact=True)).to_have_attribute("aria-pressed", "true")
                page.get_by_role("button", name="Friday", exact=True).click()
                page.get_by_role("button", name="Save task", exact=True).click()
                expect(page.locator("#editor")).not_to_be_visible()
                page.locator("#date").fill("2026-12-11")
                expect(page.locator(".task-title")).to_have_text("Physics revision")
                page.locator('.navigation a[href="/week"]').click()
                expect(page.locator('.week-day')).to_have_count(7)
                first = page.locator('.week-day').first.locator('.task').first
                first.get_by_role('button', name='Move', exact=True).click()
                page.locator('#move-form input[name="plan_date"]').fill('2026-12-08')
                page.get_by_role('button', name='Move task', exact=True).click()
                expect(page.locator('#day-2026-12-08 .task')).to_have_count(1)
                page.locator('#day-2026-12-08 .task').drag_to(page.locator('#day-2026-12-10 h2'))
                expect(page.locator('#day-2026-12-10 .task')).to_have_count(1)
                expect(page.locator('#day-2026-12-08 .task')).to_have_count(0)
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
                page.screenshot(path='output/cadence-folio-week-desktop.png', full_page=True)
                page.locator('.navigation a[href="/month"]').click()
                expect(page.locator('.month-cell')).to_have_count(31)
                page.locator('.month-cell').nth(6).click()
                expect(page.locator('#day-tasks .task')).to_have_count(1)
                page.set_viewport_size({'width':390,'height':844})
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
                page.screenshot(path='output/cadence-folio-month-mobile.png', full_page=True)
                page.locator('.navigation a[href="/stats"]').click()
                expect(page.locator('.metric')).to_have_count(3)
                set_theme('dark')
                expect(page.locator('html')).to_have_attribute('data-theme','dark')
                page.reload()
                expect(page.locator('html')).to_have_attribute('data-theme','dark')
                page.emulate_media(reduced_motion='reduce')
                assert page.locator('.metric').first.evaluate("n => getComputedStyle(n).animationName") == 'none'
                page.screenshot(path='output/cadence-folio-stats-dark.png', full_page=True)
                set_theme('light')
                page.locator('.navigation a[href="/today"]').click()
                expect(page.locator('#summary')).to_have_text('No tasks scheduled for this day.')
                # Seed illustrative test data through the public API, never a real account.
                page.evaluate("""async () => {
                  const token = (await (await fetch('/api/v1/auth/csrf')).json()).data.csrf_token;
                  async function create(body) { const res=await fetch('/api/v1/tasks',{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':token},body:JSON.stringify(body)}); if(!res.ok) throw Error(await res.text()); }
                  for (const [title,time,minutes] of [['Read 10 pages','08:00',20],['Practice problems','14:00',30],['Evening walk','18:00',20]]) await create({title,due_time:time,est_min:minutes,priority:title==='Practice problems'?'high':'normal',rule:{kind:'daily',anchor_date:'2026-12-07'}});
                }""")
                page.reload()
                expect(page.locator('.task')).to_have_count(3)
                page.get_by_role('button',name='Filters',exact=True).click()
                page.locator('#filter-priority').select_option('high')
                expect(page.locator('.task')).to_have_count(1)
                page.locator('#filter-priority').select_option('')
                expect(page.locator('.task')).to_have_count(3)
                page.get_by_role('button',name='Filters',exact=True).click()
                page.locator('.task-title input').first.check()
                expect(page.locator('#summary')).to_have_text('1 of 3 active tasks complete')
                expect(page.locator('#remaining-count')).to_have_text('2')
                expect(page.locator('#planned-minutes')).to_have_text('70')
                expect(page.locator('#review-summary')).to_have_text('1 of 3 active tasks complete')
                expect(page.locator('.timeline-section > h2')).to_have_text(['☼Morning1','◒Afternoon1','☾Evening1'])
                assert page.locator('.task-title input').first.evaluate('n => n === document.activeElement')
                page.locator('#notice').evaluate("n => n.textContent = ''")
                page.locator('.task-title input').first.blur()
                page.evaluate('scrollTo(0,0)')
                page.mouse.move(0,0)
                expect(page.locator('#ring-fill')).to_have_attribute('style', 'stroke-dashoffset: 209.544;')
                page.screenshot(path='output/cadence-folio-today-mobile.png')
                assert page.locator('.task-title').first.bounding_box()['y'] < 620
                expect(page.locator('.task-title').filter(has_text='Practice problems')).to_be_visible()
                for width in [320, 768]:
                    page.set_viewport_size({'width':width,'height':900})
                    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
                    assert page.locator('#add').bounding_box()['height'] >= 44
                    assert page.locator('#week-strip button').first.bounding_box()['width'] >= 44
                page.set_viewport_size({'width':390,'height':844})
                set_theme('dark')
                expect(page.locator('html')).to_have_attribute('data-theme','dark')
                page.screenshot(path='output/cadence-folio-today-mobile-dark.png')
                set_theme('light')
                page.set_viewport_size({'width':1365,'height':900})
                page.evaluate('scrollTo(0,0)')
                page.screenshot(path='output/cadence-folio-today-desktop.png', full_page=True)
                # Layout and navigation behave as separate desktop and mobile compositions.
                agenda = page.locator('.agenda-column').bounding_box()
                support = page.locator('#today-overview').bounding_box()
                assert support['x'] > agenda['x'] + agenda['width']
                for width in [320,390,768,1024,1365,1920]:
                    page.set_viewport_size({'width':width,'height':900})
                    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
                    expect(page.locator('#search')).to_be_visible()
                    assert page.locator('#add').bounding_box()['height'] >= 44
                    assert page.locator('#week-strip button').first.bounding_box()['width'] >= 44
                page.set_viewport_size({'width':390,'height':844})
                page.locator('#week-strip button').nth(1).click()
                expect(page.locator('#date')).to_have_value('2026-12-08')
                page.locator('#open-reflection').click()
                page.locator('#review-note').fill('Tuesday has its own note.')
                page.get_by_role('button',name='Save reflection',exact=True).click()
                expect(page.locator('#notice')).to_have_text('Reflection saved.')
                page.locator('#reflection-dialog button[data-close]').first.click()
                page.locator('#week-strip button').first.click()
                page.locator('#open-reflection').click()
                expect(page.locator('#review-note')).to_have_value('')
                page.locator('#reflection-dialog button[data-close]').first.click()
                page.locator('#week-strip button').nth(1).click()
                page.locator('#open-reflection').click()
                expect(page.locator('#review-note')).to_have_value('Tuesday has its own note.')
                page.locator('#reflection-dialog button[data-close]').first.click()
                page.locator('#week-strip button').first.click()
                assert not errors, errors
                browser.close()
        finally:
            server.shutdown()
            thread.join(timeout=5)
        print(json.dumps({"result": "passed", "viewports": ["390x844", "1365x900"], "checks": ["login", "Mon + Wed picker", "save", "complete", "undo", "no Tuesday task", "Wednesday task", "series scope", "add Friday", "week move by date", "calendar historical detail", "theme persistence", "reduced motion", "completion focus", "timeline order", "DM Sans loaded", "empty-day add action", "clear search filters", "daily widgets", "320/768 widths", "44px add action", "week strip click and keyboard focus", "date-specific reflection via day strip", "full-height mobile editor", "320–1920 widths", "desktop supporting column"], "page_errors": errors}))


if __name__ == "__main__":
    run()
