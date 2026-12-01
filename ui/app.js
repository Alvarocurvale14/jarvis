/* JARVIS · interfaz: mapa, nota, filtros, reactor, barra. */
(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const fmt = (n, d = 1) => Number(n).toLocaleString("es-AR", { maximumFractionDigits: d, minimumFractionDigits: d });

  // toda llamada al servidor va con X-Jarvis: el servidor rechaza órdenes que no vengan de esta página
  const _fetch = window.fetch.bind(window);
  window.fetch = (u, o) => { o = o || {}; o.headers = Object.assign({ "X-Jarvis": "1" }, o.headers || {}); return _fetch(u, o); };

  const S = { graph: null, data: null, status: null, hidden: new Set(), noteId: null, reactor: "espera" };
  window.JARVIS = S; // los pasos siguientes (chat, voz) se cuelgan de acá

  // ── avisos visibles ──
  let toastT = null;
  function toast(msg, kind) {
    const t = $("toast"); t.textContent = msg; t.className = "on" + (kind === "info" ? " info" : "");
    clearTimeout(toastT); toastT = setTimeout(() => (t.className = ""), kind === "info" ? 3500 : 7000);
  }
  S.toast = toast;
  function pill(id, state, text) {
    const p = $(id); p.className = "pill " + (state || ""); p.lastElementChild.textContent = text;
  }
  S.pill = pill;

  // ── markdown mínimo con [[enlaces]] que se pulsan ──
  function md(text, links) {
    text = text.replace(/^---\s*\n[\s\S]*?\n---\s*\n/, "");
    const blocks = [], out = [];
    text = text.replace(/```[\s\S]*?```/g, (m) => { blocks.push(m.slice(3, -3).replace(/^\w*\n/, "")); return "\u0000" + (blocks.length - 1) + "\u0000"; });
    const inline = (s) => esc(s)
      .replace(/\[\[([^\]|#\n]+)(#[^\]|\n]*)?(?:\|([^\]\n]*))?\]\]/g, (m, name, h, alias) => {
        const key = name.trim(), id = links && links[key];
        const label = esc(alias || key);
        return id !== undefined ? `<span class="wl" data-id="${id}">${label}</span>` : `<span class="wl dead" title="no está en el mapa">${label}</span>`;
      })
      .replace(/`([^`]+)`/g, "<code>$1</code>")
      .replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>")
      .replace(/(^|[\s(])\*([^*\n]+)\*/g, "$1<i>$2</i>")
      .replace(/\[([^\]]+)\]\((https?:[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
    let list = false, table = false;
    for (const raw of text.split("\n")) {
      const line = raw.trimEnd();
      const code = line.match(/^\u0000(\d+)\u0000$/);
      if (code) { out.push(`<pre>${esc(blocks[+code[1]])}</pre>`); continue; }
      if (/^\s*[-*+] /.test(line) || /^\s*\d+\. /.test(line)) {
        if (!list) { out.push("<ul>"); list = true; }
        out.push("<li>" + inline(line.replace(/^\s*([-*+]|\d+\.) /, "")) + "</li>"); continue;
      } else if (list) { out.push("</ul>"); list = false; }
      if (/^\|.*\|$/.test(line)) {
        if (/^\|[\s:|-]+\|$/.test(line)) continue;
        if (!table) { out.push("<table>"); table = true; }
        out.push("<tr>" + line.slice(1, -1).split("|").map((c) => "<td>" + inline(c.trim()) + "</td>").join("") + "</tr>"); continue;
      } else if (table) { out.push("</table>"); table = false; }
      const h = line.match(/^(#{1,4}) (.*)/);
      if (h) { out.push(`<h${h[1].length}>${inline(h[2])}</h${h[1].length}>`); continue; }
      if (/^> ?/.test(line)) { out.push("<blockquote>" + inline(line.replace(/^> ?/, "")) + "</blockquote>"); continue; }
      if (line.trim()) out.push("<p>" + inline(line) + "</p>");
    }
    if (list) out.push("</ul>"); if (table) out.push("</table>");
    return out.join("");
  }
  S.md = md;

  // ── nota abierta ──
  async function openNote(id, center) {
    if (id === null || id === undefined) return closeNote();
    const r = await fetch("/api/note?id=" + id).then((r) => r.json()).catch(() => ({ error: "sin conexión con el servidor" }));
    if (r.error) return toast(r.error);
    S.noteId = id;
    $("noteType").textContent = r.type + " · " + r.deg + " enlaces";
    $("notePath").textContent = r.rel;
    $("noteBody").innerHTML = md(r.text.length > 60000 ? r.text.slice(0, 60000) + "\n\n… (recortado)" : r.text, r.links);
    $("noteBody").scrollTop = 0;
    $("noteNeighbors").innerHTML = r.neighbors.map((n) => `<span class="chip" data-id="${n.id}">${esc(n.title)}</span>`).join("");
    $("note").classList.add("open"); $("note").scrollTop = 0;
    if (S.graph) S.graph.select(id, center);
    document.querySelectorAll("#topList li").forEach((li) => li.classList.toggle("sel", +li.dataset.id === id));
  }
  function closeNote() {
    $("note").classList.remove("open"); S.noteId = null; if (S.graph) S.graph.clearSelection();
    document.querySelectorAll("#topList li.sel").forEach((li) => li.classList.remove("sel"));
  }
  S.openNote = openNote;
  $("noteClose").onclick = closeNote;
  document.addEventListener("click", (e) => {
    const el = e.target.closest("[data-id]");
    if (el && el.closest("#note, #top, #answer")) openNote(+el.dataset.id, true);
  });

  // ── filtros por tipo ──
  function renderFilters() {
    const counts = {};
    for (const n of S.data.nodes) counts[n.k] = (counts[n.k] || 0) + 1;
    const types = Object.keys(counts).sort((a, b) => counts[b] - counts[a]);
    $("filterList").innerHTML = types.map((t) => `<li data-type="${esc(t)}" class="${S.hidden.has(t) ? "off" : ""}">
      <span class="sw" style="background:${Graph.colorOf(t)}"></span><span class="t">${esc(t)}</span><span class="n">${counts[t]}</span></li>`).join("");
  }
  $("filterList").addEventListener("click", (e) => {
    const li = e.target.closest("li"); if (!li) return;
    const t = li.dataset.type;
    if (e.altKey) { S.hidden = new Set(Object.keys(countTypes()).filter((x) => x !== t)); }
    else S.hidden.has(t) ? S.hidden.delete(t) : S.hidden.add(t);
    S.graph.setHidden(S.hidden); S.graph.userMoved = false; renderFilters();
  });
  $("filtersAll").onclick = () => { S.hidden.clear(); S.graph.setHidden(S.hidden); S.graph.userMoved = false; renderFilters(); };
  function countTypes() { const c = {}; for (const n of S.data.nodes) c[n.k] = 1; return c; }

  // ── más conectadas y saltados ──
  function renderTop() {
    $("topCount").textContent = S.data.nodes.length.toLocaleString("es-AR") + " archivos";
    $("topList").innerHTML = S.data.top.filter((n) => n.deg > 0).map((n) => `<li data-id="${n.id}">
      <span class="n">${n.deg}</span><span class="sw" style="background:${Graph.colorOf(n.type)}"></span><span class="t" title="${esc(n.rel)}">${esc(n.title)}</span></li>`).join("");
    const sk = S.data.saltados || [];
    const d = $("skipped");
    d.style.display = sk.length ? "" : "none";
    d.querySelector("summary").textContent = sk.length + " archivos saltados (PDF escaneados o de más de 2 MB)";
    d.querySelector("ul").innerHTML = sk.map((s) => `<li title="${esc(s.motivo)}">${esc(s.rel)} — ${esc(s.motivo)}</li>`).join("");
  }

  // ── reactor ──
  const R = { el: $("reactor"), t0: performance.now(), level: 0 };
  const REACTOR_TXT = { espera: "en espera", escuchando: "escuchando", pensando: "pensando", hablando: "hablando" };
  S.setState = function (st) {
    S.reactor = st; $("reactorState").textContent = REACTOR_TXT[st] || st;
    $("reactorState").style.color = st === "espera" ? "" : "var(--accent-soft)";
  };
  S.setLevel = (v) => { R.level = v; };
  function drawReactor(t) {
    requestAnimationFrame(drawReactor);
    const c = R.el, ctx = c.getContext("2d"), W = c.width, cx = W / 2, cy = W / 2, time = (t - R.t0) / 1000;
    ctx.clearRect(0, 0, W, W);
    const st = S.reactor;
    const speed = { espera: 0.12, escuchando: 0.35, pensando: 1.1, hablando: 0.5 }[st] || 0.12;
    const active = st !== "espera";
    const lvl = st === "escuchando" || st === "hablando" ? R.level : 0;
    R.rot = (R.rot || 0) + speed * 0.016 * 2;
    const rings = [
      { r: 210, n: 96, len: 10, w: 2, dir: 1 }, { r: 182, n: 60, len: 16, w: 3, dir: -1.4 },
      { r: 150, n: 36, len: 8, w: 4, dir: 0.8 }, { r: 124, n: 120, len: 5, w: 1.5, dir: -0.5 },
    ];
    rings.forEach((g, gi) => {
      const rot = R.rot * g.dir;
      for (let i = 0; i < g.n; i++) {
        const a = rot + (i / g.n) * Math.PI * 2;
        const gap = gi === 1 && i % 10 > 7; if (gap) continue;
        const boost = active ? (0.5 + 0.5 * Math.sin(a * 3 + time * 3)) * lvl * 18 : 0;
        const r1 = g.r, r2 = g.r + g.len + boost;
        const on = active && (i + Math.floor(time * (gi + 2) * 3)) % (gi + 5) === 0;
        ctx.strokeStyle = on ? ACENTO.soft : active ? "rgba(" + ACENTO.rgb + ",0.55)" : "rgba(160,150,190,0.28)";
        ctx.lineWidth = g.w;
        ctx.beginPath(); ctx.moveTo(cx + Math.cos(a) * r1, cy + Math.sin(a) * r1); ctx.lineTo(cx + Math.cos(a) * r2, cy + Math.sin(a) * r2); ctx.stroke();
      }
    });
    // arco de progreso cuando piensa
    if (st === "pensando") {
      ctx.strokeStyle = ACENTO.acc; ctx.lineWidth = 3;
      ctx.beginPath(); ctx.arc(cx, cy, 104, time * 4, time * 4 + 1.2); ctx.stroke();
      ctx.beginPath(); ctx.arc(cx, cy, 104, time * 4 + Math.PI, time * 4 + Math.PI + 1.2); ctx.stroke();
    }
    // núcleo con poco brillo
    const glow = ctx.createRadialGradient(cx, cy, 10, cx, cy, 100);
    glow.addColorStop(0, active ? "rgba(" + ACENTO.rgb + ",0.22)" : "rgba(" + ACENTO.rgb + ",0.08)");
    glow.addColorStop(1, "rgba(" + ACENTO.rgb + ",0)");
    ctx.fillStyle = glow; ctx.beginPath(); ctx.arc(cx, cy, 100, 0, 6.283); ctx.fill();
    ctx.strokeStyle = active ? "rgba(183,155,255,0.6)" : "rgba(160,150,190,0.25)"; ctx.lineWidth = 1.5;
    ctx.beginPath(); ctx.arc(cx, cy, 96 + lvl * 8, 0, 6.283); ctx.stroke();
    ctx.fillStyle = active ? "#ece6ff" : "#bdb6d2";
    ctx.font = "600 30px -apple-system, Inter, system-ui, sans-serif"; ctx.textAlign = "center"; ctx.textBaseline = "middle";
    ctx.fillText(S.nombre || "JARVIS", cx, cy);
  }
  requestAnimationFrame(drawReactor);

  // ── barra: ejemplos que rotan ──
  const EXAMPLES = [
    "¿Qué dice la lección de apagar lo que pierde?", "Dame el parte del día", "¿Qué tengo esta semana?",
    "Planeá mi día", "¿Hay correos sin leer?", "Recordá que el lunes reviso reembolsos", "¿Qué opinás de subir presupuesto en Italia?",
    "Buscá en internet el CPM promedio en Polonia",
  ];
  let exI = 0;
  setInterval(() => { if (!$("q").value) $("q").placeholder = EXAMPLES[(exI = (exI + 1) % EXAMPLES.length)]; }, 4000);
  $("q").placeholder = EXAMPLES[0];

  // ── conversación ──
  S.cid = (crypto.randomUUID ? crypto.randomUUID() : String(Date.now()) + Math.random()).slice(0, 36); // cada recarga = conversación nueva
  S.busy = false;
  const TOOL_LABEL = { buscar_en_mi_cerebro: "buscó en tus archivos", investigar_en_la_web: "investigó en internet", leer_correo: "leyó el correo",
    parte_del_dia: "parte del día", recordar: "memoria", planear_el_dia: "plan del día", numeros_del_negocio: "números en vivo del panel" };
  const short = (rel) => (rel || "").split("/").pop();
  const secs = (ms) => fmt(ms / 1000, 1) + " s";

  function renderCard(c) {
    if (!c) return "";
    if (c.tipo === "buscar") {
      if (!c.resultados.length) return '<div class="toolcard">Sin coincidencias en tus archivos.</div>';
      const rows = c.resultados.map((x) => `<div class="row"><span class="k">${fmt(x.score, 1)}</span><div>
        <span class="src" data-id="${x.id}">${esc(x.title)}</span> <span class="badge">${esc(x.rel)}</span><div style="color:var(--muted)">${esc(x.snippet)}</div></div></div>`).join("");
      if (c.no_relevante) return `<details class="toolcard" style="opacity:.6"><summary style="cursor:pointer;color:var(--faint)">${c.resultados.length} resultados no relevantes (no se usaron)</summary>${rows}</details>`;
      return '<div class="toolcard">' + rows + "</div>";
    }
    if (c.tipo === "correo") {
      if (!c.conectado) return '<div class="toolcard"><span class="warn">Correo no conectado.</span> Exportalo a data/real/inbox.json (ver README).</div>';
      return '<div class="toolcard">' + c.correos.map((m) => `<div class="row"><span class="k">${esc((m.fecha || "").slice(5, 16).replace("T", " "))}</span><div>
        ${m.leido ? "" : '<span class="badge hot">sin leer</span> '}<b>${esc(m.de)}</b> · ${esc(m.asunto)}
        ${m.en_archivos ? `<div><span class="badge hot">en tus archivos</span> <span class="src" data-name="${esc(short(m.en_archivos))}">${esc(short(m.en_archivos))}</span></div>` : '<div style="color:var(--faint)">no está en tus archivos</div>'}</div></div>`).join("") + "</div>";
    }
    if (c.tipo === "parte") {
      const ev = c.eventos === null ? '<div class="row"><span class="k">calendario</span><span class="warn">no conectado</span></div>'
        : (c.eventos.length ? c.eventos.map((e) => `<div class="row"><span class="k">${esc((e.inicio || "").slice(c.semana ? 5 : 11, 16).replace("T", " "))}</span><div>${esc(e.titulo || "")} <span style="color:var(--faint)">${esc(e.lugar || "")}</span></div></div>`).join("")
          : '<div class="row"><span class="k">calendario</span><span>nada agendado</span></div>');
      const ml = c.sin_leer === null ? '<div class="row"><span class="k">correo</span><span class="warn">no conectado</span></div>'
        : `<div class="row"><span class="k">sin leer</span><div>${c.sin_leer.length ? c.sin_leer.map((m) => esc(m.de + ": " + m.asunto)).join("<br>") : "nada"}</div></div>`;
      const pd = c.pendientes.map((p) => `<div class="row"><span class="k">${p.plata ? '<span class="badge hot">plata</span>' : ""}${p.atrasado ? ' <span class="badge">atrasado</span>' : ""}</span><div>${esc(p.texto)} <span class="src" data-name="${esc(short(p.archivo))}">${esc(short(p.archivo))}</span></div></div>`).join("");
      return `<div class="toolcard"><div style="color:var(--faint);font:11px var(--mono)">${c.semana ? "SEMANA" : "HOY"} · ${esc(c.hoy)}</div>${ev}${ml}${pd || '<div class="row"><span class="k">pendientes</span><span>ninguno</span></div>'}</div>`;
    }
    if (c.tipo === "plan") {
      return '<div class="toolcard">' + c.items.map((p, i) => `<div class="row"><span class="k">${i + 1}</span><div><b>${esc(p.que || "")}</b>
        <div style="color:var(--muted)">${esc(p.por_que || "")}${p.fuente ? ` · <span class="src" data-name="${esc(short(p.fuente))}">${esc(short(p.fuente))}</span>` : ""}</div></div></div>`).join("") + "</div>";
    }
    if (c.tipo === "confirmar" || c.tipo === "tarea") {
      const t = c.tarea || {};
      const btns = t.estado === "esperando_ok" ? `<div class="tbtns"><button class="btn primary" data-tok="${t.id}">Sí, hacelo</button><button class="btn" data-tno="${t.id}">No</button></div>`
        : (t.estado === "corriendo" || t.estado === "en_cola") ? `<div class="tbtns"><button class="btn" data-tno="${t.id}">Cancelar</button></div>` : "";
      return `<div class="toolcard"><div class="row"><span class="k"><span class="est ${t.estado}">${esc(EST[t.estado] || t.estado)}</span></span><div>${esc(t.orden || "")}
        ${t.plata ? '<div><span class="badge hot">toca plata</span></div>' : ""}</div></div>${btns}</div>`;
    }
    if (c.tipo === "numeros") {
      const t = c.total || {};
      const usd = (x) => (x === null || x === undefined) ? "–" : fmt(x, 0);
      const sg = (x) => (x > 0 ? "+" : "") + fmt(x, 0);
      const per = { hoy: "HOY", ayer: "AYER" }[c.periodo] || ("ÚLTIMOS " + c.periodo + " DÍAS");
      const rows = (c.lineas || []).map((f) => `<tr><td>${esc(f.nombre)}</td><td class="${f.ganancia < 0 ? "warn" : ""}">${sg(f.ganancia)}</td><td>${f.ventas}</td><td>${usd(f.bruto)}</td><td>${usd(f.gasto)}</td><td>${f.roas === null ? "–" : fmt(f.roas, 2)}</td></tr>`).join("");
      return `<div class="toolcard"><div style="color:var(--faint);font:11px var(--mono)">${per} · ${esc(c.rango[0])}${c.rango[0] !== c.rango[1] ? " a " + esc(c.rango[1]) : ""} · panel propio · gasto leído ${esc(c.gasto_leido_a_las || "?")}</div>
        <div class="row"><span class="k">ganancia</span><div><b class="${t.ganancia < 0 ? "warn" : ""}">${sg(t.ganancia)} USD</b>${c.dias > 1 ? ` · ${sg(t.por_dia)} por día` : ""} <span style="color:var(--faint)">(neto − gasto − devoluciones − fijos)</span></div></div>
        <div class="row"><span class="k">ventas</span><div>${t.ventas} · cobrado ${usd(t.bruto)} (neto ${usd(t.neto)}, pos-pago ${usd(t.pos)}) · gasto ${usd(t.gasto)} · ROAS <b>${t.roas === null ? "–" : fmt(t.roas, 2)}</b></div></div>
        <div class="row"><span class="k">meta</span><div>faltan ${usd(5000 - t.por_dia)} USD por día para 5.000</div></div>
        <table class="ntable"><tr><th>mercado</th><th>ganancia</th><th>ventas</th><th>cobrado</th><th>gasto</th><th>ROAS</th></tr>${rows}</table></div>`;
    }
    if (c.tipo === "memoria") {
      if (!c.items.length) return '<div class="toolcard">Todavía no guardé nada.</div>';
      return '<div class="toolcard">' + c.items.map((m) => `<div class="row"><span class="k">${esc(m.fecha)}</span><div>${esc(m.texto)}</div></div>`).join("") + "</div>";
    }
    return "";
  }
  S.renderCard = renderCard;

  // ── tareas (modo hacer) ──
  const EST = { esperando_ok: "espera tu sí", en_cola: "en cola", corriendo: "haciendo", listo: "listo", error: "falló", cancelada: "cancelada", interrumpida: "cortada" };
  S.tareas = { prev: {}, list: [] };
  const mmss = (s) => Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0");
  function renderTareas(list) {
    S.tareas.list = list;
    const shown = list.slice(0, 12);
    $("tareasCard").style.display = shown.length ? "" : "none";
    const act = list.filter((t) => ["corriendo", "en_cola", "esperando_ok"].includes(t.estado)).length;
    $("tareasCount").textContent = act ? act + " activas" : "";
    $("tareasList").innerHTML = shown.map((t) => {
      const last = t.estado === "corriendo" ? (t.pasos || []).slice(-1)[0] || "arrancando…" : (t.decir || "");
      const btn = t.estado === "esperando_ok" ? `<div class="tbtns"><button class="btn primary" data-tok="${t.id}">Sí</button><button class="btn" data-tno="${t.id}">No</button></div>`
        : (t.estado === "corriendo" || t.estado === "en_cola") ? `<div class="tbtns"><button class="btn" data-tno="${t.id}">Cancelar</button></div>` : "";
      return `<li data-tarea="${t.id}"><div class="trow"><span class="est ${t.estado}">${EST[t.estado] || t.estado}</span><span class="t" title="${esc(t.orden)}">${esc(t.orden)}</span></div>
        <div class="sub">${t.estado === "esperando_ok" ? "" : mmss(t.segundos) + " · "}${esc(last)}</div>${btn}</li>`;
    }).join("");
  }
  function showTarea(t) {
    const pasos = (t.pasos || []).map((p) => "- " + p).join("\n");
    const det = (t.resultado ? md(t.resultado, {}) : "") + (pasos ? `<details class="toolcard"><summary style="cursor:pointer;color:var(--faint)">${(t.pasos || []).length} pasos</summary>${md(pasos, {})}</details>` : "")
      + (t.error ? `<div class="warn">${esc(t.error)}</div>` : "");
    const meta = [`<span class="est ${t.estado}">${EST[t.estado] || t.estado}</span>`, mmss(t.segundos)];
    if (t.costo_usd) meta.push("cuota ≈ " + fmt(t.costo_usd, 2) + " USD");
    if (t.sesion) meta.push(`seguir en la terminal: <code>claude --resume ${esc(t.sesion)}</code>`);
    showAnswer(t.pedido, t.decir || t.orden, det, meta.join(" · "));
  }
  async function pollTareas() {
    const r = await fetch("/api/tareas").then((x) => x.json()).catch(() => null);
    if (r && r.tareas) {
      for (const t of r.tareas) {
        const before = S.tareas.prev[t.id];
        if (before && ["corriendo", "en_cola"].includes(before) && ["listo", "error"].includes(t.estado)) {
          toast((t.estado === "listo" ? "Terminó: " : "Falló: ") + (t.decir || t.orden), "info");
          if (S.say) S.say((t.estado === "listo" ? "Terminé. " : "Falló una tarea. ") + (t.decir || ""));
          if (!$("answer").classList.contains("open")) showTarea(t);
        }
        S.tareas.prev[t.id] = t.estado;
      }
      renderTareas(r.tareas);
    }
    const active = r && r.tareas && r.tareas.some((t) => ["corriendo", "en_cola", "esperando_ok"].includes(t.estado));
    setTimeout(pollTareas, active ? 2500 : 8000);
  }
  S.pollTareas = pollTareas;
  async function tareaAccion(id, ok) {
    const r = await fetch("/api/tarea/" + (ok ? "confirmar" : "cancelar"), { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id }) }).then((x) => x.json()).catch(() => ({ error: "el servidor no responde" }));
    if (r.error) return toast(r.error);
    toast(ok ? "Lanzado. Te aviso cuando termine." : "Cancelada.", "info");
    if (S.say) S.say(ok ? "Dale, lo lanzo." : "Listo, no lo hago.");
    const t = S.tareas.list.find((x) => x.id === id); if (t) t.estado = r.tarea.estado;
    fetch("/api/tareas").then((x) => x.json()).then((r) => { for (const t of r.tareas) S.tareas.prev[t.id] = t.estado; renderTareas(r.tareas); });
    $("ansDetail").querySelectorAll(`[data-tok="${id}"],[data-tno="${id}"]`).forEach((b) => b.closest(".tbtns").remove());
  }
  document.addEventListener("click", (e) => {
    const ok = e.target.closest("[data-tok]"), no = e.target.closest("[data-tno]");
    if (ok) { e.stopPropagation(); return tareaAccion(ok.dataset.tok, true); }
    if (no) { e.stopPropagation(); return tareaAccion(no.dataset.tno, false); }
    const li = e.target.closest("#tareasList li[data-tarea]");
    if (li) { const t = S.tareas.list.find((x) => x.id === li.dataset.tarea); if (t) showTarea(t); }
  });

  S.ask = async function (text) {
    if (S.busy) return toast("Esperá: todavía estoy pensando la anterior.", "info");
    S.busy = true;
    const web = /internet|en la web|google|investig|averigu|online/i.test(text);
    S.setState("pensando");
    showAnswer(text, web ? "Buscando en internet… tarda de 15 a 40 segundos." : "…", "", web ? '<span class="warn">búsqueda en internet: es la respuesta lenta</span>' : "");
    const tClient = performance.now();
    let r;
    try {
      r = await fetch("/api/ask", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ q: text, cid: S.cid }) }).then((x) => x.json());
    } catch (e) { r = { error: "el servidor no responde" }; }
    S.busy = false;
    if (r.error) { S.setState("espera"); showAnswer(text, "", "", `<span class="warn">${esc(r.error)}</span>`); document.dispatchEvent(new CustomEvent("jarvis:answer", { detail: r })); return null; }
    const total = Math.round(performance.now() - tClient);
    const ids = (r.card && r.card.tipo === "buscar" && !r.card.no_relevante) ? r.card.resultados.map((x) => x.id) : [];
    if (S.graph) S.graph.pulse(ids);
    const meta = [];
    meta.push(`<span class="${!r.web && total > 6000 ? "warn" : ""}">${secs(total)}</span>`);
    meta.push(`cerebro ${secs(r.ms_cerebro)} · herramienta ${secs(r.ms_herramienta)}`);
    if (r.herramienta) meta.push(TOOL_LABEL[r.herramienta] || r.herramienta); else meta.push("conversación");
    if (r.modo === "respaldo") meta.push(`<span class="warn">${esc(r.aviso)}</span>`);
    if (r.no_conectado) meta.push(`<span class="warn">no conectado: ${esc(r.no_conectado)}</span>`);
    if (r.recordado) meta.push(`<span class="src">guardado en ${esc(r.recordado.archivo)}</span>`);
    if (r.tarea) { meta.push(r.tarea.estado === "esperando_ok" ? '<span class="warn">espera tu «sí»</span>' : "lanzado en segundo plano"); S.tareas.prev[r.tarea.id] = r.tarea.estado; fetch("/api/tareas").then((x) => x.json()).then((x) => renderTareas(x.tareas)); }
    if (r.formato_ok === false) meta.push('<span class="warn">respuesta sin formato JSON</span>');
    let det = renderCard(r.card);
    if (r.detalle) det += `<div>${md(r.detalle, {})}</div>`;
    if (r.recordado) det = `<div class="toolcard"><div class="row"><span class="k">guardé</span><div>${esc(r.recordado.texto)}</div></div></div>` + det;
    showAnswer(text, r.di, det, meta.join(" · "));
    $("timing").textContent = (r.modo === "respaldo" ? "respaldo · " : "") + secs(total);
    pill("pBrain", r.modo === "respaldo" ? "bad" : "ok", r.modo === "respaldo" ? "cerebro: sin respuesta" : "cerebro · " + secs(r.ms_cerebro));
    S.setState("espera");
    document.dispatchEvent(new CustomEvent("jarvis:answer", { detail: r }));
    return r;
  };

  $("ansClose").onclick = () => $("answer").classList.remove("open");
  $("bDay").onclick = () => S.ask("Dame el parte del día");
  $("bPlan").onclick = () => S.ask("Planeá mi día");
  $("bMem").onclick = async () => {
    const c = await fetch("/api/memory").then((x) => x.json()).catch(() => null);
    showAnswer("", "Esto es lo que tengo guardado.", renderCard(c), "memoria · " + (c ? c.items.length : 0) + " cosas");
  };
  document.addEventListener("click", (e) => {
    const el = e.target.closest("[data-name]"); if (!el) return;
    fetch("/api/note?name=" + encodeURIComponent(el.dataset.name)).then((x) => x.json()).then((n) => { if (!n.error) openNote(n.id, true); });
  });

  function showAnswer(you, say, detailHtml, metaHtml) {
    $("ansYou").textContent = you ? "Vos: " + you : "";
    $("ansSay").textContent = say || "";
    $("ansDetail").innerHTML = detailHtml || "";
    $("ansMeta").innerHTML = metaHtml || "";
    $("answer").classList.add("open"); $("answer").scrollTop = 0;
  }
  S.showAnswer = showAnswer;
  $("bar").addEventListener("submit", (e) => {
    e.preventDefault();
    const text = $("q").value.trim(); if (!text) return;
    $("q").value = ""; S.ask(text);
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && document.activeElement !== $("q") && !S.onEsc) { $("answer").classList.remove("open"); }
  });

  // ── arranque ──
  async function boot() {
    let st;
    for (;;) {
      st = await fetch("/api/status").then((r) => r.json()).catch(() => null);
      if (!st) { pill("pVault", "bad", "servidor caído"); $("loadingInfo").textContent = " · el servidor no responde"; await sleep(2000); continue; }
      S.status = st;
      if (st.asistente) { S.nombre = st.asistente; document.title = st.asistente; }
      pill("pMode", st.modo === "demo" ? "demo" : "ok", st.modo === "demo" ? "DEMO · hoy " + st.hoy : "datos reales · " + st.hoy);
      if (st.vault_error) { pill("pVault", "bad", "mapa: " + st.vault_error); $("loadingInfo").textContent = " · error: " + st.vault_error; return; }
      if (st.vault_listo) break;
      pill("pVault", "warn", "leyendo carpetas…"); await sleep(700);
    }
    const s = st.stats;
    pill("pVault", "ok", s.archivos.toLocaleString("es-AR") + " notas · " + s.enlaces.toLocaleString("es-AR") + " enlaces");
    const cb = st.cerebro;
    if (!cb) pill("pBrain", "", "cerebro: sin módulo");
    else if (cb.ok === null) { pill("pBrain", "warn", "cerebro: calentando…"); pollBrain(); }
    else pill("pBrain", cb.ok ? "ok" : "bad", cb.ok ? "cerebro listo · " + secs(cb.warm_ms) : "cerebro caído: " + cb.detalle);
    S.data = await fetch("/api/graph").then((r) => r.json());
    $("loading").style.display = "none";
    S.graph = new Graph($("map"), {
      onSelect: (n) => (n ? openNote(n.id, false) : closeNote()),
      onHover: () => {},
    });
    S.graph.setData(S.data);
    renderFilters(); renderTop(); pollTareas();
    document.dispatchEvent(new CustomEvent("jarvis:ready", { detail: st }));
    const qp = new URLSearchParams(location.search).get("q"); // atajo: /?q=Planeá mi día
    if (qp) S.ask(qp);
  }
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  async function pollBrain() {
    for (let i = 0; i < 40; i++) {
      await sleep(1500);
      const st = await fetch("/api/status").then((r) => r.json()).catch(() => null);
      const cb = st && st.cerebro; if (!cb || cb.ok === null) continue;
      pill("pBrain", cb.ok ? "ok" : "bad", cb.ok ? "cerebro listo · " + secs(cb.warm_ms) : "cerebro caído: " + cb.detalle);
      if (!cb.ok) toast("El cerebro (claude -p) no responde: " + cb.detalle + ". Sigo en modo respaldo.");
      return;
    }
  }
  boot();
})();
