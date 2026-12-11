(function () {
  "use strict";

  const app = document.getElementById("race-app");
  if (!app) {
    return;
  }

  const urls = {
    state: app.dataset.stateUrl,
    progress: app.dataset.progressUrl,
    start: app.dataset.startUrl,
  };
  const csrfMeta = document.querySelector('meta[name="csrf-token"]');
  const csrfToken = csrfMeta ? csrfMeta.content : "";
  const byId = function (id) {
    return document.getElementById(id);
  };

  const ui = {
    statusText: byId("race-status-text"),
    startButton: byId("start-btn"),
    leaveForm: byId("leave-form"),
    track: byId("race-track"),
    countdown: byId("race-countdown"),
    display: byId("race-display"),
    input: byId("race-input"),
    box: byId("race-box"),
    lock: byId("race-lock"),
    lockText: byId("race-lock-text"),
    results: byId("race-results"),
    resultsTitle: byId("results-title"),
    resultsBody: byId("results-body"),
    rematchForm: byId("rematch-form"),
    rematchButton: byId("rematch-btn"),
    rematchNotice: byId("rematch-notice"),
    playerCount: byId("player-count"),
    error: byId("race-error"),
    announcer: byId("race-announcer"),
    time: byId("race-time"),
    wpm: byId("race-wpm"),
    accuracy: byId("race-accuracy"),
    position: byId("race-position"),
  };

  const MAX_RUN_PAST_ERROR = 12;
  const SEND_INTERVAL_MS = 350;
  const CAR_SVG =
    '<svg viewBox="0 0 40 20" aria-hidden="true"><path d="M6 13 9 6.5C9.6 5.3 10.8 4.5 12.1 4.5h12.3c1.1 0 2.2.5 2.9 1.4L31 10.5l4.2 1.1c1.6.4 2.8 1.9 2.8 3.6V15c0 .8-.7 1.5-1.5 1.5H34a4 4 0 0 0-8 0H14a4 4 0 0 0-8 0H3.5C2.7 16.5 2 15.8 2 15v-.6C2 13.6 2.6 13 3.4 13Z"/><circle cx="10" cy="16.5" r="2.6"/><circle cx="30" cy="16.5" r="2.6"/></svg>';

  let state = null;
  let clockOffset = 0;
  let target = null;
  let spans = [];
  let previous = "";
  let mistakes = 0;
  let lastSent = 0;
  let sendTimer = null;
  let pollTimer = null;
  let doneLocally = false;
  let unlocked = false;
  let lastAnnounced = "";

  function escapeHtml(text) {
    return String(text).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function ordinal(n) {
    const rest = n % 100;
    if (rest >= 11 && rest <= 13) {
      return n + "th";
    }
    return n + ({ 1: "st", 2: "nd", 3: "rd" }[n % 10] || "th");
  }

  function serverNow() {
    return Date.now() / 1000 + clockOffset;
  }

  function announce(message) {
    if (message !== lastAnnounced) {
      lastAnnounced = message;
      ui.announcer.textContent = message;
    }
  }

  function showError(message) {
    ui.error.textContent = message;
    ui.error.hidden = !message;
  }

  async function call(url, method, body) {
    try {
      const response = await fetch(url, {
        method: method,
        credentials: "same-origin",
        headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken },
        body: method === "GET" ? undefined : JSON.stringify(body || {}),
      });
      const data = await response.json();
      if (data && data.state) {
        return Object.assign({}, data.state, { error: data.error });
      }
      if (!response.ok && data && data.error) {
        showError(data.error);
        return null;
      }
      return data;
    } catch (problem) {
      showError("Connection problem. Retrying…");
      return null;
    }
  }

  function correctPrefix(value) {
    let count = 0;
    while (count < value.length && value[count] === target[count]) {
      count += 1;
    }
    return count;
  }

  function setTarget(text) {
    target = text;
    spans = [];
    ui.display.textContent = "";
    const fragment = document.createDocumentFragment();
    for (let i = 0; i < target.length; i += 1) {
      const span = document.createElement("span");
      span.className = target[i] === " " ? "char space" : "char";
      span.textContent = target[i];
      fragment.appendChild(span);
      spans.push(span);
    }
    ui.display.appendChild(fragment);
    const me = state && state.me;
    if (me && me.progress > 0 && !me.finished) {
      ui.input.value = target.slice(0, me.progress);
      previous = ui.input.value;
    }
    renderText(ui.input.value);
  }

  function renderText(value) {
    const prefix = correctPrefix(value);
    for (let i = 0; i < spans.length; i += 1) {
      const span = spans[i];
      span.classList.remove("correct", "incorrect", "current");
      if (i < prefix) {
        span.classList.add("correct");
      } else if (i < value.length) {
        span.classList.add("incorrect");
      }
    }
    if (value.length < spans.length) {
      spans[value.length].classList.add("current");
      const caret = spans[value.length];
      const lineHeight = caret.offsetHeight || 30;
      if (caret.offsetTop + lineHeight * 2 > ui.display.scrollTop + ui.display.clientHeight || caret.offsetTop < ui.display.scrollTop) {
        ui.display.scrollTop = Math.max(0, caret.offsetTop - lineHeight);
      }
    }
  }

  function standings() {
    return state.players.slice().sort(function (a, b) {
      if (a.place && b.place) {
        return a.place - b.place;
      }
      if (a.place || b.place) {
        return a.place ? -1 : 1;
      }
      return b.progress - a.progress;
    });
  }

  function myLiveProgress() {
    if (!target) {
      return 0;
    }
    return correctPrefix(ui.input.value);
  }

  const lanes = new Map();
  const laneList = document.createElement("div");
  const seatList = document.createElement("div");
  laneList.className = "lane-list";
  seatList.className = "lane-list";
  ui.track.append(laneList, seatList);

  function laneFor(player) {
    let lane = lanes.get(player.id);
    if (!lane) {
      const root = document.createElement("div");
      root.innerHTML =
        '<div class="lane-name"><span class="lane-avatar"></span><span class="lane-label"></span><span class="lane-tags"></span></div>' +
        '<div class="lane-road"><div class="lane-fill"></div><div class="lane-car">' + CAR_SVG + "</div>" +
        '<div class="lane-finish" aria-hidden="true"></div></div><div class="lane-stat"></div>';
      lane = {
        root: root,
        avatar: root.querySelector(".lane-avatar"),
        label: root.querySelector(".lane-label"),
        tags: root.querySelector(".lane-tags"),
        road: root.querySelector(".lane-road"),
        stat: root.querySelector(".lane-stat"),
      };
      lanes.set(player.id, lane);
      laneList.appendChild(root);
    }
    return lane;
  }

  function renderTrack() {
    const seen = new Set();
    state.players.forEach(function (player) {
      const lane = laneFor(player);
      seen.add(player.id);
      let percent = player.percent;
      if (player.is_me && target && !player.finished && unlocked) {
        percent = Math.max(percent, (myLiveProgress() / target.length) * 100);
      }
      const tags = [];
      if (player.is_host && state.kind === "room") {
        tags.push('<span class="tag">Host</span>');
      }
      if (player.is_bot) {
        tags.push('<span class="tag">AI</span>');
      }
      lane.root.className = "lane" + (player.is_me ? " is-me" : "") + (player.finished ? " is-done" : "") + (player.is_bot ? " is-bot" : "");
      lane.avatar.textContent = player.name.charAt(0).toUpperCase();
      lane.label.innerHTML = escapeHtml(player.name) + (player.is_me ? " <em>(you)</em>" : "");
      lane.tags.innerHTML = tags.join("");
      lane.road.style.setProperty("--p", Math.min(percent, 100) / 100);
      lane.stat.innerHTML =
        (player.place ? '<span class="lane-place">' + ordinal(player.place) + "</span>" : "") +
        "<strong>" + Math.round(player.wpm) + "</strong> wpm";
    });
    lanes.forEach(function (lane, id) {
      if (!seen.has(id)) {
        lane.root.remove();
        lanes.delete(id);
      }
    });

    const openSeats = state.kind === "room" && state.status === "waiting" ? Math.max(0, state.max_players - state.players.length) : 0;
    if (seatList.childElementCount !== openSeats) {
      seatList.innerHTML = "";
      for (let i = 0; i < openSeats; i += 1) {
        const seat = document.createElement("div");
        seat.className = "lane is-empty";
        seat.innerHTML = '<div class="lane-name"><span class="lane-avatar">+</span><span class="lane-label">Open seat</span></div><div class="lane-road"></div><div class="lane-stat"></div>';
        seatList.appendChild(seat);
      }
    }
    if (ui.playerCount) {
      ui.playerCount.textContent = state.players.length + " / " + state.max_players + " players";
    }
  }

  function renderStatus() {
    const me = state.me || {};
    const waiting = state.status === "waiting";
    ui.startButton.hidden = !(waiting && state.is_host);
    ui.leaveForm.hidden = !waiting;
    let text = "";
    if (waiting && state.kind === "ai") {
      text = "Press Start race when you are ready. The AI starts typing as soon as the countdown ends.";
    } else if (waiting && state.is_host) {
      text = state.players.length > 1
        ? "Everyone in? Start the race when you are ready."
        : "Share the party code with your friends, then start the race.";
    } else if (waiting) {
      text = "Waiting for the host to start the race…";
    } else if (state.status === "countdown") {
      text = "Get ready…";
    } else if (state.status === "running" && (me.finished || doneLocally)) {
      text = "You finished! Waiting for the other racers…";
    } else if (state.status === "running") {
      text = "Go! Type the text below.";
    } else {
      text = "Race over.";
    }
    ui.statusText.textContent = text;
    ui.box.classList.toggle("is-waiting", waiting);
    if (waiting) {
      ui.lockText.textContent = "The text appears when the countdown starts.";
    }
    announce(text);
  }

  function renderResults() {
    const me = state.me || {};
    const over = state.status === "finished";
    if (!over && !me.finished) {
      ui.results.hidden = true;
      return;
    }
    ui.results.hidden = false;
    ui.resultsTitle.textContent = over ? (me.place ? "You finished " + ordinal(me.place) + "!" : "Race over") : "You finished " + ordinal(me.place) + "!";
    ui.resultsBody.innerHTML = standings()
      .map(function (player) {
        return (
          '<tr class="' + (player.is_me ? "is-me" : "") + '">' +
          '<td class="cell-rank">' + (player.place ? '<span class="rank rank-' + player.place + '">' + player.place + "</span>" : '<span class="muted">' + (over ? "DNF" : "Racing") + "</span>") + "</td>" +
          '<td class="cell-main"><strong>' + escapeHtml(player.name) + "</strong></td>" +
          '<td class="num strong" data-label="WPM">' + (player.finished ? player.wpm : "–") + "</td>" +
          '<td class="num" data-label="Accuracy">' + (player.finished && player.accuracy !== null ? player.accuracy + "%" : "–") + "</td>" +
          '<td class="num" data-label="Time">' + (player.seconds !== null ? player.seconds + "s" : Math.round(player.percent) + "%") + "</td>" +
          "</tr>"
        );
      })
      .join("");
    ui.rematchForm.hidden = !over;
    if (state.next_code) {
      ui.rematchButton.textContent = "Join rematch";
      ui.rematchNotice.hidden = false;
      ui.rematchNotice.textContent = "A rematch room is ready: " + state.next_code + ".";
    } else {
      ui.rematchButton.textContent = state.kind === "ai" ? "Race again" : "Rematch";
      ui.rematchNotice.hidden = true;
    }
  }

  function renderStats() {
    const me = state.me || {};
    const now = serverNow();
    if (state.starts_at && state.status !== "waiting") {
      const left = state.status === "finished" ? 0 : Math.max(0, state.ends_at - now);
      ui.time.textContent = Math.ceil(left) + "s";
    } else {
      ui.time.textContent = "–";
    }
    if (me.finished) {
      ui.wpm.textContent = Math.round(me.wpm);
      ui.accuracy.textContent = me.accuracy + "%";
    } else if (unlocked && state.starts_at) {
      const prefix = myLiveProgress();
      const minutes = Math.max(now - state.starts_at, 0.5) / 60;
      ui.wpm.textContent = Math.round(prefix / 5 / minutes);
      ui.accuracy.textContent = prefix ? ((prefix / (prefix + mistakes)) * 100).toFixed(1) + "%" : "100%";
    }
    if (state.status === "waiting") {
      ui.position.textContent = "–";
    } else {
      const order = standings();
      const index = order.findIndex(function (player) {
        return player.is_me;
      });
      ui.position.textContent = me.place ? ordinal(me.place) : index + 1 + "/" + order.length;
    }
  }

  function applyState(data) {
    if (!data || !data.players) {
      return;
    }
    state = data;
    clockOffset = data.server_time - Date.now() / 1000;
    if (data.target && target === null) {
      setTarget(data.target);
    }
    if (data.me && data.me.finished) {
      doneLocally = true;
      ui.input.disabled = true;
    }
    showError(data.error || "");
    renderTrack();
    renderStatus();
    renderResults();
    renderStats();
  }

  function schedulePoll() {
    window.clearTimeout(pollTimer);
    let delay = 1000;
    if (state && (state.status === "countdown" || state.status === "running")) {
      delay = 500;
    } else if (state && state.status === "finished") {
      delay = 3000;
    }
    pollTimer = window.setTimeout(poll, delay);
  }

  async function poll() {
    applyState(await call(urls.state, "GET"));
    schedulePoll();
  }

  function unlock() {
    if (unlocked || doneLocally) {
      return;
    }
    unlocked = true;
    ui.input.disabled = false;
    ui.lock.hidden = true;
    app.classList.add("racing");
    ui.input.focus();
  }

  function tick() {
    if (!state || !state.starts_at) {
      ui.countdown.hidden = true;
      return;
    }
    const remaining = state.starts_at - serverNow();
    if (state.status !== "finished" && remaining > 0) {
      ui.countdown.hidden = false;
      ui.countdown.textContent = Math.ceil(remaining);
      ui.lock.hidden = true;
    } else {
      ui.countdown.hidden = true;
      if (state.status !== "finished") {
        unlock();
      }
    }
    if (state.status === "finished" && !doneLocally) {
      ui.input.disabled = true;
    }
    renderStats();
  }

  async function sendProgress() {
    window.clearTimeout(sendTimer);
    sendTimer = null;
    lastSent = Date.now();
    applyState(await call(urls.progress, "PUT", { typed: ui.input.value, mistakes: mistakes }));
  }

  function queueSend() {
    if (sendTimer) {
      return;
    }
    const wait = Math.max(0, SEND_INTERVAL_MS - (Date.now() - lastSent));
    sendTimer = window.setTimeout(sendProgress, wait);
  }

  ui.input.addEventListener("input", function () {
    if (!target || doneLocally || !unlocked) {
      ui.input.value = previous;
      return;
    }
    let value = ui.input.value.replace(/\r?\n/g, " ");
    const prefix = correctPrefix(value);
    if (value.length > prefix + MAX_RUN_PAST_ERROR) {
      value = value.slice(0, prefix + MAX_RUN_PAST_ERROR);
    }
    if (value.length > target.length) {
      value = value.slice(0, target.length);
    }
    for (let i = previous.length; i < value.length; i += 1) {
      if (value[i] !== target[i]) {
        mistakes += 1;
      }
    }
    if (value !== ui.input.value) {
      ui.input.value = value;
    }
    previous = value;
    renderText(value);
    if (state) {
      renderTrack();
      renderStats();
    }
    if (value === target) {
      doneLocally = true;
      ui.input.disabled = true;
      sendProgress();
    } else {
      queueSend();
    }
  });

  ui.input.addEventListener("keydown", function (event) {
    if (["Enter", "Tab", "ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "Home", "End"].includes(event.key)) {
      event.preventDefault();
    }
  });

  ["paste", "drop", "cut"].forEach(function (name) {
    ui.input.addEventListener(name, function (event) {
      event.preventDefault();
    });
  });

  ui.input.addEventListener("focus", function () {
    ui.box.classList.add("focused");
    const end = ui.input.value.length;
    ui.input.setSelectionRange(end, end);
  });

  ui.input.addEventListener("blur", function () {
    ui.box.classList.remove("focused");
  });

  ui.box.addEventListener("click", function () {
    if (!ui.input.disabled) {
      ui.input.focus();
    }
  });

  ui.startButton.addEventListener("click", async function () {
    ui.startButton.disabled = true;
    applyState(await call(urls.start, "POST"));
    ui.startButton.disabled = false;
    schedulePoll();
  });

  document.querySelectorAll("[data-copy]").forEach(function (button) {
    button.addEventListener("click", async function () {
      const original = button.textContent;
      try {
        await navigator.clipboard.writeText(button.dataset.copy);
        button.textContent = "Copied!";
      } catch (problem) {
        window.prompt("Copy this:", button.dataset.copy);
      }
      window.setTimeout(function () {
        button.textContent = original;
      }, 1600);
    });
  });

  window.setInterval(tick, 100);
  poll();
})();
