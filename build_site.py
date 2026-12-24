"""Assemble a portable page from the shared form and the JavaScript solver."""

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
UI = ROOT / "membcheck"
BROWSER = ROOT / "browser"
PAGE = ROOT / "docs" / "index.html"


def build():
    def read(path):
        return path.read_text(encoding="utf-8")

    form = read(UI / "index.html")
    style = read(UI / "style.css")
    form = form.replace('<link rel="stylesheet" href="/style.css">', f"<style>\n{style}</style>")
    modules = ["crack.js", "studies.js", "diagrams.js", "app.js", "study-view.js"]
    for name in ["backend.js", *modules]:
        form = form.replace(f'<script defer src="/{name}"></script>\n', "")
    config = json.loads(read(UI / "pv20.json"))
    data = csv.reader(read(ROOT / "validation" / "pv20.csv").splitlines())
    lab = [(float(x), float(y)) for series, x, y in data if series == "lab"]
    engine = read(BROWSER / "materials.js") + read(BROWSER / "solver.js")
    scripts = (
        f'<script id="engine">\n{engine}</script>\n'
        f'<script>const pv20 = {json.dumps(config)}; const measurements = {json.dumps(lab)};</script>\n'
        f'<script>\n{read(BROWSER / "local.js")}</script>\n'
    )
    scripts += "".join(f"<script>\n{read(UI / name)}</script>\n" for name in modules)
    return form.replace("</body>", scripts + "</body>")


if __name__ == "__main__":
    PAGE.parent.mkdir(exist_ok=True)
    PAGE.write_text(build(), encoding="utf-8", newline="\n")
    print(f"Built {PAGE.name} ({PAGE.stat().st_size:,} bytes)")
