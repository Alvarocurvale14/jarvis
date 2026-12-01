"""EL ÚNICO ARCHIVO QUE TOCA TUS DATOS REALES.

Todo lo que JARVIS lee de tu vida (carpetas, correo, calendario) pasa por aquí.
JARVIS_DEMO se lee SOLO en este archivo. Por defecto: demo (1).
"""
import datetime
import json
import os
import re
import zlib
from pathlib import Path

import config

# ── Carpetas reales, SOLO LECTURA (las elegís en mi/config.json → "carpetas") ─
REAL_FOLDERS = config.carpetas()

ROOT = Path(__file__).resolve().parent.parent
DEMO = os.environ.get("JARVIS_DEMO", "1").strip() != "0"
DEMO_DIR = ROOT / "data" / "demo"
REAL_DIR = ROOT / "data" / "real"
CACHE_DIR = ROOT / "data" / "cache"
MEMORY_DIR = ROOT / "memory" / ("demo" if DEMO else "real")

SKIP_DIRS = {"node_modules", ".git", "__pycache__", ".venv", "venv", ".obsidian", ".trash", ".Trash"}

# Lo que no querés que JARVIS lea (mi/config.json → "excluir", rutas como «carpeta/subcarpeta»).
# No se borra nada: solo JARVIS deja de leerlo.
EXCLUDE_PREFIXES = list(config.get("excluir") or [])
EXCLUDE_DIR_NAMES = {"_revision", "revision", "revision-g", "rev", "_trabajo", "muestras", "salidas",
                     "logs", "log-pendiente", "pruebas", "tmp", "respaldo", "_ranking"}
EXCLUDE_FILE_RE = re.compile(r"^(err|out|log)[_\-\d]", re.I)
MAX_BYTES = 2 * 1024 * 1024
EXTS = {".md", ".txt", ".pdf"}


def mode():
    return "demo" if DEMO else "real"


def folders():
    """Lista de (etiqueta, ruta) que se leen."""
    if DEMO:
        return [("demo", str(DEMO_DIR / "vault"))]
    return [(Path(f).name.lstrip("_") or f, f) for f in REAL_FOLDERS]


def today():
    """En demo, 'hoy' es la fecha fija guardada en los datos."""
    if DEMO:
        try:
            meta = json.loads((DEMO_DIR / "meta.json").read_text("utf-8"))
            return datetime.date.fromisoformat(meta["hoy"])
        except Exception:
            pass
    return datetime.date.today()


def profile():
    """mi/perfil.md (quién soy). En demo, el perfil inventado de los datos de demo."""
    p = DEMO_DIR / "perfil.md" if DEMO else ROOT / "mi" / "perfil.md"
    try:
        return p.read_text("utf-8")
    except Exception:
        return ""


# ── Archivos de las carpetas ────────────────────────────────────────────────
def list_files():
    """Devuelve (archivos, saltados). Cada archivo: dict(root, label, rel, path, size, mtime)."""
    files, skipped = [], []
    for label, base in folders():
        if not os.path.isdir(base):
            skipped.append({"rel": base, "motivo": "carpeta no existe"})
            continue
        for dirpath, dirnames, filenames in os.walk(base):
            reldir = label + "/" + os.path.relpath(dirpath, base)
            dirnames[:] = [d for d in dirnames
                           if d not in SKIP_DIRS and not d.startswith(".")
                           and (DEMO or (d not in EXCLUDE_DIR_NAMES and not any(
                               os.path.normpath(reldir + "/" + d).startswith(p) for p in EXCLUDE_PREFIXES)))]
            for fn in filenames:
                ext = os.path.splitext(fn)[1].lower()
                if ext not in EXTS or fn.startswith(".") or (not DEMO and EXCLUDE_FILE_RE.match(fn)):
                    continue
                full = os.path.join(dirpath, fn)
                try:
                    st = os.stat(full)
                except OSError:
                    continue
                rel = label + "/" + os.path.relpath(full, base)
                if st.st_size > MAX_BYTES:
                    skipped.append({"rel": rel, "motivo": "más de 2 MB"})
                    continue
                files.append({"label": label, "rel": rel, "path": full,
                              "size": st.st_size, "mtime": int(st.st_mtime)})
    return files, skipped


def read_file(path):
    """Lee un archivo en texto. Para PDF devuelve '' si no tiene texto extraíble."""
    if path.lower().endswith(".pdf"):
        return pdf_text(path)
    with open(path, "rb") as fh:
        raw = fh.read(MAX_BYTES)
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("latin-1", "replace")


