"""Tus carpetas convertidas en un mapa que se puede buscar.

No abre archivos por su cuenta: todo lo lee a través de data.py.
Índice BM25 en memoria (postings en array) + caché en data/cache.
"""
import array
import hashlib
import math
import os
import pickle
import re
import threading
import time
from collections import Counter

import data

LINK_RE = re.compile(r"\[\[([^\]\|#\n]+)(?:#[^\]\|\n]*)?(?:\|[^\]\n]*)?\]\]")
WORD_RE = re.compile(r"[a-z0-9ñ]{2,}")
ACCENTS = str.maketrans("áàäâãéèëêíìïîóòöôõúùüûç", "aaaaaeeeeiiiiooooouuuuc")
INDEX_CHARS = 60000  # se indexan los primeros 60 000 caracteres de cada archivo
CACHE_VERSION = 4

STOP = set("""
a al algo algun alguna algunas alguno algunos ante antes aqui asi aun aunque cada como con contra cual cuales
cuando de del desde donde dos el ella ellas ello ellos en entre era eran es esa esas ese eso esos esta estaba
estan estar estas este esto estos fue fueron ha habia han hasta hay la las le les lo los mas me mi mis mucho muy
nada ni no nos nosotros o os otra otras otro otros para pero poco por porque que quien se sea segun ser si sin
sobre son su sus tambien tan te tenia tiene tienen todo todos tu tus un una uno unos ya yo vos sos tenes
viene vienen anda andan van fue va estamos estoy dame decime dime cual cuanto cuanta cuantos cuantas hola sabes quiero queres puedes podes hace hacer
the and for with that this from are was were you your what which have has not but all can will
il di che per non con una sono del della
""".split())


def tokenize(text):
    return [w for w in WORD_RE.findall(text.lower().translate(ACCENTS)) if w not in STOP]


def _norm_name(s):
    s = s.strip().lower().translate(ACCENTS)
    s = s.rsplit("/", 1)[-1]
    for ext in (".md", ".txt", ".pdf"):
        if s.endswith(ext):
            s = s[: -len(ext)]
    return s


TYPE_ALIAS = {"lecciones": "leccion", "lección": "leccion", "notas": "nota", "mocs": "moc",
              "project": "proyecto", "proyectos": "proyecto", "feedback": "regla", "reference": "referencia",
              "user": "referencia", "diario": "diario", "inbox": "inbox", "prompt": "prompt"}


def _type_of(f, text):
    t = None
    m = re.match(r"---\s*\n(.*?)\n---", text, re.S)
    if m:
        mt = re.search(r"^\s*(?:type|tipo):\s*([\w\-áéíóú]+)", m.group(1), re.M)
        if mt and len(mt.group(1)) < 20:
            t = mt.group(1).lower()
    if t is None:
        parts = f["rel"].split("/")
        if f["rel"].lower().endswith(".pdf"):
            t = "pdf"
        elif data.mode() == "demo" and len(parts) > 2:
            t = parts[1]
        elif parts[0] == "cerebro":
            t = re.sub(r"^\d+-", "", parts[1]) if len(parts) > 2 else "cerebro"
        else:
            t = parts[0]
    t = TYPE_ALIAS.get(t, t)
    return t if t in ("nota", "leccion", "moc", "proyecto", "regla", "referencia", "diario", "inbox",
                      "prompt", "pdf", "compartido", "cerebro", "cliente", "producto", "campana",
                      "reunion", "idea") else "otro"


