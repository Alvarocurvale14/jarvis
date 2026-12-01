"""El cerebro: la llamada a `claude -p`, la sesión, el calentamiento y el respaldo.

Claude no ejecuta nada: el servidor ya corrió la herramienta y le pasa el resultado.
Usa tu suscripción (sin ANTHROPIC_API_KEY), modelo y esfuerzo fijos en el comando.
"""
import collections
import json
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

import config
import data
import ejecutor
import memory
import tools

ROOT = Path(__file__).resolve().parent.parent
PROMPT = Path(__file__).resolve().parent / "prompt.md"
SALA = Path(__file__).resolve().parent / "sala"  # la charla corre acá adentro: .claude/settings.json le prohíbe Bash, Edit, Write y leer .env
CLAUDE_BIN = os.environ.get("JARVIS_CLAUDE_BIN") or shutil.which("claude") or os.path.expanduser("~/.local/bin/claude")
TIMEOUT, TIMEOUT_WEB = 25, 60
MAX_TURNS = 10

STATE = {"ok": None, "detalle": "calentando…", "warm_ms": None, "ultimo_ms": None}


# ── la llamada ──────────────────────────────────────────────────────────────
def system_prompt():
    mem = memory.recent(25)
    hoy = data.today()
    base = PROMPT.read_text("utf-8").replace("{ASISTENTE}", config.get("asistente") or "JARVIS").replace("{TONO}", config.get("tono") or "")
    parts = [base, "# QUIÉN SOY\n" + (data.profile() or "(sin perfil)")]
    if mem:
        parts.append("# MEMORIA (cosas que pidió recordar)\n" + "\n".join("- %s: %s" % (m["fecha"], m["texto"]) for m in mem))
    parts.append("# HOY\n%s%s" % (hoy.isoformat(), " (modo DEMO: datos inventados)" if data.mode() == "demo" else ""))
    return "\n\n".join(parts)


def run_claude(message, session_id=None, web=False, timeout=None):
    """Devuelve (dict de salida de claude | None, error | None, ms)."""
    if not os.path.exists(CLAUDE_BIN):
        return None, "no encuentro el comando claude", 0
    # el prompt de sistema va en un archivo y la pregunta por stdin: en Windows los argumentos largos se rompen
    data.CACHE_DIR.mkdir(parents=True, exist_ok=True)
    sysfile = data.CACHE_DIR / ("sistema-%s.md" % os.urandom(4).hex())
    sysfile.write_text(system_prompt(), "utf-8")
    cmd = [CLAUDE_BIN, "-p", "--output-format", "json", "--model", "sonnet", "--effort", "low",
           "--safe-mode", "--system-prompt-file", str(sysfile), "--tools", "WebSearch,WebFetch" if web else ""]
    if web:
        cmd += ["--allowedTools", "WebSearch,WebFetch"]
    if session_id:
        cmd += ["--resume", session_id]
    env = dict(os.environ)
    env.pop("ANTHROPIC_API_KEY", None)  # que use la suscripción y no cobre aparte
    env["MAX_THINKING_TOKENS"] = os.environ.get("JARVIS_THINKING", "0")  # sin razonamiento extendido: responde, no delibera
    t0 = time.time()
    try:
        p = subprocess.run(cmd, input=message, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           env=env, cwd=str(SALA), timeout=timeout or (TIMEOUT_WEB if web else TIMEOUT))
    except subprocess.TimeoutExpired:
        return None, "tardó más de %d s" % (timeout or (TIMEOUT_WEB if web else TIMEOUT)), int((time.time() - t0) * 1000)
    finally:
        try:
            sysfile.unlink()
        except Exception:
            pass
    ms = int((time.time() - t0) * 1000)
    try:
        out = json.loads(p.stdout)
    except ValueError:
        err = (p.stderr or p.stdout or "sin salida").strip().splitlines()
        return None, "salida inválida: " + (err[-1][:160] if err else "?"), ms
    if out.get("is_error"):
        return out, "error de claude: " + str(out.get("result") or out.get("subtype"))[:160], ms
    return out, None, ms


