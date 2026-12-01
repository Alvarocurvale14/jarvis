"""Modo «hacer»: JARVIS lanza un Claude Code completo (el «jefe» con voz, en Sonnet) para ejecutar lo que pedís.

- Corre en tu carpeta de usuario con TU configuración: CLAUDE.md, skills, agentes,
  conectores (los que tengas en Claude: anuncios, tiendas, Gmail, Drive…) y la terminal.
- Arranca con tu machete (mi/jefe.md), los números de hoy si los conectaste y las últimas tareas.
- Modo de permisos «auto»: los mismos frenos y la misma lista de autorizaciones que
  tu chat JEFE. No usa bypass.
- Lo que toca plata espera tu «sí» (en voz o con el botón) antes de lanzarse.
- Lo de un mercado se lo pasa al chat abierto de ese mercado (SendMessage).
"""
import collections
import json
import os
import shutil
import signal
import subprocess
import threading
import time
import uuid

import config
import data

HOME = os.path.expanduser("~")
CLAUDE_BIN = os.environ.get("JARVIS_CLAUDE_BIN") or shutil.which("claude") or os.path.join(HOME, ".local/bin/claude")
MAX_RUNNING = int(os.environ.get("JARVIS_MAX_TAREAS", "3"))
TIMEOUT = int(os.environ.get("JARVIS_TIMEOUT_TAREA", str(45 * 60)))
MODELO = os.environ.get("JARVIS_MODELO_TAREA") or config.get("modelo_tareas") or "sonnet"  # Sonnet: ~0,40 USD de cuota por tarea simple; Opus ~2,5 veces más
JEFE = str(config.MI / "jefe.md")
WINDOWS = os.name == "nt"


def _kill(p):
    """Corta la tarea y todo lo que lanzó (solo su propio grupo de procesos)."""
    try:
        if WINDOWS:
            subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True)
        else:
            os.killpg(p.pid, signal.SIGTERM)
    except Exception:
        pass
KEEP = 50

TASKS = collections.OrderedDict()
LOCK = threading.Lock()
PROCS = {}


def _store():
    return data.CACHE_DIR / ("tareas-%s.json" % data.mode())


def _save():
    try:
        data.CACHE_DIR.mkdir(parents=True, exist_ok=True)
        tmp = str(_store()) + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(list(TASKS.values()), fh, ensure_ascii=False)
        os.replace(tmp, _store())
    except Exception:
        pass


def _load():
    try:
        items = json.loads(_store().read_text("utf-8"))
    except Exception:
        return
    for t in items[-KEEP:]:
        if t.get("estado") in ("corriendo", "en_cola"):
            t.update(estado="interrumpida", fin=t.get("fin") or time.time(),
                     decir="Se cortó porque se reinició JARVIS.")
        TASKS[t["id"]] = t


_load()


def public(t):
    out = {k: t.get(k) for k in ("id", "pedido", "orden", "plata", "estado", "creada", "inicio", "fin", "decir",
                                 "resultado", "pasos", "sesion", "costo_usd", "error")}
    out["segundos"] = int((t.get("fin") or time.time()) - (t.get("inicio") or t.get("creada")))
    return out


def listar():
    with LOCK:
        return [public(t) for t in reversed(TASKS.values())]


def crear(pedido, orden, plata):
    """Crea la tarea. Si toca plata queda esperando tu OK; si no, se lanza."""
    if data.mode() == "demo":
        return None
    t = {"id": uuid.uuid4().hex[:8], "pedido": pedido[:500], "orden": orden[:2000], "plata": bool(plata),
         "estado": "esperando_ok" if plata else "en_cola", "creada": time.time(), "inicio": None, "fin": None,
         "decir": "", "resultado": "", "pasos": [], "sesion": None, "costo_usd": None, "error": None}
    with LOCK:
        TASKS[t["id"]] = t
        while len(TASKS) > KEEP:
            TASKS.popitem(last=False)
    _save()
    if not plata:
        _pump()
    return public(t)


def confirmar(tid):
    with LOCK:
        t = TASKS.get(tid)
        if not t or t["estado"] != "esperando_ok":
            return None
        t["estado"] = "en_cola"
        t["confirmada"] = time.time()
    _save()
    _pump()
    return public(t)


