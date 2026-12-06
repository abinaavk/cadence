"""Upgrade from a worker holding obsolete CSS, without clearing personal storage."""
import json
import sys
import tempfile
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from flask import Response
from playwright.sync_api import expect, sync_playwright
from werkzeug.security import generate_password_hash
from werkzeug.serving import make_server

from cadence import create_app
from cadence.db import migrate, tx


def run():
    with tempfile.TemporaryDirectory(prefix='cadence-update-') as tmp:
        app = create_app({'DATABASE': str(Path(tmp) / 'test.sqlite'), 'COOKIE_SECURE': False})
        with app.app_context():
            migrate()
            with tx() as db:
                db.execute("INSERT INTO users(id,slot,name,pw_hash,ct) VALUES ('test',1,'test',?,'2026-12-06')", (generate_password_hash('disposable test password'),))
                db.execute("INSERT INTO settings(uid,ct,ut) VALUES ('test','2026-12-06','2026-12-06')")
        @app.get('/legacy-sw.js')
        def legacy():
            return Response("""
const CACHE='cadence-shell-v6';
self.addEventListener('install',e=>e.waitUntil(caches.open(CACHE).then(c=>c.put('/static/css/base.css',new Response('body{--obsolete-style:1}',{headers:{'Content-Type':'text/css'}}))).then(()=>self.skipWaiting())));
self.addEventListener('activate',e=>e.waitUntil(self.clients.claim()));
self.addEventListener('fetch',e=>{if(new URL(e.request.url).pathname==='/static/css/base.css')e.respondWith(caches.match(e.request));});
""", mimetype='text/javascript')
        server = make_server('127.0.0.1', 0, app, threaded=True)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        errors = []
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch()
                ctx = browser.new_context(viewport={'width': 390, 'height': 844})
                page = ctx.new_page()
                page.on('pageerror', lambda err: errors.append(str(err)))
                base = 'http://127.0.0.1:' + str(server.server_port)
                page.goto(base + '/login')
                page.evaluate("async()=>{await navigator.serviceWorker.register('/legacy-sw.js');await navigator.serviceWorker.ready;}")
                page.wait_for_function('() => navigator.serviceWorker.controller')
                assert page.evaluate("async()=>(await (await fetch('/static/css/base.css')).text()).includes('--obsolete-style')")
                page.reload()
                assert page.evaluate("getComputedStyle(document.body).getPropertyValue('--obsolete-style')") == ''
                page.get_by_label('Username').fill('test')
                page.get_by_label('Password', exact=True).fill('disposable test password')
                page.get_by_role('button', name='Sign in', exact=True).click()
                expect(page.locator('#week-strip button')).to_have_count(7)
                expect(page.locator('#update-app')).to_be_visible(timeout=15000)
                expect(page.locator('#sync-state')).to_contain_text('0 pending')
                page.locator('#update-app').click()
                page.wait_for_function("() => navigator.serviceWorker.controller?.scriptURL.endsWith('/sw.js')")
                page.reload()
                page.wait_for_function("async()=>!(await caches.keys()).includes('cadence-shell-v6')")
                expect(page.locator('#week-strip button')).to_have_count(7)
                assert page.evaluate("getComputedStyle(document.body).getPropertyValue('--obsolete-style')") == ''
                ctx.set_offline(True)
                page.reload()
                expect(page.locator('#week-strip button')).to_have_count(7)
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
                Path('output').mkdir(exist_ok=True)
                page.evaluate('() => document.activeElement.blur()')
                page.screenshot(path='output/cadence-cache-upgrade-mobile.png', full_page=True)
                assert not errors, errors
                browser.close()
        finally:
            server.shutdown()
            thread.join(timeout=5)
    print(json.dumps({'result':'passed','checks':['stale CSS reproduced','new CSS bypasses legacy cache','worker update accepted','old cache retired','offline reload preserves layout','no page errors']}))


if __name__ == '__main__':
    run()
