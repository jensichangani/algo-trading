// Dashboard-specific functionality for 1-hour view with consolidated Indicators
(function () {
  // Use unique names to avoid collision with historic.js or other scripts
  let dbChart, mainSeries;
  let sma5Line, ema20Line, sma100Line, rsiLine, adxLine;

  window.isRefreshing = window.isRefreshing || false;

  // ---------- DATA CLEAN FUNCTION ----------
  function cleanData(items) {
    const seen = new Set();
    return (items || [])
      .filter((i) => i && i.time && !isNaN(i.time))
      .filter((i) => {
        if (seen.has(i.time)) return false;
        seen.add(i.time);
        return true;
      })
      .sort((a, b) => a.time - b.time);
  }

  // ---------- INITIALIZE DATA ----------
  window.initDashboardData = function () {
    const chartData = cleanData(window.CANDLE_DATA || []);
    const markers = (window.MARKER_DATA || []).filter(
      (m) => m && m.time && !isNaN(m.time),
    );

    const stats = {
      pnl: window.STATS?.pnl || 0.0,
      trades: window.STATS?.trades || 0,
      mode: window.STATS?.mode || "LIVE",
      symbol: window.STATS?.symbol || "NIFTY FUT (1 HR)",
    };

    window.FULL_CANDLE_DATA = [...chartData];
    window.FULL_MARKER_DATA = [...markers];
    window.FULL_TRADE_HISTORY = [...(window.TRADE_HISTORY || [])];
    window.CURRENT_STATS = { ...stats };
  }

  function initDashboardChart() {
    const container = document.getElementById("chart");
    if (!container) return;

    dbChart = LightweightCharts.createChart(container, {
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
        tickMarkFormatter: (time, tickMarkType) => {
          const date = new Date(time * 1000);
          if (tickMarkType < 3) return date.toLocaleString("en-GB", { day: "numeric", month: "short", year: "2-digit", timeZone: "Asia/Kolkata" });
          return date.toLocaleString("en-GB", { hour: "2-digit", minute: "2-digit", hour12: false, timeZone: "Asia/Kolkata" });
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
          top: 0.1,    // Candles in top 70%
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
            day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false, timeZone: "Asia/Kolkata",
          });
        },
      },
    });

    mainSeries = dbChart.addCandlestickSeries({
      upColor: "#089981", downColor: "#f23645", borderVisible: false,
      wickUpColor: "#089981", wickDownColor: "#f23645",
      priceScaleId: 'right', // Explicitly on right
    });

    // Price-based indicators (Right price scale)
    sma5Line = dbChart.addLineSeries({ color: "#58a6ff", lineWidth: 1, title: "SMA 5", priceScaleId: 'right', priceLineVisible: false });
    ema20Line = dbChart.addLineSeries({ color: "#ff9800", lineWidth: 1, title: "EMA 20", priceScaleId: 'right', priceLineVisible: false });
    sma100Line = dbChart.addLineSeries({ color: "#f23645", lineWidth: 2, title: "SMA 100", priceScaleId: 'right', priceLineVisible: false });

    // Oscillators (Left price scale - restricted to bottom section)
    rsiLine = dbChart.addLineSeries({
      color: "#9c27b0", lineWidth: 1, title: "RSI 2",
      priceScaleId: 'left',
      priceLineVisible: false,
    });
    adxLine = dbChart.addLineSeries({
      color: "#f44336", lineWidth: 1, title: "ADX 14",
      priceScaleId: 'left',
      priceLineVisible: false,
    });

    dbChart.subscribeCrosshairMove((p) => {
      if (!p.time) return;
      const candle = (window.FULL_CANDLE_DATA || []).find(c => c.time === p.time);
      if (!candle) return;

      // Update Top Status Bar
      const ids = {
        "v-o": candle.open, "v-h": candle.high, "v-l": candle.low, "v-c": candle.close,
        "v-sma5": candle.sma5, "v-ema20": candle.ema20, "v-sma100": candle.sma100,
        "v-rsi2": candle.rsi2, "v-adx14": candle.adx14
      };

      for (const [id, val] of Object.entries(ids)) {
        const el = document.getElementById(id);
        if (el) el.innerText = val !== null && val !== undefined ? val.toFixed(2) : "-";
      }

      // Update Floating Legend (Upstox Style)
      const lids = {
        "l-sma5": candle.sma5, "l-ema20": candle.ema20, "l-sma100": candle.sma100,
        "l-rsi2": candle.rsi2, "l-adx14": candle.adx14
      };
      for (const [id, val] of Object.entries(lids)) {
        const el = document.getElementById(id);
        if (el) el.innerText = val !== null && val !== undefined ? val.toFixed(2) : "-";
      }

      const vV = document.getElementById("v-v");
      if (vV) vV.innerText = (candle ? candle.volume || 0 : 0).toLocaleString();

      const isUp = candle.close >= candle.open;
      const color = isUp ? "#089981" : "#f23645";
      ["v-o", "v-h", "v-l", "v-c", "v-v"].forEach((id) => {
        const el = document.getElementById(id);
        if (el) el.style.color = color;
      });

      const vB = document.getElementById("v-b");
      const vHE = document.getElementById("v-he");
      const vTA = document.getElementById("v-ta");
      if (vB) vB.innerText = Math.abs(candle.close - candle.open).toFixed(2);
      if (vHE) vHE.innerText = (candle.high - Math.max(candle.open, candle.close)).toFixed(2);
      if (vTA) vTA.innerText = (Math.min(candle.open, candle.close) - candle.low).toFixed(2);

      if (typeof updateCandleTimeDisplay === 'function') updateCandleTimeDisplay(p.time);
    });

    window.addEventListener("resize", resizeDashboardChart);

    // ResizeObserver is the most reliable way to handle dynamic layout shifts (e.g., sidebar loading)
    if (window.ResizeObserver) {
      const ro = new ResizeObserver(() => resizeDashboardChart());
      ro.observe(container);
    }

    // Trigger initial resizes
    setTimeout(resizeDashboardChart, 100);
    setTimeout(resizeDashboardChart, 500);
    setTimeout(resizeDashboardChart, 1000);
  }

  function resizeDashboardChart() {
    const container = document.getElementById("chart");
    if (dbChart && container) {
      dbChart.applyOptions({
        width: container.clientWidth,
        height: container.clientHeight
      });
    }
  }

  function updateDashboardChart(chartData, markers) {
    if (!mainSeries || !dbChart) return;
    const candles = cleanData(chartData);

    mainSeries.setData(candles);
    mainSeries.setMarkers(markers || []);

    const setLineData = (line, key) => {
      line.setData(candles.map(d => ({ time: d.time, value: d[key] })).filter(d => d.value !== null && d.value !== undefined));
    };

    setLineData(sma5Line, 'sma5');
    setLineData(ema20Line, 'ema20');
    setLineData(sma100Line, 'sma100');
    setLineData(rsiLine, 'rsi2');
    setLineData(adxLine, 'adx14');

    if (!window.INITIAL_FIT_DONE) {
      setTimeout(() => { dbChart.timeScale().fitContent(); window.INITIAL_FIT_DONE = true; }, 100);
    }
  }

  window.refreshDashboardUI = function (yF, mF, yT, mT, overrideTrades = null, startTs = null, endTs = null) {
    if (!yF) { yF = "ALL"; mF = "ALL"; yT = "ALL"; mT = "ALL"; }
    const stats = window.CURRENT_STATS || window.STATS || {};
    let tradeHistory = (overrideTrades || window.FULL_TRADE_HISTORY || []).filter(t => t);
    let candleData = cleanData(window.CANDLE_DATA);
    let markerData = (window.FULL_MARKER_DATA || []).filter(m => m && m.time);

    if (yF !== "ALL") {
      const startVal = parseInt(yF) * 100 + parseInt(mF);
      const endVal = parseInt(yT) * 100 + parseInt(mT);
      const filterByRange = (items, tp) => items.filter(i => {
        if (!i || !i[tp]) return false;
        const dt = tp === "entry_time" ? new Date(i[tp]) : new Date(i[tp] * 1000);
        const v = dt.getFullYear() * 100 + (dt.getMonth() + 1);
        return v >= startVal && v <= endVal;
      });
      tradeHistory = filterByRange(tradeHistory, "entry_time");
      candleData = filterByRange(candleData, "time");
      markerData = filterByRange(markerData, "time");
    } else if (startTs && endTs) {
      const filterByTs = (items, tp) => items.filter(i => {
        const t = tp === "entry_time" ? new Date(i[tp]).getTime() : i[tp] * 1000;
        return t >= startTs && t <= endTs;
      });
      tradeHistory = filterByTs(tradeHistory, "entry_time");
      candleData = filterByTs(candleData, "time");
      markerData = filterByTs(markerData, "time");
    }

    updateDashboardChart(candleData, markerData);

    let globalPnL = 0;
    (window.FULL_TRADE_HISTORY || []).forEach(t => globalPnL += (t.profit || 0));

    const setField = (id, val, cls) => {
      const el = document.getElementById(id);
      if (el) {
        if (cls) el.className = "value " + cls;
        el.innerText = val;
      }
    };

    setField("display-symbol", stats.symbol || "NIFTY FUT - 1HR");
    setField("display-pnl", (globalPnL >= 0 ? "+" : "") + "₹" + globalPnL.toLocaleString(undefined, { minimumFractionDigits: 2 }), globalPnL >= 0 ? "p-pos" : "p-neg");
    setField("display-trades", (window.FULL_TRADE_HISTORY || []).length);

    return tradeHistory.length;
  };

  document.addEventListener("DOMContentLoaded", () => {
    window.initDashboardData();
    initDashboardChart();

    const wait = () => {
      if (window.FULL_CANDLE_DATA?.length > 0) window.refreshDashboardUI();
      else if (window.CANDLE_DATA?.length > 0) { // Fallback if data is present but not init
         window.initDashboardData();
         window.refreshDashboardUI();
      }
      else setTimeout(wait, 200);
    };
    wait();
  });
})();
