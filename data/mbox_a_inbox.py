"""Convierte un export de Gmail (Google Takeout, archivo .mbox) en data/real/inbox.json.

Uso: python3 data/mbox_a_inbox.py ~/Downloads/Takeout/Correo/Recibidos.mbox [cantidad]
Se queda con los últimos N correos (50 por defecto). Solo librería estándar.
"""
import email
import email.utils
import json
import mailbox
import re
import sys
from email.header import decode_header, make_header
from pathlib import Path

OUT = Path(__file__).resolve().parent / "real" / "inbox.json"


def _h(v):
    try:
        return str(make_header(decode_header(v or "")))
    except Exception:
        return v or ""


def _text(msg):
    part = None
    if msg.is_multipart():
        for p in msg.walk():
            if p.get_content_type() == "text/plain" and not p.get_filename():
                part = p
                break
    else:
        part = msg
    if part is None:
        return ""
    try:
        raw = part.get_payload(decode=True) or b""
        txt = raw.decode(part.get_content_charset() or "utf-8", "replace")
    except Exception:
        return ""
    txt = re.sub(r"(?m)^>.*$", "", txt)
    return re.sub(r"\s+", " ", txt).strip()[:300]


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 50
    box = mailbox.mbox(sys.argv[1])
    items = []
    for i, m in enumerate(box):
        when = email.utils.parsedate_to_datetime(m["Date"]) if m["Date"] else None
        name, addr = email.utils.parseaddr(_h(m["From"]))
        labels = (m.get("X-Gmail-Labels") or "").lower()
        items.append({"id": "m%d" % i, "de": name or addr, "correo": addr, "asunto": _h(m["Subject"]),
                      "fecha": when.replace(tzinfo=None).isoformat(timespec="minutes") if when else "",
                      "leido": "unread" not in labels and "no leídos" not in labels, "resumen": _text(m)})
    items.sort(key=lambda x: x["fecha"], reverse=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"messages": items[:n]}, ensure_ascii=False, indent=1), "utf-8")
    print("listo: %d correos en %s" % (min(n, len(items)), OUT))


if __name__ == "__main__":
    main()
