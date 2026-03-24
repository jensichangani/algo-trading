// Dashboard-specific functionality
// (Variables like chart, series are shared and declared in common.js)

window.isRefreshing = window.isRefreshing || false;

// ---------- DATA CLEAN FUNCTION ----------

// ---------- INITIALIZE DATA ----------
window.initDashboardData = function() {
  const chartData = cleanData(window.CANDLE_DATA || []);

  const markers = (window.MARKER_DATA || []).filter(
    (m) => m && m.time && !isNaN(m.time),
  );

  const stats = {
    pnl: window.STATS?.pnl || 0.0,
    trades: window.STATS?.trades || 0,
    mode: window.STATS?.mode || "LIVE",
    symbol: window.STATS?.symbol || "NIFTY FUT (HISTORIC)",
  };

  const tradeHistory = window.TRADE_HISTORY || [];

  // Persist full data
  window.FULL_CANDLE_DATA = [...chartData];
  window.FULL_MARKER_DATA = [...markers];
  window.FULL_TRADE_HISTORY = [...tradeHistory];
  window.CURRENT_STATS = { ...stats };
}

function initDashboardChart() {
  const container = document.getElementById("chart");
  if (!container) return;

  chart = LightweightCharts.createChart(container, {
    width: container.clientWidth,
    height: container.clientHeight,
    layout: {
      backgroundColor: "transparent",
      textColor: "#8b949e",
      fontSize: 11,
      fontFamily: "Inter",
    },
    grid: {
      vertLines: { color: "rgba(48, 54, 61, 0.1)" },
      horzLines: { color: "rgba(48, 54, 61, 0.1)" },
    },
    timeScale: {
      visible: true,
      timeVisible: true,
      secondsVisible: false,
      borderColor: "rgba(48, 54, 61, 0.8)",
      rightOffset: 40,
      barSpacing: 15,
      fixLeftEdge: false,
      tickMarkFormatter: (time, tickMarkType, locale) => {
        const date = new Date(time * 1000);
        // If it's a new day or month, show date with year
        if (tickMarkType < 3) {
          return date.toLocaleString("en-GB", {
            day: "numeric",
            month: "short",
            year: "2-digit",
            timeZone: "Asia/Kolkata",
          });
        }
        return date.toLocaleString("en-GB", {
          hour: "2-digit",
          minute: "2-digit",
          hour12: false,
          timeZone: "Asia/Kolkata",
        });
      },
    },
    leftPriceScale: {
      visible: true,
      borderColor: "rgba(48, 54, 61, 0.8)",
      scaleMargins: {
        top: 0.75,   // RSI/ADX in bottom 25%
        bottom: 0.05,
      },
    },
    rightPriceScale: {
      visible: true,
      borderColor: "rgba(48, 54, 61, 0.8)",
      autoScale: true,
      scaleMargins: {
        top: 0.1,    // Candles in top 65%
        bottom: 0.35,
      },
    },
    crosshair: {
      mode: LightweightCharts.CrosshairMode.Normal,
    },
    localization: {
      timeFormatter: (time) => {
        const date = new Date(time * 1000);
        return date.toLocaleString("en-GB", {
          day: "numeric",
          month: "short",
          year: "numeric",
          hour: "2-digit",
          minute: "2-digit",
          hour12: false,
          timeZone: "Asia/Kolkata",
        });
      },
    },
  });

  series = chart.addCandlestickSeries({
    upColor: "#089981",
    downColor: "#f23645",
    borderVisible: false,
    wickUpColor: "#089981",
    wickDownColor: "#f23645",
  });

  // Add indicator series (Price-based)
  sma5Series = chart.addLineSeries({
    color: "#58a6ff",
    lineWidth: 1,
    title: "SMA 5",
    priceScaleId: 'right',
    priceLineVisible: false
  });

  ema20Series = chart.addLineSeries({
    color: "#ff9800",
    lineWidth: 1,
    title: "EMA 20",
    priceScaleId: 'right',
    priceLineVisible: false
  });

  sma100Series = chart.addLineSeries({
    color: "#f23645",
    lineWidth: 2,
    title: "SMA 100",
    priceScaleId: 'right',
    priceLineVisible: false
  });

  rsiSeries = chart.addLineSeries({
    color: "#9c27b0",
    lineWidth: 1,
    title: "RSI 2",
    priceScaleId: "left",
    priceLineVisible: false,
  });

  adxSeries = chart.addLineSeries({
    color: "#f44336",
    lineWidth: 1,
    title: "ADX 14",
    priceScaleId: "left",
    priceLineVisible: false,
  });

  // UI Hover Interaction
  chart.subscribeCrosshairMove((p) => {
    if (!p.point) return;
    const d = p.seriesPrices.get(series);
    if (!d) return;
    const isUp = d.close >= d.open;
    const color = isUp ? "#089981" : "#f23645";

    const vO = document.getElementById("v-o");
    const vH = document.getElementById("v-h");
    const vL = document.getElementById("v-l");
    const vC = document.getElementById("v-c");
    const vV = document.getElementById("v-v");
    const vB = document.getElementById("v-b");
    const vHE = document.getElementById("v-he");
    const vTA = document.getElementById("v-ta");

    if (vO) vO.innerText = d.open.toFixed(2);
    if (vH) vH.innerText = d.high.toFixed(2);
    if (vL) vL.innerText = d.low.toFixed(2);
    if (vC) vC.innerText = d.close.toFixed(2);

    // Fix: Volume lookup in FULL_CANDLE_DATA for Dashboard
    const fullCandle = (window.FULL_CANDLE_DATA || []).find(
      (c) => c.time === p.time,
    );
    if (vV)
      vV.innerText = (fullCandle ? fullCandle.volume || 0 : 0).toLocaleString();

    ["v-o", "v-h", "v-l", "v-c", "v-v"].forEach((id) => {
      const el = document.getElementById(id);
      if (el) el.style.color = color;
    });

    if (vB) vB.innerText = Math.abs(d.close - d.open).toFixed(2);
    if (vHE) vHE.innerText = (d.high - Math.max(d.open, d.close)).toFixed(2);
    if (vTA) vTA.innerText = (Math.min(d.open, d.close) - d.low).toFixed(2);

    // Indicators display (Top Status Bar and Floating Legend)
    const sma5Val = p.seriesPrices.get(sma5Series);
    const ema20Val = p.seriesPrices.get(ema20Series);
    const sma100Val = p.seriesPrices.get(sma100Series);
    const rsiVal = p.seriesPrices.get(rsiSeries);
    const adxVal = p.seriesPrices.get(adxSeries);

    // Data for both display grids
    const indicatorMap = {
      "sma5": sma5Val, "ema20": ema20Val, "sma100": sma100Val,
      "rsi2": rsiVal, "adx14": adxVal
    };

    // Update Top Grid (v-ids) and Legend (l-ids)
    for (const [key, val] of Object.entries(indicatorMap)) {
      const vEl = document.getElementById("v-" + key);
      const lEl = document.getElementById("l-" + key);
      const strVal = val !== null && val !== undefined ? val.toFixed(2) : "-";
      
      if (vEl) {
        vEl.innerText = strVal;
        // Keep specific colors for top grid items
        if (key === "sma5") vEl.style.color = "#58a6ff";
        if (key === "ema20") vEl.style.color = "#ff9800";
        if (key === "sma100") vEl.style.color = "#f23645";
        if (key === "rsi2") vEl.style.color = "#9c27b0";
        if (key === "adx14") vEl.style.color = "#f44336";
      }
      if (lEl) lEl.innerText = strVal;
    }

    // Sync footer with hovered candle time
    if (p.time) updateCandleTimeDisplay(p.time);
  });

  // Window resize handler
  window.addEventListener("resize", () => {
    if (chart) {
      chart.applyOptions({
        width: container.clientWidth,
        height: container.clientHeight,
      });
    }
  });
}

