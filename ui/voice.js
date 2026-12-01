/* JARVIS · voz: micrófono con corte por silencio, transcripción, respuesta hablada y reactor. */
(function () {
  "use strict";
  // ── ajustes (tocar acá) ──
  const SILENCE_MS = 900;        // silencio que cierra el turno
  const VOL_THRESHOLD = 0.018;   // volumen (RMS 0-1) que cuenta como voz
  const MIN_SPEECH_MS = 350;     // menos de esto no se manda (un «sí» dura ~0,4 s)
  const MAX_TURN_MS = 30000;     // un turno no dura más que esto
  const IDLE_RESTART_MS = 15000; // sin voz: se reinicia la grabación para no juntar ruido
  const TICK_MS = 50;            // cada cuánto se mide el volumen

  const S = window.JARVIS;
  const $ = (id) => document.getElementById(id);
  const fmt = (n) => Number(n).toLocaleString("es-AR", { maximumFractionDigits: 1, minimumFractionDigits: 1 });

  const V = {
    convo: false,      // modo conversación: escucha sola después de cada respuesta
    muted: localStorage.getItem("jarvis.muted") === "1",
    stream: null, ctx: null, micAnalyser: null, rec: null, chunks: [],
    listening: false, speaking: false, audio: null, timer: null,
    voiceOk: null, history: [],
  };
  S.voice = V;

  // ── pills ──
  function micPill(state, text) { S.pill("pMic", state, text); }
  function voicePill(st) {
    const v = st && st.voz;
    if (!v) { S.pill("pVoice", "bad", "voz: sin módulo"); V.voiceOk = false; return; }
    if (!v.clave) { S.pill("pVoice", "bad", "voz: falta la clave en .env"); V.voiceOk = false; return; }
    if (v.ok === null) { S.pill("pVoice", "warn", "voz: probando…"); V.voiceOk = null; return; }
    V.voiceOk = v.ok;
    S.pill("pVoice", v.ok ? (V.muted ? "warn" : "ok") : "bad",
      v.ok ? (V.muted ? "voz silenciada" : "voz · " + String(v.nombre || "elegida").split(" - ")[0]) : "voz caída: " + v.detalle);
  }
  function setMuteBtn() { $("bMute").classList.toggle("on", V.muted); $("bMute").title = V.muted ? "Activar la voz" : "Silenciar la voz"; }

  // ── micrófono ──
  async function ensureMic() {
    if (V.stream) return true;
    if (!window.isSecureContext) { micPill("bad", "mic: abrí localhost"); S.toast("El micrófono solo anda en http://localhost:" + location.port + " (no con la IP)."); return false; }
    if (!navigator.mediaDevices || !window.MediaRecorder) {
      micPill("bad", "mic: este navegador no graba"); S.toast("Este navegador no permite grabar. Usá Chrome, Edge o Safari al día."); return false;
    }
    try {
      V.stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
    } catch (e) {
      const blocked = e && (e.name === "NotAllowedError" || e.name === "SecurityError");
      micPill("bad", blocked ? "mic: bloqueado" : "mic: no hay micrófono");
      const inFrame = window.top !== window.self;
      S.toast(inFrame ? "Acá adentro (VS Code u otra app) no hay micrófono: abrí http://localhost:" + location.port + " en Chrome, Edge o Safari."
        : blocked ? "Micrófono bloqueado. En el candado de la barra de direcciones poné Micrófono: Permitir y recargá. Si sigue, Ajustes del Sistema → Privacidad → Micrófono → prendé tu navegador."
        : "No encontré un micrófono: " + (e && e.message));
      return false;
    }
    V.ctx = V.ctx || new (window.AudioContext || window.webkitAudioContext)();
    const src = V.ctx.createMediaStreamSource(V.stream);
    V.micAnalyser = V.ctx.createAnalyser(); V.micAnalyser.fftSize = 1024;
    src.connect(V.micAnalyser);
    micPill("ok", "mic listo");
    return true;
  }
  function rms(analyser) {
    const buf = new Float32Array(analyser.fftSize);
    analyser.getFloatTimeDomainData(buf);
    let s = 0; for (let i = 0; i < buf.length; i++) s += buf[i] * buf[i];
    return Math.sqrt(s / buf.length);
  }
  function pickMime() {
    for (const m of ["audio/webm;codecs=opus", "audio/webm", "audio/ogg;codecs=opus", "audio/mp4"]) if (MediaRecorder.isTypeSupported(m)) return m;
    return "";
  }

  // ── escuchar un turno ──
  async function listen() {
    if (V.listening || V.speaking || S.busy) return;
    if (!(await ensureMic())) { stopConvo(); return; }
    if (V.ctx.state === "suspended") await V.ctx.resume();
    if (V.ctx.state !== "running") { S.toast("Tocá la pantalla una vez para activar el audio y volvé a apretar el micrófono."); stopConvo(); return; }
    const mime = pickMime();
    V.rec = new MediaRecorder(V.stream, mime ? { mimeType: mime } : undefined);
    V.chunks = [];
    V.rec.ondataavailable = (e) => { if (e.data && e.data.size) V.chunks.push(e.data); };
    const t0 = performance.now();
    let first = 0, last = 0, discard = false, forced = false;
    V.listening = true; V.history = []; V.heard = false;
    S.setState("escuchando"); micPill("ok", "mic · escuchando");
    $("bMic").classList.add("on"); $("live").classList.add("on");
    V.rec.start(250);
    V.finishNow = () => { forced = true; };
    V.cancel = () => { discard = true; forced = true; };

    V.timer = setInterval(() => {
      const now = performance.now();
      const v = rms(V.micAnalyser);
      S.setLevel(Math.min(1, v * 9));
      V.history.push(v); if (V.history.length > 56) V.history.shift();
      drawBars(); $("liveSecs").textContent = fmt((now - t0) / 1000) + " s" + (first ? "" : " · hablá");
      if (v > VOL_THRESHOLD) { if (!first) first = now; last = now; V.heard = true; }
      const silent = first && now - last > SILENCE_MS;
      const tooLong = now - t0 > MAX_TURN_MS;
      const idle = !first && now - t0 > IDLE_RESTART_MS;
      if (forced || silent || tooLong || idle) {
        clearInterval(V.timer);
        const speechMs = first ? last - first : 0;
        if (idle && !forced) discard = true;
        stopRec().then((blob) => turnDone(blob, speechMs, discard, idle && !forced));
      }
    }, TICK_MS);
  }
  function stopRec() {
    return new Promise((res) => {
      const rec = V.rec; if (!rec || rec.state === "inactive") return res(null);
      rec.onstop = () => res(new Blob(V.chunks, { type: rec.mimeType || "audio/webm" }));
      rec.stop();
    });
  }
  function endListeningUi() {
    V.listening = false; V.finishNow = V.cancel = null;
    S.setLevel(0); $("live").classList.remove("on");
    $("bMic").classList.toggle("on", V.convo);
    micPill(V.stream ? "ok" : "", V.convo ? "mic · conversación" : (V.stream ? "mic listo" : "micrófono"));
  }
  async function turnDone(blob, speechMs, discard, idle) {
    endListeningUi();
    if (discard || !blob) {
      S.setState("espera");
      if (idle && V.convo) listen();       // sigue esperando que hables
      return;
    }
    if (speechMs < MIN_SPEECH_MS) {       // ruido o un «eh»: no se manda
      S.setState("espera");
      if (V.convo) listen();
      return;
    }
    S.setState("pensando");
    $("ansSay").textContent = "…";
    let r;
    try {
      r = await fetch("/api/listen", { method: "POST", headers: { "Content-Type": blob.type || "audio/webm" }, body: blob }).then((x) => x.json());
    } catch (e) { r = { error: "el servidor no responde" }; }
    if (r.error || !r.texto) {
      S.setState("espera");
      S.toast(r.error ? "No pude transcribir: " + r.error : "No te entendí. Repetilo.", r.error ? "" : "info");
      if (V.convo) listen();              // un fallo de transcripción no corta la charla
      return;
    }
    V.lastStt = r.ms;
    S.ask(r.texto);                       // la respuesta vuelve por «jarvis:answer»
  }

  // ── hablar ──
  async function say(text) {
    if (!text || V.muted || V.voiceOk === false) return false;
    V.speaking = true; S.setState("hablando");
    const t0 = performance.now();
    let res;
    try {
      res = await fetch("/api/speak", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ texto: text }) });
    } catch (e) { res = null; }
    if (!res || !(res.headers.get("Content-Type") || "").startsWith("audio/")) {
      const j = res ? await res.json().catch(() => ({})) : { error: "el servidor no responde" };
      V.speaking = false; S.setState("espera");
      S.toast("La voz no salió: " + (j.error || "error desconocido") + ". Te dejo la respuesta escrita.");
      S.pill("pVoice", "bad", "voz caída");
      return false;
    }
    const blob = await res.blob();
    const ttsMs = Math.round(performance.now() - t0);
    try { V.ctx = V.ctx || new (window.AudioContext || window.webkitAudioContext)(); } catch (e) { V.ctx = null; }
    const url = URL.createObjectURL(blob);
    const audio = new Audio(url); V.audio = audio;
    if (V.ctx) {
      try {
        if (V.ctx.state === "suspended") await V.ctx.resume();
        const src = V.ctx.createMediaElementSource(audio);
        const an = V.ctx.createAnalyser(); an.fftSize = 1024;
        src.connect(an); an.connect(V.ctx.destination);
        V.outAnalyser = an;
      } catch (e) { V.outAnalyser = null; }
    }
    const lvl = setInterval(() => { if (V.outAnalyser) S.setLevel(Math.min(1, rms(V.outAnalyser) * 6)); }, TICK_MS);
    const t = $("timing"); t.textContent = t.textContent + " · voz " + fmt(ttsMs / 1000) + " s" + (V.lastStt ? " · oído " + fmt(V.lastStt / 1000) + " s" : "");
    V.lastStt = null;
    await new Promise((done) => {
      audio.onended = audio.onerror = audio.onpause = done;
      audio.play().catch((e) => { S.toast("El navegador no dejó reproducir el audio: tocá la página una vez y repetí."); done(); });
    });
    clearInterval(lvl); URL.revokeObjectURL(url);
    V.audio = null; V.outAnalyser = null; V.speaking = false;
    S.setLevel(0); S.setState("espera");
    return true;
  }
  function stopSpeaking() { if (V.audio) { V.audio.pause(); } }

  // avisos de tareas: se dicen cuando JARVIS está libre (nunca encima de vos ni de otra respuesta)
  const queue = [];
  S.say = (text) => { if (text) { queue.push(text); drain(); } };
  async function drain() {
    if (!queue.length) return;
    if (V.listening && !V.heard && V.cancel) { V.cancel(); await new Promise((r) => setTimeout(r, 400)); }  // escuchaba en silencio: hablo y vuelvo a escuchar
    if (V.speaking || V.listening || S.busy) { setTimeout(drain, 1000); return; }
    const wasConvo = V.convo;
    await say(queue.shift());
    if (queue.length) drain(); else if (wasConvo && V.convo) listen();
  }

  // cada respuesta (escrita o hablada) se dice en voz alta; en conversación, después vuelve a escuchar
  document.addEventListener("jarvis:answer", async (e) => {
    const r = e.detail || {};
    await say(r.di);
    if (V.convo) listen();
  });

  // ── controles ──
  function unlockAudio() {  // tiene que correr dentro del toque (Safari y Chrome lo exigen)
    try { V.ctx = V.ctx || new (window.AudioContext || window.webkitAudioContext)(); if (V.ctx.state === "suspended") V.ctx.resume(); } catch (e) { V.ctx = null; }
  }
  function startConvo() { unlockAudio(); V.convo = true; $("bMic").classList.add("on"); listen(); }
  function stopConvo() {
    V.convo = false; $("bMic").classList.remove("on");
    if (V.cancel) V.cancel();
    stopSpeaking();
    micPill(V.stream ? "ok" : "", V.stream ? "mic listo" : "micrófono");
  }
  $("bMic").onclick = () => {
    $("bMic").blur();
    if (V.speaking) { stopSpeaking(); if (!V.convo) startConvo(); return; }  // interrumpir y hablar vos
    V.convo ? stopConvo() : startConvo();
  };
  $("bMute").onclick = () => {
    V.muted = !V.muted; localStorage.setItem("jarvis.muted", V.muted ? "1" : "0");
    if (V.muted) stopSpeaking();
    setMuteBtn(); voicePill(S.status);
  };
  document.addEventListener("keydown", (e) => {
    const typing = document.activeElement && /INPUT|TEXTAREA/.test(document.activeElement.tagName);
    if (e.code === "Space" && !typing) {
      e.preventDefault(); e.stopPropagation();
      if (document.activeElement && document.activeElement.tagName === "BUTTON") document.activeElement.blur();
      if (V.speaking) { stopSpeaking(); V.convo = true; return; }     // cortar y escuchar (se reanuda al terminar)
      if (V.listening) { V.finishNow && V.finishNow(); return; }      // ya terminé de hablar
      if (!S.busy) startConvo();
    }
    if (e.key === "Escape") {
      if (V.speaking || V.listening || V.convo) { e.stopImmediatePropagation(); stopConvo(); S.setState(S.busy ? "pensando" : "espera"); }
    }
  }, true);

  // ── barras del micrófono en vivo ──
  function drawBars() {
    const c = $("bars"), ctx = c.getContext("2d"), W = c.width, H = c.height;
    ctx.clearRect(0, 0, W, H);
    const n = 56, bw = W / n;
    for (let i = 0; i < V.history.length; i++) {
      const v = Math.min(1, V.history[i] * 9), h = Math.max(2, v * (H - 4));
      ctx.fillStyle = V.history[i] > VOL_THRESHOLD ? ACENTO.soft : "rgba(160,150,190,0.35)";
      ctx.fillRect(i * bw + 1, (H - h) / 2, bw - 2, h);
    }
  }

  // ── arranque ──
  setMuteBtn();
  document.addEventListener("jarvis:ready", (e) => {
    voicePill(e.detail);
    micPill("", "micrófono · Espacio");
    if (!e.detail.voz || e.detail.voz.ok === null) {
      (async function poll() {
        for (let i = 0; i < 20; i++) {
          await new Promise((r) => setTimeout(r, 1500));
          const st = await fetch("/api/status").then((r) => r.json()).catch(() => null);
          if (st && st.voz && st.voz.ok !== null) { S.status = st; voicePill(st); if (!st.voz.ok) S.toast("La voz no está lista: " + st.voz.detalle); return; }
        }
      })();
    } else if (!e.detail.voz.ok) S.toast("La voz no está lista: " + e.detail.voz.detalle + ". Las respuestas salen escritas.");
    if (new URLSearchParams(location.search).get("voz") === "1") startConvo(); // atajo: /?voz=1 arranca escuchando
  });
})();
