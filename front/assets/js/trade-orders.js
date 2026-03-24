// Orders and trade functionality

function openTradeModal() {
  const modal = document.getElementById("orders-modal");
  if (modal) {
    modal.style.display = "flex";
    switchModalTab("summary");
    // Prioritize FULL_TRADE_HISTORY for historic page backtests
    const trades =
      window.FULL_TRADE_HISTORY && window.FULL_TRADE_HISTORY.length > 0
        ? window.FULL_TRADE_HISTORY
        : window.TRADE_HISTORY || [];
    updateOrdersModal(trades);
  }
}

function closeTradeModal() {
  const modal = document.getElementById("orders-modal");
  if (modal) {
    modal.style.display = "none";
  }
}

function switchModalTab(tabName) {
  // Update tab styles
  const tabs = ["summary", "orders"];
  tabs.forEach((tab) => {
    const tabEl = document.getElementById(`tab-${tab}`);
    const viewEl = document.getElementById(`view-${tab}`);

    if (tabEl) {
      if (tab === tabName) {
        tabEl.style.color = "var(--accent)";
        tabEl.style.borderBottom = "2px solid var(--accent)";
      } else {
        tabEl.style.color = "var(--dim)";
        tabEl.style.borderBottom = "none";
      }
    }

    if (viewEl) {
      viewEl.style.display = tab === tabName ? "block" : "none";
    }
  });
}

function updateOrdersModal(tradeHistory) {
  if (!Array.isArray(tradeHistory)) return;

  // Update Order History Modal Table
  const modalTableBody = document.getElementById("modal-trade-body");
  if (modalTableBody) {
    modalTableBody.innerHTML = "";

    tradeHistory
      .slice()
      .reverse()
      .forEach((t) => {
        const rowHtml = `
        <td style="color: var(--dim)">${t.entry_time}</td>
        <td style="color: var(--dim)">${t.exit_time || "-"}</td>
        <td>
          <strong>${t.strategy}</strong>
          ${t.basis ? `<div style="font-size: 10px; color: var(--dim); margin-top: 4px;">${t.basis}</div>` : ""}
        </td>
        <td>${t.entry_price.toFixed(1)}</td>
        <td>${t.exit_price ? t.exit_price.toFixed(1) : "-"}</td>
        <td><span class="pnl-badge" style="background: rgba(255,255,255,0.05)">${t.exit_reason || "BACKTEST"}</span></td>
        <td><span class="pnl-badge ${t.profit >= 0 ? "pnl-pos" : "pnl-neg"}">₹${t.profit.toFixed(2)}</span></td>
      `;

        const jumpToTrade = () => {
          if (histChart && t.entry_unix) {
            histChart.timeScale().scrollToPosition(0, false);
            histChart.timeScale().setVisibleRange({
              from: t.entry_unix - 3600 * 2,
              to: (t.exit_unix || t.entry_unix) + 3600 * 4,
            });
          }
        };

        const modalRow = document.createElement("tr");
        modalRow.style.cursor = "pointer";
        modalRow.innerHTML = rowHtml;
        modalRow.onclick = () => {
          closeTradeModal();
          jumpToTrade();
        };
        modalTableBody.appendChild(modalRow);
      });
  }

  // Update Modal Summary Stats
  updateModalSummary(tradeHistory);
}