_STREAM = re.compile(rb"<<(.*?)>>\s*stream\r?\n(.*?)\r?\nendstream", re.S)
_TEXTOP = re.compile(rb"\((?:\\.|[^\\)])*\)\s*(?:Tj|'|\")|\[(?:[^\]]*)\]\s*TJ|T\*|Td|TD", re.S)
_STR = re.compile(rb"\(((?:\\.|[^\\)])*)\)", re.S)


def _unescape(s):
    out, i = bytearray(), 0
    while i < len(s):
        c = s[i]
        if c == 0x5C and i + 1 < len(s):
            n = s[i + 1]
            m = {ord("n"): 10, ord("r"): 13, ord("t"): 9, ord("b"): 8, ord("f"): 12}
            if n in m:
                out.append(m[n]); i += 2; continue
            if 0x30 <= n <= 0x37:
                j = i + 1; oct_ = b""
                while j < len(s) and len(oct_) < 3 and 0x30 <= s[j] <= 0x37:
                    oct_ += bytes([s[j]]); j += 1
                out.append(int(oct_, 8) & 255); i = j; continue
            out.append(n); i += 2; continue
        out.append(c); i += 1
    return out.decode("latin-1")


def pdf_text(path):
    """Texto de un PDF con la librería estándar. Los escaneados devuelven ''."""
    try:
        with open(path, "rb") as fh:
            data = fh.read(MAX_BYTES)
    except OSError:
        return ""
    chunks = []
    for head, body in _STREAM.findall(data):
        if b"FlateDecode" in head:
            try:
                body = zlib.decompress(body)
            except Exception:
                continue
        elif b"Filter" in head:
            continue
        if b"BT" not in body:
            continue
        for op in _TEXTOP.finditer(body):
            tok = op.group(0)
            if tok in (b"T*",) or tok.endswith(b"Td") or tok.endswith(b"TD"):
                chunks.append("\n" if tok == b"T*" else " ")
                continue
            for s in _STR.findall(tok):
                chunks.append(_unescape(s))
    text = re.sub(r"[ \t]+", " ", "".join(chunks))
    letters = sum(ch.isalpha() for ch in text)
    return text if letters >= 40 else ""


# ── Correo y calendario (exportados a data/real/) ───────────────────────────
def inbox():
    """Lista de correos o None si no está conectado."""
    p = (DEMO_DIR if DEMO else REAL_DIR) / "inbox.json"
    if not p.exists():
        return None
    try:
        data = json.loads(p.read_text("utf-8"))
        return data.get("messages", data) if isinstance(data, dict) else data
    except Exception:
        return None


def calendar():
    """Lista de eventos {inicio, fin, titulo, lugar, nota} o None si no está conectado."""
    base = DEMO_DIR if DEMO else REAL_DIR
    p = base / "calendar.json"
    if p.exists():
        try:
            data = json.loads(p.read_text("utf-8"))
            return data.get("events", data) if isinstance(data, dict) else data
        except Exception:
            return None
    ics = sorted(base.glob("*.ics"))
    if ics:
        return _parse_ics(ics[0].read_text("utf-8", "replace"))
    return None


def _ics_date(v):
    v = v.split(":")[-1].strip()
    try:
        if len(v) == 8:
            return datetime.datetime.strptime(v, "%Y%m%d").isoformat()
        dt = datetime.datetime.strptime(v[:15], "%Y%m%dT%H%M%S")
        if v.endswith("Z"):
            dt = dt.replace(tzinfo=datetime.timezone.utc).astimezone().replace(tzinfo=None)
        return dt.isoformat()
    except ValueError:
        return None


def _parse_ics(text):
    text = re.sub(r"\r?\n[ \t]", "", text)  # despliega líneas
    events = []
    for block in re.findall(r"BEGIN:VEVENT(.*?)END:VEVENT", text, re.S):
        ev = {}
        for line in block.splitlines():
            if ":" not in line:
                continue
            key, val = line.split(":", 1)
            k = key.split(";")[0].upper()
            val = val.replace("\\n", "\n").replace("\\,", ",").replace("\\;", ";")
            if k == "DTSTART":
                ev["inicio"] = _ics_date(line)
            elif k == "DTEND":
                ev["fin"] = _ics_date(line)
            elif k == "SUMMARY":
                ev["titulo"] = val
            elif k == "LOCATION":
                ev["lugar"] = val
            elif k == "DESCRIPTION":
                ev["nota"] = val[:500]
        if ev.get("inicio"):
            events.append(ev)
    events.sort(key=lambda e: e["inicio"])
    return events


# ── Memoria (la escribe memory.py, aquí solo la ruta) ──────────────────────
def memory_dir():
    MEMORY_DIR.mkdir(parents=True, exist_ok=True)
    return MEMORY_DIR