class Vault:
    def __init__(self):
        self.ready = False
        self.error = None
        self.nodes = []        # dict(id,title,rel,path,type,deg,size)
        self.edges = []        # (a,b)
        self.neighbors = []
        self.by_name = {}
        self.postings = {}     # term -> (array docs, array tf)
        self.doclen = None
        self.avgdl = 1.0
        self.skipped = []
        self.build_seconds = 0
        self.lock = threading.Lock()

    # ── construcción ──
    def load(self):
        t0 = time.time()
        try:
            files, skipped = data.list_files()
            sig = hashlib.sha1(repr((CACHE_VERSION, data.mode(),
                                     [(f["rel"], f["size"], f["mtime"]) for f in files])).encode()).hexdigest()
            cache = data.CACHE_DIR / ("vault-%s.pickle" % data.mode())
            state = None
            if cache.exists():
                try:
                    with open(cache, "rb") as fh:
                        state = pickle.load(fh)
                    if state.get("sig") != sig:
                        state = None
                except Exception:
                    state = None
            if state is None:
                state = self._build(files, skipped)
                state["sig"] = sig
                data.CACHE_DIR.mkdir(parents=True, exist_ok=True)
                tmp = str(cache) + ".tmp"
                with open(tmp, "wb") as fh:
                    pickle.dump(state, fh, protocol=pickle.HIGHEST_PROTOCOL)
                os.replace(tmp, cache)
            with self.lock:
                for k, v in state.items():
                    if k != "sig":
                        setattr(self, k, v)
                self.ready = True
        except Exception as e:  # se ve en pantalla
            self.error = "%s: %s" % (type(e).__name__, e)
        self.build_seconds = round(time.time() - t0, 1)

    def _build(self, files, skipped):
        nodes, raw_links = [], []
        tmp_post = {}
        doclen = array.array("I")
        skipped = list(skipped)
        for f in files:
            text = data.read_file(f["path"])
            if f["rel"].lower().endswith(".pdf") and not text:
                skipped.append({"rel": f["rel"], "motivo": "PDF escaneado o sin texto"})
                continue
            i = len(nodes)
            title = os.path.splitext(os.path.basename(f["rel"]))[0]
            nodes.append({"id": i, "title": title, "rel": f["rel"], "path": f["path"],
                          "type": _type_of(f, text[:2000]), "size": f["size"], "mtime": f["mtime"]})
            raw_links.append({_norm_name(m) for m in LINK_RE.findall(text)})
            toks = tokenize(title + " ") * 3 + tokenize(text[:INDEX_CHARS])
            doclen.append(len(toks))
            for term, tf in Counter(toks).items():
                p = tmp_post.get(term)
                if p is None:
                    p = tmp_post[term] = (array.array("I"), array.array("H"))
                p[0].append(i)
                p[1].append(min(tf, 65535))
        # nombres → id (primero gana; preferimos .md)
        by_name = {}
        for n in sorted(nodes, key=lambda n: (not n["rel"].endswith(".md"), n["id"])):
            by_name.setdefault(_norm_name(n["title"]), n["id"])
        neighbors = [set() for _ in nodes]
        for i, names in enumerate(raw_links):
            for nm in names:
                j = by_name.get(nm)
                if j is not None and j != i:
                    neighbors[i].add(j)
                    neighbors[j].add(i)
        edges = sorted({(min(i, j), max(i, j)) for i, ns in enumerate(neighbors) for j in ns})
        for n in nodes:
            n["deg"] = len(neighbors[n["id"]])
        # términos que aparecen en más del 60 % de los archivos no ayudan a buscar
        limit = max(50, int(len(nodes) * 0.6))
        postings = {t: p for t, p in tmp_post.items() if len(p[0]) <= limit}
        return {"nodes": nodes, "edges": edges, "neighbors": [sorted(s) for s in neighbors],
                "by_name": by_name, "postings": postings, "doclen": doclen,
                "avgdl": (sum(doclen) / len(doclen)) if doclen else 1.0, "skipped": skipped}

    # ── consultas ──
    def resolve(self, name):
        return self.by_name.get(_norm_name(name))

    def search(self, query, k=5, min_score=0.0):
        terms = [t for t in dict.fromkeys(tokenize(query))]
        if not self.ready or not terms:
            return []
        N = len(self.nodes)
        scores = {}
        k1, b = 1.4, 0.75
        for t in terms:
            p = self.postings.get(t)
            if p is None:
                continue
            docs, tfs = p
            idf = math.log(1 + (N - len(docs) + 0.5) / (len(docs) + 0.5))
            for d, tf in zip(docs, tfs):
                dl = self.doclen[d]
                s = idf * tf * (k1 + 1) / (tf + k1 * (1 - b + b * dl / self.avgdl))
                scores[d] = scores.get(d, 0.0) + s
        # pequeño premio por estar conectado (notas centrales)
        ranked = sorted(scores.items(), key=lambda kv: -(kv[1] * (1 + 0.02 * min(self.nodes[kv[0]]["deg"], 25))))
        out = []
        for d, s in ranked[:k]:
            if s < min_score:
                break
            n = self.nodes[d]
            out.append({"id": d, "title": n["title"], "rel": n["rel"], "type": n["type"],
                        "score": round(s, 2), "snippet": self.snippet(d, terms)})
        return out

    def snippet(self, d, terms, width=420):
        text = data.read_file(self.nodes[d]["path"])
        text = re.sub(r"^---\s*\n.*?\n---\s*\n", "", text, flags=re.S)
        low = text.lower().translate(ACCENTS)
        pos = min([p for p in (low.find(t) for t in terms) if p >= 0] or [0])
        start = max(0, pos - width // 3)
        s = text[start:start + width].replace("\n", " ")
        return ("…" if start else "") + re.sub(r"\s+", " ", s).strip() + "…"

    def note(self, d):
        n = self.nodes[d]
        text = data.read_file(n["path"])
        links = {}
        for m in LINK_RE.findall(text):
            j = self.resolve(m)
            if j is not None:
                links[m.strip()] = j
        return {"id": d, "title": n["title"], "rel": n["rel"], "type": n["type"], "deg": n["deg"],
                "text": text[:200000], "links": links,
                "neighbors": [{"id": j, "title": self.nodes[j]["title"]} for j in self.neighbors[d][:60]]}

    def top(self, k=10):
        return [{"id": n["id"], "title": n["title"], "rel": n["rel"], "deg": n["deg"], "type": n["type"]}
                for n in sorted(self.nodes, key=lambda n: -n["deg"])[:k]]

    def graph(self):
        def group(rel):
            parts = rel.split("/")
            return "/".join(parts[:3] if parts[0] == "compartido" else parts[:2])
        return {"nodes": [{"i": n["id"], "t": n["title"], "k": n["type"], "d": n["deg"], "g": group(n["rel"])}
                          for n in self.nodes],
                "edges": self.edges}

    def stats(self):
        by_ext = Counter(os.path.splitext(n["rel"])[1].lower() for n in self.nodes)
        by_type = Counter(n["type"] for n in self.nodes)
        by_root = Counter(n["rel"].split("/")[0] for n in self.nodes)
        return {"archivos": len(self.nodes), "enlaces": len(self.edges), "por_extension": dict(by_ext),
                "por_tipo": dict(by_type.most_common()), "por_carpeta": dict(by_root),
                "saltados": len(self.skipped), "segundos": self.build_seconds}


if __name__ == "__main__":
    import json, sys
    v = Vault()
    v.load()
    if v.error:
        print("ERROR", v.error); sys.exit(1)
    print(json.dumps(v.stats(), ensure_ascii=False, indent=1))
    print("TOP 10:")
    for t in v.top(10):
        print("  %3d  %s  (%s)" % (t["deg"], t["title"], t["rel"]))
    pdfs = [s for s in v.skipped if "PDF" in s["motivo"]]
    print("PDF saltados:", len(pdfs))
    for s in pdfs[:15]:
        print("   ", s["rel"])
    big = [s for s in v.skipped if "2 MB" in s["motivo"]]
    print("Más de 2 MB:", len(big))
    if len(sys.argv) > 1:
        for r in v.search(" ".join(sys.argv[1:])):
            print(r["score"], r["rel"])