function resizeDashboardChart() {
  if (chart) {
    chart.applyOptions({
      width: document.getElementById("chart-container").clientWidth,
      height: document.getElementById("chart-container").clientHeight,
    });
    chart.timeScale().fitContent();
  }
}

function updateDashboardChart(chartData, markers) {
  if (!series || !chart) return;

  const cleanCandles = cleanData(chartData);

  // Set data for candlestick series
  series.setData(cleanCandles);
  series.setMarkers(markers || []);

  // Calculate and set indicators
  // Try to use pre-calculated indicators from CSV first
  const hasSma5 = cleanCandles.some((c) => c.sma5 !== undefined && c.sma5 !== null);
  const hasEma20 = cleanCandles.some((c) => c.ema20 !== undefined && c.ema20 !== null);
  const hasSma100 = cleanCandles.some((c) => c.sma100 !== undefined && c.sma100 !== null);
  const hasRsi = cleanCandles.some((c) => c.rsi2 !== undefined && c.rsi2 !== null);
  const hasAdx = cleanCandles.some((c) => c.adx14 !== undefined && c.adx14 !== null);

  if (hasSma5) {
    sma5Series.setData(cleanCandles.filter(c => c.sma5 != null && c.sma5 > 0).map(c => ({ time: c.time, value: c.sma5 })));
  } else if (typeof calculateSMA === "function") {
    sma5Series.setData(calculateSMA(cleanCandles, 5));
  }

  if (hasEma20) {
    ema20Series.setData(cleanCandles.filter(c => c.ema20 != null && c.ema20 > 0).map(c => ({ time: c.time, value: c.ema20 })));
  } else if (typeof calculateEMA === "function") {
    ema20Series.setData(calculateEMA(cleanCandles, 20));
  }

  if (hasSma100) {
    sma100Series.setData(cleanCandles.filter(c => c.sma100 != null && c.sma100 > 0).map(c => ({ time: c.time, value: c.sma100 })));
  } else if (typeof calculateSMA === "function") {
    sma100Series.setData(calculateSMA(cleanCandles, 100));
  }

  if (hasRsi) {
    rsiSeries.setData(cleanCandles.filter(c => c.rsi2 != null && c.rsi2 > 0).map(c => ({ time: c.time, value: c.rsi2 })));
  } else if (typeof calculateRSI === "function") {
    rsiSeries.setData(calculateRSI(cleanCandles, 2));
  }

  if (hasAdx) {
    adxSeries.setData(cleanCandles.filter(c => c.adx14 != null && c.adx14 > 0).map(c => ({ time: c.time, value: c.adx14 })));
  } else if (typeof calculateADX === "function") {
    adxSeries.setData(calculateADX(cleanCandles, 14));
  }

  // Default zoom: Show last 100 candles if there's enough data
  if (!window.INITIAL_FIT_DONE) {
    setTimeout(() => {
      if (cleanCandles.length > 100) {
        chart.timeScale().setVisibleLogicalRange({
          from: cleanCandles.length - 100,
          to: cleanCandles.length - 1,
        });
      } else {
        chart.timeScale().fitContent();
      }
      window.INITIAL_FIT_DONE = true;
    }, 100);
  }
}

