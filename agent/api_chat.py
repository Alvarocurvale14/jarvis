"""Rutas de la conversación: /api/ask y /api/memory."""
import threading

import cerebro
import ejecutor
import tools


def register(route, app):
    vault = app["vault"]

    @route("POST", "/api/ask")
    def api_ask(q, body):
        question = str((body or {}).get("q", "")).strip()[:2000]
        cid = str((body or {}).get("cid", "anon"))[:64]
        if not question:
            return {"error": "pregunta vacía"}
        return cerebro.ask(cid, question, vault)

    @route("GET", "/api/memory")
    def api_memory(q, body):
        return tools.memory_card()

    @route("GET", "/api/tareas")
    def api_tareas(q, body):
        return {"tareas": ejecutor.listar()}

    @route("POST", "/api/tarea/confirmar")
    def api_confirmar(q, body):
        tid = str((body or {}).get("id", ""))
        for s in cerebro.SESSIONS.values():
            if s.pending == tid:
                s.pending = None
        t = ejecutor.confirmar(tid)
        return {"tarea": t} if t else {"error": "esa tarea ya no espera confirmación"}

    @route("POST", "/api/tarea/cancelar")
    def api_cancelar(q, body):
        tid = str((body or {}).get("id", ""))
        for s in cerebro.SESSIONS.values():
            if s.pending == tid:
                s.pending = None
        t = ejecutor.cancelar(tid)
        return {"tarea": t} if t else {"error": "esa tarea ya terminó"}

    def status():
        st = cerebro.STATE
        return {"cerebro": {"ok": st["ok"], "detalle": st["detalle"], "warm_ms": st["warm_ms"], "ultimo_ms": st["ultimo_ms"]},
                "tareas": {"corriendo": ejecutor.running_count(), "esperando_ok": ejecutor.pending_count()}}

    app.setdefault("status_hooks", []).append(status)
    threading.Thread(target=cerebro.warmup, daemon=True).start()
