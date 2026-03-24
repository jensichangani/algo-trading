// Common functions and variables shared across all screens
let isRefreshing = false;
window.BASE_URL = window.location.origin;

// Helper to include shared components without flicker
function includeComponent(
  url,
  targetSelector,
  position = "beforeend",
  isSidebar = false,
) {
  return fetch(url)
    .then((res) => res.text())
    .then((html) => {
      const isCollapsed = localStorage.getItem("sidebarCollapsed") === "true";
      if (isSidebar && isCollapsed) {
        html = html.replace('class="sidebar"', 'class="sidebar collapsed"');
      }

      const target = document.querySelector(targetSelector) || document.body;
      if (position === "beforebegin") {
        target.insertAdjacentHTML("beforebegin", html);
      } else if (position === "beforeend") {
        target.insertAdjacentHTML("beforeend", html);
      } else {
        target.insertAdjacentHTML("afterbegin", html);
      }

      if (isSidebar) {
        setupSidebarLogic();
      }
    });
}

function setupSidebarLogic() {
  const sidebar = document.querySelector(".sidebar");
  if (!sidebar) return;

  const currentPath = window.location.pathname;
  const fileName = currentPath.split("/").pop();

  const navItems = sidebar.querySelectorAll(".nav-item");
  navItems.forEach((item) => {
    if (item.getAttribute("data-page") === fileName) {
      item.classList.add("active");
    }
  });

  const toggleBtn = document.getElementById("sidebar-toggle");
  if (toggleBtn) {
    toggleBtn.addEventListener("click", () => {
      sidebar.classList.toggle("collapsed");
      localStorage.setItem(
        "sidebarCollapsed",
        sidebar.classList.contains("collapsed"),
      );
    });
  }
}

document.addEventListener("DOMContentLoaded", () => {
  // Initialization that doesn't depend on components
  if (typeof updateTimer === "function") {
    updateTimer();
    setInterval(updateTimer, 1000);
  }
  
  // Start Global Sync Polling (Every 5 seconds)
  if (location.protocol !== "file:") {
    setInterval(window.syncDataWithServer, 5000);
  }

  // Initial UI Update for Audio Toggle
  const btn = document.getElementById("audio-toggle-btn");
  if (btn) {
    btn.innerHTML = window.isAudioEnabled ? "🔊 Alerts On" : "🔇 Alerts Off";
    btn.className = "value " + (window.isAudioEnabled ? "p-pos" : "p-neg");
  }
});

// initSidebarActive();

// Global variables
window.isBacktestActive = false;
window.isFetchingData = false;
window.lastSyncTime = 0;

// Helper function to safely set DOM element text
function safeSetText(elementId, text) {
  const element = document.getElementById(elementId);
  if (element) {
    element.innerText = text;
  }
}

// Helper function to safely set DOM element HTML
function safeSetHtml(elementId, html) {
  const element = document.getElementById(elementId);
  if (element) {
    element.innerHTML = html;
  }
}

// Helper function to safely set DOM element className
function safeSetClass(elementId, className) {
  const element = document.getElementById(elementId);
  if (element) {
    element.className = className;
  }
}
let chart = null;
let histChart = null;
let series = null;
let histSeries = null;
let sma5Series = null;
let ema20Series = null;
let sma50Series = null;
let rsiSeries = null;
let adxSeries = null;
let histEMASeries = null;
let histMA50Series = null;
let histMA5Series = null;
let histRSISeries = null;
let histADXSeries = null;

// Data storage
window.FULL_CANDLE_DATA = window.FULL_CANDLE_DATA || [];
window.FULL_MARKER_DATA = window.FULL_MARKER_DATA || [];
window.FULL_TRADE_HISTORY = window.FULL_TRADE_HISTORY || [];
window.STATS = window.STATS || {};
window.CURRENT_STATS = window.CURRENT_STATS || {};
window.lastPlayedSirenTs = 0;
window.isAudioEnabled = localStorage.getItem("isAudioEnabled") === "true";

