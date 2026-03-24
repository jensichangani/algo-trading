// Strategy management functionality

let strategies = [];
let currentEditingStrategyId = null;

window.addEventListener("load", () => {
  const tableSelector = document.getElementById("strategy-table-selector");

  if (tableSelector) {
    tableSelector.addEventListener("change", loadStrategies);
  }

  // Load strategies when page opens
  loadStrategies();
});

const STRATEGY_FIELDS = [
  "current_candle_open",
  "current_candle_high",
  "current_candle_low",
  "current_candle_close",
  "prev_candle_open",
  "prev_candle_high",
  "prev_candle_low",
  "prev_candle_close",
  "prev2_candle_open",
  "prev2_candle_high",
  "prev2_candle_low",
  "prev2_candle_close",
  "current_head",
  "current_body",
  "current_tail",
  "prev_head",
  "prev_body",
  "prev_tail",
  "prev2_head",
  "prev2_body",
  "prev2_tail",
  "current_is_bullish",
  "prev_is_bullish",
  "prev2_is_bullish",
  "current_tail_body_ratio",
  "prev_tail_body_ratio",
  "current_head_body_ratio",
  "prev_head_body_ratio",
  "current_tail_head_ratio",
  "prev_tail_head_ratio",
  "both_last_2_positive",
  "any_last_2_negative",
  "sum_last_2_bodies",
  "curr_time",
  "curr_time_m",
  "hourly_rsi_2",
  "hourly_sma_200",
  "hourly_sma_5",
  "hourly_ema_20",
  "hourly_adx_14",
  "hourly_swing_high_20",
  "hourly_swing_low_20",
  "hourly_close",
  "hourly_low",
  "daily_prev_close",
  "Gap_Pct",
  "min15_pierced_prev_low",
  "min15_closed_above_prev_low",
  "min15_is_hammer",
  "min15_vol_spike",
  "hourly_sma_100",
  "hourly_sma_50",
  "sma5_5m",
  "ema20_5m",
  "sma50_5m",
  "today_market",
  "today_high",
  "today_low",
  "current_price",
];

const STRATEGY_OPS = ["<", ">", "<=", ">=", "="];
const STRATEGY_LOGIC = [
  "NONE",
  "AND",
  "AND NOT",
  "OR",
  "OR NOT",
  "(",
  ")",
  "AND (",
  "OR (",
  "AND ( (",
  "OR ( (",
  ") AND (",
  ") OR (",
  ") ) AND (",
  ") ) OR (",
];

function initSearchableDropdown(selectElement) {
  if (typeof TomSelect === "undefined") return;
  if (selectElement && !selectElement.tomselect) {
    new TomSelect(selectElement, {
      create: false,
      maxOptions: null,
      sortField: { field: "text", direction: "asc" },
    });
  }
}

async function loadStrategies() {
  try {
    const grid = document.getElementById("main-strategy-grid");
    if (!grid) return;

    const tableSelector = document.getElementById("strategy-table-selector");
    const table = tableSelector ? tableSelector.value : "strategies";

    const res = await fetch(`${BASE_URL}/api/strategies?table=${table}`);

    strategies = await res.json();

    renderStrategies();
  } catch (e) {
    console.error("Failed to load strategies", e);
  }
}

