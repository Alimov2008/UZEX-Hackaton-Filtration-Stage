// UZEX Intelligence — Frontend App

const API_BASE = "";

// ─── DOM refs ───
const questionInput = document.getElementById("questionInput");
const sendBtn = document.getElementById("sendBtn");
const responseArea = document.getElementById("responseArea");
const loadingState = document.getElementById("loadingState");
const answerCard = document.getElementById("answerCard");
const errorCard = document.getElementById("errorCard");
const statusBadge = document.getElementById("statusBadge");
const answerLang = document.getElementById("answerLang");
const answerText = document.getElementById("answerText");
const resultTable = document.getElementById("resultTable");
const evidenceDetails = document.getElementById("evidenceDetails");
const evidenceContent = document.getElementById("evidenceContent");
const errorText = document.getElementById("errorText");

// ─── Helpers ───
function show(el) { el.classList.remove("hidden"); }
function hide(el) { el.classList.add("hidden"); }

function fmt(val) {
  if (val === null || val === undefined) return "—";
  if (typeof val === "number") {
    if (val >= 1e12) return (val / 1e12).toFixed(2) + " трлн";
    if (val >= 1e9)  return (val / 1e9).toFixed(2) + " млрд";
    if (val >= 1e6)  return (val / 1e6).toFixed(2) + " млн";
    if (Number.isInteger(val)) return val.toLocaleString();
    return val.toLocaleString(undefined, { maximumFractionDigits: 4 });
  }
  return String(val);
}

function isNumericCol(colName) {
  const numCols = ["amount", "uzs", "count", "total", "avg", "price", "volume", "units", "qty"];
  return numCols.some(k => colName.toLowerCase().includes(k));
}

// ─── Load stats on page load ───
async function loadStats() {
  try {
    const res = await fetch(`${API_BASE}/api/stats`);
    if (!res.ok) return;
    const data = await res.json();

    document.getElementById("statDeals").textContent =
      (data.table_counts?.deals || 0).toLocaleString();
    document.getElementById("statContracts").textContent =
      (data.table_counts?.contracts || 0).toLocaleString();
    document.getElementById("statParticipants").textContent =
      (data.table_counts?.participants || 0).toLocaleString();
    document.getElementById("statBrokers").textContent =
      (data.table_counts?.brokers || 0).toLocaleString();

    // Year breakdown
    if (data.deals_by_year) {
      const lines = Object.entries(data.deals_by_year)
        .map(([yr, cnt]) => `${yr}: ${Number(cnt).toLocaleString()} ta bitim`)
        .join("<br>");
      document.getElementById("statsYears").innerHTML = lines;
    }
  } catch {}
}

// ─── Ask question ───
async function askQuestion() {
  const q = questionInput.value.trim();
  if (!q) return;

  // Show loading
  show(responseArea);
  show(loadingState);
  hide(answerCard);
  hide(errorCard);
  sendBtn.disabled = true;

  try {
    const res = await fetch(`${API_BASE}/api/ask`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: q })
    });

    hide(loadingState);

    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: res.statusText }));
      show(errorCard);
      errorText.textContent = err.detail || "Server error";
      return;
    }

    const data = await res.json();
    renderAnswer(data, q);
  } catch (err) {
    hide(loadingState);
    show(errorCard);
    errorText.textContent = "Network error: " + err.message;
  } finally {
    sendBtn.disabled = false;
  }
}

// ─── Render answer ───
function renderAnswer(data, question) {
  show(answerCard);

  // Status badge
  const statusLabels = {
    success: "✓ Tasdiqlangan / Подтверждено",
    no_data: "⊘ Ma'lumot yo'q / Нет данных",
    ambiguous: "? Noaniq / Неоднозначно",
    unsupported: "✗ Qo'llanilmaydi / Не поддерживается",
    error: "! Xatolik / Ошибка"
  };
  statusBadge.textContent = statusLabels[data.status] || data.status;
  statusBadge.className = `status-badge status-${data.status}`;

  // Language label
  const langLabels = { uz: "🇺🇿 O'zbek", ru: "🇷🇺 Русский", en: "🇬🇧 English" };
  answerLang.textContent = langLabels[data.language] || data.language;

  // Answer text
  answerText.textContent = data.answer || "";
  if (data.verified) {
    answerText.className = "answer-text answer-verified";
  } else {
    answerText.className = "answer-text answer-refused";
  }

  // Result table
  if (data.query_result && data.query_result.rows && data.query_result.rows.length > 0) {
    renderTable(data.query_result);
    show(resultTable);
  } else {
    hide(resultTable);
  }

  // Evidence
  if (data.evidence) {
    renderEvidence(data.evidence, data.query_result);
    show(evidenceDetails);
  } else {
    hide(evidenceDetails);
  }
}