// Audio playing logic
window.playClientSiren = function() {
  if (!window.isAudioEnabled) return;
  
  console.log("🔊 UI SIREN TRIGGERED: Playing audio on this machine.");
  const banner = document.getElementById("siren-banner");
  if (banner) banner.style.display = "flex";

  const audio = new Audio('../../siren.mp3');
  audio.play().catch(e => console.warn("Audio playback blocked or failed:", e));
  
  // Stop the siren and hide banner after 30 seconds
  setTimeout(() => {
    try {
      if (banner) banner.style.display = "none";
      audio.pause();
      audio.currentTime = 0;
    } catch (e) { console.error("Error stopping audio:", e); }
  }, 30000);
};

window.toggleAudio = function() {
  window.isAudioEnabled = !window.isAudioEnabled;
  localStorage.setItem("isAudioEnabled", window.isAudioEnabled);
  const btn = document.getElementById("audio-toggle-btn");
  if (btn) {
    btn.innerHTML = window.isAudioEnabled ? "🔊 Alerts On" : "🔇 Alerts Off";
    btn.className = "value " + (window.isAudioEnabled ? "p-pos" : "p-neg");
  }
  // Play a short silent sound or the siren once to "unlock" audio on user interaction
  if (window.isAudioEnabled) {
    console.log("🔊 UI Audio Alerts ENABLED. Browser audio context unlocked.");
    const audio = new Audio('../../siren.mp3');
    audio.volume = 0.1; // Low volume for test
    audio.play().then(() => {
        setTimeout(() => { audio.pause(); audio.currentTime = 0; audio.volume = 1.0; }, 500);
    }).catch(e => console.warn("Initial audio unlock failed:", e));
  } else {
    console.log("🔇 UI Audio Alerts DISABLED.");
  }
};

// Centralized Live Data Sync
window.syncDataWithServer = async function() {
  if (window.isBacktestActive || location.protocol === "file:") return;
  
  // Use window.BASE_URL or fallback to relative/default
  const baseUrl = window.BASE_URL || ""; 
  
  try {
    const endpoint = window.DASHBOARD_MODE === "1hr" ? "/api/data_1hr" : "/api/data";
    const res = await fetch(`${baseUrl}${endpoint}`);
    const data = await res.json();
    if (data && data.candles) {
      window.CANDLE_DATA = data.candles;
      window.MARKER_DATA = data.markers;
      window.TRADE_HISTORY = data.trades;
      window.STATS = data.stats;
      
      // Update UI components if they exist
      if (typeof window.initDashboardData === "function") window.initDashboardData();
      if (typeof window.refreshDashboardUI === "function") window.refreshDashboardUI();
      
      // --- CLIENT-SIDE SIRE TICKER ---
      if (data.stats && data.stats.last_siren_ts) {
        const sirenTs = data.stats.last_siren_ts;
        const now = Math.floor(Date.now() / 1000);
        const sirenAge = now - sirenTs;

        if (window.lastPlayedSirenTs === 0) {
          // First sync after page load
          window.lastPlayedSirenTs = sirenTs;
          
          if (sirenAge >= 0 && sirenAge < 30) {
             console.log(`🚨 ACTIVE SIREN DETECTED ON STARTUP (Age: ${sirenAge}s). Playing...`);
             window.playClientSiren();
          } else {
             console.log(`🔊 Siren initialized (Old: ${sirenAge}s ago).`);
          }
        } else if (sirenTs > window.lastPlayedSirenTs) {
          // New siren triggered while page was active!
          console.log(`🚨 NEW SIREN DETECTED! (${sirenTs} > ${window.lastPlayedSirenTs})`);
          window.playClientSiren();
          window.lastPlayedSirenTs = sirenTs;
        }
      }
      
      const syncEl = document.getElementById("last-update");
      if (syncEl) syncEl.innerText = "Last Sync: " + new Date().toLocaleTimeString();
    }
  } catch (e) {
    console.error("Global sync failed:", e);
  }
};

// Utility functions
function toLocalDateTime(ts) {
  const d = new Date(ts * 1000);
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
}

function timeToMins(hhmm) {
  const [h, m] = hhmm.split(":").map(Number);
  return h * 60 + m;
}

function getMinuteOfDay(ts) {
  const d = new Date(ts * 1000);
  return d.getHours() * 60 + d.getMinutes();
}

function updateCandleTimeDisplay(timestamp) {
  if (!timestamp) return;
  const dt = new Date(timestamp * 1000);
  const element = document.getElementById("candle-time-val");
  if (element) {
    element.innerText = dt.toLocaleString("en-GB", {
      day: "numeric",
      month: "short",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
      timeZone: "Asia/Kolkata",
    });
  }
}

