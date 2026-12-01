/* JARVIS · mapa en canvas (no SVG: con SVG se traba pasadas las 1.500 notas).
   Fuerzas con grilla espacial, etiquetas sin pisarse, respira cuando se asienta. */
(function () {
  "use strict";

  // tonos apagados por tipo; el violeta queda solo para lo activo
  const TYPE_COLORS = {
    nota: "#6f7d99", leccion: "#78977f", moc: "#a38f6e", proyecto: "#9a7b7b", regla: "#8783a6",
    referencia: "#6f949e", diario: "#8c8775", inbox: "#76768a", prompt: "#957f9d", pdf: "#9e7b89",
    compartido: "#4a5262", cerebro: "#8a8a9a", cliente: "#9a8667", producto: "#6f9692", campana: "#7f86a3",
    reunion: "#7b8a9e", idea: "#919a74", otro: "#565666",
  };
  const ACCENT = ACENTO.acc, ACCENT_SOFT = ACENTO.soft;
  const BG_DIM = 0.12;

  function rng(seed) { // mulberry32: mismo mapa cada vez
    return function () {
      seed |= 0; seed = (seed + 0x6d2b79f5) | 0;
      let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  function hash(s) { let h = 2166136261; for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); } return h >>> 0; }

  class Graph {
    constructor(canvas, opts) {
      this.c = canvas; this.ctx = canvas.getContext("2d");
      this.opts = opts || {};
      this.nodes = []; this.edges = []; this.adj = [];
      this.cam = { x: 0, y: 0, k: 1 };
      this.hidden = new Set(); this.pulsed = new Set();
      this.hover = null; this.sel = null; this.userMoved = false;
      this.alpha = 0; this.t0 = performance.now(); this.lastDraw = 0;
      this._bind(); this._resize();
      window.addEventListener("resize", () => this._resize());
      requestAnimationFrame((t) => this._frame(t));
    }

    static colorOf(type) { return TYPE_COLORS[type] || TYPE_COLORS.otro; }

    setData(g) {
      const r = rng(2911);
      const groups = new Map();
      this.nodes = g.nodes.map((n) => {
        if (!groups.has(n.g)) groups.set(n.g, groups.size);
        return { id: n.i, title: n.t, type: n.k, deg: n.d, g: groups.get(n.g), x: 0, y: 0, vx: 0, vy: 0,
                 r: Math.min(2.2 + Math.sqrt(n.d) * 1.25, 15), ph: r() * 6.283, color: Graph.colorOf(n.k) };
      });
      // posición inicial: cada grupo en su ángulo, determinista
      const G = groups.size;
      const spread = Math.sqrt(this.nodes.length) * 16;
      const gAngle = [...groups.keys()].map((k) => (hash(k) % 6283) / 1000);
      for (const n of this.nodes) {
        const a = gAngle[n.g] + (r() - 0.5) * 0.8, d = spread * (0.25 + 0.75 * Math.sqrt(r()));
        n.x = Math.cos(a) * d; n.y = Math.sin(a) * d;
      }
      this.edges = g.edges.filter((e) => e[0] < this.nodes.length && e[1] < this.nodes.length);
      this.adj = this.nodes.map(() => []);
      for (const [a, b] of this.edges) { this.adj[a].push(b); this.adj[b].push(a); }
      this.order = this.nodes.slice().sort((a, b) => b.deg - a.deg);
      this.groupCount = G;
      const linked = this.nodes.filter((n) => n.deg > 0).length;
      this.ringR = linked > 20 && linked < this.nodes.length * 0.7 ? Math.sqrt(linked) * 40 + 120 : 0;
      this.alpha = 1; this.userMoved = false; this.ticks = 0;
      // precalentamiento: llega casi acomodado y termina de asentarse a la vista
      const tw = performance.now();
      while (this.alpha > 0.12 && performance.now() - tw < 700) this._tick();
      this.warm = { ticks: this.ticks, ms: Math.round(performance.now() - tw) };
      for (const n of this.nodes) { n.dx = n.x; n.dy = n.y; }
      this._fit(true);
    }

    setHidden(set) { this.hidden = new Set(set); }
    pulse(ids) { this.pulsed = new Set(ids || []); this.pulseT = performance.now(); }
    visible(n) { return !this.hidden.has(n.type); }

    select(id, center) {
      const n = this.nodes[id]; if (!n) return;
      this.sel = n;
      if (center) {
        this.userMoved = true;
        const k = Math.max(this.cam.k, 1.1);
        this._animateCam(n.x, n.y, k);
      }
    }
    clearSelection() { this.sel = null; }

    // ── simulación ──
    _tick() {
      const N = this.nodes, a = this.alpha;
      const cell = 58;
      const grid = new Map();
      for (let i = 0; i < N.length; i++) {
        const n = N[i];
        const key = Math.floor(n.x / cell) * 73856093 ^ Math.floor(n.y / cell) * 19349663;
        let arr = grid.get(key); if (!arr) grid.set(key, (arr = [])); arr.push(i);
        if (n.deg > 0 || !this.ringR) { n.fx = -n.x * 0.0022; n.fy = -n.y * 0.0022; } // gravedad suave
        else { // lo suelto orbita afuera: no aprieta al cerebro
          const d = Math.sqrt(n.x * n.x + n.y * n.y) || 1, f = ((d - this.ringR) / d) * 0.004;
          n.fx = -n.x * f; n.fy = -n.y * f;
        }
      }
      for (let i = 0; i < N.length; i++) {
        const n = N[i], cx = Math.floor(n.x / cell), cy = Math.floor(n.y / cell);
        for (let ox = -1; ox <= 1; ox++) for (let oy = -1; oy <= 1; oy++) {
          const arr = grid.get((cx + ox) * 73856093 ^ (cy + oy) * 19349663); if (!arr) continue;
          for (const j of arr) {
            if (j <= i) continue;
            const m = N[j]; let dx = n.x - m.x, dy = n.y - m.y, d2 = dx * dx + dy * dy;
            const R = 24 + n.r + m.r;
            if (d2 >= R * R) continue;
            if (d2 < 0.01) { dx = (i % 7) - 3 + 0.1; dy = (j % 5) - 2 + 0.1; d2 = dx * dx + dy * dy; }
            const d = Math.sqrt(d2), f = ((R - d) / d) * 0.14;
            n.fx += dx * f; n.fy += dy * f; m.fx -= dx * f; m.fy -= dy * f;
          }
        }
      }
      // resortes en los enlaces
      for (const [i, j] of this.edges) {
        const n = N[i], m = N[j], dx = m.x - n.x, dy = m.y - n.y, d = Math.sqrt(dx * dx + dy * dy) || 1;
        const L = 34 + Math.min(n.r + m.r, 20), f = ((d - L) / d) * 0.035;
        n.fx += dx * f; n.fy += dy * f; m.fx -= dx * f; m.fy -= dy * f;
      }
      // cohesión por carpeta
      const sx = new Float64Array(this.groupCount), sy = new Float64Array(this.groupCount), sc = new Float64Array(this.groupCount);
      for (const n of N) { sx[n.g] += n.x; sy[n.g] += n.y; sc[n.g]++; }
      for (const n of N) {
        if (sc[n.g] < 2) continue;
        const kc = n.deg === 0 ? 0.012 : 0.0015; // lo enlazado se ordena por sus enlaces
        n.fx += (sx[n.g] / sc[n.g] - n.x) * kc; n.fy += (sy[n.g] / sc[n.g] - n.y) * kc;
      }
      for (const n of N) {
        n.vx = (n.vx + n.fx * a) * 0.58; n.vy = (n.vy + n.fy * a) * 0.58;
        n.x += n.vx; n.y += n.vy;
      }
      this.alpha *= 0.988; this.ticks++;
      if (this.alpha < 0.015) this.alpha = 0;
    }

    // ── cámara ──
    _resize() {
      const dpr = window.devicePixelRatio || 1;
      this.dpr = dpr; this.W = window.innerWidth; this.H = window.innerHeight;
      this.c.width = this.W * dpr; this.c.height = this.H * dpr;
    }
    _fit(instant) {
      let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity, any = false;
      const coreOnly = this.ringR && this.nodes.some((n) => n.deg > 0 && this.visible(n));
      for (const n of this.nodes) {
        if (!this.visible(n) || (coreOnly && n.deg === 0)) continue; any = true;
        x0 = Math.min(x0, n.x); y0 = Math.min(y0, n.y); x1 = Math.max(x1, n.x); y1 = Math.max(y1, n.y);
      }
      if (!any) return;
      const padX = coreOnly ? 760 : 700, padY = coreOnly ? 300 : 220; // deja lugar a los paneles
      const k = Math.min((this.W - padX) / Math.max(x1 - x0, 50), (this.H - padY) / Math.max(y1 - y0, 50), 3);
      const t = { x: (x0 + x1) / 2, y: (y0 + y1) / 2 - 20 / k, k: Math.max(k, 0.05) };
      if (instant) this.cam = t; else { this.cam.x += (t.x - this.cam.x) * 0.08; this.cam.y += (t.y - this.cam.y) * 0.08; this.cam.k += (t.k - this.cam.k) * 0.08; }
    }
    _animateCam(x, y, k) { this.camTarget = { x, y, k }; }
    toScreen(x, y) { return [(x - this.cam.x) * this.cam.k + this.W / 2, (y - this.cam.y) * this.cam.k + this.H / 2]; }
    toWorld(sx, sy) { return [(sx - this.W / 2) / this.cam.k + this.cam.x, (sy - this.H / 2) / this.cam.k + this.cam.y]; }

    _bind() {
      const c = this.c; let down = null;
      c.addEventListener("pointerdown", (e) => { down = { x: e.clientX, y: e.clientY, cx: this.cam.x, cy: this.cam.y, moved: 0 }; c.setPointerCapture(e.pointerId); });
      c.addEventListener("pointermove", (e) => {
        if (down) {
          const dx = e.clientX - down.x, dy = e.clientY - down.y;
          down.moved = Math.max(down.moved, Math.abs(dx) + Math.abs(dy));
          if (down.moved > 3) {
            c.classList.add("dragging"); this.userMoved = true; this.camTarget = null;
            this.cam.x = down.cx - dx / this.cam.k; this.cam.y = down.cy - dy / this.cam.k;
          }
          return;
        }
        const h = this._hit(e.clientX, e.clientY);
        if (h !== this.hover) { this.hover = h; c.classList.toggle("pointing", !!h); this.opts.onHover && this.opts.onHover(h); }
      });
      c.addEventListener("pointerup", (e) => {
        c.classList.remove("dragging");
        if (down && down.moved <= 3) {
          const h = this._hit(e.clientX, e.clientY);
          if (h) { this.sel = h; this.opts.onSelect && this.opts.onSelect(h); }
          else { this.sel = null; this.opts.onSelect && this.opts.onSelect(null); }
        }
        down = null;
      });
      c.addEventListener("pointerleave", () => { if (this.hover) { this.hover = null; this.opts.onHover && this.opts.onHover(null); } });
      c.addEventListener("wheel", (e) => {
        e.preventDefault(); this.userMoved = true; this.camTarget = null;
        const [wx, wy] = this.toWorld(e.clientX, e.clientY);
        const k = Math.min(Math.max(this.cam.k * Math.exp(-e.deltaY * 0.0015), 0.03), 8);
        this.cam.k = k;
        this.cam.x = wx - (e.clientX - this.W / 2) / k; this.cam.y = wy - (e.clientY - this.H / 2) / k;
      }, { passive: false });
      c.addEventListener("dblclick", () => { this.userMoved = false; this.camTarget = null; });
    }

    _hit(sx, sy) {
      let best = null, bd = Infinity;
      for (const n of this.nodes) {
        if (!this.visible(n)) continue;
        const [x, y] = this.toScreen(n.dx, n.dy);
        const d = (x - sx) ** 2 + (y - sy) ** 2, rr = Math.max(n.r * this.cam.k, 3) + 4;
        if (d < rr * rr && d < bd) { bd = d; best = n; }
      }
      return best;
    }

    // ── dibujo ──
    _frame(t) {
      requestAnimationFrame((tt) => this._frame(tt));
      if (!this.nodes.length) return;
      if (this.alpha > 0) {
        const steps = this.nodes.length > 3000 ? 1 : this.nodes.length > 1200 ? 2 : 4;
        for (let s = 0; s < steps && this.alpha > 0; s++) this._tick();
      }
      if (t - this.lastDraw < 30) return; // ~30 fps alcanza para respirar
      this.lastDraw = t;
      if (this.camTarget) {
        const ct = this.camTarget;
        this.cam.x += (ct.x - this.cam.x) * 0.12; this.cam.y += (ct.y - this.cam.y) * 0.12; this.cam.k += (ct.k - this.cam.k) * 0.12;
        if (Math.abs(ct.x - this.cam.x) * this.cam.k < 0.5 && Math.abs(ct.k - this.cam.k) < 0.002) this.camTarget = null;
      } else if (!this.userMoved) this._fit(false);
      this._draw(t);
    }

    _draw(t) {
      const ctx = this.ctx, k = this.cam.k, time = (t - this.t0) / 1000;
      ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
      ctx.clearRect(0, 0, this.W, this.H);
      // respiración: cada punto se mece apenas, el conjunto late
      const breath = 1 + Math.sin(time * 0.45) * 0.006;
      for (const n of this.nodes) {
        n.dx = n.x * breath + Math.sin(time * 0.7 + n.ph) * 0.9;
        n.dy = n.y * breath + Math.cos(time * 0.6 + n.ph) * 0.9;
      }
      const focus = this.hover || this.sel;
      const hl = focus ? new Set([focus.id, ...this.adj[focus.id]]) : null;

      // enlaces
      ctx.lineWidth = 1;
      ctx.strokeStyle = hl ? "rgba(255,255,255,0.025)" : "rgba(200,195,225,0.075)";
      ctx.beginPath();
      for (const [i, j] of this.edges) {
        const a = this.nodes[i], b = this.nodes[j];
        if (!this.visible(a) || !this.visible(b)) continue;
        if (hl && (i === focus.id || j === focus.id)) continue;
        const [x1, y1] = this.toScreen(a.dx, a.dy), [x2, y2] = this.toScreen(b.dx, b.dy);
        ctx.moveTo(x1, y1); ctx.lineTo(x2, y2);
      }
      ctx.stroke();
      if (focus) {
        ctx.strokeStyle = "rgba(" + ACENTO.rgb + ",0.75)"; ctx.lineWidth = 1.2; ctx.beginPath();
        for (const j of this.adj[focus.id]) {
          const b = this.nodes[j]; if (!this.visible(b)) continue;
          const [x1, y1] = this.toScreen(focus.dx, focus.dy), [x2, y2] = this.toScreen(b.dx, b.dy);
          ctx.moveTo(x1, y1); ctx.lineTo(x2, y2);
        }
        ctx.stroke();
      }

      // puntos
      const pulseOn = this.pulsed.size > 0;
      const pulseA = pulseOn ? 0.5 + 0.5 * Math.sin((t - (this.pulseT || 0)) / 260) : 0;
      for (const n of this.nodes) {
        if (!this.visible(n)) continue;
        const [x, y] = this.toScreen(n.dx, n.dy);
        if (x < -30 || y < -30 || x > this.W + 30 || y > this.H + 30) continue;
        const r = Math.max(n.r * Math.sqrt(k), 1.3);
        const active = focus && n.id === focus.id, isSel = this.sel && n.id === this.sel.id;
        ctx.globalAlpha = hl && !hl.has(n.id) ? BG_DIM : 1;
        if (active || isSel) {
          ctx.fillStyle = "rgba(" + ACENTO.rgb + ",0.18)"; ctx.beginPath(); ctx.arc(x, y, r + 7, 0, 6.283); ctx.fill();
          ctx.fillStyle = ACCENT;
        } else ctx.fillStyle = hl && hl.has(n.id) ? ACCENT_SOFT : n.color;
        ctx.beginPath(); ctx.arc(x, y, r, 0, 6.283); ctx.fill();
        if (pulseOn && this.pulsed.has(n.id)) {
          ctx.globalAlpha = 0.35 + pulseA * 0.5; ctx.strokeStyle = ACCENT_SOFT; ctx.lineWidth = 1.5;
          ctx.beginPath(); ctx.arc(x, y, r + 4 + pulseA * 4, 0, 6.283); ctx.stroke();
        }
      }
      ctx.globalAlpha = 1;
      this._labels(focus, hl);
    }

    _labels(focus, hl) {
      const ctx = this.ctx, k = this.cam.k, placed = [];
      ctx.font = "11px -apple-system, Inter, system-ui, sans-serif"; ctx.textBaseline = "middle";
      const max = Math.min(8 + Math.round(k * 12), 45);
      const queue = [];
      if (focus) queue.push(focus, ...this.adj[focus.id].map((i) => this.nodes[i]).sort((a, b) => b.deg - a.deg));
      if (this.sel && this.sel !== focus) queue.push(this.sel);
      for (const id of this.pulsed) if (this.nodes[id]) queue.push(this.nodes[id]);
      const prio = queue.length;
      queue.push(...this.order);
      let count = 0;
      const seen = new Set();
      for (let qi = 0; qi < queue.length && count < max + prio; qi++) {
        const n = queue[qi];
        if (seen.has(n.id) || !this.visible(n)) continue; seen.add(n.id);
        if (qi >= prio && n.deg === 0 && k < 2.5) continue;
        if (qi >= prio && hl && !hl.has(n.id)) continue;
        const [x, y] = this.toScreen(n.dx, n.dy);
        if (x < 0 || y < 0 || x > this.W || y > this.H) continue;
        const label = n.title.length > 34 ? n.title.slice(0, 32) + "…" : n.title;
        const w = ctx.measureText(label).width, r = Math.max(n.r * Math.sqrt(k), 1.3);
        const box = [x + r + 4, y - 7, x + r + 6 + w, y + 7];
        let hit = false;
        for (const p of placed) if (box[0] < p[2] && box[2] > p[0] && box[1] < p[3] && box[3] > p[1]) { hit = true; break; }
        if (hit && qi > 0) continue; // se salta la que choca
        placed.push(box); count++;
        const strong = qi < prio;
        ctx.lineWidth = 3; ctx.strokeStyle = "rgba(7,6,11,0.85)"; ctx.strokeText(label, box[0], y);
        ctx.fillStyle = strong ? (focus && n.id === focus.id ? "#ffffff" : "#d9d3ee") : "rgba(185,180,205,0.7)";
        ctx.fillText(label, box[0], y);
      }
    }
  }

  window.Graph = Graph;
})();
