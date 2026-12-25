"""Build a portable page with a downloadable copy of its editable sources."""

import base64
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parent
UI = ROOT / "membcheck"
BROWSER = ROOT / "browser"
PAGE = ROOT / "docs" / "index.html"
MODULES = ("crack.js", "studies.js", "diagrams.js", "app.js", "study-view.js")
ZIP_URL = "data:application/zip;base64,"


def read(path):
    return path.read_text(encoding="utf-8")


def browser_source():
    paths = [ROOT / name for name in ("LICENSE", "NOTICE", "METHODS.md", "build_site.py")]
    paths.extend(UI / name for name in ("index.html", "style.css", "pv20.json", *MODULES))
    paths.extend(BROWSER / name for name in ("materials.js", "solver.js", "local.js"))
    return {path.relative_to(ROOT).as_posix(): read(path).encode() for path in paths}


def source_zip():
    stream = BytesIO()
    with ZipFile(stream, "w") as archive:
        for name, content in browser_source().items():
            info = ZipInfo(name)  # Stable timestamp for reproducible builds.
            info.create_system = 3
            archive.writestr(info, content, compress_type=ZIP_DEFLATED)
    return base64.b64encode(stream.getvalue()).decode("ascii")


def build(source=None):
    form = read(UI / "index.html")
    notice = read(ROOT / "NOTICE").strip()
    form = form.replace("<html", f"<!--\n{notice}\n-->\n<html", 1)
    download = f'<a download="MembCheck-browser.zip" href="{ZIP_URL}{source or source_zip()}">Download source</a>'
    form = form.replace("<!-- browser source -->", " · " + download)
    style = read(UI / "style.css")
    form = form.replace('<link rel="stylesheet" href="/style.css">', f"<style>\n{style}</style>")
    for name in ("backend.js", *MODULES):
        form = form.replace(f'<script defer src="/{name}"></script>\n', "")
    config = json.loads(read(UI / "pv20.json"))
    engine = read(BROWSER / "materials.js") + read(BROWSER / "solver.js")
    scripts = (
        f'<script id="engine">\n{engine}</script>\n'
        f'<script>const pv20 = {json.dumps(config)};</script>\n'
        f'<script>\n{read(BROWSER / "local.js")}</script>\n'
    )
    scripts += "".join(f"<script>\n{read(UI / name)}</script>\n" for name in MODULES)
    return form.replace("</body>", scripts + "</body>")


def current_build():
    # Compression output can differ across zlib releases. Compare the actual files.
    html = read(PAGE)
    if ZIP_URL not in html:
        return False
    source = html.split(ZIP_URL, 1)[1].split('"', 1)[0]
    with ZipFile(BytesIO(base64.b64decode(source, validate=True))) as archive:
        files = {name: archive.read(name) for name in archive.namelist()}
    return files == browser_source() and html == build(source)


if __name__ == "__main__":
    PAGE.parent.mkdir(exist_ok=True)
    PAGE.write_text(build(), encoding="utf-8", newline="\n")
    print(f"Built {PAGE.name} ({PAGE.stat().st_size:,} bytes)")