// ─── Render result table ───
function renderTable(queryResult) {
  const { columns, rows } = queryResult;
  if (!columns || !rows) { resultTable.innerHTML = ""; return; }

  const table = document.createElement("table");
  table.className = "result-table";

  // Header
  const thead = table.createTHead();
  const hrow = thead.insertRow();
  columns.forEach(col => {
    const th = document.createElement("th");
    th.textContent = col;
    hrow.appendChild(th);
  });

  // Body
  const tbody = table.createTBody();
  rows.slice(0, 20).forEach(row => {
    const tr = tbody.insertRow();
    row.forEach((val, i) => {
      const td = tr.insertCell();
      td.textContent = fmt(val);
      if (isNumericCol(columns[i])) {
        td.className = "num-cell";
      }
    });
  });

  resultTable.innerHTML = "";
  if (rows.length > 20) {
    const note = document.createElement("p");
    note.style.cssText = "font-size:0.75rem;color:var(--text-muted);padding:4px 0;";
    note.textContent = `Показано 20 из ${rows.length} строк`;
    resultTable.appendChild(note);
  }
  resultTable.appendChild(table);
}

// ─── Render evidence ───
function renderEvidence(ev, qr) {
  evidenceContent.innerHTML = "";

  const rows = [
    ["Manba / Источник", ev.source_table],
    ["Davr / Период", ev.period || "—"],
    ["Filtrlar / Фильтры", ev.applied_filters ? JSON.stringify(ev.applied_filters) : "—"],
    ["Aggregatsiya / Агрегация", ev.aggregation_type || "—"],
    ["Guruhlash / Группировка", ev.grouping_dimension || "—"],
    ["Mos yozuvlar / Совпавших записей", (ev.matching_records || 0).toLocaleString()],
    ["Bajarilish vaqti / Время", ev.query_execution_time_ms ? ev.query_execution_time_ms.toFixed(1) + " ms" : "—"],
  ];

  rows.forEach(([key, val]) => {
    const row = document.createElement("div");
    row.className = "evidence-row";
    row.innerHTML = `
      <span class="evidence-key">${key}</span>
      <span class="evidence-val">${val || "—"}</span>
    `;
    evidenceContent.appendChild(row);
  });

  // Sample transaction IDs
  if (ev.sample_transaction_ids && ev.sample_transaction_ids.length > 0) {
    const row = document.createElement("div");
    row.className = "evidence-row";
    row.innerHTML = `
      <span class="evidence-key">Namuna ID'lar</span>
      <span class="evidence-val">${ev.sample_transaction_ids.join(", ")}</span>
    `;
    evidenceContent.appendChild(row);
  }

  // SQL block
  if (ev.sql_executed) {
    const sqlRow = document.createElement("div");
    sqlRow.className = "evidence-row";
    sqlRow.style.flexDirection = "column";
    sqlRow.innerHTML = `
      <span class="evidence-key">SQL so'rov / SQL запрос</span>
      <pre class="sql-block">${escapeHtml(ev.sql_executed)}</pre>
    `;
    evidenceContent.appendChild(sqlRow);
  }
}

function escapeHtml(text) {
  return text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

// ─── Event listeners ───
sendBtn.addEventListener("click", askQuestion);
questionInput.addEventListener("keydown", e => {
  if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); askQuestion(); }
});

document.querySelectorAll(".example-pill").forEach(btn => {
  btn.addEventListener("click", () => {
    questionInput.value = btn.dataset.q;
    questionInput.focus();
    askQuestion();
  });
});

// Auto-resize textarea
questionInput.addEventListener("input", () => {
  questionInput.style.height = "auto";
  questionInput.style.height = Math.min(questionInput.scrollHeight, 150) + "px";
});

// ─── Init ───
loadStats();