function refreshDashboardUI(
  yF,
  mF,
  yT,
  mT,
  overrideTrades = null,
  startTs = null,
  endTs = null,
) {
  // Defaults to "ALL" if not provided by filter button
  if (!yF) {
    yF = "ALL";
    mF = "ALL";
    yT = "ALL";
    mT = "ALL";
  }

  const stats = window.CURRENT_STATS || window.STATS || {};
  let tradeHistory = (overrideTrades || window.FULL_TRADE_HISTORY || []).filter(
    (t) => t,
  );
  let candleData = cleanData(window.CANDLE_DATA);
  let markerData = (window.FULL_MARKER_DATA || []).filter((m) => m && m.time);

  // --- RANGE FILTERING ---
  if (yF !== "ALL") {
    const startVal = parseInt(yF) * 100 + parseInt(mF);
    const endVal = parseInt(yT) * 100 + parseInt(mT);

    const filterByRange = (items, timeProp) => {
      return items.filter((item) => {
        if (!item || !item[timeProp]) return false;
        const dt =
          timeProp === "entry_time"
            ? new Date(item[timeProp])
            : new Date(item[timeProp] * 1000);
        const val = dt.getFullYear() * 100 + (dt.getMonth() + 1);
        return val >= startVal && val <= endVal;
      });
    };

    tradeHistory = filterByRange(tradeHistory, "entry_time");
    candleData = filterByRange(candleData, "time");
    markerData = filterByRange(markerData, "time");
  } else if (startTs && endTs) {
    // --- DATE RANGE FILTERING (From Performance Tab) ---
    const filterByTs = (items, timeProp) => {
      return items.filter((item) => {
        const t =
          timeProp === "entry_time"
            ? new Date(item[timeProp]).getTime()
            : item[timeProp] * 1000;
        return t >= startTs && t <= endTs;
      });
    };
    tradeHistory = filterByTs(tradeHistory, "entry_time");
    candleData = filterByTs(candleData, "time");
    markerData = filterByTs(markerData, "time");
  }

  // --- UPDATE CHART ---
  updateDashboardChart(candleData, markerData);

  // --- GLOBAL STATS (Dashboard Header) ---
  const globalTrades = window.FULL_TRADE_HISTORY || [];
  let globalPnL = 0;
  globalTrades.forEach((t) => (globalPnL += t.profit || 0));

  const displaySymbol = document.getElementById("display-symbol");
  const displayPnl = document.getElementById("display-pnl");
  const displayTrades = document.getElementById("display-trades");

  if (displaySymbol) displaySymbol.innerText = stats.symbol || "NIFTY FUT";
  if (displayPnl) {
    displayPnl.innerText =
      (globalPnL >= 0 ? "+" : "") +
      "₹" +
      globalPnL.toLocaleString(undefined, {
        minimumFractionDigits: 2,
      });
    displayPnl.className = "value " + (globalPnL >= 0 ? "p-pos" : "p-neg");
  }
  if (displayTrades) displayTrades.innerText = globalTrades.length;

  // --- FILTERED STATS (Performance Section) ---
  let periodTotalPnL = 0;
  tradeHistory.forEach((t) => (periodTotalPnL += t.profit || 0));

  // Table
  const tableBody = document.getElementById("trade-history-body");
  if (tableBody) {
    tableBody.innerHTML = "";
    const investment = 1000000;
    let posTrades = 0,
      negTrades = 0,
      peakPnL = 0,
      runningPnL = 0,
      currentDrawdown = 0;

    tradeHistory
      .slice()
      .reverse()
      .forEach((t) => {
        if (!t) return;
        const pnlValue = t.profit || 0;
        const entryPrice = t.entry_price || 0;
        const exitPrice = t.exit_price || 0;

        runningPnL += pnlValue;
        if (pnlValue > 0) posTrades++;
        else if (pnlValue < 0) negTrades++;
        if (runningPnL > peakPnL) peakPnL = runningPnL;
        const dd = peakPnL - runningPnL;
        if (dd > currentDrawdown) currentDrawdown = dd;

        const row = document.createElement("tr");
        row.innerHTML = `
        <td style="color: var(--dim)">${t.entry_time || "-"}</td>
        <td style="color: var(--dim)">${t.exit_time || "-"}</td>
        <td>
          <strong>${t.strategy || "Unknown"}</strong>
        </td>
        <td>
          <div style="font-size: 10px; color: #8b949e; line-height: 1.4; max-width: 250px;">
            ${t.basis || "Strategy parameters met"}
          </div>
        </td>
        <td>${entryPrice.toFixed(1)}</td>
        <td>${exitPrice ? exitPrice.toFixed(1) : "-"}</td>
        <td><span class="pnl-badge" style="background: rgba(255,255,255,0.05)">${t.exit_reason || t.reason || "OPEN"}</span></td>
        <td><span class="pnl-badge ${pnlValue >= 0 ? "pnl-pos" : "pnl-neg"}">₹${pnlValue.toFixed(2)}</span></td>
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

  // Mode Tag
  const statusTag = document.getElementById("status-tag");

  if (statusTag) {
    if (stats.mode === "MOCK") {
      statusTag.innerHTML =
        '<span class="dot" style="background: var(--dim); box-shadow:none; animation:none;"></span>MOCK ENGINE';
      statusTag.style.borderColor = "var(--dim)";
      statusTag.style.color = "var(--dim)";
      statusTag.style.background = "rgba(139,148,158,0.1)";
    } else {
      statusTag.innerHTML = '<span class="dot"></span>LIVE';
    }
  }

  return tradeHistory.length;
}
window.refreshDashboardUI = refreshDashboardUI;

function loadDataSource(fileName) {
  localStorage.setItem("algo_data_source", fileName);
  location.reload();
}

// Initialize dashboard when DOM is ready
document.addEventListener("DOMContentLoaded", () => {
  const savedSource =
    localStorage.getItem("algo_data_source") || "current_data.js";
  const dropdown = document.getElementById("data-toggle");
  if (dropdown) dropdown.value = savedSource;

  initDashboardData();
  initDashboardChart();

  setTimeout(() => {
    resizeDashboardChart();
  }, 500);

  // ⭐ LOAD DATA INTO DASHBOARD
  function waitForCandleData() {
    if (window.FULL_CANDLE_DATA && window.FULL_CANDLE_DATA.length > 0) {
      refreshDashboardUI();
    } else {
      setTimeout(waitForCandleData, 200);
    }
  }

  waitForCandleData();
});