function renderStrategies() {
  const grid = document.getElementById("main-strategy-grid");
  if (!grid) return;

  grid.innerHTML = "";

  strategies.forEach((s) => {
    const card = document.createElement("div");
    card.className = "strategy-card";
    card.id = `strategy-card-${s.id}`;
    const isActive = s.is_active === 1;

    const target = s.params.target || 100;
    const sl = s.params.sl || 35;
    const targetMode = s.params.target_mode || "fixed";
    const slMode = s.params.sl_mode || "fixed";
    const targetCap = s.params.target_cap || 100;
    const slCap = s.params.sl_cap || 40;

    const rules = Array.isArray(s.params.protocol_rules)
      ? s.params.protocol_rules
      : [];

    card.innerHTML = `
      <div style="display: flex; justify-content: space-between; align-items: start; margin-bottom: 12px;">
        <div class="strategy-name" style="font-size: 18px; font-weight: 700; color: #fff;">${s.name}</div>
        <div style="display: flex; gap: 8px; align-items: center;">
          <span class="pnl-badge ${isActive ? "pnl-pos" : "pnl-neg"}" style="cursor: pointer" onclick="toggleStrategy(${s.id})">
            ${isActive ? "Active" : "Paused"}
          </span>
        </div>
      </div>

      <div class="param-group" style="background: rgba(0,0,0,0.2); padding: 15px; border-radius: 12px; border: 1px solid #30363d; margin-bottom: 20px;">
        <div style="display: flex; justify-content: space-between; align-items: flex-end;">
          <div>
            <div style="font-size: 10px; color: var(--dim); text-transform: uppercase; margin-bottom: 2px;">TARGET / SL</div>
            <div style="font-size: 11px; font-weight: 700; color: #fff;">
              ${s.params.target_mode === "fixed" ? "FIXED" : "CUSTOM"} [${s.params.target}] / ${s.params.sl_mode === "fixed" ? "FIXED" : "CUSTOM"} [${s.params.sl}]
            </div>
          </div>
        </div>

        <div style="color: #8b949e; font-size: 10px; margin-bottom: 8px; font-weight: 800; text-transform: uppercase; display: flex; align-items: center; gap: 6px;">
          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">
            <path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z"></path>
          </svg>
          ENTRY & SIGNAL PROTOCOL
        </div>
        <div style="font-size: 11px; color: var(--dim); line-height: 1.8; font-family: 'JetBrains Mono', monospace;">
          ${(() => {
            let indent = 0;
            return rules && rules.length > 0
              ? rules
                  .map((r, idx) => {
                    const connector =
                      idx > 0 ? rules[idx - 1].log || "AND" : "";

                    if (connector.includes(")"))
                      indent = Math.max(
                        0,
                        indent - (connector.split(")").length - 1),
                      );
                    const currentIndent = indent * 15;
                    if (connector.includes("("))
                      indent += connector.split("(").length - 1;

                    return `
                <div style="display: flex; gap: 8px; align-items: center; padding: 3px 0; padding-left: ${currentIndent}px;">
                  ${idx > 0 ? `<span style="color: #f0883e; font-weight: 800; font-size: 10px; min-width: 30px;">${connector}</span>` : '<span style="min-width: 30px;"></span>'}
                  <span style="color: #60a5fa">${String(r.f1 || "").replace(/_/g, " ")}</span>
                  <span style="color: #8b949e; font-weight: 700;">${r.op || ""}</span>
                  <span style="color: #fff">${String(r.f2 || "").replace(/_/g, " ")}</span>
                </div>`;
                  })
                  .join("")
              : '<div style="color: #ff7b72; font-style: italic;">No rules defined</div>';
          })()}
        </div>
      </div>
      <div class="strategy-actions-row">
        <button class="btn-edit-full" onclick="openStrategyEditor(${s.id})" title="Edit Strategy">Edit Strategy</button>
        <button class="btn-delete-full" onclick="deleteStrategy(${s.id})" title="Delete Strategy">Delete Strategy</button>
      </div>
    `;
    grid.appendChild(card);
  });

  // Add "Add New strategy" placeholder card
  const addCard = document.createElement("div");
  addCard.className = "strategy-card";
  addCard.style.border = "2px dashed #30363d";
  addCard.style.display = "flex";
  addCard.style.flexDirection = "column";
  addCard.style.alignItems = "center";
  addCard.style.justifyContent = "center";
  addCard.style.minHeight = "400px";
  addCard.style.cursor = "pointer";
  addCard.onclick = addNewStrategy;
  addCard.innerHTML = `
    <div style="background: rgba(88, 166, 255, 0.1); width: 64px; height: 64px; border-radius: 50%; display: flex; align-items: center; justify-content: center; margin-bottom: 24px; transition: all 0.3s;">
      <svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="#58a6ff" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">
        <line x1="12" y1="5" x2="12" y2="19"></line>
        <line x1="5" y1="12" x2="19" y2="12"></line>
      </svg>
    </div>
    <div style="font-weight: 800; color: #58a6ff; font-size: 18px;">Create New Strategy</div>
    <div style="color: #8b949e; font-size: 13px; margin-top: 10px;">Define custom triggers and risk</div>
  `;
  addCard.onmouseover = () => {
    addCard.style.borderColor = "#58a6ff";
    addCard.children[0].style.transform = "scale(1.1)";
  };
  addCard.onmouseout = () => {
    addCard.style.borderColor = "#30363d";
    addCard.children[0].style.transform = "scale(1)";
  };
  grid.appendChild(addCard);
}