# ── la respuesta: JSON dentro del texto, validado aquí ─────────────────────
SPEECH_SUBS = [
    (r"(\d)\s*%", r"\1 por ciento"), (r"%", " por ciento"), (r"\bUS\$\s*", "dólares "), (r"\bUSD\b", "dólares"),
    (r"€", " euros"), (r"≈\s*", "unos "), (r"→|->", ", "), (r"\s&\s", " y "), (r"\$\s*(\d)", r"\1"),
    (r"[*_#`>|~\[\]{}]", ""), (r"\s/\s", " o "), (r"\s+", " "),
]


def clean_speech(text):
    t = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", str(text or ""))
    t = re.sub(r"^\s*[-•]\s*", "", t, flags=re.M)
    for a, b in SPEECH_SUBS:
        t = re.sub(a, b, t)
    t = re.sub(r"[\U0001F300-\U0001FAFF☀-➿]", "", t).strip()
    words = t.split()
    if len(words) > 25:
        # nunca dejar una frase a medias: final de oración dentro de 25 palabras,
        # si no, se tolera hasta 34 para terminarla; si no, se corta en la última coma
        def last_end(s):
            return max(s.rfind(". "), s.rfind("? "), s.rfind("! "), len(s) - 1 if s[-1:] in ".?!" else -1)
        cut = " ".join(words[:25])
        end = last_end(cut + " ")
        if end > 40:
            return cut[: end + 1]
        longer = " ".join(words[:34])
        end = last_end(longer + " ")
        if end > len(cut) - 1:
            return longer[: end + 1]
        comma = max(cut.rfind(", "), cut.rfind("; "), cut.rfind(": "))
        return (cut[:comma] if comma > 40 else cut.rstrip(",;:")) + "."
    return t


def parse_answer(text):
    t = (text or "").strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)
    obj = None
    a, b = t.find("{"), t.rfind("}")
    if a != -1 and b > a:
        try:
            obj = json.loads(t[a:b + 1])
        except ValueError:
            obj = None
    if not isinstance(obj, dict):
        return {"di": clean_speech(t[:300]), "detalle": "", "recordar": None, "plan": None, "formato_ok": False, "relevante": True,
                "tarea": None, "plata": False}
    plan = obj.get("plan")
    if not isinstance(plan, list):
        plan = None
    else:
        plan = [p if isinstance(p, dict) else {"que": str(p)} for p in plan][:5]
    rec = obj.get("recordar")
    rec = rec.strip() if isinstance(rec, str) and rec.strip() and rec.strip().lower() != "null" else None
    det = obj.get("detalle")
    tarea = obj.get("tarea")
    tarea = tarea.strip() if isinstance(tarea, str) and tarea.strip() and tarea.strip().lower() != "null" else None
    return {"di": clean_speech(obj.get("di", "")), "detalle": det if isinstance(det, str) else "",
            "recordar": rec, "plan": plan, "formato_ok": True, "relevante": obj.get("relevante") is not False,
            "tarea": tarea, "plata": obj.get("plata") is True}


# ── sesiones ────────────────────────────────────────────────────────────────
class Session:
    def __init__(self):
        self.claude_id = None
        self.turns = collections.deque(maxlen=MAX_TURNS)  # para el respaldo
        self.last_tool = None
        self.pending = None  # tarea que espera tu «sí»
        self.lock = threading.Lock()


SESSIONS = collections.OrderedDict()
SLOCK = threading.Lock()


def session(cid):
    with SLOCK:
        s = SESSIONS.get(cid)
        if s is None:
            s = SESSIONS[cid] = Session()
            while len(SESSIONS) > 30:
                SESSIONS.popitem(last=False)
        return s


def _history_text(s):
    return "\n".join("Usuario: %s\nJARVIS: %s" % (q, a) for q, a in s.turns)