def cancelar(tid):
    with LOCK:
        t = TASKS.get(tid)
        if not t or t["estado"] not in ("esperando_ok", "en_cola", "corriendo"):
            return None
        was_running = t["estado"] == "corriendo"
        t.update(estado="cancelada", fin=time.time(), decir="Cancelada.")
    p = PROCS.get(tid)
    if was_running and p and p.poll() is None:
        _kill(p)
    _save()
    return public(t)


def _pump():
    """Lanza las que están en cola mientras haya lugar."""
    with LOCK:
        running = sum(1 for t in TASKS.values() if t["estado"] == "corriendo")
        queued = [t for t in TASKS.values() if t["estado"] == "en_cola"]
        start = queued[: max(0, MAX_RUNNING - running)]
        for t in start:
            t.update(estado="corriendo", inicio=time.time())
    for t in start:
        threading.Thread(target=_run, args=(t,), daemon=True).start()
    if start:
        _save()


def _contexto():
    """Lo que el ejecutor ya sabe al arrancar: los números de hoy y las últimas tareas (así no empieza de cero)."""
    parts = []
    try:
        import tools
        parts.append("NÚMEROS EN VIVO DE HOY:\n" + tools.leer_numeros("hoy"))
    except LookupError:
        pass  # sin conectar
    except Exception as e:
        parts.append("Números en vivo: no se pudieron leer (%s)." % str(e)[:120])
    with LOCK:
        prev = [x for x in TASKS.values() if x["estado"] in ("listo", "error", "cancelada")][-5:]
    if prev:
        parts.append("ÚLTIMAS TAREAS DE JARVIS (de la más vieja a la más nueva):\n" + "\n".join(
            "- %s · «%s» → %s: %s" % (time.strftime("%d/%m %H:%M", time.localtime(x.get("fin") or x["creada"])), x["pedido"][:140],
                                      x["estado"], (x.get("decir") or "")[:200]) for x in prev))
    return "\n\n".join(parts)


def _prompt(t):
    quien = config.get("persona") or "la persona"
    ok = ("%s CONFIRMÓ esta orden (dijo «sí»): ejecutala tal cual." % quien if t["plata"]
          else "Esta orden no toca plata: ejecutala sin pedir confirmación.")
    return (
        "Sos el EJECUTOR de %s, el asistente de voz de %s. Te lo pidió por voz:\n"
        "«%s»\n\nOrden a ejecutar: %s\n%s\n\n"
        "Reglas del ejecutor:\n"
        "1. Seguí sus reglas de CLAUDE.md y su memoria como en cualquier chat suyo.\n"
        "2. Si la orden es de UN mercado o de un chat puntual, mirá con ListAgents si hay un chat abierto de ese mercado; "
        "si lo hay, pasale la orden con SendMessage (clara y completa) y contá a quién se la pasaste. Si no hay, hacelo vos.\n"
        "3. Si en el camino aparece algo que toca plata (presupuestos, prender o apagar en Meta, subir creativos, "
        "mandar correos a clientes, precios, compras, reembolsos) y NO está en la orden de arriba, NO lo hagas: "
        "terminá y decí qué hace falta confirmar.\n"
        "4. Para abrir algo en Visual Studio Code usá `open -a \"Visual Studio Code\" <ruta>` en Mac o `code <ruta>` en "
        "Windows y Linux. Nunca recargues ni cierres ventanas de VS Code: se cortan los chats de Claude abiertos ahí.\n"
        "5. Nunca muestres claves ni tokens.\n"
        "6. Sé breve en lo que escribís. Al final, la ÚLTIMA línea tiene que ser exactamente:\n"
        "DECIR: <qué hiciste y el resultado, máximo 25 palabras, con este tono: %s Sin markdown ni símbolos>\n\n%s"
    ) % (config.get("asistente") or "JARVIS", quien, t["pedido"], t["orden"], ok, config.get("tono") or "", _contexto())


def _step(t, text):
    text = " ".join(str(text).split())[:200]
    if text:
        t["pasos"] = (t["pasos"] + [text])[-25:]