let loaderTimerInterval = null;
let loaderStartTime = 0;

function showLoader(text = "Please wait...", totalItems = 0) {
  const loader = document.getElementById("global-loader");
  if (loader) {
    const loaderText = loader.querySelector(".loader-text");
    if (loaderText) loaderText.innerText = text;

    const progress = document.getElementById("loader-progress");
    if (progress) {
      progress.style.display = "block";
      progress.innerText = "0%";
    }

    loader.style.display = "flex";

    // Reset and start timer
    if (loaderTimerInterval) clearInterval(loaderTimerInterval);
    loaderStartTime = Date.now();

    // If we have totalItems, we can estimate time (approx 1000 candles per second)
    const estimatedSecs = totalItems > 0 ? Math.max(2, totalItems / 1000) : 0;

    loaderTimerInterval = setInterval(() => {
      const elapsedMs = Date.now() - loaderStartTime;
      const elapsedSecs = Math.floor(elapsedMs / 1000);

      let msg = `Elapsed: ${elapsedSecs}s`;
      if (estimatedSecs > 0) {
        const remaining = Math.max(1, Math.round(estimatedSecs - elapsedSecs));
        msg += ` | Est. Remaining: ${remaining}s`;

        // Update percentage based on estimate, but cap at 98% until hideLoader
        const percent = Math.min(98, (elapsedSecs / estimatedSecs) * 100);
        updateLoaderProgress(percent);
      }

      if (loaderText) {
        const baseText = text.includes(" (") ? text.split(" (")[0] : text;
        loaderText.innerText = `${baseText} (${msg})`;
      }
    }, 1000);
  }
}

function updateLoaderProgress(percent) {
  const progress = document.getElementById("loader-progress");
  if (progress) {
    progress.style.display = "block";
    progress.innerText = Math.round(percent) + "%";
  }
}

function hideLoader() {
  if (loaderTimerInterval) {
    clearInterval(loaderTimerInterval);
    loaderTimerInterval = null;
  }
  const loader = document.getElementById("global-loader");
  if (loader) {
    loader.style.display = "none";
  }
}

function cleanData(items) {
  const seen = new Set();
  return (items || [])
    .filter(
      (i) =>
        i &&
        i.time &&
        !isNaN(i.time) &&
        (i.open == null || (!isNaN(i.open) && isFinite(i.open))),
    )
    .filter((i) => {
      if (seen.has(i.time)) return false;
      seen.add(i.time);
      return true;
    })
    .sort((a, b) => a.time - b.time);
}

// Screen switching function
function switchScreen(screenId, el) {
  // Toggle Nav Items
  document
    .querySelectorAll(".nav-item")
    .forEach((item) => item.classList.remove("active"));
  el.classList.add("active");

  // Toggle Screens
  document
    .querySelectorAll(".screen")
    .forEach((screen) => screen.classList.remove("active"));
  document.getElementById("screen-" + screenId).classList.add("active");

  if (screenId === "strategy") {
    if (typeof loadStrategies === "function") {
      loadStrategies();
    }
  }

  // Resize Chart if switching to dashboard or historic
  if (screenId === "dashboard") {
    setTimeout(() => {
      if (chart && typeof resizeDashboardChart === "function") {
        resizeDashboardChart();
      }
      // RESUME LIVE SYNC WHEN RETURNING TO DASHBOARD
      if (isBacktestActive && typeof syncDataWithServer === "function") {
        isBacktestActive = false;
        console.log("Returned to Dashboard. Resuming Live Sync...");
        syncDataWithServer();
      }
    }, 0);
  } else if (screenId === "historic") {
    setTimeout(() => {
      if (histChart && typeof resizeHistoricChart === "function") {
        resizeHistoricChart();
      }
    }, 0);
  }

  // AUTO-HIDE ORDERS MODAL ON OTHER PAGES
  if (screenId !== "historic" && typeof closeTradeModal === "function") {
    closeTradeModal();
  }
}

// Authentication functions
async function checkAuthStatus() {
  try {
    const res = await fetch(`${BASE_URL}/api/auth-status`);
    const data = await res.json();
    console.log("Auth Status Check:", data);
    const overlay = document.getElementById("auth-overlay");
    const loginBtn = document.getElementById("login-btn");

    if (data.needs_auth) {
      if (overlay) overlay.style.display = "flex";
      if (loginBtn)
        loginBtn.onclick = () => window.open(data.login_url, "_blank");
    } else {
      if (overlay) overlay.style.display = "none";
    }
  } catch (e) {
    console.error("Auth status check failed:", e);
  }
}

