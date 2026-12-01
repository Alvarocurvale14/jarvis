(function () {
  const css = getComputedStyle(document.documentElement);
  const acc = (css.getPropertyValue("--accent") || "").trim() || "#8b5cf6";
  const soft = (css.getPropertyValue("--accent-soft") || "").trim() || "#b79bff";
  const h = acc.replace("#", "");
  const rgb = [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16) || 0).join(",");
  window.ACENTO = { acc, soft, rgb };
})();
