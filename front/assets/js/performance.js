// Performance analysis functionality

// Performance-specific functions are mostly handled in dashboard.js and orders.js
// This file contains any additional performance analysis features
function initPerformanceData() {
  const tradeHistory = window.TRADE_HISTORY || [];

  // Store full trade history globally
  window.FULL_TRADE_HISTORY = [...tradeHistory];
}

function calculateAdvancedMetrics(trades) {
  if (!Array.isArray(trades) || trades.length === 0) {
    return {
      sharpeRatio: 0,
      sortinoRatio: 0,
      maxConsecutiveWins: 0,
      maxConsecutiveLosses: 0,
      averageWin: 0,
      averageLoss: 0,
      profitFactor: 0,
      recoveryFactor: 0,
    };
  }

  const profits = trades.map((t) => t.profit || 0);
  const wins = profits.filter((p) => p > 0);
  const losses = profits.filter((p) => p < 0);

  // Calculate consecutive wins/losses
  let maxConsecutiveWins = 0;
  let maxConsecutiveLosses = 0;
  let currentWins = 0;
  let currentLosses = 0;

  profits.forEach((profit) => {
    if (profit > 0) {
      currentWins++;
      currentLosses = 0;
      maxConsecutiveWins = Math.max(maxConsecutiveWins, currentWins);
    } else if (profit < 0) {
      currentLosses++;
      currentWins = 0;
      maxConsecutiveLosses = Math.max(maxConsecutiveLosses, currentLosses);
    }
  });

  const totalProfit = wins.reduce((sum, p) => sum + p, 0);
  const totalLoss = Math.abs(losses.reduce((sum, p) => sum + p, 0));

  const averageWin = wins.length > 0 ? totalProfit / wins.length : 0;
  const averageLoss = losses.length > 0 ? totalLoss / losses.length : 0;

  const profitFactor =
    totalLoss > 0 ? totalProfit / totalLoss : totalProfit > 0 ? Infinity : 0;

  // Calculate running drawdown for recovery factor
  let peak = 0;
  let maxDrawdown = 0;
  let runningPnL = 0;

  profits.forEach((profit) => {
    runningPnL += profit;
    if (runningPnL > peak) peak = runningPnL;
    const drawdown = peak - runningPnL;
    if (drawdown > maxDrawdown) maxDrawdown = drawdown;
  });

  const recoveryFactor =
    maxDrawdown > 0
      ? totalProfit / maxDrawdown
      : totalProfit > 0
        ? Infinity
        : 0;

  // Calculate Sharpe ratio (simplified, assuming 0% risk-free rate)
  const returns = profits;
  const avgReturn = returns.reduce((sum, r) => sum + r, 0) / returns.length;
  const variance =
    returns.reduce((sum, r) => sum + Math.pow(r - avgReturn, 2), 0) /
    returns.length;
  const stdDev = Math.sqrt(variance);
  const sharpeRatio = stdDev > 0 ? avgReturn / stdDev : 0;

  // Calculate Sortino ratio (focuses on downside deviation)
  const downsideReturns = returns.filter((r) => r < 0);
  const avgDownside =
    downsideReturns.length > 0
      ? downsideReturns.reduce((sum, r) => sum + r, 0) / downsideReturns.length
      : 0;
  const downsideVariance =
    returns.reduce((sum, r) => {
      if (r < avgDownside) return sum + Math.pow(r - avgDownside, 2);
      return sum;
    }, 0) / returns.length;
  const downsideStdDev = Math.sqrt(downsideVariance);
  const sortinoRatio = downsideStdDev > 0 ? avgReturn / downsideStdDev : 0;

  return {
    sharpeRatio: sharpeRatio.toFixed(3),
    sortinoRatio: sortinoRatio.toFixed(3),
    maxConsecutiveWins,
    maxConsecutiveLosses,
    averageWin: averageWin.toFixed(2),
    averageLoss: averageLoss.toFixed(2),
    profitFactor: profitFactor.toFixed(2),
    recoveryFactor: recoveryFactor.toFixed(2),
  };
}