function updateModalSummary(tradeHistory) {
  const investment = 1000000;
  let posTrades = 0,
    negTrades = 0,
    peakPnL = 0,
    runningPnL = 0,
    currentDrawdown = 0;
  let totalPnL = 0;

  tradeHistory
    .slice()
    .reverse()
    .forEach((t) => {
      const pnlValue = t.profit || 0;
      totalPnL += pnlValue;
      runningPnL += pnlValue;
      if (pnlValue > 0) posTrades++;
      else if (pnlValue < 0) negTrades++;
      if (runningPnL > peakPnL) peakPnL = runningPnL;
      const dd = peakPnL - runningPnL;
      if (dd > currentDrawdown) currentDrawdown = dd;
    });

  const winRate =
    tradeHistory.length > 0 ? (posTrades / tradeHistory.length) * 100 : 0;

  // Update summary elements
  const histModalPnl = document.getElementById("hist-modal-pnl");
  const histModalWinrate = document.getElementById("hist-modal-winrate");
  const histModalPosNeg = document.getElementById("hist-modal-pos-neg");
  const histModalRoi = document.getElementById("hist-modal-roi");
  const histModalDd = document.getElementById("hist-modal-dd");
  const histModalTrades = document.getElementById("hist-modal-trades");
  const histModalAvgProfit = document.getElementById("hist-modal-avg-profit");
  const histModalPeak = document.getElementById("hist-modal-peak");

  if (histModalPnl) {
    histModalPnl.innerText =
      (totalPnL >= 0 ? "+" : "") + "₹" + totalPnL.toLocaleString();
    histModalPnl.className = "value " + (totalPnL >= 0 ? "p-pos" : "p-neg");
  }
  if (histModalWinrate) histModalWinrate.innerText = winRate.toFixed(1) + "%";
  if (histModalPosNeg)
    histModalPosNeg.innerText = `${posTrades} Win / ${negTrades} Loss`;
  if (histModalRoi)
    histModalRoi.innerText = ((totalPnL / investment) * 100).toFixed(2) + "%";
  if (histModalDd)
    histModalDd.innerText =
      "-" + ((currentDrawdown / investment) * 100).toFixed(2) + "%";
  if (histModalTrades) histModalTrades.innerText = tradeHistory.length;
  if (histModalAvgProfit)
    histModalAvgProfit.innerText =
      "₹" +
      (tradeHistory.length > 0
        ? (totalPnL / tradeHistory.length).toFixed(0)
        : "0");
  if (histModalPeak) histModalPeak.innerText = "₹" + peakPnL.toLocaleString();
}