function renderParamFields(s) {
  let html = "";
  let rules = Array.isArray(s.params.protocol_rules)
    ? s.params.protocol_rules
    : [];

  if (rules.length > 0) {
    rules.forEach((r) => {
      html += createRuleRowHtml(r.f1, r.op, r.f2, r.log);
    });
  } else {
    html = createRuleRowHtml("body", ">", "10", "NONE");
  }

  return html;
}

function openStrategyEditor(id) {
  currentEditingStrategyId = id;
  const s = strategies.find((item) => item.id === id);
  if (!s) return;

  const nameInput = document.getElementById("edit-strategy-name");
  const targetModeSelect = document.getElementById("edit-strategy-target-mode");
  const targetInput = document.getElementById("edit-strategy-target");
  const slModeSelect = document.getElementById("edit-strategy-sl-mode");
  const slInput = document.getElementById("edit-strategy-sl");

  if (nameInput) nameInput.value = s.name;

  const targetMode = s.params.target_mode || "fixed";
  const slMode = s.params.sl_mode || "fixed";

  if (targetModeSelect) {
    targetModeSelect.value = targetMode;
    syncModeUI("edit-strategy-target-mode", "edit-strategy-target");
  }
  if (targetInput) targetInput.value = s.params.target || 100;

  if (slModeSelect) {
    slModeSelect.value = slMode;
    syncModeUI("edit-strategy-sl-mode", "edit-strategy-sl");
  }
  if (slInput) slInput.value = s.params.sl || 35;

  const container = document.getElementById("edit-params-container");
  if (container) container.innerHTML = renderParamFields(s);

  // Update modal UI for Edit mode
  const modalTitle = document.querySelector(
    "#strategy-editor-modal .rule-title",
  );
  if (modalTitle) modalTitle.innerText = "Edit Trading Strategy";

  const saveBtn = document.querySelector("#strategy-editor-modal .btn-save");
  if (saveBtn) saveBtn.innerText = "Update Trading Strategy";

  const modal = document.getElementById("strategy-editor-modal");
  if (modal) modal.style.display = "flex";
}

function syncModeUI(modeId, inputId) {
  const modeSelect = document.getElementById(modeId);
  const input = document.getElementById(inputId);
  if (!modeSelect || !input) return;

  const mode = modeSelect.value;
  if (mode === "fixed") {
    input.type = "number";
    input.placeholder = "POINTS";
  } else {
    input.type = "text";
    input.placeholder = "CUSTOM FORMULA";
  }
}

function closeStrategyEditor() {
  const modal = document.getElementById("strategy-editor-modal");
  if (modal) modal.style.display = "none";
  currentEditingStrategyId = null;
}