# ── preguntar ───────────────────────────────────────────────────────────────
def ask(cid, question, vault):
    s = session(cid)
    with s.lock:
        t0 = time.time()
        if s.pending:
            quick = _answer_pending(s, question)
            if quick:
                quick["ms_total"] = int((time.time() - t0) * 1000)
                return quick
        tool, why = tools.route(question, vault, s.last_tool)
        res = tools.run(tool, question, vault) if tool else None
        ms_tool = int((time.time() - t0) * 1000)
        card = res.get("card") if res else None
        web = bool(res and res.get("web"))

        msg = []
        if res:
            msg.append('<herramienta nombre="%s">\n%s\n</herramienta>' % (tool, res["context"]))
            if card:
                msg.append("TARJETA_PINTADA: la pantalla ya muestra este resultado; tu \"detalle\" va vacío.")
            if tool == "buscar_en_mi_cerebro":
                msg.append("En \"di\" nombrá corto el archivo de donde sale (ej.: «según la lección del 26/10»).")
            if res.get("wants_plan"):
                msg.append("El plan ES la tarjeta: \"detalle\" vacío.")
        msg.append("Pregunta: " + question)
        message = "\n\n".join(msg)

        out, err, ms_claude = run_claude(message, s.claude_id, web=web)
        if err and s.claude_id and out is None and "tardó" not in err:
            # la sesión se perdió: nueva sesión con los últimos turnos del servidor
            hist = _history_text(s)
            out, err, ms2 = run_claude(("Conversación hasta ahora:\n%s\n\n" % hist if hist else "") + message, None, web=web)
            ms_claude += ms2
        payload = {"herramienta": tool, "por_que": why, "card": card, "fuentes": res.get("sources", []) if res else [],
                   "ms_herramienta": ms_tool, "ms_cerebro": ms_claude, "web": web,
                   "no_conectado": res.get("no_conectado") if res else None}

        if err or out is None:
            STATE.update(ok=False, detalle=err)
            payload.update(fallback(question, vault, tool, card, err))
        else:
            STATE.update(ok=True, detalle="sonnet · esfuerzo bajo", ultimo_ms=ms_claude)
            s.claude_id = out.get("session_id") or s.claude_id
            u = out.get("usage") or {}
            payload.update(tokens_salida=u.get("output_tokens"), tokens_entrada=(u.get("input_tokens") or 0) + (u.get("cache_read_input_tokens") or 0) + (u.get("cache_creation_input_tokens") or 0),
                           ms_api=out.get("duration_api_ms"), tokens_pensando=(u.get("output_tokens_details") or {}).get("thinking_tokens"),
                           largo_respuesta=len(out.get("result") or ""))
            ans = parse_answer(out.get("result", ""))
            payload.update(modo="claude", di=ans["di"], detalle="" if card and ans["detalle"] and not _is_draft(ans["detalle"]) else ans["detalle"],
                           formato_ok=ans["formato_ok"])
            if not ans["relevante"] and tool == "buscar_en_mi_cerebro":
                if card:
                    card = dict(card, no_relevante=True)
                payload.update(card=card, fuentes=[], por_que="Claude: la búsqueda no venía al caso")
            if res and res.get("candidatos") is not None:
                payload["card"] = {"tipo": "plan", "items": plan_items(ans["plan"], res["candidatos"])}
            elif ans["plan"]:
                payload["card"] = {"tipo": "plan", "items": ans["plan"]}
            if ans["tarea"]:
                t = ejecutor.crear(question, ans["tarea"], ans["plata"])
                if t is None:
                    payload.update(di="En la demo no ejecuto nada: arrancá con jarvis.sh real.", card=None)
                elif t["estado"] == "esperando_ok":
                    s.pending = t["id"]
                    payload["card"] = {"tipo": "confirmar", "tarea": t}
                    if "confirm" not in payload["di"].lower():
                        payload["di"] = clean_speech(payload["di"].rstrip(".") + ". ¿Confirmás?")
                else:
                    payload["card"] = {"tipo": "tarea", "tarea": t}
                payload["tarea"] = t
            if ans["recordar"]:
                saved = memory.save(ans["recordar"])
                if saved:
                    payload["recordado"] = saved
                    if saved["texto"][:40].lower() not in ans["di"].lower():
                        payload["di"] = clean_speech("Guardé esto: " + saved["texto"])
            s.turns.append((question, payload["di"]))
            s.last_tool = tool
        payload["ms_total"] = int((time.time() - t0) * 1000)
        return payload