async function submitAuthCode() {
  const codeInput = document.getElementById("auth-code-input");
  if (!codeInput || !codeInput.value) return alert("Please enter the code");

  try {
    const res = await fetch(`${BASE_URL}/api/submit-auth`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ code: codeInput.value }),
    });
    const data = await res.json();
    if (data.status === "received") {
      alert("Authentication code submitted! Starting bot...");
      checkAuthStatus();
    } else {
      alert("Error: " + (data.error || "Submission failed"));
    }
  } catch (e) {
    alert("Submission failed. Check console.");
  }
}

// Configuration loading
async function loadConfig() {
  if (location.protocol === "file:") {
    console.log("File protocol detected. Using fallback BASE_URL.");
    return;
  }

  try {
    const res = await fetch("/config/config.json");
    const config = await res.json();
    if (config.base_url) BASE_URL = config.base_url.replace(/\/$/, "");
  } catch (e) {
    console.warn("Config load failed, using fallback:", BASE_URL);
  }
}

// Initialize common functionality
async function initCommon() {
  await loadConfig();

  // Check auth status every 60 seconds for session timeout handling
  if (location.protocol !== "file:") {
    checkAuthStatus();
    setInterval(checkAuthStatus, 60000);
  }
}

// Market timer
function updateTimer() {
  // Calculate IST (UTC+5:30)
  const now = new Date();
  const utc = now.getTime() + now.getTimezoneOffset() * 60000;
  const ist = new Date(utc + 3600000 * 5.5);

  const hours = ist.getHours();
  const minutes = ist.getMinutes();
  const seconds = ist.getSeconds();

  const currentTimeInMins = hours * 60 + minutes;
  const marketOpen = 9 * 60 + 15;
  const marketClose = 15 * 60 + 30;

  const timerEl = document.getElementById("candle-timer");
  if (!timerEl) return;

  if (currentTimeInMins < marketOpen) {
    timerEl.innerText = "Opens @ 09:15";
    timerEl.style.color = "var(--dim)";
    return;
  }

  if (currentTimeInMins >= marketClose) {
    timerEl.innerText = "MARKET CLOSED";
    timerEl.style.color = "var(--bear)";
    return;
  }

  if (isBacktestActive) {
    timerEl.innerText = "ANALYSIS MODE";
    timerEl.style.color = "var(--dim)";
    return;
  }

  timerEl.style.color = "var(--accent)";
  const minutesToNextCandle = 5 - (minutes % 5);
  let remMinutes = minutesToNextCandle - 1;
  let remSeconds = 59 - seconds;

  const displayMin = String(remMinutes).padStart(2, "0");
  const displaySec = String(remSeconds).padStart(2, "0");
  timerEl.innerText = `${displayMin}:${displaySec}`;

  // Robust Interval-Based Sync Tracking
  const currentIntervalIdx = Math.floor(ist.getTime() / (5 * 60 * 1000));

  // Initialize on first run
  if (window.lastSyncInterval === undefined) {
    window.lastSyncInterval = currentIntervalIdx;
  }

  // Detect Boundary Transition
  const is1HrMode = window.DASHBOARD_MODE === "1hr";
  if (currentIntervalIdx > window.lastSyncInterval && !isRefreshing && !is1HrMode) {
    isRefreshing = true;
    window.lastSyncInterval = currentIntervalIdx;

    console.log("Candle boundary transitioning... Syncing synchronized data.");

    // Small delay (2.5s) to ensure the backend has processed and written the candle close
    setTimeout(() => {
      if (typeof syncDataWithServer === "function") {
        syncDataWithServer(false); // Full sync on boundary
      }
      setTimeout(() => {
        isRefreshing = false;
      }, 3000);
    }, 2500);
  }
}

// Initialize on load
window.addEventListener("DOMContentLoaded", initCommon);

