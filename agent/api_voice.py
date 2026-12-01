"""Rutas de la voz: /api/speak (texto → MP3) y /api/listen (audio → texto).

La clave de ElevenLabs nunca llega al navegador.
"""
import threading

import voice


def register(route, app):
    @route("POST", "/api/speak")
    def api_speak(q, body):
        text = (body or {}).get("texto", "") if isinstance(body, dict) else ""
        try:
            return (voice.speak(text), "audio/mpeg")
        except Exception as e:
            return {"error": str(e)}

    @route("POST", "/api/listen")
    def api_listen(q, body):
        raw = body.get("raw", b"") if isinstance(body, dict) else b""
        try:
            return voice.listen(raw, body.get("ctype", "audio/webm"))
        except Exception as e:
            return {"error": str(e), "texto": ""}

    def status():
        st = voice.STATE
        return {"voz": {"ok": st["ok"], "detalle": st["detalle"], "nombre": st["voz"], "clave": voice.has_key(),
                        "tts_ms": st["ultimo_tts_ms"], "stt_ms": st["ultimo_stt_ms"]}}

    app.setdefault("status_hooks", []).append(status)
    threading.Thread(target=voice.check, daemon=True).start()