TOOL_NAMES = {"Bash": "terminal", "Read": "leyendo", "Edit": "editando", "Write": "escribiendo", "Grep": "buscando",
              "Glob": "buscando archivos", "Agent": "agente", "Skill": "skill", "SendMessage": "mensaje a un chat",
              "ListAgents": "mirando los chats abiertos", "WebSearch": "internet", "WebFetch": "internet", "ToolSearch": "preparando herramientas"}


def _tool_label(block):
    name = block.get("name", "")
    inp = block.get("input") or {}
    if name.startswith("mcp__"):
        parts = name.split("__")
        return "%s · %s" % (parts[1].replace("claude_ai_", ""), parts[-1])
    label = TOOL_NAMES.get(name, name)
    hint = inp.get("description") or inp.get("skill") or inp.get("to") or inp.get("file_path") or ""
    return "%s%s" % (label, (": " + str(hint)) if hint else "")


def _run(t):
    env = dict(os.environ)
    env.pop("ANTHROPIC_API_KEY", None)
    cmd = [CLAUDE_BIN, "-p", "--output-format", "stream-json", "--verbose", "--permission-mode", "auto",
           "--model", MODELO,
           # solo las herramientas que usa: arranca con ≈ 43.600 tokens en vez de ≈ 70.000 (medido 01/12)
           "--tools", "Bash,Read,Edit,Write,Grep,Glob,ToolSearch,ListAgents,SendMessage,Skill,WebSearch,WebFetch"]
    if os.path.exists(JEFE):
        cmd += ["--append-system-prompt-file", JEFE]
    last_text = ""
    data.CACHE_DIR.mkdir(parents=True, exist_ok=True)
    errpath = data.CACHE_DIR / ("tarea-%s.err" % t["id"])
    try:
        errfh = open(errpath, "w")
        extra = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if WINDOWS else {"start_new_session": True}
        p = subprocess.Popen(cmd, cwd=HOME, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=errfh, text=True, encoding="utf-8", errors="replace", **extra)
        p.stdin.write(_prompt(t))  # la orden por stdin: en Windows los argumentos largos se rompen
        p.stdin.close()
    except Exception as e:
        t.update(estado="error", fin=time.time(), error=str(e), decir="No pude lanzar Claude Code.")
        _save(); _pump()
        return
    PROCS[t["id"]] = p
    killer = threading.Timer(TIMEOUT, lambda: p.poll() is None and _kill(p))
    killer.start()
    result = None
    try:
        for line in p.stdout:
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            typ = ev.get("type")
            if typ == "system" and ev.get("session_id"):
                t["sesion"] = ev["session_id"]
            elif typ == "assistant":
                for b in (ev.get("message") or {}).get("content") or []:
                    if b.get("type") == "tool_use":
                        _step(t, _tool_label(b))
                    elif b.get("type") == "text" and b.get("text", "").strip():
                        last_text = b["text"].strip()
                        _step(t, last_text.splitlines()[0])
            elif typ == "result":
                result = ev
        p.wait()
    finally:
        killer.cancel()
        errfh.close()
        PROCS.pop(t["id"], None)
    if t["estado"] == "cancelada":
        _save(); _pump()
        return
    text = ((result or {}).get("result") or last_text or "").strip()
    decir = ""
    lines = text.splitlines()
    for i in range(len(lines) - 1, -1, -1):
        if lines[i].strip().upper().startswith("DECIR:"):
            decir = lines[i].split(":", 1)[1].strip()
            text = "\n".join(lines[:i]).strip()
            break
    ok = result is not None and not result.get("is_error") and p.returncode == 0
    if not ok and not result:
        try:
            err = errpath.read_text("utf-8", "replace")[-400:]
        except Exception:
            err = ""
        t["error"] = err or "terminó sin resultado (código %s)" % p.returncode
    t.update(estado="listo" if ok else "error", fin=time.time(), resultado=text[:20000],
             decir=decir or ("Terminé." if ok else "La tarea falló. Mirá el detalle en pantalla."),
             costo_usd=(result or {}).get("total_cost_usd"))
    _save()
    _pump()


def running_count():
    with LOCK:
        return sum(1 for t in TASKS.values() if t["estado"] in ("corriendo", "en_cola"))


def pending_count():
    with LOCK:
        return sum(1 for t in TASKS.values() if t["estado"] == "esperando_ok")
