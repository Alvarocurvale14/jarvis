"""Configuración de cada persona: todo lo personal vive en la carpeta `mi/` (nunca se sube a GitHub).

  mi/config.json  · nombre del asistente, tu nombre, tono, carpetas, voz, colores, puerto, números
  mi/perfil.md    · «quién soy»: lo que JARVIS sabe de vos y de tu negocio
  mi/jefe.md      · el machete del ejecutor: tus herramientas, dónde está cada cosa y tus reglas

Los arma el instalador (CLAUDE.md de esta carpeta). Si falta algo, se usan los valores por defecto.
"""
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MI = ROOT / "mi"

DEFAULTS = {
    "asistente": "JARVIS",
    "persona": "",
    "idioma": "es",
    "tono": "Español neutro, corto y directo. Primero el número o el nombre.",
    "carpetas": [],
    "excluir": [],
    "voz": {"id": "", "nombre": ""},
    "velocidad_voz": 1.08,
    "colores": {"fondo": "#07060b", "acento": "#8b5cf6", "acento_suave": "#b79bff"},
    "puerto": 8791,
    "numeros": {"comando": "", "descripcion": ""},
    "modo_hacer": True,
    "modelo_tareas": "sonnet",
}


def _merge(base, extra):
    out = dict(base)
    for k, v in (extra or {}).items():
        out[k] = _merge(base[k], v) if isinstance(v, dict) and isinstance(base.get(k), dict) else v
    return out


def load():
    try:
        user = json.loads((MI / "config.json").read_text("utf-8"))
    except Exception:
        user = {}
    return _merge(DEFAULTS, user)


CFG = load()


def get(key, default=None):
    return CFG.get(key, default)


def carpetas():
    return [os.path.expanduser(os.path.expandvars(c)) for c in CFG.get("carpetas") or []]


def leer_mi(nombre):
    try:
        return (MI / nombre).read_text("utf-8")
    except Exception:
        return ""


def instalado():
    return (MI / "config.json").exists()