function createRuleRowHtml(f1 = "body", op = ">", f2 = "10", log = "AND") {
  let optF1 = STRATEGY_FIELDS.map(
    (f) =>
      `<option value="${f}" ${f1 === f ? "selected" : ""}>${f.replace(/_/g, " ")}</option>`,
  ).join("");

  let optOp = STRATEGY_OPS.map(
    (o) => `<option value="${o}" ${op === o ? "selected" : ""}>${o}</option>`,
  ).join("");

  let optLogic = STRATEGY_LOGIC.map(
    (l) => `<option value="${l}" ${log === l ? "selected" : ""}>${l}</option>`,
  ).join("");

  let f2Str = String(f2).toLowerCase();
  let isF2Field = STRATEGY_FIELDS.includes(f2);
  let isBoolean =
    f2Str === "true" || f2Str === "false" || f2Str === "1" || f2Str === "0";

  let f2Html = "";
  if (isF2Field) {
    f2Html = `<select class="rule-select f2-val">${optF1.replace(`selected`, ``).replace(`value="${f2}"`, `value="${f2}" selected`)}</select>`;
  } else if (isBoolean) {
    let isTrue = f2Str === "true" || f2Str === "1";
    f2Html = `<select class="rule-select f2-val">
      <option value="true" ${isTrue ? "selected" : ""}>True</option>
      <option value="false" ${!isTrue ? "selected" : ""}>False</option>
    </select>`;
  } else {
    f2Html = `<input type="number" step="any" class="rule-input f2-val" placeholder="VALUE" value="${f2}">`;
  }

  return `
    <div class="param-row" style="display: flex; gap: 12px; align-items: center; margin-bottom: 12px; background: #0d1117; padding: 12px; border-radius: 12px; border: 1px solid #30363d;">
      <select class="rule-select f1-sel" style="flex: 2; height: 42px; background: #161b22; border: 1px solid #30363d; border-radius: 8px; color: #fff; padding: 0 12px; font-size: 13px;">${optF1}</select>
      <select class="rule-select op-sel" style="flex: 1; height: 42px; background: #161b22; border: 1px solid #30363d; border-radius: 8px; color: #fff; padding: 0 12px; font-size: 13px;">${optOp}</select>

      <div style="display: flex; gap: 8px; flex: 4; align-items: center;">
        <select class="rule-select f2-type" onchange="handleF2TypeChange(this)" style="flex: 1; height: 42px; background: #161b22; border: 1px solid #30363d; border-radius: 8px; color: #8b949e; padding: 0 12px; font-size: 13px;">
          <option value="field" ${isF2Field ? "selected" : ""}>FIELD</option>
          <option value="value" ${!isF2Field && !isBoolean ? "selected" : ""}>VALUE</option>
          <option value="boolean" ${isBoolean ? "selected" : ""}>BOOLEAN</option>
        </select>
        <div class="f2-container" style="flex: 1.5;">${f2Html}</div>
      </div>

      <select class="rule-select log-sel" style="flex: 1.5; height: 42px; background: #161b22; border: 1px solid #30363d; border-radius: 8px; color: #8b949e; padding: 0 12px;">${optLogic}</select>
      <div style="display: flex; gap: 4px; align-items: center; justify-content: center; min-width: 80px;">
        <button class="btn-icon" onclick="insertRuleRowRef(this)" title="Insert Rule After" style="background: rgba(88, 166, 255, 0.1); color: #58a6ff; border: none; padding: 10px; border-radius: 8px; cursor: pointer; transition: all 0.2s;" onmouseover="this.style.background='rgba(88,166,255,0.2)';" onmouseout="this.style.background='rgba(88,166,255,0.1)';">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">
            <line x1="12" y1="5" x2="12" y2="19"></line>
            <line x1="5" y1="12" x2="19" y2="12"></line>
          </svg>
        </button>
        <button class="btn-icon remove" onclick="this.closest('.param-row').remove()" title="Remove" style="background: rgba(248, 81, 73, 0.1); color: #f85149; border: none; padding: 10px; border-radius: 8px; cursor: pointer; transition: all 0.2s;" onmouseover="this.style.background='rgba(248,81,73,0.2)';" onmouseout="this.style.background='rgba(248,81,73,0.1)';">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">
            <line x1="18" y1="6" x2="6" y2="18"></line>
            <line x1="6" y1="6" x2="18" y2="18"></line>
          </svg>
        </button>
      </div>
    </div>
  `;
}

