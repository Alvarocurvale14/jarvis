#!/usr/bin/env python3
"""Ayudante del instalador de JARVIS (solo librería estándar). Lo usa Claude siguiendo CLAUDE.md.

  python3 instalar.py chequear                     # Python, Claude Code, sesión iniciada
  python3 instalar.py clave                        # pide la clave de ElevenLabs SIN mostrarla y la guarda en .env
  python3 instalar.py voces [--idioma es] [--genero male|female] [--acento argentine] [--buscar texto]
  python3 instalar.py escuchar <voice_id> [--texto "…"]   # reproduce una muestra
  python3 instalar.py agregar <public_owner_id> <voice_id> "<nombre>"   # suma una voz de la biblioteca a tu cuenta
  python3 instalar.py verificar                    # prueba todo con tu configuración (mi/)

Nunca imprime la clave: los errores muestran solo el código HTTP y el motivo.
En Windows usá «py» en vez de «python3».
"""
import getpass
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ENV = ROOT / ".env"
MI = ROOT / "mi"
API = "https://api.elevenlabs.io/v1"


# ── utilidades ──────────────────────────────────────────────────────────────
def leer_env():
    out = {}
    if ENV.exists():
        for line in ENV.read_text("utf-8").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def guardar_env(vals):
    txt = "".join("%s=%s\n" % (k, v) for k, v in vals.items() if v)
    old = os.umask(0o077)
    try:
        ENV.write_text(txt, "utf-8")
    finally:
        os.umask(old)
    try:
        os.chmod(ENV, 0o600)
    except Exception:
        pass


def clave():
    return os.environ.get("ELEVENLABS_API_KEY", "").strip() or leer_env().get("ELEVENLABS_API_KEY", "")


def pedir(path, data=None, method=None, raw=False, timeout=30):
    k = clave()
    if not k:
        sys.exit("Falta la clave de ElevenLabs: corré «python3 instalar.py clave» en tu terminal.")
    h = {"xi-api-key": k, "Accept": "application/json"}
    body = None
    if data is not None:
        body = json.dumps(data).encode()
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(API + path, data=body, headers=h, method=method or ("POST" if body else "GET"))
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            b = r.read()
            return b if raw else json.loads(b or b"{}")
    except urllib.error.HTTPError as e:
        try:
            det = json.loads(e.read()).get("detail")
            det = det.get("message") if isinstance(det, dict) else det
        except Exception:
            det = ""
        raise SystemExit("ElevenLabs respondió %d %s" % (e.code, (det or "")[:200]))
    except urllib.error.URLError as e:
        raise SystemExit("Sin conexión con ElevenLabs: %s" % e.reason)


def reproducir(path):
    if os.environ.get("JARVIS_SIN_SONIDO"):
        return
    if sys.platform == "darwin":
        subprocess.run(["afplay", str(path)])
    elif os.name == "nt":
        os.startfile(str(path))  # abre el reproductor de Windows
        time.sleep(6)
    else:
        for p in ("mpg123", "ffplay", "xdg-open"):
            if shutil.which(p):
                subprocess.run([p] + (["-nodisp", "-autoexit", "-loglevel", "quiet"] if p == "ffplay" else []) + [str(path)])
                break