function updatePerformanceMetrics() {
  const trades =
    window.CURRENT_FILTERED_TRADES || window.FULL_TRADE_HISTORY || [];

  const metrics = calculateAdvancedMetrics(trades);

  // Update advanced metrics display if elements exist
  const sharpeEl = document.getElementById("perf-sharpe");
  const sortinoEl = document.getElementById("perf-sortino");
  const consecutiveWinsEl = document.getElementById("perf-consecutive-wins");
  const consecutiveLossesEl = document.getElementById(
    "perf-consecutive-losses",
  );
  const avgWinEl = document.getElementById("perf-avg-win");
  const avgLossEl = document.getElementById("perf-avg-loss");
  const profitFactorEl = document.getElementById("perf-profit-factor");
  const recoveryFactorEl = document.getElementById("perf-recovery-factor");

  if (sharpeEl) sharpeEl.innerText = metrics.sharpeRatio;
  if (sortinoEl) sortinoEl.innerText = metrics.sortinoRatio;
  if (consecutiveWinsEl)
    consecutiveWinsEl.innerText = metrics.maxConsecutiveWins;
  if (consecutiveLossesEl)
    consecutiveLossesEl.innerText = metrics.maxConsecutiveLosses;
  if (avgWinEl) avgWinEl.innerText = "₹" + metrics.averageWin;
  if (avgLossEl) avgLossEl.innerText = "₹" + metrics.averageLoss;
  if (profitFactorEl) profitFactorEl.innerText = metrics.profitFactor;
  if (recoveryFactorEl) recoveryFactorEl.innerText = metrics.recoveryFactor;
}

function generatePerformanceReport() {
  const trades = window.FULL_TRADE_HISTORY || [];
  if (trades.length === 0) {
    alert("No trade data available for performance report.");
    return;
  }

  const metrics = calculateAdvancedMetrics(trades);
  const stats = window.CURRENT_STATS || window.STATS || {};

  let totalPnL = 0;
  trades.forEach((t) => (totalPnL += t.profit || 0));

  const investment = 1000000;
  const roi = ((totalPnL / investment) * 100).toFixed(2);
  const winRate = (
    (trades.filter((t) => (t.profit || 0) > 0).length / trades.length) *
    100
  ).toFixed(1);

  const report = `
PERFORMANCE ANALYSIS REPORT
Generated: ${new Date().toLocaleString()}

=== BASIC METRICS ===
Total P&L: ₹${totalPnL.toLocaleString()}
Total Trades: ${trades.length}
Win Rate: ${winRate}%
ROI: ${roi}%
Average Profit/Trade: ₹${(totalPnL / trades.length).toFixed(2)}

=== ADVANCED METRICS ===
Sharpe Ratio: ${metrics.sharpeRatio}
Sortino Ratio: ${metrics.sortinoRatio}
Profit Factor: ${metrics.profitFactor}
Recovery Factor: ${metrics.recoveryFactor}
Max Consecutive Wins: ${metrics.maxConsecutiveWins}
Max Consecutive Losses: ${metrics.maxConsecutiveLosses}
Average Win: ₹${metrics.averageWin}
Average Loss: ₹${metrics.averageLoss}

=== TRADE BREAKDOWN ===
Winning Trades: ${trades.filter((t) => (t.profit || 0) > 0).length}
Losing Trades: ${trades.filter((t) => (t.profit || 0) < 0).length}
Breakeven Trades: ${trades.filter((t) => (t.profit || 0) === 0).length}

=== STRATEGY PERFORMANCE ===
${generateStrategyBreakdown(trades)}
  `.trim();

  // Create modal to display report
  const modal = document.createElement("div");
  modal.className = "modal-overlay";
  modal.style.display = "flex";
  modal.innerHTML = `
    <div class="modal-content" style="max-width: 800px; max-height: 80vh; overflow-y: auto;">
      <div class="modal-header">
        <h2 style="color: var(--accent);">Performance Analysis Report</h2>
        <button onclick="this.closest('.modal-overlay').remove()" style="background: transparent; border: none; color: var(--dim); cursor: pointer; font-size: 20px;">✕</button>
      </div>
      <div class="modal-body">
        <pre style="background: var(--background); color: var(--text); padding: 20px; border-radius: 8px; font-family: 'JetBrains Mono', monospace; font-size: 12px; line-height: 1.6; white-space: pre-wrap;">${report}</pre>
        <div style="margin-top: 20px; display: flex; gap: 10px;">
          <button onclick="navigator.clipboard.writeText(this.previousElementSibling.textContent); alert('Report copied to clipboard!')" style="background: var(--accent); color: white; border: none; padding: 10px 20px; border-radius: 6px; cursor: pointer;">Copy Report</button>
          <button onclick="downloadPerformanceReport()" style="background: var(--dim); color: white; border: none; padding: 10px 20px; border-radius: 6px; cursor: pointer;">Download as Text</button>
        </div>
      </div>
    </div>
  `;

  document.body.appendChild(modal);
}