function downloadTradeHistoryCSV(mode = "orders") {
  const trades = window.FULL_TRADE_HISTORY || [];
  if (trades.length === 0) {
    alert("No trade history available to download.");
    return;
  }

  let csvString = "";
  const now = new Date().toISOString().slice(0, 10);

  if (mode === "summary") {
    // Summary CSV
    let totalPnL = 0,
      posTrades = 0,
      negTrades = 0,
      peakPnL = 0,
      runningPnL = 0,
      currentDrawdown = 0;
    trades.forEach((t) => {
      const p = t.profit || 0;
      totalPnL += p;
      runningPnL += p;
      if (p > 0) posTrades++;
      else if (p < 0) negTrades++;
      if (runningPnL > peakPnL) peakPnL = runningPnL;
      const dd = peakPnL - runningPnL;
      if (dd > currentDrawdown) currentDrawdown = dd;
    });

    const winRate =
      trades.length > 0
        ? ((posTrades / trades.length) * 100).toFixed(1)
        : "0.0";
    const investment = 1000000;
    const roi = ((totalPnL / investment) * 100).toFixed(2);
    const maxDD = ((currentDrawdown / investment) * 100).toFixed(2);
    const avgProfit =
      trades.length > 0 ? (totalPnL / trades.length).toFixed(0) : "0";

    csvString = "Metric,Value\n";
    csvString += `Report Generated,${now}\n`;
    csvString += `Total Profit,${totalPnL.toFixed(2)}\n`;
    csvString += `Win Rate,${winRate}%\n`;
    csvString += `Total Trades,${trades.length}\n`;
    csvString += `Wins,${posTrades}\n`;
    csvString += `Losses,${negTrades}\n`;
    csvString += `ROI,${roi}%\n`;
    csvString += `Max Drawdown,-${maxDD}%\n`;
    csvString += `Avg Profit/Trade,${avgProfit}\n`;
    csvString += `Peak PnL,${peakPnL.toFixed(2)}\n`;
  } else {
    // Orders CSV
    const headers = [
      "Entry Time",
      "Exit Time",
      "Strategy",
      "Verified Basis",
      "Entry Price",
      "Exit Price",
      "Reason",
      "PnL",
    ];
    const csvRows = [headers.join(",")];

    trades
      .slice()
      .reverse()
      .forEach((t) => {
        const safeBasis = t.basis ? t.basis.replace(/"/g, '""') : "";
        const row = [
          `"${t.entry_time}"`,
          `"${t.exit_time || "-"}"`,
          `"${t.strategy}"`,
          `"${safeBasis}"`,
          t.entry_price.toFixed(2),
          t.exit_price ? t.exit_price.toFixed(2) : "-",
          `"${t.exit_reason || "BACKTEST"}"`,
          (t.profit || 0).toFixed(2),
        ];
        csvRows.push(row.join(","));
      });
    csvString = csvRows.join("\n");
  }

  const blob = new Blob([csvString], { type: "text/csv" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `trade_${mode}_${new Date().getTime()}.csv`;
  a.click();
  URL.revokeObjectURL(url);
}

async function deleteTradeRecord(strategy, entryTime) {
  if (!confirm(`Delete trade record for ${strategy} at ${entryTime}?`)) return;

  try {
    const res = await fetch(`${BASE_URL}/api/delete-trade`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        strategy: strategy,
        entry_time: entryTime,
      }),
    });

    const data = await res.json();

    if (res.ok) {
      // Remove deleted trade from local memory
      window.TRADE_HISTORY = (window.TRADE_HISTORY || []).filter(
        (t) => !(t.strategy === strategy && t.entry_time === entryTime),
      );

      // Re-render table
      renderOrdersTable(window.TRADE_HISTORY);

      alert("Trade record deleted successfully");
    } else {
      throw new Error(data.error || "Delete failed");
    }
  } catch (e) {
    console.error("Delete trade error", e);
    alert("Failed to delete trade record");
  }
}

function renderOrdersTable(tradeHistory) {
  const tableBody = document.getElementById("trade-history-body");
  if (!tableBody) return;

  tableBody.innerHTML = "";

  tradeHistory
    .slice()
    .reverse()
    .forEach((t) => {
      const pnlValue = t.profit || 0;
      const pnlClass = pnlValue >= 0 ? "pnl-pos" : "pnl-neg";

      const row = document.createElement("tr");

      row.innerHTML = `
        <td style="color: var(--dim)">${t.entry_time}</td>
        <td style="color: var(--dim)">${t.exit_time || "-"}</td>
        <td><strong>${t.strategy}</strong></td>

        <td>
          <div style="font-size:10px;color:#8b949e;line-height:1.4;max-width:250px;">
            ${t.basis || "Strategy parameters met"}
          </div>
        </td>

        <td>${t.entry_price.toFixed(1)}</td>
        <td>${t.exit_price ? t.exit_price.toFixed(1) : "-"}</td>

        <td>
          <span class="pnl-badge" style="background: rgba(255,255,255,0.05)">
            ${t.exit_reason || "OPEN"}
          </span>
        </td>

        <td>
          <span class="pnl-badge ${pnlClass}">
            ₹${pnlValue.toFixed(2)}
          </span>
        </td>

        <td>
          <button onclick="deleteTradeRecord('${t.strategy}', '${t.entry_time}')" style="background:transparent; border:none; cursor:pointer; color:#f85149; padding: 4px;" title="Delete Trade">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                <polyline points="3 6 5 6 21 6"></polyline>
                <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path>
            </svg>
          </button>
        </td>
      `;

      tableBody.appendChild(row);
    });
}

// Initialize orders functionality
document.addEventListener("DOMContentLoaded", () => {
  const trades = window.TRADE_HISTORY || window.FULL_TRADE_HISTORY || [];

  renderOrdersTable(trades);
});
