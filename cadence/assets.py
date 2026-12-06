"""Release-specific asset URLs keep styles and relative JS imports together."""
import hashlib
from pathlib import Path

from flask import url_for


def init_assets(app):
    root = Path(app.static_folder)
    paths = sorted(path for path in root.rglob("*") if path.is_file())
    # Include templates so changing the offline shell also installs a new worker.
    paths += sorted(path for path in (Path(app.root_path) / "templates").rglob("*") if path.is_file())
    digest = hashlib.sha256()
    for path in paths:
        body = path.read_bytes()
        digest.update(str(path.relative_to(app.root_path)).encode())
        digest.update(len(body).to_bytes(8, "big"))
        digest.update(body)
    app.config["ASSET_VERSION"] = digest.hexdigest()[:20]
    app.config["SHELL_ASSETS"] = [str(path.relative_to(root)) for path in paths
                                  if path.is_relative_to(root) and path.name != "sw.js"]

    @app.template_global()
    def asset_url(filename):
        return url_for("pages.asset", ver=app.config["ASSET_VERSION"], filename=filename)