function handleF2TypeChange(typeSelect) {
  const container = typeSelect.parentElement.querySelector(".f2-container");
  const val = typeSelect.value;
  const baseStyle =
    "width: 100%; height: 42px; background: #161b22; border: 1px solid #30363d; border-radius: 8px; color: #fff; padding: 0 12px;";

  if (val === "value") {
    container.innerHTML = `<input type="number" step="any" class="rule-input f2-val" style="${baseStyle}" placeholder="Value" value="10">`;
  } else if (val === "boolean") {
    container.innerHTML = `<select class="rule-select f2-val" style="${baseStyle}">
      <option value="true">True</option>
      <option value="false">False</option>
    </select>`;
  } else {
    let optFields = STRATEGY_FIELDS.map(
      (f) => `<option value="${f}">${f.replace(/_/g, " ")}</option>`,
    ).join("");
    container.innerHTML = `<select class="rule-select f2-val" style="${baseStyle}">${optFields}</select>`;
  }
}

function addNewRuleRowInEditor() {
  const container = document.getElementById("edit-params-container");
  if (!container) return;

  const div = document.createElement("div");
  div.innerHTML = createRuleRowHtml("", ">", "10", "AND");
  const newRow = div.firstElementChild;
  container.appendChild(newRow);
  newRow.style.animation = "fadeIn 0.3s ease-out";

  setTimeout(() => {
    container.scrollTop = container.scrollHeight;
    newRow
      .querySelectorAll(".f1-sel, .f2-val-searchable")
      .forEach(initSearchableDropdown);
  }, 50);
}

function insertRuleRowRef(btn) {
  const row = btn.closest(".param-row");
  const container = document.getElementById("edit-params-container");
  if (!container) return;

  const div = document.createElement("div");
  div.innerHTML = createRuleRowHtml("", ">", "10", "AND");
  const newRow = div.firstElementChild;
  row.after(newRow);
  newRow.style.animation = "fadeIn 0.3s ease-out";
  setTimeout(() => {
    newRow
      .querySelectorAll(".f1-sel, .f2-val-searchable")
      .forEach(initSearchableDropdown);
    container.scrollTop = container.scrollHeight;
  }, 10);
}

