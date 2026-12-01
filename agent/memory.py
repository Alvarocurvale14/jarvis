"""Escribe en memory/ y en ningún otro sitio. Un archivo con fecha por cada cosa."""
import re
import unicodedata

import data


def _slug(text):
    t = unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()
    t = re.sub(r"[^a-z0-9]+", "-", t).strip("-")
    return t[:50] or "nota"


def save(text):
    """Guarda una cosa. Devuelve el texto exacto guardado y el archivo (relativo a memory/)."""
    text = re.sub(r"\s+", " ", str(text)).strip()[:600]
    if not text:
        return None
    hoy = data.today().isoformat()
    folder = data.memory_dir()
    base = "%s-%s" % (hoy, _slug(text))
    path = folder / (base + ".md")
    i = 2
    while path.exists():
        path = folder / ("%s-%d.md" % (base, i)); i += 1
    # la ruta final tiene que quedar dentro de memory/: nunca en otro sitio
    if folder.resolve() not in path.resolve().parents:
        raise ValueError("ruta de memoria inválida")
    path.write_text("---\nfecha: %s\n---\n\n%s\n" % (hoy, text), "utf-8")
    return {"texto": text, "archivo": "memory/%s/%s" % (folder.name, path.name), "fecha": hoy}


def recent(n=30):
    folder = data.memory_dir()
    items = []
    for p in sorted(folder.glob("*.md"), reverse=True)[:n]:
        raw = p.read_text("utf-8")
        m = re.search(r"fecha:\s*(\S+)", raw)
        body = re.sub(r"^---.*?---\s*", "", raw, flags=re.S).strip()
        items.append({"fecha": m.group(1) if m else "", "texto": body, "archivo": p.name})
    return items
