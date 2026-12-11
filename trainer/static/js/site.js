(function () {
  "use strict";

  const EYE =
    '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5C6.5 5 2.7 9.1 1.5 12c1.2 2.9 5 7 10.5 7s9.3-4.1 10.5-7C21.3 9.1 17.5 5 12 5Zm0 11.5a4.5 4.5 0 1 1 0-9 4.5 4.5 0 0 1 0 9Zm0-7a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5Z"/></svg>';
  const EYE_OFF =
    '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3.3 2 2 3.3l3.1 3.1C3.4 7.8 2.2 9.8 1.5 12c1.2 2.9 5 7 10.5 7 1.9 0 3.6-.5 5.1-1.2l3.6 3.6 1.3-1.3L3.3 2ZM12 16.5A4.5 4.5 0 0 1 7.5 12c0-.8.2-1.5.5-2.1l1.6 1.6A2.5 2.5 0 0 0 12.5 14.4l1.6 1.6c-.6.3-1.3.5-2.1.5ZM12 5c-1.3 0-2.6.3-3.7.7l1.9 1.9c.6-.1 1.2-.1 1.8-.1a4.5 4.5 0 0 1 4.5 4.5c0 .6 0 1.2-.2 1.8l2.9 2.9c1.5-1.3 2.6-2.9 3.3-4.7C21.3 9.1 17.5 5 12 5Z"/></svg>';

  function setupPasswordToggles() {
    document.querySelectorAll("[data-password-toggle]").forEach(function (button) {
      const input = document.getElementById(button.getAttribute("aria-controls"));
      if (!input) {
        return;
      }
      const label = button.querySelector("span");
      const icon = button.querySelector("i");

      function render(shown) {
        icon.innerHTML = shown ? EYE_OFF : EYE;
        label.textContent = shown ? "Hide" : "Show";
        button.setAttribute("aria-pressed", String(shown));
        button.setAttribute("aria-label", shown ? "Hide password" : "Show password");
      }

      button.addEventListener("click", function () {
        const shown = input.type === "password";
        input.type = shown ? "text" : "password";
        render(shown);
        input.focus();
        const end = input.value.length;
        try {
          input.setSelectionRange(end, end);
        } catch (problem) {
          return;
        }
      });

      const form = input.form;
      if (form) {
        form.addEventListener("submit", function () {
          input.type = "password";
        });
      }

      render(false);
      button.hidden = false;
    });
  }

  function setupMenu() {
    const toggle = document.getElementById("nav-toggle");
    const panel = document.getElementById("nav-panel");
    if (!toggle || !panel) {
      return;
    }

    function setOpen(open) {
      panel.classList.toggle("open", open);
      toggle.setAttribute("aria-expanded", String(open));
      toggle.setAttribute("aria-label", open ? "Close menu" : "Open menu");
      document.body.classList.toggle("menu-open", open);
    }

    toggle.addEventListener("click", function () {
      setOpen(!panel.classList.contains("open"));
    });

    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && panel.classList.contains("open")) {
        setOpen(false);
        toggle.focus();
      }
    });

    document.addEventListener("click", function (event) {
      if (panel.classList.contains("open") && !panel.contains(event.target) && !toggle.contains(event.target)) {
        setOpen(false);
      }
    });

    window.matchMedia("(min-width: 1025px)").addEventListener("change", function (query) {
      if (query.matches) {
        setOpen(false);
      }
    });
  }

  setupPasswordToggles();
  setupMenu();
})();
