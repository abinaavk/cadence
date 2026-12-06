import json
import re
from pathlib import Path

from flask import Flask

from cadence.assets import init_assets


def test_release_urls_cover_modules_fonts_and_offline_shell(app):
    client = app.test_client()
    html = client.get('/offline').text
    ver = app.config['ASSET_VERSION']
    prefix = '/assets/' + ver + '/'
    assert prefix + 'css/base.css' in html
    assert prefix + 'js/app.js' in html
    worker = client.get('/sw.js')
    assert worker.headers['Cache-Control'] == 'no-store'
    assert '__BUILD__' not in worker.text
    urls = json.loads(re.search(r'const ASSETS=(.*);', worker.text)[1])
    assert prefix + 'js/extras.js' in urls
    for url in urls:
        res = client.get(url)
        assert res.status_code == 200, url
        if url.startswith(prefix):
            assert 'immutable' in res.headers['Cache-Control']
    # Relative imports and the CSS font URL stay inside this same release.
    assert client.get(prefix + 'js/api.js').status_code == 200
    assert client.get(prefix + 'fonts/dm-sans-latin.woff2').status_code == 200
    assert client.get('/assets/old-release/css/base.css').status_code == 404
    assert client.get(prefix + '../config.py').status_code == 404


def test_release_changes_with_content_but_not_checkout_directory(tmp_path):
    versions = []
    for folder in ('first', 'second'):
        root = tmp_path / folder
        (root / 'static').mkdir(parents=True)
        (root / 'templates').mkdir()
        (root / 'static' / 'app.js').write_text('same content')
        (root / 'templates' / 'base.html').write_text('same shell')
        app = Flask(__name__, root_path=str(root))
        init_assets(app)
        versions.append(app.config['ASSET_VERSION'])
    assert versions[0] == versions[1]
    (Path(app.static_folder) / 'app.js').write_text('new content')
    init_assets(app)
    assert app.config['ASSET_VERSION'] != versions[0]
    before = app.config['ASSET_VERSION']
    (Path(app.root_path) / 'templates' / 'base.html').write_text('new shell')
    init_assets(app)
    assert app.config['ASSET_VERSION'] != before
