(function () {
  "use strict";

  const app = document.getElementById("typing-app");
  if (!app) {
    return;
  }

  const target = JSON.parse(document.getElementById("target-text").textContent);
  const duration = Number(app.dataset.duration) || 0;

  const display = document.getElementById("text-display");
  const input = document.getElementById("typing-input");
  const box = document.getElementById("typing-box");
  const finishButton = document.getElementById("finish-btn");
  const form = document.getElementById("submit-form");
  const progressBar = document.getElementById("progress-bar");
  const statusRegion = document.getElementById("typing-status");
  let announcedEnding = false;
  const stats = {
    time: document.getElementById("stat-time"),
    wpm: document.getElementById("stat-wpm"),
    accuracy: document.getElementById("stat-accuracy"),
    errors: document.getElementById("stat-errors"),
  };

  const blockedKeys = ["Enter", "Tab", "ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "Home", "End", "PageUp", "PageDown"];
  const spans = [];
  let previous = "";
  let startTime = null;
  let timerId = null;
  let finished = false;

  function buildDisplay() {
    const fragment = document.createDocumentFragment();
    for (let i = 0; i < target.length; i += 1) {
      const span = document.createElement("span");
      span.className = target[i] === " " ? "char space" : "char";
      span.textContent = target[i];
      fragment.appendChild(span);
      spans.push(span);
    }
    display.appendChild(fragment);
    if (spans.length) {
      spans[0].classList.add("current");
    }
  }

  function announce(message) {
    if (statusRegion) {
      statusRegion.textContent = message;
    }
  }

  function elapsedSeconds() {
    return startTime === null ? 0 : (performance.now() - startTime) / 1000;
  }

  function countCorrect(value) {
    let correct = 0;
    for (let i = 0; i < value.length; i += 1) {
      if (value[i] === target[i]) {
        correct += 1;
      }
    }
    return correct;
  }

  function render(value) {
    let from = 0;
    const shared = Math.min(previous.length, value.length);
    while (from < shared && previous[from] === value[from]) {
      from += 1;
    }
    const to = Math.min(Math.max(previous.length, value.length), target.length - 1);
    for (let i = from; i <= to; i += 1) {
      const span = spans[i];
      span.classList.remove("correct", "incorrect", "current");
      if (i < value.length) {
        span.classList.add(value[i] === target[i] ? "correct" : "incorrect");
      }
    }
    if (value.length < target.length) {
      spans[value.length].classList.add("current");
    }
    keepCaretVisible(value.length);
  }

  function keepCaretVisible(index) {
    const span = spans[Math.min(index, spans.length - 1)];
    if (!span) {
      return;
    }
    const lineHeight = span.offsetHeight || 30;
    const top = span.offsetTop;
    const visibleBottom = display.scrollTop + display.clientHeight;
    if (top + lineHeight * 2 > visibleBottom || top < display.scrollTop) {
      display.scrollTop = Math.max(0, top - lineHeight);
    }
  }

  function formatClock(seconds) {
    const whole = Math.floor(seconds);
    if (whole < 60) {
      return whole + "s";
    }
    const minutes = Math.floor(whole / 60);
    const rest = String(whole % 60).padStart(2, "0");
    return minutes + ":" + rest;
  }

  function updateStats() {
    const value = input.value;
    const seconds = elapsedSeconds();
    const correct = countCorrect(value);
    const minutes = seconds / 60;

    stats.wpm.textContent = seconds >= 1 ? Math.round(correct / 5 / minutes) : 0;
    stats.accuracy.textContent = value.length ? ((correct / value.length) * 100).toFixed(1) + "%" : "100%";
    stats.errors.textContent = value.length - correct;

    if (duration) {
      const remaining = Math.max(0, duration - seconds);
      stats.time.textContent = Math.ceil(remaining) + "s";
      progressBar.style.width = Math.min(100, (seconds / duration) * 100) + "%";
      app.classList.toggle("ending", remaining <= 10 && startTime !== null);
      if (remaining <= 10 && startTime !== null && !announcedEnding) {
        announcedEnding = true;
        announce("Ten seconds left.");
      }
    } else {
      stats.time.textContent = formatClock(seconds);
      progressBar.style.width = (value.length / target.length) * 100 + "%";
    }
  }

  function tick() {
    updateStats();
    if (duration && elapsedSeconds() >= duration) {
      finish();
    }
  }

  function start() {
    startTime = performance.now();
    timerId = window.setInterval(tick, 200);
    finishButton.disabled = false;
    app.classList.add("running");
    announce("Timer started.");
  }

  function finish() {
    if (finished || startTime === null) {
      return;
    }
    finished = true;
    window.clearInterval(timerId);
    const seconds = duration ? Math.min(elapsedSeconds(), duration) : elapsedSeconds();
    updateStats();
    input.disabled = true;
    finishButton.disabled = true;
    finishButton.textContent = "Saving…";
    announce(
      "Finished. " + stats.wpm.textContent + " words per minute, " + stats.accuracy.textContent + " accuracy. Saving your result."
    );
    app.classList.remove("running");
    app.classList.add("finished");
    form.elements.typed.value = input.value;
    form.elements.elapsed.value = seconds.toFixed(2);
    form.submit();
  }

  function moveCaretToEnd() {
    const end = input.value.length;
    input.setSelectionRange(end, end);
  }

  input.addEventListener("input", function () {
    if (finished) {
      return;
    }
    let value = input.value.replace(/\r?\n/g, " ");
    if (value.length > target.length) {
      value = value.slice(0, target.length);
    }
    if (value !== input.value) {
      input.value = value;
    }
    if (startTime === null && value.length > 0) {
      start();
    }
    render(value);
    previous = value;
    updateStats();
    if (value.length === target.length) {
      finish();
    }
  });

  input.addEventListener("keydown", function (event) {
    if (blockedKeys.includes(event.key)) {
      event.preventDefault();
    }
  });

  ["paste", "drop", "cut"].forEach(function (name) {
    input.addEventListener(name, function (event) {
      event.preventDefault();
    });
  });

  input.addEventListener("focus", function () {
    box.classList.add("focused");
    moveCaretToEnd();
  });

  input.addEventListener("blur", function () {
    box.classList.remove("focused");
  });

  input.addEventListener("mouseup", moveCaretToEnd);
  input.addEventListener("select", moveCaretToEnd);

  box.addEventListener("click", function () {
    input.focus();
  });

  finishButton.addEventListener("click", finish);

  buildDisplay();
  updateStats();
  input.focus();
})();