def bajar(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as r:
        return r.read()


# ── comandos ────────────────────────────────────────────────────────────────
def cmd_chequear(_):
    ok = True
    v = sys.version_info
    print(("OK " if v >= (3, 9) else "FALTA ") + "Python %d.%d (hace falta 3.9 o más nuevo)" % (v.major, v.minor))
    ok &= v >= (3, 9)
    claude = shutil.which("claude") or os.path.expanduser("~/.local/bin/claude")
    if not os.path.exists(claude) and not shutil.which("claude"):
        print("FALTA Claude Code (el comando «claude»). Instalalo desde https://claude.com/claude-code")
        return 1
    env = dict(os.environ)
    env.pop("ANTHROPIC_API_KEY", None)
    try:
        p = subprocess.run([claude, "-p", "--model", "haiku", "--output-format", "json", "--safe-mode", "--tools", ""],
                           input="Respondé solo: OK", capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=90, env=env)
        r = json.loads(p.stdout or "{}")
        bien = not r.get("is_error") and "OK" in str(r.get("result", "")).upper()
    except Exception:
        bien = False
    print(("OK " if bien else "FALTA ") + "Claude Code con sesión iniciada (con tu suscripción)")
    ok &= bien
    print(("OK " if clave() else "FALTA ") + "clave de ElevenLabs en .env")
    print("Todo listo para seguir." if ok else "Resolvé lo que dice FALTA y volvé a correr este chequeo.")
    return 0 if ok else 1


def cmd_clave(_):
    print("Pegá tu clave de ElevenLabs (https://elevenlabs.io/app/settings/api-keys). No se va a ver mientras la pegás.")
    print("Si la clave tiene permisos por función, activá: Text to Speech, Speech to Text, Voices (leer y escribir) y User (leer).")
    k = getpass.getpass("Clave: ").strip()
    if not k:
        return print("No pegaste nada. Volvé a correr el comando.") or 1
    os.environ["ELEVENLABS_API_KEY"] = k
    try:
        sub = pedir("/user/subscription")
    except SystemExit as e:
        print("La clave no anda: %s" % e)
        return 1
    vals = leer_env()
    vals["ELEVENLABS_API_KEY"] = k
    guardar_env(vals)
    usados, tope = sub.get("character_count", 0), sub.get("character_limit", 0)
    print("Clave guardada en .env (solo vos la podés leer). Plan: %s · créditos usados %s de %s." % (sub.get("tier", "?"), usados, tope))
    return 0


def cmd_voces(args):
    idioma = _opt(args, "--idioma", "es")
    genero = _opt(args, "--genero", "")
    acento = _opt(args, "--acento", "")
    buscar = _opt(args, "--buscar", "")
    print("=== Voces que ya tenés en tu cuenta (se usan directo) ===")
    mias = pedir("/voices").get("voices", [])
    for v in mias[:40]:
        lab = v.get("labels") or {}
        print("- %s · id %s · %s %s %s · %s" % (v.get("name"), v.get("voice_id"), lab.get("gender", ""), lab.get("accent", ""),
                                             lab.get("age", ""), v.get("category", "")))
    q = {"page_size": "25", "language": idioma, "sort": "trending"}
    if genero:
        q["gender"] = genero
    if acento:
        q["accent"] = acento
    if buscar:
        q["search"] = buscar
    print("\n=== Biblioteca de ElevenLabs (idioma %s%s%s) · para usarlas hay que agregarlas ===" % (
        idioma, ", " + genero if genero else "", ", acento " + acento if acento else ""))
    for v in pedir("/shared-voices?" + urllib.parse.urlencode(q)).get("voices", []):
        print("- %s · id %s · dueño %s · %s %s %s · %s" % (v.get("name"), v.get("voice_id"), v.get("public_owner_id"),
                                                       v.get("gender", ""), v.get("accent", ""), v.get("age", ""),
                                                       (v.get("description") or "").replace("\n", " ")[:110]))
        if v.get("preview_url"):
            print("    muestra: %s" % v["preview_url"])
    return 0


def cmd_escuchar(args):
    if not args:
        return print("Uso: instalar.py escuchar <voice_id> [--texto \"…\"]") or 1
    vid = args[0]
    texto = _opt(args, "--texto", "Hola, soy tu asistente. Así sueno cuando te leo los números del día.")
    mias = {v["voice_id"]: v for v in pedir("/voices").get("voices", [])}
    tmp = Path(tempfile.gettempdir()) / ("jarvis-voz-%s.mp3" % vid)
    if vid in mias:
        audio = pedir("/text-to-speech/%s?output_format=mp3_44100_64" % vid,
                      {"text": texto, "model_id": "eleven_flash_v2_5"}, raw=True)
    else:
        found = pedir("/shared-voices?" + urllib.parse.urlencode({"search": vid, "page_size": "5"})).get("voices", [])
        prev = next((v.get("preview_url") for v in found if v.get("voice_id") == vid), None)
        if not prev:
            return print("No encuentro esa voz. Agregala primero con «agregar» o copiá bien el id.") or 1
        audio = bajar(prev)
    tmp.write_bytes(audio)
    print("Reproduciendo %s…" % vid)
    reproducir(tmp)
    return 0


def cmd_agregar(args):
    if len(args) < 3:
        return print("Uso: instalar.py agregar <public_owner_id> <voice_id> \"<nombre>\"") or 1
    owner, vid, nombre = args[0], args[1], args[2]
    r = pedir("/voices/add/%s/%s" % (owner, vid), {"new_name": nombre})
    print("Voz agregada a tu cuenta: %s · id para usar: %s" % (nombre, r.get("voice_id")))
    return 0


def cmd_verificar(_):
    sys.path.insert(0, str(ROOT / "agent"))
    import config  # noqa
    ok = True
    if not config.instalado():
        print("FALTA mi/config.json (el instalador lo arma).")
        return 1
    print("OK asistente: %s · persona: %s · puerto %s" % (config.get("asistente"), config.get("persona"), config.get("puerto")))
    for c in config.carpetas():
        e = os.path.isdir(c)
        ok &= e
        print(("OK " if e else "FALTA ") + "carpeta %s" % c)
    if not config.carpetas():
        print("AVISO: sin carpetas en «carpetas»: JARVIS no va a tener notas para leer.")
    print(("OK " if config.leer_mi("perfil.md").strip() else "FALTA ") + "mi/perfil.md (quién sos)")
    print(("OK " if config.leer_mi("jefe.md").strip() else "AVISO ") + "mi/jefe.md (el machete del ejecutor)")
    vid = (config.get("voz") or {}).get("id")
    if not vid:
        print("FALTA voz.id en mi/config.json")
        ok = False
    else:
        try:
            audio = pedir("/text-to-speech/%s?output_format=mp3_44100_64" % vid, {
                "text": "Hola %s, soy %s. Ya estoy listo." % ((config.get("persona") or "").split(" ")[0], config.get("asistente")),
                "model_id": "eleven_flash_v2_5", "language_code": (config.get("idioma") or "es")[:2]}, raw=True)
            tmp = Path(tempfile.gettempdir()) / "jarvis-listo.mp3"
            tmp.write_bytes(audio)
            print("OK voz %s (escuchala)" % ((config.get("voz") or {}).get("nombre") or vid))
            reproducir(tmp)
        except SystemExit as e:
            ok = False
            print("FALTA voz: %s" % e)
    cmd = ((config.get("numeros") or {}).get("comando") or "").strip()
    if cmd:
        import tools  # noqa
        try:
            print("OK números en vivo:\n" + tools.leer_numeros("hoy")[:600])
        except Exception as e:
            print("AVISO números en vivo: %s" % e)
    print("\nTodo listo: arrancá con ./jarvis.sh (Mac/Linux) o jarvis.cmd (Windows)." if ok else "\nArreglá lo que dice FALTA y volvé a verificar.")
    return 0 if ok else 1


def _opt(args, name, default):
    if name in args:
        i = args.index(name)
        if i + 1 < len(args):
            return args[i + 1]
    return default


CMDS = {"chequear": cmd_chequear, "clave": cmd_clave, "voces": cmd_voces, "escuchar": cmd_escuchar,
        "agregar": cmd_agregar, "verificar": cmd_verificar}

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in CMDS:
        print(__doc__)
        sys.exit(1)
    sys.exit(CMDS[sys.argv[1]](sys.argv[2:]) or 0)
