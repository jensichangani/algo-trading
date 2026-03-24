// Historic data functionality
// Global variables like histChart are declared in common.js

function initHistoricChart() {
  const container = document.getElementById("hist-chart");
  if (!container) return;

  histChart = LightweightCharts.createChart(container, {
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
      tickMarkFormatter: (time, tickMarkType, locale) => {
        const date = new Date(time * 1000);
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
    rightPriceScale: {
      borderColor: "rgba(48, 54, 61, 0.8)",
      autoScale: true,
      mode: 0,
    },
    crosshair: {
      mode: LightweightCharts.CrosshairMode.Normal,
      vertLine: {
        color: "rgba(88, 166, 255, 0.5)",
        width: 1,
        style: 2,
        labelBackgroundColor: "#161b22",
      },
      horzLine: {
        color: "rgba(88, 166, 255, 0.5)",
        width: 1,
        style: 2,
        labelBackgroundColor: "#161b22",
      },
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

  histSeries = histChart.addCandlestickSeries({
    upColor: "#089981",
    downColor: "#f23645",
    borderVisible: false,
    wickUpColor: "#089981",
    wickDownColor: "#f23645",
  });

  // Add indicator series
  histEMASeries = histChart.addLineSeries({
    color: "#58a6ff",
    lineWidth: 1,
    title: "EMA 20",
  });

  histSMA100Series = histChart.addLineSeries({
    color: "#f59e0b",
    lineWidth: 1,
    title: "SMA 100",
  });

  histMA5Series = histChart.addLineSeries({
    color: "#10b981",
    lineWidth: 1,
    title: "SMA 5",
  });

  histRSISeries = histChart.addLineSeries({
    color: "#8b5cf6",
    lineWidth: 1,
    title: "RSI 2",
    priceScaleId: "rsi",
  });

  histADXSeries = histChart.addLineSeries({
    color: "#ef4444",
    lineWidth: 1,
    title: "ADX 14",
    priceScaleId: "adx",
  });

  // Set price scale for RSI and ADX
  histChart.priceScale("rsi").applyOptions({
    scaleMargins: {
      top: 0.7,
      bottom: 0.15,
    },
    visible: false,
  });

  histChart.priceScale("adx").applyOptions({
    scaleMargins: {
      top: 0.85,
      bottom: 0,
    },
    visible: false,
  });

  // Historic Hover Interaction
  histChart.subscribeCrosshairMove((p) => {
    if (!p.point) return;
    const d = p.seriesPrices.get(histSeries);
    if (!d) return;
    const color = d.close >= d.open ? "#089981" : "#f23645";

    const vhO = document.getElementById("vh-o");
    const vhH = document.getElementById("vh-h");
    const vhL = document.getElementById("vh-l");
    const vhC = document.getElementById("vh-c");
    const vhV = document.getElementById("vh-v");
    const vhB = document.getElementById("vh-b");
    const vhHE = document.getElementById("vh-he");
    const vhTA = document.getElementById("vh-ta");

    if (vhO) vhO.innerText = d.open.toFixed(1);
    if (vhH) vhH.innerText = d.high.toFixed(1);
    if (vhL) vhL.innerText = d.low.toFixed(1);
    if (vhC) vhC.innerText = d.close.toFixed(1);

    const fullCandle = (window.FULL_CANDLE_DATA || []).find(
      (c) => c.time === p.time,
    );
    if (vhV)
      vhV.innerText = (
        fullCandle ? fullCandle.volume || 0 : 0
      ).toLocaleString();

    if (vhB) vhB.innerText = Math.abs(d.close - d.open).toFixed(1);
    if (vhHE) vhHE.innerText = (d.high - Math.max(d.open, d.close)).toFixed(1);
    if (vhTA) vhTA.innerText = (Math.min(d.open, d.close) - d.low).toFixed(1);

    // Indicators display
    const indicators = {
      sma5: fullCandle?.sma5 ?? fullCandle?.hourly_sma_5 ?? p.seriesPrices.get(histMA5Series),
      ema20: fullCandle?.ema20 ?? fullCandle?.hourly_ema_20 ?? p.seriesPrices.get(histEMASeries),
      sma50: fullCandle?.sma50 ?? fullCandle?.hourly_sma_50,
      sma100: fullCandle?.sma100 ?? fullCandle?.hourly_sma_100 ?? p.seriesPrices.get(histSMA100Series),
      rsi2: fullCandle?.rsi2 ?? fullCandle?.hourly_rsi_2 ?? p.seriesPrices.get(histRSISeries),
      adx14: fullCandle?.adx14 ?? fullCandle?.hourly_adx_14 ?? p.seriesPrices.get(histADXSeries)
    };

    const vhSMA5 = document.getElementById("vh-sma5");
    const vhEMA20 = document.getElementById("vh-ema20");
    const vhSMA100 = document.getElementById("vh-sma100") || document.getElementById("vh-sma50");
    const vhRSI2 = document.getElementById("vh-rsi2");
    const vhADX14 = document.getElementById("vh-adx14");

    if (vhSMA5) vhSMA5.innerText = indicators.sma5 != null ? indicators.sma5.toFixed(2) : "-";
    if (vhEMA20) vhEMA20.innerText = indicators.ema20 != null ? indicators.ema20.toFixed(2) : "-";
    if (vhSMA100) vhSMA100.innerText = indicators.sma100 != null ? indicators.sma100.toFixed(2) : "-";
    if (vhRSI2) vhRSI2.innerText = indicators.rsi2 != null ? indicators.rsi2.toFixed(2) : "-";
    if (vhADX14) vhADX14.innerText = indicators.adx14 != null ? indicators.adx14.toFixed(2) : "-";

    const hlSMA5 = document.getElementById("hl-sma5");
    const hlEMA20 = document.getElementById("hl-ema20");
    const hlSMA100 = document.getElementById("hl-sma100");
    const hlRSI2 = document.getElementById("hl-rsi2");
    const hlADX14 = document.getElementById("hl-adx14");

    if (hlSMA5) hlSMA5.innerText = indicators.sma5 != null ? indicators.sma5.toFixed(2) : "-";
    if (hlEMA20) hlEMA20.innerText = indicators.ema20 != null ? indicators.ema20.toFixed(2) : "-";
    if (hlSMA100) hlSMA100.innerText = indicators.sma100 != null ? indicators.sma100.toFixed(2) : "-";
    if (hlRSI2) hlRSI2.innerText = indicators.rsi2 != null ? indicators.rsi2.toFixed(2) : "-";
    if (hlADX14) hlADX14.innerText = indicators.adx14 != null ? indicators.adx14.toFixed(2) : "-";

    ["vh-o", "vh-h", "vh-l", "vh-c", "vh-v", "vh-b", "vh-he", "vh-ta"].forEach(
      (id) => {
        const el = document.getElementById(id);
        if (el) el.style.color = color;
      },
    );

    if (p.time) updateCandleTimeDisplay(p.time);
  });
}

function resizeHistoricChart() {
  if (histChart) {
    const container = document.getElementById("hist-chart-container");
    if (container) {
      histChart.applyOptions({
        width: container.clientWidth,
        height: container.clientHeight,
      });
      histChart.timeScale().fitContent();
      if (window.FULL_MARKER_DATA) {
        histSeries.setMarkers(window.FULL_MARKER_DATA);
      }
    }
  }
}

function updateHistoricChart(chartData, markers) {
  if (!histSeries || !histChart) return;
  const candleData = cleanData(window.FULL_CANDLE_DATA);
  const getSeriesData = (key, fallbackFn, period) => {
    if (candleData.length > 0 && (candleData[0][key] !== undefined || candleData[0][`hourly_${key}`] !== undefined)) {
      return candleData.map(d => ({
        time: d.time,
        value: d[key] ?? d[`hourly_${key}`] ?? d[`hourly_${key.replace('sma', 'sma_').replace('ema', 'ema_').replace('rsi', 'rsi_').replace('adx', 'adx_')}`]
      })).filter(v => v.value != null);
    }
    return fallbackFn(candleData, period);
  };

  histSeries.setData(candleData);
  histEMASeries.setData(getSeriesData('ema20', calculateEMA, 20));
  histSMA100Series.setData(getSeriesData('sma100', calculateSMA, 100));
  histMA5Series.setData(getSeriesData('sma5', calculateSMA, 5));
  histRSISeries.setData(getSeriesData('rsi2', calculateRSI, 2));
  histADXSeries.setData(getSeriesData('adx14', calculateADX, 14));

  const mSeen = new Set();
  const cleanMarkers = (markers || [])
    .filter((m) => m && m.time && !isNaN(m.time))
    .filter((m) => {
      if (mSeen.has(m.time)) return false;
      mSeen.add(m.time);
      return true;
    })
    .sort((a, b) => a.time - b.time);

  histSeries.setMarkers(cleanMarkers);
  histChart.timeScale().fitContent();
}

/**
 * Handles manual CSV/Excel file uploads.
 */
function handleFileUpload(event) {
  const file = event.target.files[0];
  if (!file) return;

  showLoader("Uploading & Parsing CSV...");
  isBacktestActive = true;
  console.log("Backtest initiated. Live sync paused.");

  const reader = new FileReader();
  const isExcel = file.name.endsWith(".xlsx") || file.name.endsWith(".xls");

  reader.onload = function (e) {
    const data = e.target.result;
    let historicData = [];

    if (isExcel) {
      const workbook = XLSX.read(data, { type: "array" });
      const sheetName = workbook.SheetNames[0];
      const worksheet = workbook.Sheets[sheetName];
      const json = XLSX.utils.sheet_to_json(worksheet, { header: 1 });

      for (let i = 1; i < json.length; i++) {
        const row = json[i];
        if (row.length < 5) continue;
        let dtValue = row[0];
        let dt;
        if (typeof dtValue === "number") {
          dt = new Date(Math.round((dtValue - 25569) * 86400 * 1000));
        } else {
          dt = new Date(String(dtValue).trim());
        }
        if (isNaN(dt.getTime())) continue;
        const clean = (v) => parseFloat(String(v).replace(/,/g, "").trim());
        historicData.push({
          time: Math.floor(dt.getTime() / 1000),
          open: clean(row[1]),
          high: clean(row[2]),
          low: clean(row[3]),
          close: clean(row[4]),
        });
      }
    } else {
      const decoder = new TextDecoder("utf-8");
      const text = decoder.decode(data);
      const rows = text.split("\n");
      const sep = rows[0].includes(";") ? ";" : (rows[0].includes("\t") ? "\t" : ",");
      const headers = rows[0].trim().split(sep).map(h => h.replace(/"/g, "").trim().toLowerCase());
      const getIdx = (name) => {
        const idx = headers.indexOf(name.toLowerCase());
        return idx !== -1 ? idx : null;
      };

      const idxMap = {
        o: getIdx('open') ?? 1,
        h: getIdx('high') ?? 2,
        l: getIdx('low') ?? 3,
        c: getIdx('close') ?? 4,
        v: getIdx('volume') ?? 5,
        rsi2: getIdx('rsi2') ?? getIdx('hourly_rsi_2'),
        adx14: getIdx('adx14') ?? getIdx('hourly_adx_14'),
        sma5: getIdx('sma5') ?? getIdx('hourly_sma_5'),
        ema20: getIdx('ema20') ?? getIdx('hourly_ema_20'),
        sma50: getIdx('sma50') ?? getIdx('hourly_sma_50'),
        sma100: getIdx('sma100') ?? getIdx('hourly_sma_100'),
        signal: getIdx('signal')
      };

      const parseVal = (v) => parseFloat(String(v).replace(/"/g, "").replace(/,/g, "").trim());

      for (let i = 1; i < rows.length; i++) {
        let line = rows[i].trim();
        if (!line) continue;
        const cols = line.split(sep);
        if (cols.length < 5) continue;

        let dateStr = cols[0].replace(/"/g, "").trim();
        let dt = new Date(dateStr);
        if (isNaN(dt.getTime())) {
          const parts = dateStr.split(/[-/ :]/);
          if (parts.length >= 3) {
            const p0 = parseInt(parts[0]);
            const p1 = parseInt(parts[1]) - 1;
            const p2 = parseInt(parts[2]);
            const h = parseInt(parts[3]) || 0;
            const m = parseInt(parts[4]) || 0;
            const s = parseInt(parts[5]) || 0;
            if (parts[2] && parts[2].length === 4) dt = new Date(Date.UTC(p2, p1, p0, h, m, s));
            else if (parts[0] && parts[0].length === 4) dt = new Date(Date.UTC(p0, p1, p2, h, m, s));
          }
        }
        if (isNaN(dt.getTime())) {
          dt = new Date(dateStr.replace(" ", "T") + "+05:30");
          if (isNaN(dt.getTime())) dt = new Date(dateStr);
        }
        if (isNaN(dt.getTime())) continue;

        const o = parseVal(cols[idxMap.o]);
        const h = parseVal(cols[idxMap.h]);
        const l = parseVal(cols[idxMap.l]);
        const c = parseVal(cols[idxMap.c]);

        if (!isNaN(o) && !isNaN(h) && !isNaN(l) && !isNaN(c)) {
          let signal = "";
          if (idxMap.signal !== null) {
            signal = cols[idxMap.signal]?.replace(/"/g, "").trim() || "";
          } else if (cols.length > 6 && isNaN(parseVal(cols[6]))) {
            signal = cols.slice(6).join(",").replace(/"/g, "").trim();
          }

          historicData.push({
            time: Math.floor(dt.getTime() / 1000),
            open: o,
            high: h,
            low: l,
            close: c,
            volume: idxMap.v !== null ? parseVal(cols[idxMap.v]) : 0,
            signal: signal,
            rsi2: idxMap.rsi2 !== null ? parseVal(cols[idxMap.rsi2]) : undefined,
            adx14: idxMap.adx14 !== null ? parseVal(cols[idxMap.adx14]) : undefined,
            sma5: idxMap.sma5 !== null ? parseVal(cols[idxMap.sma5]) : undefined,
            ema20: idxMap.ema20 !== null ? parseVal(cols[idxMap.ema20]) : undefined,
            sma50: idxMap.sma50 !== null ? parseVal(cols[idxMap.sma50]) : undefined,
            sma100: idxMap.sma100 !== null ? parseVal(cols[idxMap.sma100]) : undefined,
          });
        }
      }
    }

    if (historicData.length > 5) {
      historicData.sort((a, b) => a.time - b.time);
      const seen = new Set();
      historicData = historicData.filter((v) => {
        if (seen.has(v.time)) return false;
        seen.add(v.time);
        return true;
      });
      const table = document.getElementById("hist-table-selector")?.value || "strategies";
      startAsyncBacktest(historicData, table, file.name);
    } else {
      hideLoader();
      alert("Invalid format or too few candles found.");
    }
  };
  if (isExcel) reader.readAsArrayBuffer(file);
  else reader.readAsText(file);
}

/**
 * Filter data from server-side year-wise CSVs.
 */
function executeHistoricFilter() {
  const yFrom = document.getElementById("hist-from-year")?.value;
  const mFrom = document.getElementById("hist-from-month")?.value;
  const yTo = document.getElementById("hist-to-year")?.value;
  const mTo = document.getElementById("hist-to-month")?.value;

  if (!yFrom || !mFrom) {
    alert("Please select both Year and Month.");
    return;
  }

  const yTo_resolved = yTo || yFrom;
  const mTo_resolved = mTo || mFrom;
  const startYear = parseInt(yFrom);
  const endYear = parseInt(yTo_resolved);

  if (endYear < startYear) {
    alert("End year cannot be before start year.");
    return;
  }

  const yearsToFetch = [];
  for (let y = startYear; y <= endYear; y++) yearsToFetch.push(y);

  showLoader(`Loading Historic Data: ${yearsToFetch.join(", ")}`);
  const table = document.getElementById("hist-table-selector")?.value || "strategies";

  const fetchPromises = yearsToFetch.map((year) => {
    let filename = table === "strategies_v2" ? `candlestick_${year}_1hrs.csv` : `candlestick_${year}.csv`;
    return fetch(`../../${filename}`).then((res) => (res.ok ? res.text() : "")).catch(() => "");
  });

  Promise.all(fetchPromises)
    .then((allTexts) => {
      let rawCandles = [];
      const firstLineStr = allTexts[0]?.trim().split("\n")[0] || "";
      const headers = firstLineStr.split(",").map(h => h.replace(/"/g, "").trim().toLowerCase());
      const getIdx = (name) => {
        const idx = headers.indexOf(name.toLowerCase());
        return idx !== -1 ? idx : null;
      };

      const idxMap = {
        o: getIdx('open') ?? 1, h: getIdx('high') ?? 2, l: getIdx('low') ?? 3, c: getIdx('close') ?? 4,
        v: getIdx('volume') ?? 5, rsi2: getIdx('rsi2') ?? getIdx('hourly_rsi_2'),
        adx14: getIdx('adx14') ?? getIdx('hourly_adx_14'), sma5: getIdx('sma5') ?? getIdx('hourly_sma_5'),
        ema20: getIdx('ema20') ?? getIdx('hourly_ema_20'), sma50: getIdx('sma50') ?? getIdx('hourly_sma_50'),
        sma100: getIdx('sma100') ?? getIdx('hourly_sma_100'), signal: getIdx('signal')
      };

      const clean = (v) => parseFloat(String(v).replace(/,/g, "").trim());

      allTexts.forEach((text) => {
        if (!text) return;
        const rows = text.trim().split("\n");
        for (let i = 1; i < rows.length; i++) {
          let line = rows[i].trim();
          if (!line) continue;
          let cols = line.split(",");
          if (cols.length < 5) continue;
          let dt = new Date(cols[0]);
          if (isNaN(dt.getTime())) continue;

          const o = clean(cols[idxMap.o]);
          const h = clean(cols[idxMap.h]);
          const l = clean(cols[idxMap.l]);
          const c = clean(cols[idxMap.c]);
          const v = idxMap.v !== null ? clean(cols[idxMap.v]) : 0;

          if (!isNaN(o) && !isNaN(h) && !isNaN(l) && !isNaN(c)) {
            let signal = "";
            if (idxMap.signal !== null) signal = cols[idxMap.signal]?.replace(/"/g, "").trim() || "";
            else if (cols.length > 6 && isNaN(clean(cols[6]))) signal = cols[6].replace(/"/g, "").trim();

            rawCandles.push({
              time: Math.floor(dt.getTime() / 1000), open: o, high: h, low: l, close: c,
              volume: isNaN(v) ? 0 : v, signal: signal,
              rsi2: idxMap.rsi2 !== null ? clean(cols[idxMap.rsi2]) : undefined,
              adx14: idxMap.adx14 !== null ? clean(cols[idxMap.adx14]) : undefined,
              sma5: idxMap.sma5 !== null ? clean(cols[idxMap.sma5]) : undefined,
              ema20: idxMap.ema20 !== null ? clean(cols[idxMap.ema20]) : undefined,
              sma50: idxMap.sma50 !== null ? clean(cols[idxMap.sma50]) : undefined,
              sma100: idxMap.sma100 !== null ? clean(cols[idxMap.sma100]) : undefined,
            });
          }
        }
      });

      if (rawCandles.length === 0) {
        hideLoader();
        alert("No valid data found.");
        return;
      }

      rawCandles.sort((a, b) => a.time - b.time);
      const startVal = parseInt(yFrom) * 100 + parseInt(mFrom);
      const endVal = parseInt(yTo_resolved) * 100 + parseInt(mTo_resolved);

      const filteredCandles = rawCandles.filter((c) => {
        const dt = new Date(c.time * 1000);
        const val = dt.getFullYear() * 100 + (dt.getMonth() + 1);
        return val >= startVal && val <= endVal;
      });

      if (filteredCandles.length === 0) {
        hideLoader();
        alert("No data found for range.");
        return;
      }

      startAsyncBacktest(filteredCandles, table);
    })
    .catch((err) => {
      hideLoader();
      console.error(err);
      alert("Error loading historic data.");
    });
}

function refreshHistoricUI() {
  const stats = window.CURRENT_STATS || window.STATS || {};
  const tradeHistory = (window.FULL_TRADE_HISTORY || []).filter((t) => t);
  const candleData = cleanData(window.FULL_CANDLE_DATA);
  const markerData = (window.FULL_MARKER_DATA || []).filter((m) => m && m.time);

  const histDisplaySymbol = document.getElementById("hist-display-symbol");
  const histDisplayPnl = document.getElementById("hist-display-pnl");
  const histDisplayTrades = document.getElementById("hist-display-trades");

  if (histDisplaySymbol) histDisplaySymbol.innerText = stats.symbol || "HISTORIC";
  const pnl = stats.pnl || 0;
  if (histDisplayPnl) {
    histDisplayPnl.innerText = (pnl >= 0 ? "+" : "") + "₹" + pnl.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    histDisplayPnl.className = "value " + (pnl >= 0 ? "p-pos" : "p-neg");
  }
  if (histDisplayTrades) histDisplayTrades.innerText = stats.trades || 0;

  if (histSeries) {
    const container = document.getElementById("hist-chart-container");
    if (container && container.clientWidth > 0) {
      histChart.applyOptions({ width: container.clientWidth, height: container.clientHeight });
      histSeries.setData(candleData);
      const mSeen = new Set();
      const cleanMarkers = markerData.filter((m) => {
        const key = `${m.time}_${m.position}_${m.shape}`;
        if (mSeen.has(key)) return false;
        mSeen.add(key);
        return true;
      }).sort((a, b) => a.time - b.time);
      setTimeout(() => { histSeries.setMarkers(cleanMarkers); histChart.timeScale().fitContent(); }, 200);
    }
  }

  if (typeof updateOrdersModal === "function") updateOrdersModal(tradeHistory);
  if (candleData.length > 0) updateCandleTimeDisplay(candleData[candleData.length - 1].time);
}

document.addEventListener("DOMContentLoaded", () => { initHistoricChart(); });

/* ASYNC BACKTEST UTILITIES */
function startAsyncBacktest(candles, table, fileName = "HISTORIC DATA") {
  showLoader("Processing Backtest...");
  fetch(`${BASE_URL}/api/backtest`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ candles, table }),
  })
    .then(res => res.json())
    .then(data => {
      if (data.job_id) {
        console.log("Backtest started (Job ID):", data.job_id);
        pollBacktestStatus(data.job_id, fileName);
      } else { throw new Error(data.error || "Failed to start"); }
    })
    .catch(err => { hideLoader(); alert("Backtest failed: " + err.message); });
}

function pollBacktestStatus(jobId, fileName) {
  const pollInterval = setInterval(() => {
    fetch(`${BASE_URL}/api/backtest/status/${jobId}`)
      .then(res => res.json())
      .then(data => {
        if (data.status === "complete") { clearInterval(pollInterval); handleBacktestResult(data.result, fileName); }
        else if (data.status === "error") { clearInterval(pollInterval); hideLoader(); alert("Backtest error: " + data.error); }
      })
      .catch(err => { clearInterval(pollInterval); hideLoader(); console.error("Poll error:", err); });
  }, 2000);
}

function handleBacktestResult(result, fileName) {
  console.log("Backtest Result Received:", result);
  if (!result) {
    console.error("Backtest result is null or undefined");
    hideLoader();
    alert("Backtest failed: Received empty result from server.");
    return;
  }
  window.FULL_CANDLE_DATA = result.candles || [];
  window.FULL_MARKER_DATA = Array.isArray(result.markers) ? [...result.markers] : [];
  window.FULL_TRADE_HISTORY = Array.isArray(result.trades) ? [...result.trades] : [];
  window.STATS = {
    pnl: result.totalPnL || 0,
    trades: (result.trades || []).length,
    mode: fileName === "HISTORIC DATA" ? "HISTORIC" : "MOCK",
    symbol: fileName
  };
  window.CURRENT_STATS = { ...window.STATS };

  const up = document.getElementById("upload-placeholder"); if (up) up.style.display = "none";
  const res = document.getElementById("historic-results"); if (res) res.style.display = "flex";

  refreshHistoricUI();
  hideLoader();
  isBacktestActive = true;
  if (window.FULL_CANDLE_DATA.length > 0) {
    updateCandleTimeDisplay(window.FULL_CANDLE_DATA[window.FULL_CANDLE_DATA.length - 1].time);
    histChart.timeScale().scrollToPosition(0, false);
  }
  alert(`Python Backtest Complete! Found ${result.trades.length} trades.`);
}
