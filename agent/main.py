"""JARVIS · servidor y API (solo librería estándar)."""
import json
import mimetypes
import os
import sys
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402
import data  # noqa: E402
import vault as vault_mod  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
UI = ROOT / "ui"
PORT = int(os.environ.get("JARVIS_PORT") or config.get("puerto") or 8791)
HOST = os.environ.get("JARVIS_HOST", "127.0.0.1")
MAX_BODY = 25 * 1024 * 1024


def load_env():
    """Lee .env sin pisar lo que ya esté en el entorno. Nunca lo imprime."""
    p = ROOT / ".env"
    if not p.exists():
        return
    for line in p.read_text("utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


load_env()
VAULT = vault_mod.Vault()
APP = {"started": time.time(), "vault": VAULT}

# los módulos de los pasos siguientes se enchufan aquí si existen
ROUTES_GET, ROUTES_POST = {}, {}


def route(method, path):
    def deco(fn):
        (ROUTES_GET if method == "GET" else ROUTES_POST)[path] = fn
        return fn
    return deco


@route("GET", "/api/status")
def api_status(q, body):
    st = {"modo": data.mode(), "hoy": data.today().isoformat(), "vault_listo": VAULT.ready,
          "vault_error": VAULT.error, "puerto": PORT, "asistente": config.get("asistente"),
          "instalado": config.instalado()}
    if VAULT.ready:
        st["stats"] = VAULT.stats()
    for hook in APP.get("status_hooks", []):
        try:
            st.update(hook())
        except Exception as e:
            st.setdefault("errores", []).append(str(e))
    return st


@route("GET", "/tema.css")
def tema(q, body):
    """Tus colores (mi/config.json → colores) encima del estilo base."""
    c = config.get("colores") or {}
    fondo, acento, suave = c.get("fondo", "#07060b"), c.get("acento", "#8b5cf6"), c.get("acento_suave", "#b79bff")
    h = acento.lstrip("#")
    try:
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    except Exception:
        r, g, b = 139, 92, 246
    css = (":root{--bg:%s;--accent:%s;--accent-soft:%s;--accent-glow:rgba(%d,%d,%d,.28)}\n"
           "html,body{background:%s}\n") % (fondo, acento, suave, r, g, b, fondo)
    return css.encode("utf-8"), "text/css; charset=utf-8"


@route("GET", "/api/graph")
def api_graph(q, body):
    if not VAULT.ready:
        return {"cargando": True, "error": VAULT.error}
    g = VAULT.graph()
    g["top"] = VAULT.top(15)
    g["saltados"] = VAULT.skipped[:400]
    return g


@route("GET", "/api/note")
def api_note(q, body):
    if not VAULT.ready:
        return {"error": "el mapa todavía carga"}
    try:
        i = int(q.get("id", ["-1"])[0])
    except ValueError:
        i = -1
    if not 0 <= i < len(VAULT.nodes):
        name = q.get("name", [""])[0]
        r = VAULT.resolve(name) if name else None
        if r is None:
            return {"error": "no existe esa nota"}
        i = r
    return VAULT.note(i)


@route("GET", "/api/search")
def api_search(q, body):
    return {"resultados": VAULT.search(q.get("q", [""])[0], k=int(q.get("k", ["8"])[0]))}


class Handler(BaseHTTPRequestHandler):
    server_version = "JARVIS/1"

    def log_message(self, fmt, *args):
        if os.environ.get("JARVIS_LOG"):
            sys.stderr.write("%s %s\n" % (self.address_string(), fmt % args))

    def _send(self, code, payload, ctype="application/json; charset=utf-8", extra=None):
        if not isinstance(payload, (bytes, bytearray)):
            payload = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(payload)

    def _static(self, path):
        if path in ("/", ""):
            path = "/index.html"
        f = (UI / path.lstrip("/")).resolve()
        if not str(f).startswith(str(UI.resolve())) or not f.is_file():
            return self._send(404, {"error": "no encontrado"})
        ctype = mimetypes.guess_type(str(f))[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "image/svg+xml"):
            ctype += "; charset=utf-8"
        self._send(200, f.read_bytes(), ctype)

    def _dispatch(self, table, body):
        u = urlparse(self.path)
        fn = table.get(u.path)
        if fn is None:
            if self.command == "GET":
                return self._static(u.path)
            return self._send(404, {"error": "no encontrado"})
        try:
            res = fn(parse_qs(u.query), body)
            if isinstance(res, tuple):  # (bytes, content-type)
                return self._send(200, res[0], res[1])
            self._send(200, res)
        except Exception as e:
            traceback.print_exc()
            self._send(500, {"error": "%s: %s" % (type(e).__name__, e)})

    def _trusted(self, post):
        """Solo esta página: Host local (contra DNS rebinding) y, en POST, el encabezado X-Jarvis
        que una web ajena no puede mandar sin permiso (JARVIS ejecuta cosas: nadie más le da órdenes)."""
        host = (self.headers.get("Host") or "").lower()
        if host not in ("localhost:%d" % PORT, "127.0.0.1:%d" % PORT, "[::1]:%d" % PORT):
            return False
        if post:
            origin = self.headers.get("Origin")
            if self.headers.get("X-Jarvis") != "1":
                return False
            if origin and origin.lower() not in ("http://localhost:%d" % PORT, "http://127.0.0.1:%d" % PORT):
                return False
        return True

    def do_GET(self):
        if not self._trusted(False):
            return self._send(403, {"error": "solo desde http://localhost:%d" % PORT})
        self._dispatch(ROUTES_GET, None)

    def do_POST(self):
        if not self._trusted(True):
            return self._send(403, {"error": "pedido rechazado: solo la página de JARVIS puede dar órdenes"})
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BODY:
            return self._send(413, {"error": "demasiado grande"})
        raw = self.rfile.read(n) if n else b""
        ctype = self.headers.get("Content-Type", "")
        body = raw
        if "json" in ctype:
            try:
                body = json.loads(raw.decode("utf-8") or "{}")
            except ValueError:
                return self._send(400, {"error": "JSON inválido"})
        self._dispatch(ROUTES_POST, {"raw": raw, "ctype": ctype} if not isinstance(body, dict) else body)


def plug_modules():
    """Enchufa cerebro, voz y memoria si ya existen (pasos 3-5)."""
    for name in ("api_chat", "api_voice"):
        try:
            mod = __import__(name)
            mod.register(route, APP)
        except ImportError:
            pass


def main():
    threading.Thread(target=VAULT.load, daemon=True).start()
    plug_modules()
    srv = ThreadingHTTPServer((HOST, PORT), Handler)
    print("JARVIS en http://localhost:%d · modo %s · hoy %s" % (PORT, data.mode(), data.today()), flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
