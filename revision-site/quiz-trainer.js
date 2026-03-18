(function () {
  const dataNode = document.getElementById("quiz-bank-data");
  if (!dataNode) {
    return;
  }

  const bank = JSON.parse(dataNode.textContent);
  const STORAGE_KEY = "map545-quiz-trainer-state-v1";

  const els = {
    chapter: document.getElementById("filter-chapter"),
    topic: document.getElementById("filter-topic"),
    difficulty: document.getElementById("filter-difficulty"),
    type: document.getElementById("filter-type"),
    size: document.getElementById("session-size"),
    summary: document.getElementById("quiz-summary"),
    list: document.getElementById("quiz-list"),
    newSession: document.getElementById("new-session"),
    reset: document.getElementById("reset-progress"),
  };

  const defaultState = {
    filters: {
      chapter: "",
      topic: "",
      difficulty: "",
      type: "",
    },
    sessionSize: "20",
    sessionIds: [],
    answers: {},
    revealed: {},
    selfMarks: {},
    objectiveResults: {},
  };

  function deepCopy(value) {
    return JSON.parse(JSON.stringify(value));
  }

  let state = loadState();

  function loadState() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (!raw) {
        return deepCopy(defaultState);
      }
      return Object.assign(deepCopy(defaultState), JSON.parse(raw));
    } catch (error) {
      return deepCopy(defaultState);
    }
  }

  function persist() {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
  }

  function escapeHtml(value) {
    return String(value)
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#39;");
  }

  function normalize(value) {
    return String(value || "").toLowerCase().replace(/[^a-z0-9]/g, "");
  }

  function shuffle(items) {
    const copy = items.slice();
    for (let idx = copy.length - 1; idx > 0; idx -= 1) {
      const swapIdx = Math.floor(Math.random() * (idx + 1));
      const temp = copy[idx];
      copy[idx] = copy[swapIdx];
      copy[swapIdx] = temp;
    }
    return copy;
  }

  function uniqueSorted(values) {
    return [...new Set(values.filter(Boolean))].sort((a, b) => a.localeCompare(b));
  }

  function populateSelect(node, values, current, label) {
    node.innerHTML = "";
    const defaultOption = document.createElement("option");
    defaultOption.value = "";
    defaultOption.textContent = label;
    node.appendChild(defaultOption);
    values.forEach((value) => {
      const option = document.createElement("option");
      option.value = value;
      option.textContent = value;
      option.selected = value === current;
      node.appendChild(option);
    });
  }

  function filteredBank() {
    return bank.filter((question) => {
      return (
        (!state.filters.chapter || question.chapter_label === state.filters.chapter) &&
        (!state.filters.topic || question.topic === state.filters.topic) &&
        (!state.filters.difficulty || question.difficulty === state.filters.difficulty) &&
        (!state.filters.type || question.type === state.filters.type)
      );
    });
  }

  function desiredCount(pool) {
    if (state.sessionSize === "All") {
      return pool.length;
    }
    return Math.min(Number(state.sessionSize || "20"), pool.length);
  }

  function regenerateSession(pool) {
    const chosen = state.sessionSize === "All" ? pool : shuffle(pool).slice(0, desiredCount(pool));
    state.sessionIds = chosen.map((item) => item.id);
    persist();
    render();
  }

  function ensureSession(forceNew) {
    const pool = filteredBank();
    const validIds = new Set(pool.map((item) => item.id));
    state.sessionIds = state.sessionIds.filter((id) => validIds.has(id));

    if (forceNew || !state.sessionIds.length || state.sessionIds.length !== desiredCount(pool)) {
      regenerateSession(pool);
      return;
    }
    render();
  }

  function getSessionQuestions() {
    const byId = new Map(bank.map((item) => [item.id, item]));
    return state.sessionIds.map((id) => byId.get(id)).filter(Boolean);
  }

  function markClass(questionId) {
    return state.selfMarks[questionId] || state.objectiveResults[questionId] || "";
  }

  function renderSummary(session) {
    const total = session.length;
    const answered = session.filter((question) => {
      const value = state.answers[question.id];
      return typeof value === "string" ? value.trim() : value !== undefined;
    }).length;
    const correct = session.filter((question) => markClass(question.id) === "correct").length;
    const partial = session.filter((question) => markClass(question.id) === "partial").length;
    const missed = session.filter((question) => markClass(question.id) === "missed").length;

    els.summary.innerHTML = `
      <div class="stat-card"><strong>${total}</strong>Questions in current session</div>
      <div class="stat-card"><strong>${answered}</strong>Questions with an answer entered</div>
      <div class="stat-card"><strong>${correct}</strong>Marked or graded correct</div>
      <div class="stat-card"><strong>${partial}</strong>Marked partial</div>
      <div class="stat-card"><strong>${missed}</strong>Marked or graded missed</div>
    `;
  }

  function renderReveal(question) {
    const keyPoints = (question.key_points_html || [])
      .map((point) => `<li>${point}</li>`)
      .join("");
    const refs = (question.lecture_refs || [])
      .map((ref) => `<li>${escapeHtml(ref)}</li>`)
      .join("");
    return `
      <div class="reveal-box">
        <p><strong>Model answer.</strong> ${question.model_answer_html || escapeHtml(question.model_answer || "")}</p>
        <p><strong>Key points to mention.</strong></p>
        <ul class="answer-checklist">${keyPoints}</ul>
        <p><strong>Lecture references.</strong></p>
        <ul class="answer-checklist">${refs}</ul>
        <p class="small-note"><strong>Exam alignment.</strong> ${escapeHtml(question.exam_alignment || "")}</p>
      </div>
    `;
  }

  function renderQuestion(question, index) {
    const card = document.createElement("article");
    const status = markClass(question.id);
    card.className = `quiz-card ${status}`.trim();
    const metaTags = [
      question.chapter_label,
      question.topic,
      question.difficulty,
      question.type,
    ]
      .map((value) => `<span class="tag">${escapeHtml(value)}</span>`)
      .join("");

    let controlsHtml = "";
    if (question.type === "open") {
      controlsHtml = `
        <textarea class="text-answer" data-id="${question.id}" data-kind="open" placeholder="Write your answer here...">${escapeHtml(state.answers[question.id] || "")}</textarea>
        <div class="mark-group">
          <button class="button" data-action="mark" data-id="${question.id}" data-mark="correct">Mark Correct</button>
          <button class="button" data-action="mark" data-id="${question.id}" data-mark="partial">Mark Partial</button>
          <button class="button" data-action="mark" data-id="${question.id}" data-mark="missed">Mark Missed</button>
        </div>
      `;
    } else if (question.type === "fill") {
      controlsHtml = `
        <input class="fill-answer" data-id="${question.id}" data-kind="fill" value="${escapeHtml(state.answers[question.id] || "")}" placeholder="Type the missing formula or term">
        <div class="question-actions">
          <button class="button" data-action="check-fill" data-id="${question.id}">Check answer</button>
        </div>
      `;
    } else {
      const selected = String(state.answers[question.id] ?? "");
      controlsHtml = `
        <div class="choice-list">
          ${(question.choices_html || question.choices || [])
            .map(
              (choice, choiceIndex) => `
                <label class="choice-row">
                  <input type="radio" name="${question.id}" value="${choiceIndex}" data-id="${question.id}" data-kind="choice" ${selected === String(choiceIndex) ? "checked" : ""}>
                  <span>${choice}</span>
                </label>
              `
            )
            .join("")}
        </div>
      `;
    }

    const statusText = status
      ? `<div class="status-line">Status: ${escapeHtml(status)}</div>`
      : "";

    card.innerHTML = `
      <div class="question-top">
        <div>
          <p class="question-number">Question ${index + 1}</p>
          <h3>${question.prompt_html || escapeHtml(question.prompt)}</h3>
          <p class="question-meta">${escapeHtml(question.chapter_title)}. ${escapeHtml(question.topic)}.</p>
        </div>
      </div>
      <div class="question-tags">${metaTags}</div>
      ${controlsHtml}
      <div class="question-actions">
        <button class="button primary" data-action="toggle-reveal" data-id="${question.id}">
          ${state.revealed[question.id] ? "Hide answer" : "Show answer"}
        </button>
      </div>
      ${statusText}
      ${state.revealed[question.id] ? renderReveal(question) : ""}
    `;
    return card;
  }

  function render() {
    const session = getSessionQuestions();
    renderSummary(session);
    els.list.innerHTML = "";
    if (!session.length) {
      els.list.innerHTML = '<div class="panel"><p>No questions match the current filters. Relax one or more filters, or switch the session size.</p></div>';
      return;
    }
    session.forEach((question, index) => {
      els.list.appendChild(renderQuestion(question, index));
    });
    if (window.MathJax && window.MathJax.typesetPromise) {
      window.MathJax.typesetPromise([els.list]).catch(() => {});
    }
  }

  function setSelfMark(questionId, mark) {
    state.selfMarks[questionId] = mark;
    persist();
    render();
  }

  function evaluateChoice(questionId, value) {
    const question = bank.find((item) => item.id === questionId);
    if (!question) {
      return;
    }
    state.answers[questionId] = String(value);
    state.objectiveResults[questionId] =
      Number(value) === Number(question.correct_index) ? "correct" : "missed";
    persist();
    render();
  }

  function evaluateFill(questionId) {
    const question = bank.find((item) => item.id === questionId);
    if (!question) {
      return;
    }
    const value = normalize(state.answers[questionId] || "");
    const accepted = (question.accepted_answers || []).some((answer) => normalize(answer) === value);
    state.objectiveResults[questionId] = accepted ? "correct" : "missed";
    persist();
    render();
  }

  function wireEvents() {
    populateSelect(els.chapter, uniqueSorted(bank.map((item) => item.chapter_label)), state.filters.chapter, "All chapters");
    populateSelect(els.topic, uniqueSorted(bank.map((item) => item.topic)), state.filters.topic, "All topics");
    populateSelect(els.difficulty, uniqueSorted(bank.map((item) => item.difficulty)), state.filters.difficulty, "All difficulties");
    populateSelect(els.type, uniqueSorted(bank.map((item) => item.type)), state.filters.type, "All question types");
    els.size.value = state.sessionSize;

    els.chapter.addEventListener("change", (event) => {
      state.filters.chapter = event.target.value;
      persist();
      ensureSession(true);
    });
    els.topic.addEventListener("change", (event) => {
      state.filters.topic = event.target.value;
      persist();
      ensureSession(true);
    });
    els.difficulty.addEventListener("change", (event) => {
      state.filters.difficulty = event.target.value;
      persist();
      ensureSession(true);
    });
    els.type.addEventListener("change", (event) => {
      state.filters.type = event.target.value;
      persist();
      ensureSession(true);
    });
    els.size.addEventListener("change", (event) => {
      state.sessionSize = event.target.value;
      persist();
      ensureSession(true);
    });
    els.newSession.addEventListener("click", () => ensureSession(true));
    els.reset.addEventListener("click", () => {
      localStorage.removeItem(STORAGE_KEY);
      window.location.reload();
    });

    els.list.addEventListener("input", (event) => {
      const target = event.target;
      if (target.dataset.kind === "open" || target.dataset.kind === "fill") {
        state.answers[target.dataset.id] = target.value;
        persist();
        renderSummary(getSessionQuestions());
      }
    });

    els.list.addEventListener("change", (event) => {
      const target = event.target;
      if (target.dataset.kind === "choice") {
        evaluateChoice(target.dataset.id, target.value);
      }
    });

    els.list.addEventListener("click", (event) => {
      const button = event.target.closest("button");
      if (!button) {
        return;
      }
      const questionId = button.dataset.id;
      if (button.dataset.action === "toggle-reveal") {
        state.revealed[questionId] = !state.revealed[questionId];
        persist();
        render();
      }
      if (button.dataset.action === "mark") {
        setSelfMark(questionId, button.dataset.mark);
      }
      if (button.dataset.action === "check-fill") {
        evaluateFill(questionId);
      }
    });
  }

  wireEvents();
  ensureSession(false);
})();