// Indicator Calculations
function calculateSMA(data, period) {
  const sma = [];
  if (!data || data.length === 0) return sma;

  for (let i = 0; i < data.length; i++) {
    if (i < period - 1) {
      sma.push({ time: data[i].time, value: null });
      continue;
    }
    let sum = 0;
    for (let j = 0; j < period; j++) {
      sum += data[i - j].close;
    }
    sma.push({ time: data[i].time, value: sum / period });
  }
  return sma;
}

function calculateEMA(data, period) {
  const ema = [];
  if (!data || data.length === 0) return ema;

  const k = 2 / (period + 1);
  let prevEma = null;

  for (let i = 0; i < data.length; i++) {
    if (i === 0) {
      prevEma = data[i].close;
      ema.push({ time: data[i].time, value: prevEma });
    } else {
      const val = data[i].close * k + prevEma * (1 - k);
      ema.push({ time: data[i].time, value: val });
      prevEma = val;
    }
  }
  return ema;
}

function calculateRSI(data, period) {
  const rsi = [];
  if (!data || data.length === 0) return rsi;

  let gains = 0;
  let losses = 0;

  for (let i = 1; i < data.length; i++) {
    const change = data[i].close - data[i - 1].close;
    if (i <= period) {
      if (change > 0) gains += change;
      else losses -= change;

      if (i === period) {
        const avgGain = gains / period;
        const avgLoss = losses / period;
        const rs = avgLoss === 0 ? 100 : avgGain / avgLoss;
        rsi.push({ time: data[i].time, value: 100 - 100 / (1 + rs) });
        gains = avgGain;
        losses = avgLoss;
      } else {
        rsi.push({ time: data[i].time, value: null });
      }
    } else {
      const gain = change > 0 ? change : 0;
      const loss = change < 0 ? -change : 0;
      gains = (gains * (period - 1) + gain) / period;
      losses = (losses * (period - 1) + loss) / period;
      const rs = losses === 0 ? 100 : gains / losses;
      rsi.push({ time: data[i].time, value: 100 - 100 / (1 + rs) });
    }
  }
  // Add padding for the first bar
  if (data.length > 0) rsi.unshift({ time: data[0].time, value: null });
  while (rsi.length < data.length) {
    rsi.unshift({ time: data[data.length - 1 - rsi.length].time, value: null });
  }
  return rsi;
}

function calculateADX(data, period) {
  const adx = [];
  if (!data || data.length < period * 2) {
    if (data)
      data.forEach((d) => adx.push({ time: d.time, value: null }));
    return adx;
  }

  const tr = [], dmPos = [], dmNeg = [];
  for (let i = 1; i < data.length; i++) {
    const h = data[i].high, l = data[i].low, pc = data[i - 1].close;
    const ph = data[i - 1].high, pl = data[i - 1].low;

    tr.push(Math.max(h - l, Math.abs(h - pc), Math.abs(l - pc)));

    const diffH = h - ph;
    const diffL = pl - l;

    dmPos.push(diffH > diffL && diffH > 0 ? diffH : 0);
    dmNeg.push(diffL > diffH && diffL > 0 ? diffL : 0);
  }

  let str = 0, sdmPos = 0, sdmNeg = 0;
  for (let i = 0; i < period; i++) {
    str += tr[i];
    sdmPos += dmPos[i];
    sdmNeg += dmNeg[i];
  }

  const dx = [];
  for (let i = period; i < data.length; i++) {
    const diPos = (sdmPos / str) * 100;
    const diNeg = (sdmNeg / str) * 100;
    const diSum = diPos + diNeg;
    dx.push(diSum === 0 ? 0 : (Math.abs(diPos - diNeg) / diSum) * 100);

    if (i < data.length - 1) {
      str = str - str / period + tr[i];
      sdmPos = sdmPos - sdmPos / period + dmPos[i];
      sdmNeg = sdmNeg - sdmNeg / period + dmNeg[i];
    }
  }

  let adxVal = 0;
  for (let i = 0; i < period; i++) adxVal += dx[i];
  adxVal /= period;

  // Padding for initial values
  for (let i = 0; i < period * 2 - 1; i++) adx.push({ time: data[i].time, value: null });
  adx.push({ time: data[period * 2 - 1].time, value: adxVal });

  for (let i = 1; i < dx.length - period + 1; i++) {
    adxVal = (adxVal * (period - 1) + dx[i + period - 1]) / period;
    adx.push({ time: data[i + period * 2 - 1].time, value: adxVal });
  }

  return adx;
}