function generateStrategyBreakdown(trades) {
  const strategyStats = {};

  trades.forEach((trade) => {
    const strategy = trade.strategy || "Unknown";
    if (!strategyStats[strategy]) {
      strategyStats[strategy] = {
        trades: 0,
        totalPnL: 0,
        wins: 0,
        losses: 0,
      };
    }

    strategyStats[strategy].trades++;
    strategyStats[strategy].totalPnL += trade.profit || 0;

    if ((trade.profit || 0) > 0) {
      strategyStats[strategy].wins++;
    } else if ((trade.profit || 0) < 0) {
      strategyStats[strategy].losses++;
    }
  });

  let breakdown = "";
  Object.entries(strategyStats).forEach(([strategy, stats]) => {
    const winRate =
      stats.trades > 0 ? ((stats.wins / stats.trades) * 100).toFixed(1) : "0";
    breakdown += `${strategy}: ${stats.trades} trades, ₹${stats.totalPnL.toFixed(2)} P&L, ${winRate}% win rate\n`;
  });

  return breakdown.trim();
}

function downloadPerformanceReport() {
  const trades = window.FULL_TRADE_HISTORY || [];
  if (trades.length === 0) return;

  const metrics = calculateAdvancedMetrics(trades);
  const stats = window.CURRENT_STATS || window.STATS || {};

  let totalPnL = 0;
  trades.forEach((t) => (totalPnL += t.profit || 0));

  const investment = 1000000;
  const roi = ((totalPnL / investment) * 100).toFixed(2);
  const winRate = (
    (trades.filter((t) => (t.profit || 0) > 0).length / trades.length) *
    100
  ).toFixed(1);

  const report = `PERFORMANCE ANALYSIS REPORT
Generated: ${new Date().toLocaleString()}

=== BASIC METRICS ===
Total P&L: ₹${totalPnL.toLocaleString()}
Total Trades: ${trades.length}
Win Rate: ${winRate}%
ROI: ${roi}%
Average Profit/Trade: ₹${(totalPnL / trades.length).toFixed(2)}

=== ADVANCED METRICS ===
Sharpe Ratio: ${metrics.sharpeRatio}
Sortino Ratio: ${metrics.sortinoRatio}
Profit Factor: ${metrics.profitFactor}
Recovery Factor: ${metrics.recoveryFactor}
Max Consecutive Wins: ${metrics.maxConsecutiveWins}
Max Consecutive Losses: ${metrics.maxConsecutiveLosses}
Average Win: ₹${metrics.averageWin}
Average Loss: ₹${metrics.averageLoss}

=== TRADE BREAKDOWN ===
Winning Trades: ${trades.filter((t) => (t.profit || 0) > 0).length}
Losing Trades: ${trades.filter((t) => (t.profit || 0) < 0).length}
Breakeven Trades: ${trades.filter((t) => (t.profit || 0) === 0).length}

=== STRATEGY PERFORMANCE ===
${generateStrategyBreakdown(trades)}`;

  const blob = new Blob([report], { type: "text/plain" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `performance_report_${new Date().getTime()}.txt`;
  a.click();
  URL.revokeObjectURL(url);
}

// Update performance metrics when data changes
function updatePerformanceDisplay() {
  updatePerformanceMetrics();
}
function updatePerformanceSummary() {
  const trades =
    window.CURRENT_FILTERED_TRADES || window.FULL_TRADE_HISTORY || [];

  const investment = 1000000;

  let totalPnL = 0;
  let posTrades = 0;
  let negTrades = 0;
  let peakPnL = 0;
  let runningPnL = 0;
  let currentDrawdown = 0;

  if (trades.length > 0) {
    trades.forEach((t) => {
      const pnl = t.profit || 0;

      totalPnL += pnl;
      runningPnL += pnl;

      if (pnl > 0) posTrades++;
      if (pnl < 0) negTrades++;

      if (runningPnL > peakPnL) peakPnL = runningPnL;

      const dd = peakPnL - runningPnL;
      if (dd > currentDrawdown) currentDrawdown = dd;
    });
  }

  const winRate =
    trades.length > 0 ? ((posTrades / trades.length) * 100).toFixed(1) : "0";
  const roi = ((totalPnL / investment) * 100).toFixed(2);
  const avgProfit =
    trades.length > 0 ? (totalPnL / trades.length).toFixed(2) : "0.00";

  document.getElementById("perf-pnl").innerText =
    (totalPnL >= 0 ? "+" : "") + "₹" + totalPnL.toLocaleString();

  document.getElementById("perf-winrate").innerText = winRate + "%";

  document.getElementById("perf-pos-neg").innerText =
    `${posTrades} Win / ${negTrades} Loss`;

  document.getElementById("perf-roi").innerText = roi + "%";

  document.getElementById("perf-dd").innerText =
    "-" + ((currentDrawdown / investment) * 100).toFixed(2) + "%";

  document.getElementById("perf-trades").innerText = trades.length;

  document.getElementById("perf-avg-profit").innerText = "₹" + avgProfit;

  document.getElementById("perf-peak").innerText =
    "₹" + peakPnL.toLocaleString();
}
// Initialize performance functionality
document.addEventListener("DOMContentLoaded", () => {
  // Add performance report button if it exists
  const reportBtn = document.getElementById("generate-performance-report");
  if (reportBtn) {
    reportBtn.addEventListener("click", generatePerformanceReport);
  }
  // Initialize trade data
  initPerformanceData();
  updatePerformanceSummary();
  updatePerformanceDisplay();
});

// Export functions for use in other modules
window.updatePerformanceDisplay = updatePerformanceDisplay;
window.generatePerformanceReport = generatePerformanceReport;
window.calculateAdvancedMetrics = calculateAdvancedMetrics;

function applyPerformanceFilter(silent = false) {
  const fromDate = document.getElementById("perf-date-from")?.value;
  const toDate = document.getElementById("perf-date-to")?.value;

  const allTrades = window.FULL_TRADE_HISTORY || window.TRADE_HISTORY || [];

  if (!fromDate || !toDate) {
    if (!silent) {
      alert("Please select both From and To dates.");
    }
    // Reset to all trades
    window.CURRENT_FILTERED_TRADES = null;
    updatePerformanceSummary();
    updatePerformanceDisplay();
    return;
  }

  const start = new Date(fromDate).getTime();
  const end = new Date(toDate).setHours(23, 59, 59, 999);

  const filteredTrades = allTrades.filter((t) => {
    const tDate = new Date(t.entry_time).getTime();
    return tDate >= start && tDate <= end;
  });

  console.log(`Performance Filter: Found ${filteredTrades.length} trades`);

  // Update global filtered trades
  window.CURRENT_FILTERED_TRADES = filteredTrades;

  // Update UI components
  updatePerformanceSummary();
  updatePerformanceDisplay();

  // If dashboard UI refresher exists, call it as well
  if (typeof refreshDashboardUI === "function") {
    refreshDashboardUI(null, null, null, null, filteredTrades, start, end);
  }
}
