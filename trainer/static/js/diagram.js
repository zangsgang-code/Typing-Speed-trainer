(function () {
  "use strict";

  const blocks = document.querySelectorAll("pre.mermaid");
  if (!blocks.length) {
    return;
  }
  if (!window.mermaid) {
    blocks.forEach(function (block) {
      block.classList.add("mermaid-fallback");
    });
    return;
  }
  const dark = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches && document.documentElement.dataset.theme !== "light";
  window.mermaid.initialize({
    startOnLoad: false,
    securityLevel: "strict",
    theme: dark || document.documentElement.dataset.theme === "dark" ? "dark" : "neutral",
    flowchart: { htmlLabels: true, curve: "basis" },
  });
  window.mermaid.run({ nodes: blocks }).catch(function () {
    blocks.forEach(function (block) {
      block.classList.add("mermaid-fallback");
    });
  });
})();
