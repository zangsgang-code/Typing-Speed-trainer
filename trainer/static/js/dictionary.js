(function () {
  "use strict";

  const panel = document.getElementById("definition");
  const chips = document.querySelectorAll(".word-chip");
  if (!panel || !chips.length) {
    return;
  }

  function escapeHtml(text) {
    return String(text).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function render(entry) {
    let html = '<h3 class="definition-word">' + escapeHtml(entry.word);
    if (entry.phonetic) {
      html += ' <span class="muted">' + escapeHtml(entry.phonetic) + "</span>";
    }
    html += "</h3>";
    if (!entry.meanings.length) {
      html += '<p class="muted">No definitions were returned for this word.</p>';
    }
    entry.meanings.forEach(function (meaning) {
      html += '<p class="definition-pos">' + escapeHtml(meaning.part_of_speech) + "</p><ol>";
      meaning.definitions.forEach(function (item) {
        html += "<li>" + escapeHtml(item.definition);
        if (item.example) {
          html += '<br><span class="muted">"' + escapeHtml(item.example) + '"</span>';
        }
        html += "</li>";
      });
      html += "</ol>";
    });
    panel.innerHTML = html;
  }

  async function lookup(chip) {
    chips.forEach(function (other) {
      other.classList.toggle("active", other === chip);
      other.setAttribute("aria-pressed", String(other === chip));
    });
    panel.innerHTML = '<p class="muted loading">Looking up "' + escapeHtml(chip.dataset.word) + '"…</p>';
    try {
      const response = await fetch(chip.dataset.url, { credentials: "same-origin" });
      const data = await response.json();
      if (!response.ok) {
        panel.innerHTML = '<p class="definition-error">' + escapeHtml(data.error || "The dictionary could not be reached.") + "</p>";
        return;
      }
      render(data);
    } catch (problem) {
      panel.innerHTML = '<p class="definition-error">The dictionary could not be reached. Check your connection and try again.</p>';
    }
  }

  chips.forEach(function (chip) {
    chip.setAttribute("aria-pressed", "false");
    chip.addEventListener("click", function () {
      lookup(chip);
    });
  });
})();