async function saveStrategyFromEditor() {
  const nameInput = document.getElementById("edit-strategy-name");
  const targetModeSelect = document.getElementById("edit-strategy-target-mode");
  const slModeSelect = document.getElementById("edit-strategy-sl-mode");
  const targetInput = document.getElementById("edit-strategy-target");
  const slInput = document.getElementById("edit-strategy-sl");
  const container = document.getElementById("edit-params-container");

  if (
    !nameInput ||
    !targetModeSelect ||
    !slModeSelect ||
    !targetInput ||
    !slInput ||
    !container
  ) {
    alert("Missing form elements");
    return;
  }

  const name = nameInput.value;
  const targetMode = targetModeSelect.value;
  const slMode = slModeSelect.value;

  let target = targetInput.value;
  let sl = slInput.value;

  if (targetMode === "fixed") target = parseFloat(target) || 0;
  if (slMode === "fixed") sl = parseFloat(sl) || 0;

  const rows = container.querySelectorAll(".param-row");
  const rules = [];

  rows.forEach((row) => {
    const f1Sel = row.querySelector(".f1-sel");
    const opSel = row.querySelector(".op-sel");
    const f2Val = row.querySelector(".f2-val");
    const logSel = row.querySelector(".log-sel");

    if (f1Sel && opSel && f2Val && logSel) {
      rules.push({
        f1: f1Sel.value,
        op: opSel.value,
        f2: f2Val.value.trim(),
        log: logSel.value,
      });
    }
  });

  const params = {
    target: target,
    sl: sl,
    target_mode: targetMode,
    sl_mode: slMode,
    target_cap: 1000,
    sl_cap: 1000,
    protocol_rules: rules,
  };

  const s = strategies.find((item) => item.id === currentEditingStrategyId);
  const isActive = s ? s.is_active : 1;
  const tableSelector = document.getElementById("strategy-table-selector");
  const table = tableSelector ? tableSelector.value : "strategies";
  const payload = { name, params, is_active: isActive, table: table };
  if (currentEditingStrategyId) payload.id = currentEditingStrategyId;

  try {
    const endpoint = currentEditingStrategyId ? "update" : "add";
    const res = await fetch(`${BASE_URL}/api/strategies/${endpoint}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (res.ok) {
      closeStrategyEditor();
      loadStrategies();
    }
  } catch (e) {
    alert("Save failed");
  }
}

async function toggleStrategy(id) {
  const s = strategies.find((item) => item.id === id);
  if (!s) return;
  s.is_active = s.is_active === 1 ? 0 : 1;

  const tableSelector = document.getElementById("strategy-table-selector");
  s.table = tableSelector ? tableSelector.value : "strategies";

  try {
    await fetch(`${BASE_URL}/api/strategies/update`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(s),
    });
    loadStrategies();
  } catch (e) {
    console.error("Failed to toggle strategy", e);
  }
}

async function deleteStrategy(id) {
  if (!confirm("Delete this strategy permanently?")) return;
  try {
    const tableSelector = document.getElementById("strategy-table-selector");
    const table = tableSelector ? tableSelector.value : "strategies";
    await fetch(`${BASE_URL}/api/strategies/delete/${id}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ table: table }),
    });
    loadStrategies();
  } catch (e) {
    console.error("Failed to delete strategy", e);
  }
}

async function addNewStrategy() {
  currentEditingStrategyId = null;

  // Reset fields for new strategy
  const nameInput = document.getElementById("edit-strategy-name");
  const targetModeSelect = document.getElementById("edit-strategy-target-mode");
  const targetInput = document.getElementById("edit-strategy-target");
  const slModeSelect = document.getElementById("edit-strategy-sl-mode");
  const slInput = document.getElementById("edit-strategy-sl");
  const container = document.getElementById("edit-params-container");

  if (nameInput) nameInput.value = "NEW STRATEGY";
  if (targetModeSelect) {
    targetModeSelect.value = "fixed";
    syncModeUI("edit-strategy-target-mode", "edit-strategy-target");
  }
  if (targetInput) targetInput.value = 100;
  if (slModeSelect) {
    slModeSelect.value = "fixed";
    syncModeUI("edit-strategy-sl-mode", "edit-strategy-sl");
  }
  if (slInput) slInput.value = 35;
  if (container)
    container.innerHTML = createRuleRowHtml("body", ">", "10", "NONE");

  // Update modal UI for Create mode
  const modalTitle = document.querySelector(
    "#strategy-editor-modal .rule-title",
  );
  if (modalTitle) modalTitle.innerText = "Create New Strategy";

  const saveBtn = document.querySelector("#strategy-editor-modal .btn-save");
  if (saveBtn) saveBtn.innerText = "Create Trading Strategy";

  const modal = document.getElementById("strategy-editor-modal");
  if (modal) modal.style.display = "flex";
}

// Initialize strategy functionality
document.addEventListener("DOMContentLoaded", () => {
  // Initialize strategy table selector change handler
  const tableSelector = document.getElementById("strategy-table-selector");
  if (tableSelector) {
    tableSelector.addEventListener("change", loadStrategies);
  }
});
