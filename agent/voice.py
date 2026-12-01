"""Voz de JARVIS con ElevenLabs: hablar (TTS flash) y escuchar (Scribe).

La clave vive solo en el servidor (.env → ELEVENLABS_API_KEY) y nunca se
devuelve ni se imprime: los errores muestran el código HTTP y el motivo.
"""
import json
import os
import re
import time
import urllib.error
import urllib.request
import uuid

import config

API = "https://api.elevenlabs.io/v1"
TTS_MODEL = "eleven_flash_v2_5"
STT_MODEL = "scribe_v1"
LANG = (config.get("idioma") or "es")[:2]
DEFAULT_VOICE = (config.get("voz") or {}).get("id", "")  # la elegís al instalar (mi/config.json → voz.id)
SPEED = float(os.environ.get("JARVIS_VOICE_SPEED", str(config.get("velocidad_voz") or 1.08)))
MAX_CHARS = 400

STATE = {"ok": None, "detalle": "sin probar", "voz": None, "ultimo_tts_ms": None, "ultimo_stt_ms": None}


def _key():
    return os.environ.get("ELEVENLABS_API_KEY", "").strip()


def voice_id():
    return os.environ.get("ELEVENLABS_VOICE_ID", "").strip() or DEFAULT_VOICE


def has_key():
    return bool(_key())


def _err(e):
    """Mensaje corto sin la clave."""
    if isinstance(e, urllib.error.HTTPError):
        detail = ""
        try:
            j = json.loads(e.read().decode("utf-8", "replace") or "{}")
            d = j.get("detail", j)
            detail = d.get("message") or d.get("status") if isinstance(d, dict) else str(d)
        except Exception:
            pass
        return "HTTP %d %s" % (e.code, (detail or "")[:160])
    return "%s: %s" % (type(e).__name__, str(e)[:160])


def _req(path, data=None, headers=None, timeout=20, method=None):
    h = {"xi-api-key": _key()}
    h.update(headers or {})
    req = urllib.request.Request(API + path, data=data, headers=h, method=method)
    return urllib.request.urlopen(req, timeout=timeout)


def check():
    """Comprueba la clave y que la voz exista. No gasta créditos."""
    if not has_key():
        STATE.update(ok=False, detalle="falta ELEVENLABS_API_KEY en .env")
        return STATE
    try:
        with _req("/voices/%s" % voice_id(), timeout=10) as r:
            j = json.loads(r.read().decode("utf-8"))
        STATE.update(ok=True, detalle="lista", voz=j.get("name") or voice_id())
    except Exception as e:
        STATE.update(ok=False, detalle=_err(e))
    return STATE


def clean(text):
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    return text[:MAX_CHARS]


def speak(text):
    """Texto → MP3 (bytes)."""
    text = clean(text)
    if not text:
        raise ValueError("texto vacío")
    if not has_key():
        raise RuntimeError("falta ELEVENLABS_API_KEY en .env")
    body = json.dumps({
        "text": text, "model_id": TTS_MODEL, "language_code": LANG,
        "voice_settings": {"stability": 0.5, "similarity_boost": 0.8, "speed": SPEED},
    }).encode("utf-8")
    t0 = time.time()
    try:
        with _req("/text-to-speech/%s?output_format=mp3_44100_64" % voice_id(), data=body,
                  headers={"Content-Type": "application/json", "Accept": "audio/mpeg"}, timeout=20) as r:
            audio = r.read()
    except Exception as e:
        STATE.update(ok=False, detalle="hablar: " + _err(e))
        raise RuntimeError("ElevenLabs no habló: " + _err(e))
    STATE.update(ok=True, detalle="lista", ultimo_tts_ms=int((time.time() - t0) * 1000))
    return audio


def listen(audio, ctype="audio/webm"):
    """Audio del micrófono → texto en español."""
    if not audio or len(audio) < 1200:
        return {"texto": "", "ms": 0, "motivo": "audio vacío"}
    if not has_key():
        raise RuntimeError("falta ELEVENLABS_API_KEY en .env")
    ext = next((e for k, e in (("webm", "webm"), ("ogg", "ogg"), ("mp4", "mp4"), ("mpeg", "mp3"), ("wav", "wav")) if k in ctype), "webm")
    boundary = uuid.uuid4().hex
    parts = []
    for k, v in (("model_id", STT_MODEL), ("language_code", LANG), ("tag_audio_events", "false")):
        parts.append(("--%s\r\nContent-Disposition: form-data; name=\"%s\"\r\n\r\n%s\r\n" % (boundary, k, v)).encode())
    parts.append(("--%s\r\nContent-Disposition: form-data; name=\"file\"; filename=\"voz.%s\"\r\n"
                  "Content-Type: %s\r\n\r\n" % (boundary, ext, ctype.split(";")[0] or "audio/webm")).encode())
    parts.append(audio)
    parts.append(("\r\n--%s--\r\n" % boundary).encode())
    t0 = time.time()
    try:
        with _req("/speech-to-text", data=b"".join(parts),
                  headers={"Content-Type": "multipart/form-data; boundary=%s" % boundary}, timeout=30) as r:
            j = json.loads(r.read().decode("utf-8"))
    except Exception as e:
        raise RuntimeError("ElevenLabs no escuchó: " + _err(e))
    ms = int((time.time() - t0) * 1000)
    STATE["ultimo_stt_ms"] = ms
    text = re.sub(r"\s+", " ", (j.get("text") or "")).strip()
    text = re.sub(r"\((?:[^)]{0,40})\)", "", text).strip()  # «(risas)», «(música)»
    return {"texto": text, "ms": ms, "idioma": j.get("language_code")}


if __name__ == "__main__":
    import sys
    sys.path.insert(0, os.path.dirname(__file__))
    from main import load_env  # noqa
    print(check())
