"""Loopback-only web application. All analysis runs in the Python library."""

import argparse
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
import json
from math import degrees
import webbrowser

from .equilibrium import SolverOptions, solve_load
from .inputs import example, panel_from_dict
from .model import as_vector, FIELD_MODELS
from .solver import full_response

ASSETS = {
    "/": ("index.html", "text/html"),
    "/backend.js": ("backend.js", "text/javascript"),
    "/studies.js": ("studies.js", "text/javascript"),
    "/study-view.js": ("study-view.js", "text/javascript"),
    "/crack.js": ("crack.js", "text/javascript"),
    "/diagrams.js": ("diagrams.js", "text/javascript"),
    "/app.js": ("app.js", "text/javascript"),
    "/style.css": ("style.css", "text/css"),
}


def sample(state, equilibrium=None, load=None, restarted=False):
    return {
        "ex_mm_m": state.strain[0] * 1000,
        "ey_mm_m": state.strain[1] * 1000,
        "gxy_mm_m": state.strain[2] * 1000,
        "fx_mpa": state.stress[0],
        "fy_mpa": state.stress[1],
        "vxy_mpa": state.stress[2],
        "steel_x_mpa": state.steel_stress[0],
        "steel_y_mpa": state.steel_stress[1],
        "f1_mpa": state.principal_concrete_stress[0],
        "f2_mpa": state.principal_concrete_stress[1],
        "e1_mm_m": state.principal_strain[0] * 1000,
        "e2_mm_m": state.principal_strain[1] * 1000,
        "angle_deg": degrees(state.principal_angle_rad),
        "crack_mm": state.crack_width_mm,
        "shear_limit_mpa": state.crack_shear_limit_mpa,
        "load_factor": load,
        "residual_mpa": max(map(abs, equilibrium.residual)) if equilibrium else None,
        "iterations": equilibrium.iterations if equilibrium else None,
        "restart": restarted,
    }


def analyze(request: dict) -> dict:
    mode = request["mode"]
    vector = as_vector(request["vector"])
    options = SolverOptions(method=request["method"])
    selected = request["model"]
    mcft = ("mcft2014", "mcft1987")
    models = {"both": mcft, "all": mcft + FIELD_MODELS, "fields": FIELD_MODELS}.get(
        selected, (selected,)
    )
    results = []
    for model in models:
        panel = panel_from_dict(request["panel"], model)
        stop, message, control = "complete", None, None
        if mode == "response":
            limit = request["limit"] / 1000
            if not 0 < limit <= 0.05:
                raise ValueError("Use a strain limit above 0 and at most 50 mm/m.")
            trace = full_response(
                panel, vector, initial_stress=request["initial"], control=request["control"],
                strain_limit=limit, maximum_step=0.0001, max_points=1000, options=options,
            )
            stop, message, control = trace.stop_reason, trace.last_error, trace.control
            rows = [sample(p.equilibrium.state, p.equilibrium, p.load_factor, p.restarted)
                    for p in trace.points]
        elif mode == "stress":
            eq = solve_load(panel, vector, options=options)
            rows = [sample(eq.state, eq)]
        elif mode == "strain":
            rows = [sample(panel.evaluate([v / 1000 for v in vector]))]
        else:
            raise ValueError("Unknown analysis mode.")
        results.append(dict(model=model, rows=rows, stop=stop, error=message, control=control))
    if len({r["control"] for r in results}) > 1:
        raise ValueError("Presets selected different control strains. Choose one explicitly.")
    return {"results": results}


class Handler(BaseHTTPRequestHandler):
    def send(self, body, mime="application/json", status=200):
        if mime == "application/json":
            body = json.dumps(body, allow_nan=False, separators=(",", ":")).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def allowed(self):
        host = f"127.0.0.1:{self.server.server_port}"
        return self.headers.get("Host") == host and self.headers.get("Origin") in (None, "http://" + host)

    def do_GET(self):
        if not self.allowed():
            return self.send_error(403)
        if self.path == "/example":
            return self.send(asdict(panel_from_dict(example())))
        if self.path not in ASSETS:
            return self.send_error(404)
        name, mime = ASSETS[self.path]
        self.send(files("membcheck").joinpath(name).read_bytes(), mime)

    def do_POST(self):
        if not self.allowed() or self.headers.get_content_type() != "application/json":
            return self.send_error(403)
        if self.path not in ("/analyze", "/panel"):
            return self.send_error(404)
        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 0 < length <= 32768:
                raise ValueError("Expected a JSON input up to 32 KiB.")
            request = json.loads(self.rfile.read(length))
            if self.path == "/panel":
                self.send(asdict(panel_from_dict(request)))
            else:
                self.send(analyze(request))
        except (ValueError, TypeError, KeyError, ArithmeticError, RecursionError) as exc:
            self.send({"error": str(exc)}, status=400)


def serve(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args(argv)
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        url = f"http://127.0.0.1:{server.server_port}/"
        print(f"MembCheck is running at {url}  Press Ctrl+C to stop.", flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0