YES_RE = re.compile(r"^\W*(si|sii|dale|confirmo|confirmado|confirmalo|hacelo|hace(lo)?|ok|okey|okay|de una|adelante|mandale|metele|va|listo|correcto|exacto)\b")
NO_RE = re.compile(r"^\W*(no|nop|cancela(lo)?|deja(lo)?|para|frena|mejor no|ni loco|espera)\b")


def _answer_pending(s, question):
    """Si hay una tarea esperando tu OK, «sí» la lanza y «no» la cancela."""
    q = tools.norm(question)
    tid = s.pending
    if YES_RE.search(q):
        s.pending = None
        t = ejecutor.confirmar(tid)
        if t:
            di = "Dale, lo lanzo. Te aviso cuando termine."
            s.turns.append((question, di))
            return {"modo": "claude", "di": di, "card": {"tipo": "tarea", "tarea": t}, "tarea": t, "herramienta": None,
                    "por_que": "confirmaste la tarea", "ms_herramienta": 0, "ms_cerebro": 0, "web": False}
    elif NO_RE.search(q):
        s.pending = None
        t = ejecutor.cancelar(tid)
        if t:
            di = "Listo, no lo hago."
            s.turns.append((question, di))
            return {"modo": "claude", "di": di, "card": {"tipo": "tarea", "tarea": t}, "tarea": t, "herramienta": None,
                    "por_que": "cancelaste la tarea", "ms_herramienta": 0, "ms_cerebro": 0, "web": False}
    return None


def plan_items(choice, cands):
    """Claude elige los números; el texto sale tal cual de tus archivos."""
    nums = []
    for c in choice or []:
        try:
            n = int(c.get("n", c.get("que")) if isinstance(c, dict) else c)
        except (TypeError, ValueError):
            continue
        if 1 <= n <= len(cands) and n not in nums:
            nums.append(n)
    if not nums:
        nums = list(range(1, min(5, len(cands)) + 1))
    items = []
    for n in nums[:5]:
        c = cands[n - 1]
        why = " y ".join(x for x, v in (("mueve plata", c["plata"]), ("está atrasado", c["atrasado"])) if v) or "pendiente abierto"
        items.append({"que": c["texto"], "por_que": why, "fuente": c["archivo"]})
    return items


def _is_draft(text):
    return bool(re.search(r"borrador|asunto:|estimad[oa]|hola .*,\n", text, re.I))


def fallback(question, vault, tool, card, err):
    """Sin cerebro: nunca se hace pasar una búsqueda por palabras como si hablara Claude."""
    base = {"modo": "respaldo", "aviso": "El cerebro no responde (%s). Modo respaldo: sin Claude." % err, "detalle": ""}
    if card:
        return dict(base, di="El cerebro no responde. Te dejo los datos en pantalla.")
    if tool in (None, "buscar_en_mi_cerebro"):
        hits = vault.search(question, k=5)
        if hits and hits[0]["score"] >= tools.SEARCH_MIN_SCORE * 0.6:
            return dict(base, di="El cerebro no responde. Te muestro lo que encontré por palabras en tus archivos.",
                        card={"tipo": "buscar", "resultados": hits})
        return dict(base, di="El cerebro no responde ahora. Probá de nuevo en un momento.")
    return dict(base, di="El cerebro no responde y esto lo necesita. Probá de nuevo en un momento.")


def warmup():
    """Llamada de calentamiento al arrancar: la primera pregunta no es la lenta."""
    out, err, ms = run_claude('Respondé exactamente {"di":"listo","detalle":"","recordar":null,"plan":null,"relevante":true}')
    if err:
        STATE.update(ok=False, detalle=err, warm_ms=ms)
    else:
        STATE.update(ok=True, detalle="sonnet · esfuerzo bajo", warm_ms=ms)
