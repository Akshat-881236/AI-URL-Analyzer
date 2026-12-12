/**
 * AI URL Analyzer - Enterprise Frontend Controller
 * Strict XSS-safe DOM rendering, responsive gauge animations, and export utilities.
 */

document.addEventListener("DOMContentLoaded", () => {
  // Mount hidden section templates dynamically so initial HTML stays clean and readable
  ["loaderAndErrorTemplate", "resultsDashboardTemplate", "modalsTemplate"].forEach((tplId) => {
    const tpl = document.getElementById(tplId);
    if (tpl && tpl.content) {
      tpl.replaceWith(tpl.content.cloneNode(true));
    }
  });

  // State
  let currentAuditData = null;
  let activeChecklistFilter = "all";
  let loadingInterval = null;

  // DOM Elements
  const form = document.getElementById("analyzeForm");
  const urlInput = document.getElementById("urlInput");
  const btnSubmit = document.getElementById("btnSubmit");
  const btnScrollAudit = document.getElementById("btnScrollAudit");
  const presetBtns = document.querySelectorAll(".preset-btn");

  const loaderSection = document.getElementById("analysisLoader");
  const loaderStatusText = document.getElementById("loaderStatusText");
  const progressBarFill = document.getElementById("progressBarFill");

  const errorCard = document.getElementById("errorCard");
  const errorTitle = document.getElementById("errorTitle");
  const errorMessage = document.getElementById("errorMessage");
  const btnDismissError = document.getElementById("btnDismissError");

  const resultsDashboard = document.getElementById("resultsDashboard");
  const btnExportJson = document.getElementById("btnExportJson");
  const btnPrintReport = document.getElementById("btnPrintReport");
  const btnExportZip = document.getElementById("btnExportZip");
  const btnDownloadSourceZip = document.getElementById("btnDownloadSourceZip");
  const btnNavHistory = document.getElementById("btnNavHistory");
  const btnOpenHistory = document.getElementById("btnOpenHistory");
  const btnCloseHistory = document.getElementById("btnCloseHistory");
  const btnClearAllHistory = document.getElementById("btnClearAllHistory");
  const historyModal = document.getElementById("historyModal");
  const historyListContainer = document.getElementById("historyListContainer");
  const btnTriggerLiveAudit = document.getElementById("btnTriggerLiveAudit");
  const liveSnapshotScrubber = document.getElementById("liveSnapshotScrubber");
  const btnPlayPauseScrubber = document.getElementById("btnPlayPauseScrubber");
  const btnStepBack = document.getElementById("btnStepBack");
  const btnStepForward = document.getElementById("btnStepForward");
  const toastNotification = document.getElementById("toastNotification");
  const toastMessage = document.getElementById("toastMessage");

  // ==========================================================================
  // Client-Side IndexedDB Persistent Audit Store
  // Retains records across browser sessions without requiring SQLite/PostgreSQL
  // ==========================================================================
  const AuditHistoryDB = {
    DB_NAME: "AIUrlAnalyzerDB",
    DB_VERSION: 1,
    STORE_NAME: "audit_records",

    open() {
      return new Promise((resolve, reject) => {
        if (!window.indexedDB) {
          return resolve(null);
        }
        const req = indexedDB.open(this.DB_NAME, this.DB_VERSION);
        req.onupgradeneeded = (e) => {
          const db = e.target.result;
          if (!db.objectStoreNames.contains(this.STORE_NAME)) {
            const store = db.createObjectStore(this.STORE_NAME, { keyPath: "id" });
            store.createIndex("timestamp", "timestamp", { unique: false });
            store.createIndex("url", "url", { unique: false });
            store.createIndex("session_slug", "session_slug", { unique: false });
          }
        };
        req.onsuccess = () => resolve(req.result);
        req.onerror = () => resolve(null);
      });
    },

    async saveAudit(auditData, ownerUid = null) {
      try {
        const db = await this.open();
        if (!db) return null;
        const tx = db.transaction(this.STORE_NAME, "readwrite");
        const store = tx.objectStore(this.STORE_NAME);

        const sessionSlug = auditData.routing?.session_slug || auditData.session_id || `audit_${Date.now()}`;
        const finalUrl = auditData.summary?.final_url || "";
        const resolvedOwner = String(ownerUid || getActiveOwnerUid());
        const record = {
          id: sessionSlug,
          session_slug: sessionSlug,
          owner_uid: resolvedOwner,
          url: finalUrl,
          slug: auditData.routing?.slug || "",
          timestamp: Date.now(),
          created_at: new Date().toLocaleString(),
          overall_score: auditData.summary?.overall_score || 0,
          overall_rating: auditData.summary?.overall_rating || "Fair",
          data: auditData
        };
        store.put(record);
        return new Promise((resolve) => {
          tx.oncomplete = () => resolve(record);
          tx.onerror = () => resolve(null);
        });
      } catch (e) {
        console.warn("IndexedDB save warning:", e);
        return null;
      }
    },

    async upsertRecord(record, ownerUid = null) {
      try {
        const db = await this.open();
        if (!db || !record || !record.id) return false;
        const scopedRecord = {
          ...record,
          owner_uid: String(record.owner_uid || ownerUid || getActiveOwnerUid())
        };
        const tx = db.transaction(this.STORE_NAME, "readwrite");
        tx.objectStore(this.STORE_NAME).put(scopedRecord);
        return new Promise((resolve) => {
          tx.oncomplete = () => resolve(true);
          tx.onerror = () => resolve(false);
        });
      } catch (e) {
        return false;
      }
    },

    async getAllAudits() {
      try {
        const db = await this.open();
        if (!db) return [];
        const tx = db.transaction(this.STORE_NAME, "readonly");
        const store = tx.objectStore(this.STORE_NAME);
        const req = store.getAll();
        return new Promise((resolve) => {
          req.onsuccess = () => {
            const results = req.result || [];
            results.sort((a, b) => (b.timestamp || 0) - (a.timestamp || 0));
            resolve(results);
          };
          req.onerror = () => resolve([]);
        });
      } catch (e) {
        return [];
      }
    },

    async getScopedAudits(ownerUid = null) {
      const targetOwner = String(ownerUid || getActiveOwnerUid());
      const all = await this.getAllAudits();
      return all.filter((r) => String(r.owner_uid || "guest") === targetOwner);
    },

    async getAuditForOwner(sessionSlug, ownerUid = null) {
      try {
        const targetOwner = String(ownerUid || getActiveOwnerUid());
        const db = await this.open();
        if (!db) return null;
        const tx = db.transaction(this.STORE_NAME, "readonly");
        const store = tx.objectStore(this.STORE_NAME);
        const req = store.get(sessionSlug);
        return new Promise((resolve) => {
          req.onsuccess = () => {
            const rec = req.result;
            if (!rec) return resolve(null);
            if (String(rec.owner_uid || "guest") !== targetOwner) return resolve(null);
            return resolve(rec.data || null);
          };
          req.onerror = () => resolve(null);
        });
      } catch (e) {
        return null;
      }
    },

    async getAudit(sessionSlug) {
      return this.getAuditForOwner(sessionSlug, getActiveOwnerUid());
    },

    async deleteAuditsByOwner(ownerUid) {
      try {
        const targetOwner = String(ownerUid || "");
        if (!targetOwner) return false;
        const all = await this.getAllAudits();
        const toDelete = all.filter((r) => String(r.owner_uid || "guest") === targetOwner);
        if (toDelete.length === 0) return true;
        const db = await this.open();
        if (!db) return false;
        const tx = db.transaction(this.STORE_NAME, "readwrite");
        const store = tx.objectStore(this.STORE_NAME);
        toDelete.forEach((r) => {
          if (r.id || r.session_slug) store.delete(r.id || r.session_slug);
        });
        return new Promise((resolve) => {
          tx.oncomplete = () => resolve(true);
          tx.onerror = () => resolve(false);
        });
      } catch (e) {
        return false;
      }
    },

    async deleteAudit(sessionSlug) {
      try {
        const db = await this.open();
        if (!db || !sessionSlug) return false;
        const tx = db.transaction(this.STORE_NAME, "readwrite");
        tx.objectStore(this.STORE_NAME).delete(sessionSlug);
        return new Promise((resolve) => {
          tx.oncomplete = () => resolve(true);
          tx.onerror = () => resolve(false);
        });
      } catch (e) {
        return false;
      }
    },

    async clearAll() {
      try {
        const db = await this.open();
        if (!db) return false;
        const tx = db.transaction(this.STORE_NAME, "readwrite");
        tx.objectStore(this.STORE_NAME).clear();
        return new Promise((resolve) => {
          tx.oncomplete = () => resolve(true);
          tx.onerror = () => resolve(false);
        });
      } catch (e) {
        return false;
      }
    }
  };

  // ==========================================================================
  // Media-Responsive Custom Modal System (Alerts, Confirms, Prompts)
  // Replaces all native alert/confirm/prompt calls
  // ==========================================================================
  const CustomModal = {
    _bringToFront(modal) {
      if (modal.parentNode && modal.parentNode.lastElementChild !== modal) {
        modal.parentNode.appendChild(modal);
      }
      modal.style.zIndex = "3000";
      modal.classList.remove("hidden");
    },

    alert(title, message, callback) {
      const modal = document.getElementById("appSystemModal");
      if (!modal) return window.alert(message);

      document.getElementById("sysModalTitle").textContent = title || "Notice";
      document.getElementById("sysModalMessage").textContent = message;
      document.getElementById("sysModalPromptWrap").classList.add("hidden");
      document.getElementById("btnSysModalCancel").classList.add("hidden");

      const confirmBtn = document.getElementById("btnSysModalConfirm");
      confirmBtn.textContent = "OK";

      const close = () => {
        modal.classList.add("hidden");
        if (callback) callback();
      };

      confirmBtn.onclick = close;
      document.getElementById("btnSysModalClose").onclick = close;
      this._bringToFront(modal);
      confirmBtn.focus();
    },

    confirm(title, message) {
      return new Promise((resolve) => {
        const modal = document.getElementById("appSystemModal");
        if (!modal) return resolve(window.confirm(message));

        document.getElementById("sysModalTitle").textContent = title || "Confirmation";
        document.getElementById("sysModalMessage").textContent = message;
        document.getElementById("sysModalPromptWrap").classList.add("hidden");
        document.getElementById("btnSysModalCancel").classList.remove("hidden");

        const confirmBtn = document.getElementById("btnSysModalConfirm");
        confirmBtn.textContent = "Confirm";

        const handleConfirm = () => {
          modal.classList.add("hidden");
          resolve(true);
        };

        const handleCancel = () => {
          modal.classList.add("hidden");
          resolve(false);
        };

        confirmBtn.onclick = handleConfirm;
        document.getElementById("btnSysModalCancel").onclick = handleCancel;
        document.getElementById("btnSysModalClose").onclick = handleCancel;
        this._bringToFront(modal);
        confirmBtn.focus();
      });
    },

    prompt(title, message, defaultValue = "") {
      return new Promise((resolve) => {
        const modal = document.getElementById("appSystemModal");
        if (!modal) return resolve(window.prompt(message, defaultValue));

        document.getElementById("sysModalTitle").textContent = title || "Input Required";
        document.getElementById("sysModalMessage").textContent = message;
        const promptWrap = document.getElementById("sysModalPromptWrap");
        const input = document.getElementById("sysModalInput");
        promptWrap.classList.remove("hidden");
        input.value = defaultValue;

        document.getElementById("btnSysModalCancel").classList.remove("hidden");
        const confirmBtn = document.getElementById("btnSysModalConfirm");
        confirmBtn.textContent = "Submit";

        const handleConfirm = () => {
          modal.classList.add("hidden");
          resolve(input.value);
        };

        const handleCancel = () => {
          modal.classList.add("hidden");
          resolve(null);
        };

        confirmBtn.onclick = handleConfirm;
        document.getElementById("btnSysModalCancel").onclick = handleCancel;
        document.getElementById("btnSysModalClose").onclick = handleCancel;
        this._bringToFront(modal);
        input.focus();
      });
    }
  };

  // Expose CustomModal to window for global safety
  window.CustomModal = CustomModal;

  // ==========================================================================
  // External Link Interstitial Interceptor with Privacy & Terms Extraction
  // ==========================================================================
  const BYPASS_DOMAINS = [
    "akshat-881236.github.io",
    "akshat-145609.github.io",
    "dpgnotes.web.app",
    "visitor-management-system-ilux.onrender.com",
    "codagenda.akshatpsd2005.workers.dev",
    "ai-advance-url-analyzer.vercel.app",
    window.location.hostname,
    "localhost",
    "127.0.0.1"
  ];

  function shouldBypassModal(urlObj, anchorEl) {
    if (anchorEl.getAttribute("bypass-modal") === "true") return true;
    if (urlObj.origin === window.location.origin) return true;
    const hostname = urlObj.hostname.toLowerCase();
    return BYPASS_DOMAINS.some((d) => hostname === d || hostname.endsWith("." + d));
  }

  document.addEventListener("click", (e) => {
    const anchor = e.target.closest("a");
    if (!anchor) return;
    const href = anchor.getAttribute("href");
    if (!href || href.startsWith("#") || href.startsWith("javascript:")) return;

    let targetUrl;
    try {
      targetUrl = new URL(href, window.location.href);
    } catch (err) {
      return;
    }

    if (shouldBypassModal(targetUrl, anchor)) {
      return; // Direct navigation allowed
    }

    // Intercept third-party external navigation
    e.preventDefault();
    openExternalLinkModal(targetUrl.href, targetUrl.hostname);
  });

  function openExternalLinkModal(destUrl, destHostname) {
    const modal = document.getElementById("externalLinkModal");
    if (!modal) {
      window.open(destUrl, "_blank", "noopener,noreferrer");
      return;
    }

    document.getElementById("extModalDomain").textContent = destHostname;
    document.getElementById("extModalFullUrl").textContent = destUrl;

    // Inferred privacy policy and terms links
    const privacyUrl = `https://${destHostname}/privacy`;
    const termsUrl = `https://${destHostname}/terms`;

    const privLink = document.getElementById("extModalPrivacyLink");
    privLink.href = privacyUrl;
    privLink.setAttribute("bypass-modal", "true");

    const termsLink = document.getElementById("extModalTermsLink");
    termsLink.href = termsUrl;
    termsLink.setAttribute("bypass-modal", "true");

    const proceedBtn = document.getElementById("btnExtModalProceed");
    const cancelBtn = document.getElementById("btnExtModalCancel");
    const closeBtn = document.getElementById("btnExtModalClose");

    const close = () => modal.classList.add("hidden");

    proceedBtn.onclick = () => {
      close();
      window.open(destUrl, "_blank", "noopener,noreferrer");
    };

    cancelBtn.onclick = close;
    closeBtn.onclick = close;

    modal.classList.remove("hidden");
  }

  // Live Snapshot Scrubber State
  let liveSnapshots = [];
  let currentSnapIndex = 0;
  let isPlaying = false;
  let playbackTimer = null;

  // Multi-step loading messages
  const pipelineSteps = [
    { text: "Connecting and verifying website reachability...", progress: "20%", node: "stepDns" },
    { text: "Crawling page structure and checking redirects...", progress: "45%", node: "stepFetch" },
    { text: "Extracting on-page metadata, headings and content...", progress: "70%", node: "stepParse" },
    { text: "Generating prioritized optimization plan...", progress: "88%", node: "stepAi" },
    { text: "Finalizing scorecard and performance report...", progress: "98%", node: "stepReport" }
  ];

  // Initialize Event Listeners
  // Engine Mode Selection Toggle
  const modeStandardLabel = document.getElementById("modeStandardLabel");
  const modeDeepLabel = document.getElementById("modeDeepLabel");

  if (modeStandardLabel && modeDeepLabel) {
    modeStandardLabel.addEventListener("click", () => {
      modeStandardLabel.classList.add("active");
      modeDeepLabel.classList.remove("active");
      const radio = modeStandardLabel.querySelector("input");
      if (radio) radio.checked = true;
    });
    modeDeepLabel.addEventListener("click", () => {
      modeDeepLabel.classList.add("active");
      modeStandardLabel.classList.remove("active");
      const radio = modeDeepLabel.querySelector("input");
      if (radio) radio.checked = true;
    });
  }

  form.addEventListener("submit", (e) => {
    e.preventDefault();
    const url = urlInput.value.trim();
    if (url) runAudit(url);
  });

  presetBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      const url = btn.getAttribute("data-url");
      if (url) {
        urlInput.value = url;
        runAudit(url);
      }
    });
  });

  btnScrollAudit.addEventListener("click", () => {
    if (activeRedirectTimer) {
      clearInterval(activeRedirectTimer);
      activeRedirectTimer = null;
    }
    const noticeBanner = document.getElementById("invalidKeyBanner");
    if (noticeBanner) noticeBanner.remove();
    const hero = document.getElementById("auditInputSection");
    if (hero) hero.style.display = "";
    if (historyModal) historyModal.classList.add("hidden");
    const dpgModal = document.getElementById("dpgAuthModal");
    if (dpgModal) dpgModal.classList.add("hidden");
    const planModal = document.getElementById("planUpgradeModal");
    if (planModal) planModal.classList.add("hidden");
    errorCard.classList.add("hidden");
    resultsDashboard.classList.add("hidden");
    loaderSection.classList.add("hidden");
    if (urlInput) urlInput.value = "";
    if (window.location.pathname !== "/") {
      window.history.pushState({}, "", "/");
      document.title = "AI URL Analyzer | Free Website SEO Audit & Optimization Tool";
    }
    window.scrollTo({ top: 0, behavior: "smooth" });
    setTimeout(() => { if (urlInput) urlInput.focus(); }, 180);
  });

  btnDismissError.addEventListener("click", () => {
    errorCard.classList.add("hidden");
    urlInput.focus();
  });

  btnExportJson.addEventListener("click", exportAuditAsJson);
  btnPrintReport.addEventListener("click", () => window.print());
  if (btnExportZip) btnExportZip.addEventListener("click", exportSourceBundleAsZip);
  if (btnDownloadSourceZip) btnDownloadSourceZip.addEventListener("click", exportSourceBundleAsZip);

  function closeHistoryModal() {
    if (historyModal) historyModal.classList.add("hidden");
    if (window.location.pathname === "/history") {
      window.history.pushState({}, "", "/");
      document.title = "AI URL Analyzer | Free Website SEO Audit & Optimization Tool";
    }
  }

  // History Modal Listeners
  if (btnNavHistory) {
    btnNavHistory.addEventListener("click", () => openHistoryModal(false));
  }
  if (btnOpenHistory) {
    btnOpenHistory.addEventListener("click", () => openHistoryModal(false));
  }
  if (btnCloseHistory) {
    btnCloseHistory.addEventListener("click", closeHistoryModal);
  }
  if (historyModal) {
    historyModal.addEventListener("click", (e) => {
      if (e.target === historyModal) closeHistoryModal();
    });
  }

  // Live Snapshot Scrubber Listeners
  if (btnTriggerLiveAudit) {
    btnTriggerLiveAudit.addEventListener("click", runLiveAuditSession);
  }
  if (liveSnapshotScrubber) {
    liveSnapshotScrubber.addEventListener("input", (e) => {
      seekSnapshot(parseInt(e.target.value, 10));
    });
  }
  if (btnPlayPauseScrubber) {
    btnPlayPauseScrubber.addEventListener("click", togglePlayback);
  }
  if (btnStepBack) {
    btnStepBack.addEventListener("click", () => {
      pausePlayback();
      seekSnapshot(Math.max(0, currentSnapIndex - 1));
    });
  }
  if (btnStepForward) {
    btnStepForward.addEventListener("click", () => {
      pausePlayback();
      seekSnapshot(Math.min(liveSnapshots.length - 1, currentSnapIndex + 1));
    });
  }

  // Copy Buttons Delegation
  document.addEventListener("click", (e) => {
    const copyBtn = e.target.closest(".btn-copy");
    if (!copyBtn) return;
    const targetId = copyBtn.getAttribute("data-target");
    const targetEl = document.getElementById(targetId);
    if (targetEl) {
      navigator.clipboard.writeText(targetEl.textContent.trim()).then(() => {
        showToast("Copied to clipboard!");
      }).catch(() => {
        showToast("Failed to copy");
      });
    }
  });

  // Checklist Filter Delegation
  const filterBtns = document.querySelectorAll(".filter-btn");
  filterBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      filterBtns.forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      activeChecklistFilter = btn.getAttribute("data-filter") || "all";
      renderChecklist(currentAuditData ? currentAuditData.checks : []);
    });
  });

  let terminalTimeouts = [];

  // ==========================================================================
  // DPGNotes Auth, Cloud History Sync, Plan Upgrades & Freemium Quota Manager
  // ==========================================================================
  const DPG_TOKEN_KEY = "aiua_dpg_token";
  const DPG_USER_KEY = "aiua_dpg_user";
  const DPG_QUOTA_KEY = "aiua_dpg_quota_v1";
  const GUEST_QUOTA_KEY = "aiua_guest_quota_v1";
  const CONSUMED_ACTIONS_KEY = "aiua_consumed_actions_v1";

  let dpgConfigCache = {
    dpgnotes_web_base: "https://dpgnotes.web.app",
    anh_dashboard_url: "https://anh-dashboard-881238.web.app",
    manual_payment: { phone: "9953854901", upi_id: "9953854901@ybl", coins_per_inr: 800 }
  };
  const PLAN_LIMITS_MAP = {
    free: { quickPerMonth: 3, deepPerMonth: 1, livePerMonth: 5, livePerDay: 1 },
    go: { quickPerDay: 5, deepPerDay: 3, livePerDay: 1 },
    pro: { quickPerDay: 15, deepPerDay: 8, livePerDay: 5 },
    plus: { quickPerDay: 25, deepPerDay: 14, livePerDay: 10 }
  };

  let dpgSessionToken = localStorage.getItem(DPG_TOKEN_KEY) || "";
  let dpgUserProfile = (() => {
    try { return JSON.parse(localStorage.getItem(DPG_USER_KEY) || "null"); } catch (_) { return null; }
  })();
  let dpgQuotaState = (() => {
    if (!dpgSessionToken) return null;
    try {
      const cached = JSON.parse(localStorage.getItem(DPG_QUOTA_KEY) || "null");
      if (!cached || !cached.plan) return null;
      const ist = new Date(Date.now() + 5.5 * 60 * 60 * 1000).toISOString();
      const todayKey = ist.slice(0, 10);
      if (cached.dayKey && cached.dayKey !== todayKey) return null;
      return cached;
    } catch (_) { return null; }
  })();
  let guestQuotaState = null;
  let currentAuditOwnerUid = "";

  function getActiveOwnerUid() {
    return (dpgSessionToken && dpgUserProfile?.uid) ? String(dpgUserProfile.uid) : "guest";
  }

  function resetActiveReportViewIfScopedOut(allowedOwnerUid) {
    if (!currentAuditData) return;
    if (currentAuditOwnerUid && currentAuditOwnerUid !== allowedOwnerUid) {
      currentAuditData = null;
      currentAuditOwnerUid = "";
      liveStreamRunId += 1;
      if (livePollTimer) {
        clearInterval(livePollTimer);
        livePollTimer = null;
      }
      if (resultsDashboard) resultsDashboard.classList.add("hidden");
      if (window.location.pathname.startsWith("/reports/")) {
        window.history.replaceState({}, "", "/");
      }
    }
  }

  function getIstDateKeys() {
    const ist = new Date(Date.now() + 5.5 * 60 * 60 * 1000).toISOString();
    return { dayKey: ist.slice(0, 10), monthKey: ist.slice(0, 7) };
  }

  function isActionConsumedLocally(actionId) {
    if (!actionId) return false;
    try {
      const list = JSON.parse(sessionStorage.getItem(CONSUMED_ACTIONS_KEY) || "[]");
      return Array.isArray(list) && list.includes(actionId);
    } catch (_) { return false; }
  }

  function markActionConsumedLocally(actionId) {
    if (!actionId) return;
    try {
      const list = JSON.parse(sessionStorage.getItem(CONSUMED_ACTIONS_KEY) || "[]");
      if (Array.isArray(list) && !list.includes(actionId)) {
        list.push(actionId);
        sessionStorage.setItem(CONSUMED_ACTIONS_KEY, JSON.stringify(list.slice(-150)));
      }
    } catch (_) {}
  }

  function getGuestUsageRecord() {
    const { dayKey, monthKey } = getIstDateKeys();
    try {
      const raw = JSON.parse(localStorage.getItem(GUEST_QUOTA_KEY) || "{}");
      return {
        quickMonth: Number((raw.monthly && raw.monthly[monthKey]?.quick) || 0),
        deepMonth: Number((raw.monthly && raw.monthly[monthKey]?.deep) || 0),
        liveMonth: Number((raw.monthly && raw.monthly[monthKey]?.live) || 0),
        liveToday: Number((raw.daily && raw.daily[dayKey]?.live) || 0),
        dayKey,
        monthKey,
        raw
      };
    } catch (_) {
      return { quickMonth: 0, deepMonth: 0, liveMonth: 0, liveToday: 0, dayKey, monthKey, raw: {} };
    }
  }

  function recordGuestUsage(kind) {
    if (dpgSessionToken) return;
    const state = getGuestUsageRecord();
    const raw = state.raw || {};
    raw.monthly = raw.monthly || {};
    raw.daily = raw.daily || {};
    raw.monthly[state.monthKey] = raw.monthly[state.monthKey] || { quick: 0, deep: 0, live: 0 };
    raw.daily[state.dayKey] = raw.daily[state.dayKey] || { quick: 0, deep: 0, live: 0 };
    raw.monthly[state.monthKey][kind] = Number(raw.monthly[state.monthKey][kind] || 0) + 1;
    raw.daily[state.dayKey][kind] = Number(raw.daily[state.dayKey][kind] || 0) + 1;
    try { localStorage.setItem(GUEST_QUOTA_KEY, JSON.stringify(raw)); } catch (_) {}
  }

  function syncGuestQuotaFromServer(serverQuota) {
    if (!serverQuota || typeof serverQuota !== "object") return;
    guestQuotaState = serverQuota;
    const u = serverQuota.used || {};
    const { dayKey, monthKey } = getIstDateKeys();
    const state = getGuestUsageRecord();
    const raw = state.raw || {};
    raw.monthly = raw.monthly || {};
    raw.daily = raw.daily || {};
    raw.monthly[monthKey] = {
      quick: Number(u.quickMonth ?? 0),
      deep: Number(u.deepMonth ?? 0),
      live: Number(u.liveMonth ?? 0)
    };
    raw.daily[dayKey] = {
      quick: Number(u.quickToday ?? 0),
      deep: Number(u.deepToday ?? 0),
      live: Number(u.liveToday ?? 0)
    };
    try { localStorage.setItem(GUEST_QUOTA_KEY, JSON.stringify(raw)); } catch (_) {}
  }

  function applyQuotaResponse(quotaObj) {
    if (!quotaObj || typeof quotaObj !== "object") return;
    if (dpgSessionToken) {
      dpgQuotaState = quotaObj;
      try { localStorage.setItem(DPG_QUOTA_KEY, JSON.stringify(quotaObj)); } catch (_) {}
    } else {
      syncGuestQuotaFromServer(quotaObj);
    }
  }

  function getCurrentQuotaDisplay() {
    if (dpgSessionToken && dpgQuotaState && dpgQuotaState.plan) {
      const p = dpgQuotaState.plan || {};
      const pId = String(p.id || "free").toLowerCase();
      const baseLim = PLAN_LIMITS_MAP[pId] || PLAN_LIMITS_MAP.free;
      return {
        ...dpgQuotaState,
        limits: { ...baseLim, ...(dpgQuotaState.limits || {}) }
      };
    }
    if (!dpgSessionToken && guestQuotaState && guestQuotaState.plan) {
      return {
        ...guestQuotaState,
        limits: { ...PLAN_LIMITS_MAP.free, ...(guestQuotaState.limits || {}) }
      };
    }
    const g = getGuestUsageRecord();
    const qRem = Math.max(0, 3 - g.quickMonth);
    const dRem = Math.max(0, 1 - g.deepMonth);
    const lDayRem = Math.max(0, 1 - g.liveToday);
    const lMoRem = Math.max(0, 5 - g.liveMonth);
    return {
      plan: { id: "free", name: "Freemium", active: false },
      used: {
        quickToday: g.quickMonth,
        deepToday: g.deepMonth,
        liveToday: g.liveToday,
        quickMonth: g.quickMonth,
        deepMonth: g.deepMonth,
        liveMonth: g.liveMonth
      },
      limits: { ...PLAN_LIMITS_MAP.free },
      remaining: { quick: qRem, deep: dRem, live: Math.min(lDayRem, lMoRem), liveToday: lDayRem, liveMonth: lMoRem }
    };
  }

  /**
   * Dedicated Per-Audit / Per-Live-Scan Quota Exceeded Modal
   */
  function openQuotaExceededModal(quotaKind = "quick", overrideQuota = null, reasonText = "") {
    const modal = document.getElementById("quotaExceededModal");
    if (!modal) {
      openPlanUpgradeModal();
      return;
    }
    const q = overrideQuota || getCurrentQuotaDisplay();
    const plan = q.plan || { id: "free", name: "Freemium", active: false };
    const planId = String(plan.id || "free").toLowerCase();
    const rem = q.remaining || {};
    const used = q.used || {};
    const lim = { ...(PLAN_LIMITS_MAP[planId] || PLAN_LIMITS_MAP.free), ...(q.limits || {}) };
    const isPaid = Boolean(plan.active);

    const qLimVal = isPaid ? Number(lim.quickPerDay || 5) : Number(lim.quickPerMonth || 3);
    const dLimVal = isPaid ? Number(lim.deepPerDay || 3) : Number(lim.deepPerMonth || 1);
    const lLimVal = isPaid ? Number(lim.livePerDay || 1) : Number(lim.livePerDay || 1);
    const lMoLimVal = Number(lim.livePerMonth || 5);

    const qUsedVal = isPaid ? Number(used.quickToday ?? 0) : Number(used.quickMonth ?? 0);
    const dUsedVal = isPaid ? Number(used.deepToday ?? 0) : Number(used.deepMonth ?? 0);
    const lUsedVal = Number(used.liveToday ?? 0);
    const lMoUsedVal = Number(used.liveMonth ?? 0);

    const qLeftVal = Number(rem.quick ?? Math.max(0, qLimVal - qUsedVal));
    const dLeftVal = Number(rem.deep ?? Math.max(0, dLimVal - dUsedVal));
    const lDayLeftVal = Number(rem.liveToday ?? Math.max(0, lLimVal - lUsedVal));
    const lMoLeftVal = Number(rem.liveMonth ?? Math.max(0, lMoLimVal - lMoUsedVal));
    const lLeftVal = isPaid ? Number(rem.live ?? lDayLeftVal) : Number(rem.live ?? Math.min(lDayLeftVal, lMoLeftVal));

    const kindMeta = {
      quick: {
        badge: "Standard Quick Check",
        title: "Quick Audit Quota Exceeded",
        defaultMsg: isPaid
          ? `You have used ${qUsedVal}/${qLimVal} Quick Checks allowed today on your ${plan.name} (${qLeftVal} left today).`
          : `You have used ${qUsedVal}/${qLimVal} Free Quick Checks included this month on Freemium (${qLeftVal} left).`
      },
      deep: {
        badge: "Deep Agentic Crawl",
        title: "Full Site Review Quota Exceeded",
        defaultMsg: isPaid
          ? `You have used ${dUsedVal}/${dLimVal} Full Site Reviews allowed today on your ${plan.name} (${dLeftVal} left today).`
          : `You have used ${dUsedVal}/${dLimVal} Free Full Site Review included this month on Freemium (${dLeftVal} left).`
      },
      live: {
        badge: "Live Page Preview (75s)",
        title: "Live Preview Quota Exceeded",
        defaultMsg: isPaid
          ? `You have used ${lUsedVal}/${lLimVal} Live Page Previews allowed today on your ${plan.name} (${lLeftVal} left today).`
          : (lDayLeftVal <= 0
              ? `You have used ${lUsedVal}/${lLimVal} Free Live Preview allowed today on Freemium (${lMoUsedVal}/${lMoLimVal} used this month, ${lMoLeftVal} left this month).`
              : `You have used all ${lMoUsedVal}/${lMoLimVal} Free Live Previews allowed this month on Freemium (0 left this month).`)
      }
    }[quotaKind] || {
      badge: "Audit Quota",
      title: "Quota Limit Reached",
      defaultMsg: "Your plan limit for this operation has been reached."
    };

    const setTxt = (id, v) => { const el = document.getElementById(id); if (el) el.textContent = v; };
    setTxt("qeModalTitleText", kindMeta.title);
    setTxt("qeKindBadge", kindMeta.badge);
    setTxt("qeActivePlanBadge", dpgSessionToken ? `${plan.name}${isPaid && plan.daysRemaining ? ` (${plan.daysRemaining}d left)` : ""}` : "Guest Freemium");
    setTxt("qeReasonText", reasonText || kindMeta.defaultMsg);
    setTxt("qeResetNote", isPaid
      ? "Daily allowance resets automatically at 12:00 AM IST."
      : (quotaKind === "live" && lDayLeftVal <= 0 && lMoLeftVal > 0
          ? `Daily Live Preview cap resets at 12:00 AM IST (${lMoLeftVal}/${lMoLimVal} monthly previews still remaining).`
          : "Monthly Freemium allowances reset on the 1st of next month IST."));

    const upgradeHintByPlan = {
      free: {
        title: "Need higher limits right now?",
        sub: "Upgrade to Go (\u20B999: 5 Quick, 3 Full, 1 Live/day), Pro (\u20B9199: 15 Quick, 8 Full, 5 Live/day), or Plus (\u20B9399: 25 Quick, 14 Full, 10 Live/day) for 30 days using DPGCoins or manual UPI.",
        btn: "View Plans & Upgrade"
      },
      go: {
        title: "Need more daily audits than Go Plan?",
        sub: "Upgrade to Pro (\u20B9199: 15 Quick, 8 Full, 5 Live/day) or Plus (\u20B9399: 25 Quick, 14 Full, 10 Live/day) for 30 days using DPGCoins or manual UPI.",
        btn: "Upgrade to Pro / Plus"
      },
      pro: {
        title: "Need even higher daily limits?",
        sub: "Upgrade to Plus Plan (\u20B9399: 25 Quick Checks, 14 Full Reviews, 10 Live Previews/day) for 30 days using DPGCoins or manual UPI.",
        btn: "Upgrade to Plus"
      },
      plus: {
        title: "You are on the Plus Plan (Maximum Tier)",
        sub: "Plus Plan provides 25 Quick Checks, 14 Full Site Reviews, and 10 Live Previews per day. Your daily allowances reset automatically at 12:00 AM IST.",
        btn: "View Plan Details"
      }
    };
    const hintMeta = (isPaid ? upgradeHintByPlan[planId] : upgradeHintByPlan.free) || upgradeHintByPlan.free;
    setTxt("qeHintTitle", hintMeta.title);
    setTxt("qeHintSub", hintMeta.sub);
    setTxt("btnQeUpgradePlan", hintMeta.btn);

    const grid = document.getElementById("qeUsageGrid");
    if (grid) {
      grid.innerHTML = `
        <div class="qe-usage-tile ${quotaKind === "quick" || qLeftVal <= 0 ? "exhausted" : ""}">
          <span class="qe-tile-k">Quick Checks</span>
          <span class="qe-tile-v">${qUsedVal} / ${qLimVal}</span>
          <span class="qe-tile-sub">${isPaid ? "Today" : "This month"} &bull; ${qLeftVal} left</span>
        </div>
        <div class="qe-usage-tile ${quotaKind === "deep" || dLeftVal <= 0 ? "exhausted" : ""}">
          <span class="qe-tile-k">Full Site Reviews</span>
          <span class="qe-tile-v">${dUsedVal} / ${dLimVal}</span>
          <span class="qe-tile-sub">${isPaid ? "Today" : "This month"} &bull; ${dLeftVal} left</span>
        </div>
        <div class="qe-usage-tile ${quotaKind === "live" || lLeftVal <= 0 ? "exhausted" : ""}">
          <span class="qe-tile-k">Live Previews</span>
          <span class="qe-tile-v">${lUsedVal} / ${lLimVal} today</span>
          <span class="qe-tile-sub">${isPaid ? `${lLeftVal} left today` : `${lMoUsedVal} / ${lMoLimVal} this month (${lMoLeftVal} left)`}</span>
        </div>
      `;
    }

    const signBtn = document.getElementById("btnQeSignIn");
    if (signBtn) {
      if (dpgSessionToken) signBtn.classList.add("hidden");
      else signBtn.classList.remove("hidden");
    }

    modal.classList.remove("hidden");
  }

  function updateQuotaAndAuthUI() {
    const q = getCurrentQuotaDisplay();
    const plan = q.plan || { id: "free", name: "Freemium", active: false };
    const planId = String(plan.id || "free").toLowerCase();
    const rem = q.remaining || {};
    const used = q.used || {};
    const lim = { ...(PLAN_LIMITS_MAP[planId] || PLAN_LIMITS_MAP.free), ...(q.limits || {}) };
    const quotaText = document.getElementById("quotaSummaryText");
    const navPlanLabel = document.getElementById("navPlanLabel");
    const navAuthLabel = document.getElementById("navAuthLabel");
    const planCurTitle = document.getElementById("planCurrentTitle");
    const planCurSub = document.getElementById("planCurrentSub");
    const planCoinsPill = document.getElementById("planCoinsPill");

    if (plan.active) {
      const qLim = Number(lim.quickPerDay || 5);
      const dLim = Number(lim.deepPerDay || 3);
      const lLim = Number(lim.livePerDay || 1);
      const qUsed = Number(used.quickToday ?? Math.max(0, qLim - (rem.quick ?? qLim)));
      const dUsed = Number(used.deepToday ?? Math.max(0, dLim - (rem.deep ?? dLim)));
      const lUsed = Number(used.liveToday ?? Math.max(0, lLim - (rem.live ?? lLim)));
      const qLeft = Number(rem.quick ?? Math.max(0, qLim - qUsed));
      const dLeft = Number(rem.deep ?? Math.max(0, dLim - dUsed));
      const lLeft = Number(rem.live ?? Math.max(0, lLim - lUsed));
      const msg = `${plan.name} Used: ${qUsed}/${qLim} Quick (${qLeft} left) \u2022 ${dUsed}/${dLim} Full (${dLeft} left) \u2022 ${lUsed}/${lLim} Live today (${lLeft} left) \u2022 ${plan.daysRemaining || 30}d validity`;
      if (quotaText) quotaText.textContent = msg;
      if (navPlanLabel) navPlanLabel.textContent = plan.name.replace(" Plan", "");
      if (planCurTitle) planCurTitle.textContent = `${plan.name} \u2022 Active`;
      if (planCurSub) planCurSub.textContent = msg;
    } else {
      const qUsed = Number(used.quickMonth ?? Math.max(0, 3 - (rem.quick ?? 3)));
      const dUsed = Number(used.deepMonth ?? Math.max(0, 1 - (rem.deep ?? 1)));
      const lMoUsed = Number(used.liveMonth ?? Math.max(0, 5 - (rem.liveMonth ?? 5)));
      const lDayUsed = Number(used.liveToday ?? Math.max(0, 1 - (rem.liveToday ?? 1)));
      const qLeft = Number(rem.quick ?? Math.max(0, 3 - qUsed));
      const dLeft = Number(rem.deep ?? Math.max(0, 1 - dUsed));
      const lMoLeft = Number(rem.liveMonth ?? Math.max(0, 5 - lMoUsed));
      const lDayLeft = Number(rem.liveToday ?? Math.max(0, 1 - lDayUsed));
      const msg = `Freemium Used: ${qUsed}/3 Quick (${qLeft} left) \u2022 ${dUsed}/1 Full (${dLeft} left) \u2022 ${lMoUsed}/5 Live/mo, ${lDayUsed}/1 today (${Math.min(lDayLeft, lMoLeft)} today left)`;
      if (quotaText) quotaText.textContent = msg;
      if (navPlanLabel) navPlanLabel.textContent = "Plans";
      if (planCurTitle) planCurTitle.textContent = dpgSessionToken ? "Freemium Plan (Signed In)" : "Freemium Plan";
      if (planCurSub) planCurSub.textContent = msg;
    }

    // Highlight currently active plan card inside Audit Quotas & 30-Day Plans modal
    document.querySelectorAll("[data-plan-card]").forEach((card) => {
      const cId = card.getAttribute("data-plan-card");
      const isCurrent = Boolean(plan.active && cId === planId);
      card.classList.toggle("is-current-plan", isCurrent);
      const pill = card.querySelector("[data-plan-active]");
      if (pill) pill.classList.toggle("hidden", !isCurrent);
    });

    const navCoinsPill = document.getElementById("navDpgCoinsPill");
    const navCoinsVal = document.getElementById("navDpgCoinsVal");
    const accountStrip = document.getElementById("dpgAccountStrip");

    if (dpgSessionToken && dpgUserProfile) {
      const formattedCoins = Number(dpgUserProfile.dpgCoins || 0).toLocaleString();
      const firstName = dpgUserProfile.name ? dpgUserProfile.name.split(" ")[0] : "Account";
      const initials = (dpgUserProfile.name || dpgUserProfile.email || "DP")
        .split(/\s+/)
        .filter(Boolean)
        .slice(0, 2)
        .map((s) => s[0].toUpperCase())
        .join("") || "DP";

      if (navAuthLabel) navAuthLabel.textContent = firstName;
      if (navCoinsPill) navCoinsPill.classList.remove("hidden");
      if (navCoinsVal) navCoinsVal.textContent = formattedCoins;
      if (planCoinsPill) planCoinsPill.textContent = `${formattedCoins} DPGCoins`;

      if (accountStrip) {
        accountStrip.classList.remove("hidden");
        const initEl = document.getElementById("dpgStripInitials");
        const sNameEl = document.getElementById("dpgStripName");
        const sEmailEl = document.getElementById("dpgStripEmail");
        const sCoinsEl = document.getElementById("dpgStripCoins");
        if (initEl) initEl.textContent = initials;
        if (sNameEl) sNameEl.textContent = dpgUserProfile.name || "Contributor";
        if (sEmailEl) sEmailEl.textContent = dpgUserProfile.studentId ? `${dpgUserProfile.email} \u2022 ${dpgUserProfile.studentId}` : (dpgUserProfile.email || "");
        if (sCoinsEl) sCoinsEl.textContent = formattedCoins;
      }

      document.getElementById("dpgLoggedOutView")?.classList.add("hidden");
      document.getElementById("dpgLoggedInView")?.classList.remove("hidden");
      const nameEl = document.getElementById("dpgProfileName");
      const emailEl = document.getElementById("dpgProfileEmail");
      const coinsEl = document.getElementById("dpgProfileCoins");
      const tierEl = document.getElementById("dpgProfileTierBadge");
      if (nameEl) nameEl.textContent = dpgUserProfile.name || "DPGNotes Contributor";
      if (emailEl) emailEl.textContent = dpgUserProfile.email || "";
      if (coinsEl) coinsEl.textContent = formattedCoins;
      if (tierEl) tierEl.textContent = plan.name || "Freemium";
    } else {
      if (navAuthLabel) navAuthLabel.textContent = "Sign In";
      if (navCoinsPill) navCoinsPill.classList.add("hidden");
      if (accountStrip) accountStrip.classList.add("hidden");
      if (planCoinsPill) planCoinsPill.textContent = "Sign in to use DPGCoins";
      document.getElementById("dpgLoggedOutView")?.classList.remove("hidden");
      document.getElementById("dpgLoggedInView")?.classList.add("hidden");
    }
  }

  async function dpgProxyFetch(subpath, options = {}) {
    const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
    if (dpgSessionToken) headers.Authorization = `Bearer ${dpgSessionToken}`;
    const res = await fetch(`/api/dpgnotes/proxy/${subpath.replace(/^\/+/, "")}`, {
      cache: "no-store",
      credentials: "same-origin",
      ...options,
      headers
    });
    const data = await res.json().catch(() => ({}));
    return { ok: res.ok, status: res.status, data };
  }

  async function migrateLocalAuditsToCloud() {
    if (!dpgSessionToken || !dpgUserProfile?.uid) return;
    try {
      const uid = String(dpgUserProfile.uid);
      const localList = await AuditHistoryDB.getScopedAudits(uid);
      if (Array.isArray(localList) && localList.length > 0) {
        const mapped = localList.map((s) => ({
          id: s.id || s.session_slug,
          session_slug: s.session_slug || s.id,
          owner_uid: uid,
          action_id: s.data?.routing?.action_id || "",
          token_id: s.data?.routing?.token_id || "",
          url: s.url || s.final_url || "",
          slug: s.slug || s.data?.routing?.slug || "",
          title: s.data?.metadata?.title || s.url || "",
          score: Number(s.overall_score || 0),
          overall_score: Number(s.overall_score || 0),
          grade: s.overall_rating || "Fair",
          overall_rating: s.overall_rating || "Fair",
          audit_mode: s.data?.crawl_mode || (s.data?.site_architecture ? "deep" : "standard"),
          created_at: s.created_at || new Date(Number(s.timestamp || Date.now())).toLocaleString(),
          rawJson: JSON.stringify(s),
          timestamp: Number(s.timestamp || Date.now())
        }));
        await dpgProxyFetch("api/url-analyzer/audits/sync", {
          method: "POST",
          body: JSON.stringify({ audits: mapped })
        });
      }
    } catch (e) {
      console.warn("Migration sync note:", e);
    }
  }

  async function refreshDpgAccountAndSync() {
    try {
      const cfgRes = await fetch("/api/dpgnotes/config", { cache: "no-store", credentials: "same-origin" });
      if (cfgRes.ok) {
        dpgConfigCache = await cfgRes.json();
        if (dpgConfigCache.guest_quota) {
          syncGuestQuotaFromServer(dpgConfigCache.guest_quota);
        }
      }
    } catch (_) {}

    if (dpgSessionToken) {
      const { ok, status, data } = await dpgProxyFetch("api/url-analyzer/account", { method: "GET" });
      if (ok && data.success) {
        dpgUserProfile = data.user;
        dpgQuotaState = data.quota;
        localStorage.setItem(DPG_USER_KEY, JSON.stringify(dpgUserProfile));
        try { if (dpgQuotaState) localStorage.setItem(DPG_QUOTA_KEY, JSON.stringify(dpgQuotaState)); } catch (_) {}
      } else if (status === 401) {
        const expiredUid = dpgUserProfile?.uid ? String(dpgUserProfile.uid) : "";
        dpgSessionToken = "";
        dpgUserProfile = null;
        dpgQuotaState = null;
        localStorage.removeItem(DPG_TOKEN_KEY);
        localStorage.removeItem(DPG_USER_KEY);
        localStorage.removeItem(DPG_QUOTA_KEY);
        if (expiredUid) await AuditHistoryDB.deleteAuditsByOwner(expiredUid);
        resetActiveReportViewIfScopedOut("guest");
      }
    }
    updateQuotaAndAuthUI();
    await syncHistoryButtonVisibility();
  }

  async function completeDpgLoginSuccess(data) {
    const prevUid = dpgUserProfile?.uid ? String(dpgUserProfile.uid) : "";
    const nextUid = data.user?.uid ? String(data.user.uid) : "";
    if (prevUid && prevUid !== nextUid) {
      await AuditHistoryDB.deleteAuditsByOwner(prevUid);
    }
    dpgSessionToken = data.token;
    dpgUserProfile = data.user;
    dpgQuotaState = data.quota || null;
    localStorage.setItem(DPG_TOKEN_KEY, dpgSessionToken);
    localStorage.setItem(DPG_USER_KEY, JSON.stringify(dpgUserProfile));
    try { if (dpgQuotaState) localStorage.setItem(DPG_QUOTA_KEY, JSON.stringify(dpgQuotaState)); } catch (_) {}
    resetActiveReportViewIfScopedOut(getActiveOwnerUid());
    await migrateLocalAuditsToCloud();
    await refreshDpgAccountAndSync();
    document.getElementById("dpgAuthModal")?.classList.add("hidden");
    showToast(data.accountCreated ? "DPGNotes account verified & linked!" : "Signed in with DPGNotes!");
  }

  // Modal Triggers & DPGNotes Event Bindings
  const btnDpgAuth = document.getElementById("btnDpgAuth");
  const btnQuotaPlan = document.getElementById("btnQuotaPlan");
  const btnHeroUpgrade = document.getElementById("btnHeroUpgrade");
  const dpgAuthModal = document.getElementById("dpgAuthModal");
  const planUpgradeModal = document.getElementById("planUpgradeModal");

  const openDpgAuthModal = () => { resetUa2faView(); updateQuotaAndAuthUI(); dpgAuthModal?.classList.remove("hidden"); };
  const openPlanUpgradeModal = () => { updateQuotaAndAuthUI(); refreshDpgAccountAndSync(); planUpgradeModal?.classList.remove("hidden"); };

  btnDpgAuth?.addEventListener("click", openDpgAuthModal);
  btnQuotaPlan?.addEventListener("click", openPlanUpgradeModal);
  btnHeroUpgrade?.addEventListener("click", openPlanUpgradeModal);
  document.getElementById("navDpgCoinsPill")?.addEventListener("click", openPlanUpgradeModal);
  document.getElementById("btnStripUpgrade")?.addEventListener("click", openPlanUpgradeModal);
  document.getElementById("dpgStripCoinsBadge")?.addEventListener("click", openPlanUpgradeModal);
  document.getElementById("btnOpenUpgradeFromAccount")?.addEventListener("click", () => {
    dpgAuthModal?.classList.add("hidden");
    openPlanUpgradeModal();
  });
  document.getElementById("btnCloseDpgAuth")?.addEventListener("click", () => { resetUa2faView(); dpgAuthModal?.classList.add("hidden"); });
  document.getElementById("btnClosePlanModal")?.addEventListener("click", () => planUpgradeModal?.classList.add("hidden"));
  document.getElementById("btnCloseQuotaExceeded")?.addEventListener("click", () => document.getElementById("quotaExceededModal")?.classList.add("hidden"));
  document.getElementById("btnQeDismiss")?.addEventListener("click", () => document.getElementById("quotaExceededModal")?.classList.add("hidden"));
  document.getElementById("btnQeUpgradePlan")?.addEventListener("click", () => {
    document.getElementById("quotaExceededModal")?.classList.add("hidden");
    openPlanUpgradeModal();
  });
  document.getElementById("btnQeSignIn")?.addEventListener("click", () => {
    document.getElementById("quotaExceededModal")?.classList.add("hidden");
    openDpgAuthModal();
  });

  // SSO Popup Login
  document.getElementById("btnDpgSsoPopup")?.addEventListener("click", () => {
    const webBase = dpgConfigCache.dpgnotes_web_base || "https://dpgnotes.web.app";
    const ssoUrl = `${webBase}/auth-layer.html?sso_app=ai-url-analyzer&sso_origin=${encodeURIComponent(window.location.origin)}&v=${Date.now()}`;
    const popup = window.open(ssoUrl, "dpgnotes_sso", "width=520,height=680,menubar=no,toolbar=no");
    if (!popup) {
      CustomModal.alert("Popup Blocked", "Please allow popups for this site to sign in with DPGNotes, or enter your DPGNotes email and password directly.");
    }
  });

  window.addEventListener("message", async (event) => {
    if (!event.data || event.data.type !== "DPGNOTES_SSO_TOKEN" || !event.data.idToken) return;
    const { ok, data } = await dpgProxyFetch("api/url-analyzer/auth/sso-exchange", {
      method: "POST",
      body: JSON.stringify({
        idToken: event.data.idToken,
        refreshToken: event.data.refreshToken || "",
        ssoHint: {
          uid: event.data.uid || "",
          email: event.data.email || "",
          name: event.data.name || "",
          studentId: event.data.studentId || "",
          dpgCoins: event.data.dpgCoins ?? 0,
          refreshToken: event.data.refreshToken || ""
        }
      })
    });
    if (ok && data.success) {
      await completeDpgLoginSuccess(data);
    } else {
      CustomModal.alert("Sign-In Failed", data.error || "Could not verify DPGNotes sign-in token.");
    }
  });

  // Direct DPGNotes Email/ID + Password Sign-In (with DPGNotes 2FA + ANH Dashboard 2FA Site)
  let pendingUa2faState = null;
  let pendingUa2faTimer = null;

  function resetUa2faView() {
    if (pendingUa2faTimer) {
      clearInterval(pendingUa2faTimer);
      pendingUa2faTimer = null;
    }
    pendingUa2faState = null;
    document.getElementById("dpgLogin2faForm")?.classList.add("hidden");
    document.getElementById("dpgLoginForm")?.classList.remove("hidden");
    const otpEl = document.getElementById("dpg2faOtpInput");
    if (otpEl) otpEl.value = "";
    const stEl = document.getElementById("dpg2faStatus");
    if (stEl) { stEl.classList.add("hidden"); stEl.textContent = ""; }
  }

  document.getElementById("btnBackToDpgLoginFrom2fa")?.addEventListener("click", resetUa2faView);

  document.getElementById("dpgLoginForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const errEl = document.getElementById("dpgLoginError");
    const submitBtn = document.getElementById("btnDpgLoginSubmit");
    const identifier = document.getElementById("dpgLoginIdentifier")?.value.trim();
    const password = document.getElementById("dpgLoginPassword")?.value || "";
    if (errEl) errEl.classList.add("hidden");
    if (submitBtn) submitBtn.disabled = true;
    try {
      const { ok, data } = await dpgProxyFetch("api/url-analyzer/auth/login", {
        method: "POST",
        body: JSON.stringify({ identifier, password })
      });
      if (!ok || !data.success) {
        if (errEl) {
          errEl.textContent = data.error || "Invalid DPGNotes credentials.";
          errEl.classList.remove("hidden");
        }
        return;
      }
      if (data.requires2fa) {
        const allowOtp = data.emailOtpEnabled !== false;
        const allowAnh2fa = data.anh2faEnabled !== false && Boolean(data.challengeId && data.challengeSecret);
        pendingUa2faState = {
          twoFactorToken: data.twoFactorToken,
          uid: data.uid,
          email: data.email,
          challengeId: data.challengeId || "",
          challengeSecret: data.challengeSecret || "",
          emailOtpEnabled: allowOtp,
          anh2faEnabled: allowAnh2fa
        };
        document.getElementById("dpgLoginForm")?.classList.add("hidden");
        document.getElementById("dpgLogin2faForm")?.classList.remove("hidden");
        const otpSec = document.getElementById("uaEmailOtpSection");
        if (otpSec) otpSec.classList.toggle("hidden", !allowOtp);
        const otpInp = document.getElementById("dpg2faOtpInput");
        if (otpInp) otpInp.required = allowOtp;
        const divEl = document.getElementById("ua2faDivider");
        if (divEl) divEl.classList.toggle("hidden", !(allowOtp && allowAnh2fa));
        const anhBtn = document.getElementById("btnUaAnh2faVerify");
        if (anhBtn) anhBtn.classList.toggle("hidden", !allowAnh2fa);
        const noteEl = document.getElementById("dpg2faNoteText");
        if (noteEl) {
          const safeEmail = String(data.email || "your DPGNotes account").replace(/</g, "&lt;");
          if (allowOtp && allowAnh2fa) {
            noteEl.innerHTML = `Two-Factor Verification required for <strong id="dpg2faEmailLabel">${safeEmail}</strong>. Enter the 6-digit DPGNotes OTP (triggered from AI URL Analyzer) or verify via ANH Dashboard.`;
          } else if (allowOtp) {
            noteEl.innerHTML = `Email OTP 2FA enabled for <strong id="dpg2faEmailLabel">${safeEmail}</strong>. Enter the 6-digit DPGNotes code triggered from AI URL Analyzer.`;
          } else {
            noteEl.innerHTML = `ANH Dashboard 2FA enabled for <strong id="dpg2faEmailLabel">${safeEmail}</strong>. Click below to approve this AI URL Analyzer sign-in on ANH Dashboard.`;
          }
        } else {
          const emLbl = document.getElementById("dpg2faEmailLabel");
          if (emLbl) emLbl.textContent = data.email || "your DPGNotes account";
        }
        const stEl = document.getElementById("dpg2faStatus");
        if (stEl) {
          stEl.className = "auth-error-msg success";
          stEl.textContent = data.message || "Complete Two-Factor Verification below to sign in.";
          stEl.classList.remove("hidden");
        }
        return;
      }
      await completeDpgLoginSuccess(data);
    } finally {
      if (submitBtn) submitBtn.disabled = false;
    }
  });

  document.getElementById("dpgLogin2faForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!pendingUa2faState) return;
    const otp = document.getElementById("dpg2faOtpInput")?.value.trim() || "";
    const stEl = document.getElementById("dpg2faStatus");
    const btn = document.getElementById("btnDpg2faVerifySubmit");
    if (!otp || otp.length !== 6) {
      if (stEl) {
        stEl.className = "auth-error-msg";
        stEl.textContent = "Please enter the 6-digit verification code.";
        stEl.classList.remove("hidden");
      }
      return;
    }
    if (btn) btn.disabled = true;
    try {
      const { ok, data } = await dpgProxyFetch("api/url-analyzer/auth/verify-2fa", {
        method: "POST",
        body: JSON.stringify({
          twoFactorToken: pendingUa2faState.twoFactorToken,
          otp,
          mode: "otp"
        })
      });
      if (!ok || !data.success) {
        if (stEl) {
          stEl.className = "auth-error-msg";
          stEl.textContent = data.error || "Invalid or expired OTP.";
          stEl.classList.remove("hidden");
        }
        return;
      }
      resetUa2faView();
      await completeDpgLoginSuccess(data);
    } finally {
      if (btn) btn.disabled = false;
    }
  });

  document.getElementById("btnDpg2faResend")?.addEventListener("click", async () => {
    if (!pendingUa2faState) return;
    const stEl = document.getElementById("dpg2faStatus");
    const { ok, data } = await dpgProxyFetch("api/url-analyzer/auth/resend-2fa", {
      method: "POST",
      body: JSON.stringify({ twoFactorToken: pendingUa2faState.twoFactorToken })
    });
    if (stEl) {
      stEl.className = ok && data.success ? "auth-error-msg success" : "auth-error-msg";
      stEl.textContent = (ok && data.success) ? (data.message || "Verification code resent.") : (data.error || "Could not resend OTP.");
      stEl.classList.remove("hidden");
    }
  });

  document.getElementById("btnUaAnh2faVerify")?.addEventListener("click", () => {
    if (!pendingUa2faState) return;
    const stEl = document.getElementById("dpg2faStatus");
    const anhBase = (dpgConfigCache.anh_dashboard_url || "https://anh-dashboard-881238.web.app").replace(/\/+$/, "");
    const verifyUrl = `${anhBase}/?mode=2fa-verify&challengeId=${encodeURIComponent(pendingUa2faState.challengeId)}&challengeSecret=${encodeURIComponent(pendingUa2faState.challengeSecret)}&email=${encodeURIComponent(pendingUa2faState.email)}&dpgUid=${encodeURIComponent(pendingUa2faState.uid)}&app=${encodeURIComponent("AI URL Analyzer")}&origin=${encodeURIComponent(window.location.origin)}`;
    const popup = window.open(verifyUrl, "anh_2fa_verify", "width=520,height=680,menubar=no,toolbar=no");
    if (stEl) {
      stEl.className = "auth-error-msg success";
      stEl.textContent = popup
        ? "Waiting for approval in ANH Dashboard 2FA window..."
        : "Popup blocked! Allow popups or open ANH Dashboard -> 2FA Verification tab.";
      stEl.classList.remove("hidden");
    }
    const activeState = pendingUa2faState;
    const checkChallengeApproval = async () => {
      if (!pendingUa2faState || pendingUa2faState.challengeId !== activeState.challengeId) return;
      const { ok, status, data } = await dpgProxyFetch("api/url-analyzer/auth/verify-2fa", {
        method: "POST",
        body: JSON.stringify({
          twoFactorToken: activeState.twoFactorToken,
          challengeId: activeState.challengeId,
          challengeSecret: activeState.challengeSecret,
          mode: "challenge"
        })
      });
      if (ok && data.success) {
        resetUa2faView();
        await completeDpgLoginSuccess(data);
      } else if (status === 401 || status === 403 || status === 404 || status === 410 || data.denied) {
        if (pendingUa2faTimer) { clearInterval(pendingUa2faTimer); pendingUa2faTimer = null; }
        if (stEl) {
          stEl.className = "auth-error-msg";
          stEl.textContent = data.error || "2FA session expired or was denied. Please sign in again.";
          stEl.classList.remove("hidden");
        }
      }
    };
    const onAnhDecision = async (event) => {
      if (!event.data || event.data.type !== "ANH_2FA_DECISION") return;
      if (event.data.challengeId !== activeState.challengeId || event.data.challengeSecret !== activeState.challengeSecret) return;
      window.removeEventListener("message", onAnhDecision);
      await checkChallengeApproval();
    };
    window.addEventListener("message", onAnhDecision);
    if (pendingUa2faTimer) clearInterval(pendingUa2faTimer);
    pendingUa2faTimer = setInterval(checkChallengeApproval, 2500);
  });

  // Forgot Password + DPGNotes Email OTP Flow
  let resolvedRecoveryEmail = "";
  document.getElementById("btnShowDpgForgot")?.addEventListener("click", () => {
    document.getElementById("dpgLoginForm")?.classList.add("hidden");
    document.getElementById("dpgForgotForm")?.classList.remove("hidden");
  });
  document.getElementById("btnBackToDpgLogin")?.addEventListener("click", () => {
    document.getElementById("dpgForgotForm")?.classList.add("hidden");
    document.getElementById("dpgLoginForm")?.classList.remove("hidden");
  });
  document.getElementById("btnSendRecoveryOtp")?.addEventListener("click", async () => {
    const idVal = document.getElementById("dpgForgotIdentifier")?.value.trim();
    const stEl = document.getElementById("dpgForgotStatus");
    if (!idVal) return;
    if (stEl) { stEl.className = "auth-error-msg"; stEl.textContent = "Resolving DPGNotes account..."; stEl.classList.remove("hidden"); }
    if (idVal.includes("@")) {
      resolvedRecoveryEmail = idVal.toLowerCase();
    } else {
      const resId = await dpgProxyFetch("api/auth/resolve-identifier", {
        method: "POST",
        body: JSON.stringify({ identifier: idVal })
      });
      if (!resId.ok || !resId.data.found) {
        if (stEl) stEl.textContent = resId.data?.error || "Account lookup unavailable. Try entering your email address directly.";
        return;
      }
      resolvedRecoveryEmail = resId.data.email;
    }
    const otpRes = await dpgProxyFetch("api/auth/send-otp", {
      method: "POST",
      body: JSON.stringify({ email: resolvedRecoveryEmail, purpose: "recovery", sourceApp: "AI URL Analyzer", timezone: Intl.DateTimeFormat().resolvedOptions().timeZone })
    });
    if (!otpRes.ok || !otpRes.data.success) {
      if (stEl) stEl.textContent = otpRes.data?.error || "Could not send verification OTP.";
      return;
    }
    document.getElementById("dpgOtpResetStep2")?.classList.remove("hidden");
    if (stEl) {
      stEl.className = "auth-error-msg success";
      stEl.textContent = `OTP sent to ${resolvedRecoveryEmail}. Check your inbox and enter it below.`;
    }
  });
  document.getElementById("dpgForgotForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const otp = document.getElementById("dpgRecoveryOtp")?.value.trim();
    const newPassword = document.getElementById("dpgNewPassword")?.value || "";
    const stEl = document.getElementById("dpgForgotStatus");
    const res = await dpgProxyFetch("api/auth/reset-password-with-otp", {
      method: "POST",
      body: JSON.stringify({ email: resolvedRecoveryEmail, otp, newPassword })
    });
    if (res.ok && res.data.success) {
      CustomModal.alert("Password Updated", "Your DPGNotes password has been updated. You can sign in now.");
      document.getElementById("dpgForgotForm")?.classList.add("hidden");
      document.getElementById("dpgLoginForm")?.classList.remove("hidden");
    } else if (stEl) {
      stEl.className = "auth-error-msg";
      stEl.textContent = res.data?.error || "Invalid or expired OTP.";
      stEl.classList.remove("hidden");
    }
  });

  document.getElementById("btnDpgSignOut")?.addEventListener("click", async () => {
    const ok = await CustomModal.confirm("Sign Out", "Sign out of DPGNotes on AI URL Analyzer? Your synced reports stay safely in your DPGNotes account.");
    if (!ok) return;
    const prevUid = dpgUserProfile?.uid ? String(dpgUserProfile.uid) : "";
    dpgSessionToken = "";
    dpgUserProfile = null;
    dpgQuotaState = null;
    localStorage.removeItem(DPG_TOKEN_KEY);
    localStorage.removeItem(DPG_USER_KEY);
    localStorage.removeItem(DPG_QUOTA_KEY);
    if (prevUid) {
      await AuditHistoryDB.deleteAuditsByOwner(prevUid);
    }
    resetActiveReportViewIfScopedOut("guest");
    dpgAuthModal?.classList.add("hidden");
    updateQuotaAndAuthUI();
    await syncHistoryButtonVisibility();
    showToast("Signed out safely. Account reports cleared from this browser.");
  });

  // Plan Purchase Actions (DPGCoins Auto-Upgrade & Manual UPI Proof)
  document.querySelectorAll(".btn-buy-coins").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const planId = btn.getAttribute("data-plan");
      if (!dpgSessionToken) {
        planUpgradeModal?.classList.add("hidden");
        openDpgAuthModal();
        CustomModal.alert("Sign In Required", "Please sign in with your DPGNotes account first to pay with DPGCoins.");
        return;
      }
      const ok = await CustomModal.confirm("Confirm DPGCoins Upgrade", `Activate ${planId.toUpperCase()} Plan for 30 days using DPGCoins? Coins will be transferred to the Admin Vault immediately.`);
      if (!ok) return;
      btn.disabled = true;
      try {
        const { ok: pOk, status: pStatus, data } = await dpgProxyFetch("api/url-analyzer/plans/purchase-coins", {
          method: "POST",
          body: JSON.stringify({ planId })
        });
        if (!pOk || !data.success) {
          if (pStatus === 401) {
            planUpgradeModal?.classList.add("hidden");
            openDpgAuthModal();
          }
          CustomModal.alert("Purchase Notice", data.error || "Unable to complete purchase.");
          return;
        }
        if (typeof data.newCoinsBalance === "number" && dpgUserProfile) {
          dpgUserProfile.dpgCoins = data.newCoinsBalance;
          try { localStorage.setItem(DPG_USER_KEY, JSON.stringify(dpgUserProfile)); } catch (_) {}
        }
        if (data.quota) applyQuotaResponse(data.quota);
        updateQuotaAndAuthUI();
        await refreshDpgAccountAndSync();
        CustomModal.alert("Plan Activated", data.message);
      } finally {
        btn.disabled = false;
      }
    });
  });

  document.querySelectorAll(".btn-buy-manual").forEach((btn) => {
    btn.addEventListener("click", () => {
      const planId = btn.getAttribute("data-plan");
      if (!dpgSessionToken) {
        planUpgradeModal?.classList.add("hidden");
        openDpgAuthModal();
        CustomModal.alert("Sign In Required", "Please sign in with your DPGNotes account first so the Admin can activate your plan once verified.");
        return;
      }
      const names = { go: "Go Plan (Rs 99)", pro: "Pro Plan (Rs 199)", plus: "Plus Plan (Rs 399)" };
      const idEl = document.getElementById("manualPlanInputId");
      const titleEl = document.getElementById("manualPlanTitle");
      if (idEl) idEl.value = planId;
      if (titleEl) titleEl.textContent = `Manual UPI Proof — ${names[planId] || planId}`;
      document.getElementById("manualPlanCheckoutBox")?.classList.remove("hidden");
    });
  });

  document.getElementById("btnHideManualCheckout")?.addEventListener("click", () => {
    document.getElementById("manualPlanCheckoutBox")?.classList.add("hidden");
  });

  document.getElementById("manualPlanForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = document.getElementById("btnSubmitManualPlan");
    const planId = document.getElementById("manualPlanInputId")?.value || "go";
    const utrOrRef = document.getElementById("manualUtrInput")?.value.trim() || "";
    const payerContact = document.getElementById("manualContactInput")?.value.trim() || "";
    const notes = document.getElementById("manualNotesInput")?.value.trim() || "";
    if (btn) btn.disabled = true;
    try {
      const { ok, data } = await dpgProxyFetch("api/url-analyzer/plans/request-manual", {
        method: "POST",
        body: JSON.stringify({ planId, utrOrRef, payerContact, notes, paymentChannel: "UPI (9953854901@ybl)" })
      });
      if (!ok || !data.success) {
        CustomModal.alert("Submission Failed", data.error || "Please check your UTR and try again.");
        return;
      }
      document.getElementById("manualPlanCheckoutBox")?.classList.add("hidden");
      document.getElementById("manualUtrInput").value = "";
      CustomModal.alert("Request Submitted", data.message);
    } finally {
      if (btn) btn.disabled = false;
    }
  });

  /**
   * Main audit initiation routine
   */
  async function runAudit(url, existingActionId = null, existingTokenId = null, existingSessionSlug = null) {
    const crawlMode = document.querySelector('input[name="crawlMode"]:checked')?.value || "standard";
    const quotaKind = crawlMode === "deep" ? "deep" : "quick";

    // Pre-check quota cleanly before leaving current view
    const qState = getCurrentQuotaDisplay();
    if (quotaKind === "quick" && (qState.remaining?.quick ?? 1) <= 0) {
      openQuotaExceededModal("quick", qState);
      return;
    }
    if (quotaKind === "deep" && (qState.remaining?.deep ?? 1) <= 0) {
      openQuotaExceededModal("deep", qState);
      return;
    }

    // Reset views
    errorCard.classList.add("hidden");
    resultsDashboard.classList.add("hidden");
    loaderSection.classList.remove("hidden");
    btnSubmit.disabled = true;

    startLoadingAnimation(crawlMode);

    let sessionTokenData = existingActionId && existingTokenId ? {
      action_id: existingActionId,
      token_id: existingTokenId,
      session_slug: existingSessionSlug,
      reports_path: `/reports/${existingSessionSlug}`
    } : null;

    try {
      // 1. Generate Backend Action Token (with Anti-Embed protection) if not provided
      if (!sessionTokenData) {
        const tokenRes = await fetch("/api/session/generate-token", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ url: url })
        });

        if (tokenRes.ok) {
          sessionTokenData = await tokenRes.json();
          if (sessionTokenData.analyzing_path) {
            window.history.pushState(
              { type: "analyzing", slug: sessionTokenData.session_slug },
              "",
              sessionTokenData.analyzing_path
            );
            const domain = sessionTokenData.slug ? sessionTokenData.slug.replace(/_/g, ".") : "Website";
            document.title = `Auditing ${domain} in Real-Time | AI URL Analyzer`;
          }
        } else if (tokenRes.status === 403) {
          const errJson = await tokenRes.json();
          throw new Error(errJson.error || "Embedded iframe usage prohibited.");
        }
      }

      // Mark action token consumed locally immediately for one-time audit discipline
      if (sessionTokenData?.action_id) {
        markActionConsumedLocally(sessionTokenData.action_id);
      }

      // 2. Perform Full Website Analysis
      const payload = {
        url: url,
        crawl_mode: crawlMode,
        action_id: sessionTokenData?.action_id,
        token_id: sessionTokenData?.token_id,
        session_slug: sessionTokenData?.session_slug
      };

      const analyzeHeaders = { "Content-Type": "application/json" };
      if (dpgSessionToken) analyzeHeaders.Authorization = `Bearer ${dpgSessionToken}`;

      const response = await fetch("/analyze", {
        method: "POST",
        headers: analyzeHeaders,
        cache: "no-store",
        credentials: "same-origin",
        body: JSON.stringify(payload)
      });

      const data = await response.json();

      if (!response.ok) {
        if (data.error_type === "TokenExpiredOrUsed") {
          loaderSection.classList.add("hidden");
          renderExpiredTokenScreen(data.error);
          return;
        }
        if (data.error_type === "QuotaExceeded") {
          if (data.quota) applyQuotaResponse(data.quota);
          updateQuotaAndAuthUI();
          openQuotaExceededModal(data.quota_kind || quotaKind, data.quota || null, data.error);
          if (window.location.pathname.startsWith("/analyzing/")) {
            window.history.replaceState({}, "", "/");
          }
          return;
        }
        if (data.quota_status) {
          applyQuotaResponse(data.quota_status);
          updateQuotaAndAuthUI();
        }
        throw new Error(data.error || `HTTP error ${response.status}`);
      }

      currentAuditData = data;
      currentAuditOwnerUid = getActiveOwnerUid();
      if (data.quota_status) {
        applyQuotaResponse(data.quota_status);
      } else {
        recordGuestUsage(quotaKind);
      }
      updateQuotaAndAuthUI();

      // 3. First persist exact JSON record in IndexedDB, then mirror exact raw JSON to DPGNotes Firestore
      const savedRecord = await AuditHistoryDB.saveAudit(data);
      if (dpgSessionToken) {
        const cloudRecord = savedRecord || {
          id: data.routing?.session_slug || data.session_id,
          session_slug: data.routing?.session_slug || data.session_id,
          url: data.summary?.final_url || url,
          slug: data.routing?.slug || "",
          timestamp: Date.now(),
          created_at: new Date().toLocaleString(),
          overall_score: Number(data.summary?.overall_score || 0),
          overall_rating: data.summary?.overall_rating || "Fair",
          data: data
        };
        const syncRes = await dpgProxyFetch("api/url-analyzer/audits", {
          method: "POST",
          body: JSON.stringify({
            audit: {
              id: cloudRecord.id,
              session_slug: cloudRecord.session_slug,
              action_id: data.routing?.action_id || "",
              token_id: data.routing?.token_id || "",
              url: cloudRecord.url,
              slug: cloudRecord.slug,
              title: data.metadata?.title || cloudRecord.url,
              score: Number(cloudRecord.overall_score || 0),
              overall_score: Number(cloudRecord.overall_score || 0),
              grade: cloudRecord.overall_rating || "Fair",
              overall_rating: cloudRecord.overall_rating || "Fair",
              audit_mode: crawlMode,
              created_at: cloudRecord.created_at,
              timestamp: cloudRecord.timestamp,
              rawJson: JSON.stringify(cloudRecord)
            }
          })
        }).catch(() => ({ ok: false }));
        if (!syncRes.ok) {
          console.warn("Cloud history sync deferred:", syncRes.data?.error || syncRes.status);
        }
      }
      await syncHistoryButtonVisibility();

      // 4. Update URL to /reports/{action_id}-{slug}-{token_id}
      const reportsPath = sessionTokenData?.reports_path || data.routing?.reports_path;
      if (reportsPath) {
        window.history.pushState(
          { type: "report", slug: data.routing?.session_slug },
          "",
          reportsPath
        );
        const host = data.summary?.final_url ? new URL(data.summary.final_url).hostname : "Website";
        document.title = `SEO Audit Report for ${host} | AI URL Analyzer`;
      }

      renderDashboard(data);
      resultsDashboard.classList.remove("hidden");

      // Scroll smoothly to dashboard
      resultsDashboard.scrollIntoView({ behavior: "smooth", block: "start" });
    } catch (err) {
      showError(err.message || "Failed to analyze target website.");
    } finally {
      stopLoadingAnimation();
      loaderSection.classList.add("hidden");
      btnSubmit.disabled = false;
    }
  }

  /**
   * Progressive Loader Pipeline Animation
   */
  function startLoadingAnimation(crawlMode = "standard") {
    let stepIndex = 0;
    const nodes = document.querySelectorAll(".step-node");
    nodes.forEach((n) => (n.className = "step-node"));
    nodes[0].classList.add("active");

    progressBarFill.style.width = pipelineSteps[0].progress;
    loaderStatusText.textContent = pipelineSteps[0].text;

    const stepIntervalMs = crawlMode === "deep" ? 4200 : 1600;

    loadingInterval = setInterval(() => {
      stepIndex++;
      if (stepIndex < pipelineSteps.length) {
        const step = pipelineSteps[stepIndex];
        loaderStatusText.textContent = step.text;
        progressBarFill.style.width = step.progress;

        for (let i = 0; i < stepIndex; i++) {
          nodes[i].className = "step-node completed";
        }
        nodes[stepIndex].className = "step-node active";
      }
    }, stepIntervalMs);

    // Agentic Terminal Logging (for Deep Crawl)
    const terminalBox = document.getElementById("agenticTerminalBox");
    const terminalBody = document.getElementById("agenticTerminalBody");

    if (crawlMode === "deep" && terminalBox && terminalBody) {
      terminalBox.classList.remove("hidden");
      terminalBody.innerHTML = "";

      const agenticLogs = [
        { delay: 300, tag: "[CONNECT]", text: "Checking website reachability and secure connection..." },
        { delay: 2000, tag: "[FETCH]", text: "Loading page HTML and verifying redirects..." },
        { delay: 4500, tag: "[CONTENT]", text: "Reading page title, description, headings, and structured data..." },
        { delay: 8000, tag: "[LINKS]", text: "Mapping internal navigation links across the website..." },
        { delay: 13000, tag: "[PAGES]", text: "Reviewing key subpages such as About, Resources, and Guides..." },
        { delay: 19000, tag: "[NOTES]", text: "Preparing clear recommendations and page overview..." },
        { delay: 26000, tag: "[READY]", text: "Finishing full website review and report..." }
      ];

      terminalTimeouts = agenticLogs.map((log) => {
        return setTimeout(() => {
          const line = document.createElement("div");
          line.className = "terminal-line";
          const sec = Math.floor(log.delay / 1000);
          const timeStr = `00:${sec < 10 ? "0" + sec : sec}`;
          line.innerHTML = `<span class="t-time">${timeStr}</span> <span class="t-tag">${log.tag}</span> <span>${log.text}</span>`;
          terminalBody.appendChild(line);
          terminalBody.scrollTop = terminalBody.scrollHeight;
        }, log.delay);
      });
    } else if (terminalBox) {
      terminalBox.classList.add("hidden");
    }
  }

  function stopLoadingAnimation() {
    if (loadingInterval) {
      clearInterval(loadingInterval);
      loadingInterval = null;
    }
    terminalTimeouts.forEach((t) => clearTimeout(t));
    terminalTimeouts = [];
  }

  /**
   * Error Handling
   */
  function showError(msg) {
    errorCard.classList.remove("hidden");
    errorMessage.textContent = msg;
    errorCard.scrollIntoView({ behavior: "smooth", block: "center" });
  }

  /**
   * Render Complete Dashboard
   */
  function renderDashboard(data) {
    const summary = data.summary || {};
    const meta = data.metadata || {};
    const headings = data.headings || {};
    const tech = data.technical || {};
    const images = data.images || {};
    const content = data.content_and_links || {};
    const ai = data.ai_recommendations || {};

    // 1. Dashboard Top Bar
    const finalUrl = summary.final_url || "";
    let hostname = "Target Website";
    try {
      hostname = new URL(finalUrl).hostname;
    } catch (e) {
      hostname = finalUrl;
    }
    document.getElementById("targetHostBadge").textContent = hostname;
    document.getElementById("targetFullUrl").textContent = finalUrl;
    document.getElementById("printDate").textContent = new Date().toLocaleString();

    // 2. Score Hero & Dial
    const overallScore = summary.overall_score || 0;
    document.getElementById("overallScoreNumber").textContent = overallScore;

    // SVG Circumference: 2 * Math.PI * 58 ≈ 364.4
    const perimeter = 364.4;
    const offset = perimeter - (overallScore / 100) * perimeter;
    const gaugeFill = document.getElementById("scoreGaugeFill");
    gaugeFill.style.strokeDashoffset = offset;

    // Gauge Color & Grade
    const gradeBadge = document.getElementById("scoreGradeBadge");
    if (overallScore >= 80) {
      gaugeFill.style.stroke = "var(--success-accent)";
      gradeBadge.className = "grade-badge";
      gradeBadge.style.background = "var(--success-bg)";
      gradeBadge.style.color = "var(--success-text)";
      gradeBadge.textContent = overallScore >= 90 ? "Grade: A+ (Exceptional)" : "Grade: A (Excellent)";
    } else if (overallScore >= 65) {
      gaugeFill.style.stroke = "var(--warning-accent)";
      gradeBadge.style.background = "var(--warning-bg)";
      gradeBadge.style.color = "var(--warning-text)";
      gradeBadge.textContent = "Grade: B (Good)";
    } else if (overallScore >= 50) {
      gaugeFill.style.stroke = "var(--warning-accent)";
      gradeBadge.style.background = "var(--warning-bg)";
      gradeBadge.style.color = "var(--warning-text)";
      gradeBadge.textContent = "Grade: C (Needs Work)";
    } else {
      gaugeFill.style.stroke = "var(--danger-accent)";
      gradeBadge.style.background = "var(--danger-bg)";
      gradeBadge.style.color = "var(--danger-text)";
      gradeBadge.textContent = "Grade: F (Critical Issues)";
    }

    // Quick Status Pills
    document.getElementById("pillHttpStatus").textContent = `${summary.status_code || 200} OK`;
    document.getElementById("pillResponseTime").textContent = `${summary.response_time_ms || 0} ms`;
    document.getElementById("pillProtocol").textContent = summary.is_https ? "HTTPS (TLS Secured)" : "HTTP (Unencrypted)";
    document.getElementById("pillRedirects").textContent = `${summary.redirect_count || 0} redirect(s)`;

    // Counts
    document.getElementById("countPassed").textContent = summary.passed_checks || 0;
    document.getElementById("countWarnings").textContent = summary.warning_checks || 0;
    document.getElementById("countFailed").textContent = summary.failed_checks || 0;

    // 3. Category Score Cards (Unified 9-Category Health System)
    renderCategoryCards(data.category_scores || {}, data.unified_health_score || null);

    // 4. Google SERP Snippet Preview
    document.getElementById("serpBreadcrumb").textContent = finalUrl;
    document.getElementById("serpTitle").textContent = meta.title || "No Title Tag Specified";
    document.getElementById("serpSnippet").textContent = meta.description || "No meta description specified. Search engines will generate snippets from page content.";

    const titleLen = meta.title_length || 0;
    document.getElementById("serpTitleLen").textContent = `${titleLen} / 60 chars`;
    const titleStatBadge = document.getElementById("serpTitleStatus");
    if (30 <= titleLen && titleLen <= 60) {
      titleStatBadge.className = "stat-badge optimal";
      titleStatBadge.textContent = "Optimal";
    } else {
      titleStatBadge.className = "stat-badge suboptimal";
      titleStatBadge.textContent = titleLen === 0 ? "Missing" : (titleLen < 30 ? "Short" : "Long");
    }

    const descLen = meta.description_length || 0;
    document.getElementById("serpDescLen").textContent = `${descLen} / 160 chars`;
    const descStatBadge = document.getElementById("serpDescStatus");
    if (70 <= descLen && descLen <= 160) {
      descStatBadge.className = "stat-badge optimal";
      descStatBadge.textContent = "Optimal";
    } else {
      descStatBadge.className = "stat-badge suboptimal";
      descStatBadge.textContent = descLen === 0 ? "Missing" : (descLen < 70 ? "Short" : "Long");
    }

    // 5. AI Recommendations Panel
    renderAiSection(ai);

    // 6. Checklist Filters & Cards
    document.getElementById("filterCountAll").textContent = summary.total_checks || 0;
    document.getElementById("filterCountPassed").textContent = summary.passed_checks || 0;
    document.getElementById("filterCountWarning").textContent = summary.warning_checks || 0;
    document.getElementById("filterCountFailed").textContent = summary.failed_checks || 0;
    renderChecklist(data.checks || []);

    // 7. Deep Telemetry
    document.getElementById("telWordCount").textContent = `${content.word_count || 0} words`;
    document.getElementById("telReadingTime").textContent = `${content.reading_time_min || 0} min`;
    document.getElementById("telFleschScore").textContent = `${content.flesch_score || 0} / 100`;
    document.getElementById("telReadingLevel").textContent = content.reading_level || "Standard";
    document.getElementById("telLang").textContent = meta.language || "Not specified";

    document.getElementById("telTotalLinks").textContent = content.total_links || 0;
    document.getElementById("telInternalLinks").textContent = content.internal_links_count || 0;
    document.getElementById("telExternalLinks").textContent = content.external_links_count || 0;
    document.getElementById("telEmptyAnchors").textContent = content.empty_anchors_count || 0;

    document.getElementById("telTotalImages").textContent = images.total_images || 0;
    document.getElementById("telImagesWithAlt").textContent = images.images_with_alt || 0;
    document.getElementById("telMissingAlt").textContent = images.missing_alt_count || 0;
    document.getElementById("telAltCoverage").textContent = `${images.alt_coverage_percent || 100}%`;

    document.getElementById("telCharset").textContent = tech.charset || "Not declared";
    document.getElementById("telCanonical").textContent = meta.canonical_url || "Not declared";
    document.getElementById("telSchemas").textContent = (tech.schema_types && tech.schema_types.length)
      ? tech.schema_types.join(", ")
      : "None detected";
    document.getElementById("telSitemaps").textContent = (tech.sitemaps_detected && tech.sitemaps_detected.length)
      ? tech.sitemaps_detected.join(", ")
      : "No robots.txt reference";

    // Heading Tree Visualizer
    renderHeadingHierarchy(headings.ordered_structure || [], headings.total_headings || 0);

    // Full-Stack Runtime Rendering
    renderRuntimeRendering(data.runtime_rendering || {});

    // Metadata & Social Tag Consistency Analysis
    renderMetadataConsistency(data.metadata_consistency || null);

    // Deep Agentic Multi-Page Architecture
    renderAgenticArchitecture(data.site_architecture);

    // Module 3: Source Code & Asset Intelligence
    renderSourceCodeAnalysis(data.source_code_analysis || {});

    // Module 4: Structured Data Intelligence
    renderStructuredData(data.structured_data || {});

    // Module 5: Form Bot Discovery
    renderFormBot(data.form_bot_analysis || {});

    // Module 2: Live Snapshot Scrubber Initializer
    initLiveAuditSection(data.summary?.final_url);

    // Client & Server Runtime Environment Telemetry
    renderEnvironmentTelemetry(data.environment || {});
  }

  /**
   * Render Unified 9-Category Score Cards (Module 10)
   */
  function renderCategoryCards(categories, unifiedHealth) {
    const container = document.getElementById("categoryCardsGrid");
    container.innerHTML = "";

    if (unifiedHealth && unifiedHealth.categories) {
      const catKeys = [
        "technical_seo",
        "on_page_seo",
        "content_quality",
        "performance",
        "accessibility",
        "structured_data",
        "security",
        "link_health",
        "source_code_quality"
      ];

      catKeys.forEach((k) => {
        const cat = unifiedHealth.categories[k];
        if (!cat) return;

        const card = document.createElement("div");
        card.className = "cat-card";

        // Click to scroll to corresponding section
        card.addEventListener("click", () => {
          let targetSection = null;
          if (k === "technical_seo") targetSection = document.getElementById("checklistCard");
          else if (k === "on_page_seo") targetSection = document.querySelector(".headings-hierarchy-box");
          else if (k === "performance") targetSection = document.getElementById("runtimeCard");
          else if (k === "source_code_quality") targetSection = document.getElementById("sourceCodeCard");
          else if (k === "structured_data") targetSection = document.getElementById("structuredDataCard");
          else if (k === "security") targetSection = document.getElementById("checklistCard");
          else targetSection = document.getElementById("checklistCard");

          if (targetSection) {
            targetSection.scrollIntoView({ behavior: "smooth", block: "center" });
          }
        });

        const header = document.createElement("div");
        header.className = "cat-header";

        const name = document.createElement("span");
        name.className = "cat-name";
        name.textContent = cat.category_name;

        const score = document.createElement("span");
        score.className = "cat-score";
        score.textContent = `${cat.score}/100`;

        header.appendChild(name);
        header.appendChild(score);

        const progressWrap = document.createElement("div");
        progressWrap.className = "cat-progress-wrap";

        const fill = document.createElement("div");
        fill.className = "cat-progress-fill";
        fill.style.width = `${cat.score}%`;

        if (cat.score >= 80) fill.style.background = "var(--success-accent)";
        else if (cat.score >= 60) fill.style.background = "#0284c7";
        else if (cat.score >= 45) fill.style.background = "var(--warning-accent)";
        else fill.style.background = "var(--danger-accent)";

        progressWrap.appendChild(fill);

        const footer = document.createElement("div");
        footer.className = "cat-footer";

        const rating = document.createElement("span");
        rating.className = `cat-rating-pill ${cat.rating}`;
        rating.textContent = cat.rating;

        const checkCounts = document.createElement("span");
        checkCounts.className = "text-muted";
        checkCounts.textContent = `${cat.passed_checks ? cat.passed_checks.length : 0} passed`;

        footer.appendChild(rating);
        footer.appendChild(checkCounts);

        card.appendChild(header);
        card.appendChild(progressWrap);
        card.appendChild(footer);

        container.appendChild(card);
      });
      return;
    }

    // Fallback for standard 5 categories
    const keys = ["metadata", "headings", "technical", "images", "content"];
    keys.forEach((k) => {
      const cat = categories[k];
      if (!cat) return;

      const card = document.createElement("div");
      card.className = "cat-card";

      const header = document.createElement("div");
      header.className = "cat-header";

      const name = document.createElement("span");
      name.className = "cat-name";
      name.textContent = cat.name;

      const score = document.createElement("span");
      score.className = "cat-score";
      score.textContent = `${cat.score}/${cat.max_score}`;

      header.appendChild(name);
      header.appendChild(score);

      const progressWrap = document.createElement("div");
      progressWrap.className = "cat-progress-wrap";

      const fill = document.createElement("div");
      fill.className = "cat-progress-fill";
      fill.style.width = `${cat.percentage}%`;

      if (cat.percentage >= 80) fill.style.background = "var(--success-accent)";
      else if (cat.percentage >= 50) fill.style.background = "var(--warning-accent)";
      else fill.style.background = "var(--danger-accent)";

      progressWrap.appendChild(fill);

      const pct = document.createElement("div");
      pct.className = "cat-pct";
      pct.textContent = `${cat.percentage}% health`;

      card.appendChild(header);
      card.appendChild(progressWrap);
      card.appendChild(pct);

      container.appendChild(card);
    });
  }

  /**
   * Render Grounded AI Recommendations
   */
  function renderAiSection(ai) {
    document.getElementById("aiSummaryText").textContent = ai.website_summary || "No summary available.";

    // Detailed Page & Site Overview
    const detailedOverviewEl = document.getElementById("aiDetailedOverviewText");
    if (detailedOverviewEl) {
      detailedOverviewEl.textContent = ai.detailed_page_overview || ai.website_summary || "Detailed overview not available.";
    }

    // Rendering Architecture Verdict
    const renderingVerdictEl = document.getElementById("aiRenderingVerdict");
    if (renderingVerdictEl) {
      renderingVerdictEl.textContent = ai.rendering_and_architecture_verdict || "Full-stack runtime content verified.";
    }

    // Strengths List
    const strengthsContainer = document.getElementById("aiStrengthsList");
    strengthsContainer.innerHTML = "";
    (ai.seo_strengths || []).forEach((str) => {
      const li = document.createElement("li");
      li.textContent = str;
      strengthsContainer.appendChild(li);
    });

    // Weaknesses List
    const weaknessesContainer = document.getElementById("aiWeaknessesList");
    weaknessesContainer.innerHTML = "";
    (ai.seo_weaknesses || []).forEach((w) => {
      const li = document.createElement("li");
      li.textContent = w;
      weaknessesContainer.appendChild(li);
    });

    // Prioritized Action Cards
    const actionsContainer = document.getElementById("aiActionCardsList");
    actionsContainer.innerHTML = "";
    (ai.prioritized_recommendations || []).forEach((act) => {
      const card = document.createElement("div");
      card.className = "action-card";

      const pill = document.createElement("span");
      const priority = (act.priority || "Medium").toLowerCase();
      pill.className = `priority-pill ${priority}`;
      pill.textContent = act.priority || "Medium";

      const content = document.createElement("div");
      content.className = "action-content";

      const title = document.createElement("div");
      title.className = "action-title";
      title.textContent = act.title || "Action Item";

      const desc = document.createElement("div");
      desc.className = "action-desc";
      desc.textContent = act.description || "";

      const impact = document.createElement("div");
      impact.className = "action-impact";
      impact.textContent = `Impact: ${act.expected_impact || "Improves overall SEO"}`;

      content.appendChild(title);
      content.appendChild(desc);
      content.appendChild(impact);

      card.appendChild(pill);
      card.appendChild(content);

      actionsContainer.appendChild(card);
    });

    // Quick Wins & Long Term
    const quickWinsContainer = document.getElementById("aiQuickWinsList");
    quickWinsContainer.innerHTML = "";
    (ai.quick_fixes || []).forEach((qf) => {
      const li = document.createElement("li");
      li.textContent = qf;
      quickWinsContainer.appendChild(li);
    });

    const longTermContainer = document.getElementById("aiLongTermList");
    longTermContainer.innerHTML = "";
    (ai.long_term_improvements || []).forEach((lt) => {
      const li = document.createElement("li");
      li.textContent = lt;
      longTermContainer.appendChild(li);
    });

    // Suggested Copy Assets
    document.getElementById("suggestedTitleText").textContent = ai.suggested_title_tag || "Optimized Title";
    document.getElementById("suggestedDescText").textContent = ai.suggested_meta_description || "Optimized Description";
    document.getElementById("suggestedH1Text").textContent = ai.suggested_h1 || "Optimized H1";

    // Disclaimer
    const disclaimerEl = document.getElementById("aiDisclaimerText");
    disclaimerEl.textContent = ai.disclaimer || "Recommendations are tailored based on page structure, content depth, and technical SEO signals.";

    // Source badge
    const badge = document.getElementById("aiSourceBadge");
    if (ai.is_ai_generated) {
      badge.textContent = "AI Action Plan";
    } else {
      badge.textContent = "Optimization Engine";
    }
  }

  /**
   * Render Checklist Items with Filters
   */
  function renderChecklist(checks) {
    const container = document.getElementById("checklistItemsContainer");
    container.innerHTML = "";

    const filtered = checks.filter((c) => {
      if (activeChecklistFilter === "all") return true;
      return c.status === activeChecklistFilter;
    });

    if (filtered.length === 0) {
      const emptyMsg = document.createElement("div");
      emptyMsg.className = "text-muted";
      emptyMsg.style.padding = "1rem";
      emptyMsg.textContent = "No checks match the selected filter.";
      container.appendChild(emptyMsg);
      return;
    }

    filtered.forEach((c) => {
      const card = document.createElement("div");
      card.className = `check-item-card ${c.status}`;

      const iconBox = document.createElement("div");
      iconBox.className = "check-status-icon";
      if (c.status === "passed") iconBox.textContent = "✓";
      else if (c.status === "warning") iconBox.textContent = "!";
      else iconBox.textContent = "✕";

      const content = document.createElement("div");
      content.className = "check-content";

      const top = document.createElement("div");
      top.className = "check-top";

      const title = document.createElement("div");
      title.className = "check-title";
      title.textContent = c.name;

      const scoreBadge = document.createElement("span");
      scoreBadge.className = "check-score-badge";
      scoreBadge.textContent = `${c.score}/${c.max_score} pts`;

      top.appendChild(title);
      top.appendChild(scoreBadge);

      const msg = document.createElement("p");
      msg.className = "check-message";
      msg.textContent = c.message;

      content.appendChild(top);
      content.appendChild(msg);

      if (c.recommendation) {
        const rec = document.createElement("div");
        rec.className = "check-recommendation";
        rec.textContent = `Recommendation: ${c.recommendation}`;
        content.appendChild(rec);
      }

      card.appendChild(iconBox);
      card.appendChild(content);

      container.appendChild(card);
    });
  }

  /**
   * Render Nested Heading Structure
   */
  function renderHeadingHierarchy(structure, totalCount) {
    const list = document.getElementById("headingsTreeList");
    const countBadge = document.getElementById("headingsCountBadge");
    if (!list) return;
    list.innerHTML = "";

    const total = totalCount || (structure ? structure.length : 0);
    if (countBadge) {
      countBadge.textContent = `${total} Heading${total === 1 ? "" : "s"} Mapped`;
    }

    if (!structure || structure.length === 0) {
      const empty = document.createElement("div");
      empty.className = "text-muted";
      empty.style.padding = "0.75rem";
      empty.textContent = "No headings found in document.";
      list.appendChild(empty);
      return;
    }

    structure.forEach((item) => {
      const node = document.createElement("div");
      const level = item.level ? item.level.toUpperCase() : "H1";
      const levelClass = `level-${level.toLowerCase()}`;
      node.className = `heading-tree-node ${levelClass}`;

      const tag = document.createElement("span");
      tag.className = `node-h-tag ${level}`;
      tag.textContent = level;

      const text = document.createElement("span");
      text.className = "node-text";
      text.textContent = item.text || "(Empty Heading)";
      text.title = item.text || "";

      node.appendChild(tag);
      node.appendChild(text);

      if (item.has_skip) {
        const warn = document.createElement("span");
        warn.className = "node-warning-badge";
        warn.textContent = item.skip_msg || "Level Skip";
        warn.title = "Non-sequential heading hierarchy jump";
        node.appendChild(warn);
      }

      list.appendChild(node);
    });
  }

  /**
   * Render Full-Stack Runtime Content Rendering & Hydration
   */
  function renderRuntimeRendering(runtime) {
    document.getElementById("rFramework").textContent = runtime.framework || "Standard Web";
    document.getElementById("rStrategy").textContent = runtime.rendering_strategy || "Direct Server HTML";
    document.getElementById("rCrawlability").textContent = runtime.crawlability_verdict || "Search Ready";

    const hydrationEl = document.getElementById("rHydration");
    if (runtime.runtime_rendered) {
      hydrationEl.textContent = "Loaded dynamically in browser";
      hydrationEl.className = "r-val text-success";
    } else if (runtime.hydration_payload_detected) {
      hydrationEl.textContent = "Preloaded page data";
      hydrationEl.className = "r-val text-success";
    } else {
      hydrationEl.textContent = "Included in initial page";
      hydrationEl.className = "r-val";
    }

    const scripts = runtime.script_metrics || {};
    document.getElementById("rTotalScripts").textContent = scripts.total_scripts || 0;
    document.getElementById("rExternalScripts").textContent = scripts.external_scripts || 0;
    document.getElementById("rNonBlockingScripts").textContent = (scripts.async_scripts || 0) + (scripts.defer_scripts || 0);
    document.getElementById("rBlockingScripts").textContent = scripts.blocking_scripts || 0;

    const verdictBadge = document.getElementById("runtimeVerdictBadge");
    if (verdictBadge) {
      verdictBadge.textContent = runtime.crawlability_verdict || "Search Ready";
    }

    const list = document.getElementById("runtimeInsightsList");
    if (list) {
      list.innerHTML = "";
      const insights = runtime.runtime_insights || ["Page content is readable by search engines."];
      insights.forEach((ins) => {
        const li = document.createElement("li");
        li.textContent = ins;
        list.appendChild(li);
      });
    }

    // Runtime-Added Scripts vs Initial Static Scripts
    const rtScripts = runtime.runtime_scripts || {};
    const diffBadge = document.getElementById("runtimeScriptsDiffBadge");
    const addedCount = Number(rtScripts.runtime_added_count || 0);
    if (diffBadge) {
      diffBadge.textContent = addedCount > 0
        ? `${addedCount} added at runtime`
        : `${rtScripts.total_runtime_scripts ?? (scripts.total_scripts || 0)} initial scripts`;
    }
    const scriptsListEl = document.getElementById("runtimeScriptsList");
    if (scriptsListEl) {
      scriptsListEl.innerHTML = "";
      const entries = (rtScripts.runtime_added_scripts && rtScripts.runtime_added_scripts.length > 0)
        ? rtScripts.runtime_added_scripts
        : (rtScripts.all_scripts || []).slice(0, 12);
      if (entries.length === 0) {
        scriptsListEl.innerHTML = `<div class="text-muted" style="font-size:0.78rem;">No external or inline scripts detected on this page.</div>`;
      } else {
        entries.forEach((sc) => {
          const row = document.createElement("div");
          row.className = `runtime-script-row${sc.added_at_runtime ? " is-dynamic" : ""}`;

          const srcSpan = document.createElement("span");
          srcSpan.className = "runtime-script-src";
          srcSpan.textContent = sc.src || (sc.inline_preview ? `Inline: ${sc.inline_preview}` : "(Inline Script)");
          srcSpan.title = sc.src || sc.inline_preview || "Inline Script";

          const metaWrap = document.createElement("div");
          metaWrap.className = "runtime-script-meta";

          const originTag = document.createElement("span");
          originTag.className = "badge-static-html";
          originTag.textContent = `${sc.origin || "Script"} • ${sc.load_strategy || "sync"}`;

          const statusTag = document.createElement("span");
          statusTag.className = sc.added_at_runtime ? "badge-runtime-injected" : "badge-static-html";
          statusTag.textContent = sc.added_at_runtime ? "Added at Runtime" : "Static HTML";

          metaWrap.appendChild(originTag);
          metaWrap.appendChild(statusTag);
          row.appendChild(srcSpan);
          row.appendChild(metaWrap);
          scriptsListEl.appendChild(row);
        });
      }
    }
  }

  /**
   * Render Metadata & Social Tag Consistency Analysis
   */
  function renderMetadataConsistency(consistency) {
    const card = document.getElementById("metadataConsistencyCard");
    if (!card) return;
    if (!consistency || !Array.isArray(consistency.comparisons)) {
      card.classList.add("hidden");
      return;
    }
    card.classList.remove("hidden");

    const score = Number(consistency.overall_consistency_score ?? 0);
    const badge = document.getElementById("consistencyScoreBadge");
    if (badge) {
      badge.textContent = `Consistency: ${score}% (${consistency.status || "Reviewed"})`;
      badge.style.background = score >= 80 ? "var(--success-bg)" : (score >= 55 ? "var(--warning-bg)" : "var(--danger-bg)");
      badge.style.color = score >= 80 ? "var(--success-text)" : (score >= 55 ? "var(--warning-text)" : "var(--danger-text)");
    }

    const shiftEl = document.getElementById("consistencyRuntimeShiftBanner");
    const sv = consistency.static_vs_runtime || {};
    if (shiftEl) {
      if (sv.title_changed || sv.description_changed || sv.og_changed || sv.twitter_changed) {
        shiftEl.classList.remove("hidden");
        const parts = [];
        if (sv.title_changed) {
          parts.push(`Title updated at runtime ("${sv.static_title || "Empty"}" -> "${sv.runtime_title}")`);
        }
        if (sv.description_changed) {
          parts.push("Meta description populated at runtime");
        }
        if (sv.og_changed || sv.twitter_changed) {
          parts.push(`Social tags hydrated (${sv.runtime_og_count || 0} OG, ${sv.runtime_twitter_count || 0} Twitter)`);
        }
        shiftEl.textContent = `Runtime Metadata Hydration Detected: ${parts.join(" • ")}.`;
      } else {
        shiftEl.classList.add("hidden");
      }
    }

    const grid = document.getElementById("metadataConsistencyGrid");
    if (!grid) return;
    grid.innerHTML = "";
    consistency.comparisons.forEach((cmp) => {
      const box = document.createElement("div");
      box.className = "consistency-card";

      const top = document.createElement("div");
      top.className = "consistency-card-top";

      const title = document.createElement("span");
      title.className = "consistency-field-name";
      title.textContent = cmp.field;

      const pill = document.createElement("span");
      const sim = Number(cmp.similarity_pct || 0);
      pill.className = `consistency-score-pill ${sim >= 80 ? "good" : (sim >= 50 ? "warn" : "poor")}`;
      pill.textContent = `${sim}% • ${cmp.status || "Reviewed"}`;

      top.appendChild(title);
      top.appendChild(pill);
      box.appendChild(top);

      const channels = document.createElement("div");
      channels.className = "consistency-channels";
      const rows = [
        { k: "Runtime HTML Tag", v: cmp.primary_value },
        { k: "Open Graph (og:*)", v: cmp.og_value },
        { k: "Twitter Card (twitter:*)", v: cmp.twitter_value }
      ];
      rows.forEach((r) => {
        const cr = document.createElement("div");
        cr.className = "consistency-channel-row";
        const ck = document.createElement("span");
        ck.className = "cc-label";
        ck.textContent = r.k;
        const cv = document.createElement("span");
        cv.className = "cc-val";
        cv.textContent = r.v || "Missing";
        cr.appendChild(ck);
        cr.appendChild(cv);
        channels.appendChild(cr);
      });
      box.appendChild(channels);

      if (cmp.note) {
        const noteEl = document.createElement("div");
        noteEl.className = "consistency-note";
        noteEl.textContent = cmp.note;
        box.appendChild(noteEl);
      }
      grid.appendChild(box);
    });
  }

  /**
   * Render Agentic Architecture (Explored Subpages)
   */
  function renderAgenticArchitecture(arch) {
    const card = document.getElementById("agenticArchCard");
    const list = document.getElementById("agenticRoutesList");
    const badge = document.getElementById("agenticLinksDiscoveredBadge");

    if (!arch || !arch.explored_routes || arch.explored_routes.length === 0) {
      if (card) card.classList.add("hidden");
      return;
    }

    if (card) card.classList.remove("hidden");
    if (badge) badge.textContent = `${arch.total_internal_links_discovered || 0} Links Discovered`;
    if (!list) return;
    list.innerHTML = "";

    arch.explored_routes.forEach((route) => {
      const item = document.createElement("div");
      item.className = "agentic-route-item";

      const top = document.createElement("div");
      top.className = "route-top-row";

      const main = document.createElement("div");
      main.className = "route-main";

      const catBadge = document.createElement("span");
      catBadge.className = "route-cat-badge";
      catBadge.textContent = route.category || "Route";

      const path = document.createElement("span");
      path.className = "route-path";
      path.textContent = route.path;

      main.appendChild(catBadge);
      main.appendChild(path);

      const meta = document.createElement("div");
      meta.className = "route-meta";
      meta.innerHTML = `<span><strong>Title:</strong> ${route.title || "N/A"}</span> &bull; <span>${route.word_count || 0} words</span>`;

      top.appendChild(main);
      top.appendChild(meta);

      item.appendChild(top);

      if (route.snippet) {
        const snip = document.createElement("div");
        snip.className = "route-snippet";
        snip.textContent = `Content Sample: "${route.snippet}"`;
        item.appendChild(snip);
      }

      list.appendChild(item);
    });
  }

  /**
   * Render Viewing Context (Visitor browser details only — never expose server/system internals)
   */
  function renderEnvironmentTelemetry(env) {
    if (!env || !env.client) return;
    const c = env.client;

    const elBrowser = document.getElementById("envBrowser");
    if (elBrowser) elBrowser.textContent = c.browser_name || "Standard Browser";

    const elDevice = document.getElementById("envDevice");
    if (elDevice) elDevice.textContent = c.device_type || "Desktop";

    const elLang = document.getElementById("envLanguage");
    if (elLang) elLang.textContent = c.accept_language || "en-US";
  }

  /**
   * Load initial environment info on page load
   */
  async function loadInitialEnvironment() {
    try {
      const res = await fetch("/api/environment");
      if (res.ok) {
        const env = await res.json();
        renderEnvironmentTelemetry(env);
      }
    } catch (e) {
      // Non-critical background telemetry
    }
  }

  /**
   * Module 3: Render Static Source Code & Asset Intelligence
   */
  function renderSourceCodeAnalysis(source) {
    if (!source) return;

    const summary = source.summary || {};
    const scoreEl = document.getElementById("codeQualityScore");
    if (scoreEl) scoreEl.textContent = `${summary.code_quality_score || 85} / 100`;

    const issuesTotalEl = document.getElementById("codeIssuesTotal");
    if (issuesTotalEl) issuesTotalEl.textContent = `${summary.total_issues || 0} issues`;

    const secFlagsEl = document.getElementById("codeSecFlags");
    if (secFlagsEl) secFlagsEl.textContent = `${(source.security_findings || []).length}`;

    const assetsTotalEl = document.getElementById("codeAssetsTotal");
    if (assetsTotalEl) assetsTotalEl.textContent = `${(source.assets_discovered || []).length} assets`;

    const list = document.getElementById("codeIssuesList");
    if (!list) return;
    list.innerHTML = "";

    const issues = source.quality_issues || [];
    if (issues.length === 0) {
      list.innerHTML = `<div class="text-muted" style="padding: 0.75rem;">Clean markup! No static code quality issues or secret leaks detected.</div>`;
      return;
    }

    issues.forEach((iss) => {
      const card = document.createElement("div");
      card.className = `code-issue-card ${iss.severity}`;

      const header = document.createElement("div");
      header.className = "issue-header";

      const title = document.createElement("span");
      title.className = "issue-title";
      title.textContent = `[${iss.language.toUpperCase()}] ${iss.message}`;

      const badge = document.createElement("span");
      badge.className = `issue-badge ${iss.severity}`;
      badge.textContent = iss.severity;

      header.appendChild(title);
      header.appendChild(badge);

      const evidence = document.createElement("div");
      evidence.className = "issue-evidence";
      evidence.textContent = `Evidence: ${iss.evidence}`;

      const recom = document.createElement("div");
      recom.className = "issue-recom";
      recom.textContent = `Recommendation: ${iss.recommendation}`;

      card.appendChild(header);
      card.appendChild(evidence);
      card.appendChild(recom);
      list.appendChild(card);
    });
  }

  function isSafeHref(url) {
    return typeof url === "string" && (url.startsWith("https://") || url.startsWith("http://") || url.startsWith("mailto:"));
  }

  function createSafeLinkEl(label, url, className = "schema-ref-link") {
    const a = document.createElement("a");
    a.className = className;
    a.href = isSafeHref(url) ? url : "#";
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    a.textContent = label || url;
    return a;
  }

  /**
   * Structured Data & Owner Information Renderer
   */
  function renderStructuredData(structured) {
    if (!structured) return;

    const badge = document.getElementById("structuredScoreBadge");
    if (badge) {
      badge.textContent = `Markup Score: ${structured.score || 0}/100`;
      badge.style.background = structured.has_structured_data ? "var(--success-bg)" : "var(--warning-bg)";
      badge.style.color = structured.has_structured_data ? "var(--success-text)" : "var(--warning-text)";
    }

    const rtLdEl = document.getElementById("runtimeJsonLdSummary");
    const rtLd = structured.runtime_json_ld || null;
    const runtimeLdNames = new Set();
    if (rtLdEl && rtLd && Number(rtLd.total_runtime_ld || 0) > 0) {
      rtLdEl.classList.remove("hidden");
      const dynCount = Number(rtLd.runtime_added_count || 0);
      const staticCount = Number(rtLd.total_static_ld || 0);
      (rtLd.runtime_added_blocks || []).forEach((b) => {
        (b.names || []).forEach((n) => runtimeLdNames.add(String(n)));
      });
      rtLdEl.innerHTML = `<span><strong>JSON-LD Discovery:</strong> ${staticCount} static block(s) in initial HTML &bull; <strong>${dynCount} added at runtime via JavaScript</strong></span>` +
        `<span class="${dynCount > 0 ? "badge-runtime-injected" : "badge-static-html"}">${dynCount > 0 ? "Dynamic Runtime Schemas" : "Static Schemas"}</span>`;
    } else if (rtLdEl) {
      rtLdEl.classList.add("hidden");
    }

    // 1. Owner, Author & Organization Summary
    const ownerSection = document.getElementById("ownerOrgSection");
    const ownerGrid = document.getElementById("ownerOrgGrid");
    if (ownerGrid && ownerSection) {
      ownerGrid.innerHTML = "";
      const owners = structured.owner_and_organization || [];
      if (owners.length === 0) {
        ownerSection.classList.add("hidden");
      } else {
        ownerSection.classList.remove("hidden");
        owners.forEach((o) => {
          const card = document.createElement("div");
          card.className = "owner-org-card";

          const top = document.createElement("div");
          top.className = "owner-org-top";

          const nameWrap = document.createElement("div");
          nameWrap.className = "owner-name-wrap";
          if (o.primary_url && isSafeHref(o.primary_url)) {
            const nameLink = createSafeLinkEl(o.name, o.primary_url, "owner-name-link");
            nameWrap.appendChild(nameLink);
          } else {
            const nameSpan = document.createElement("span");
            nameSpan.className = "owner-name-text";
            nameSpan.textContent = o.name;
            nameWrap.appendChild(nameSpan);
          }

          const roleBadge = document.createElement("span");
          roleBadge.className = "entity-type-badge";
          roleBadge.textContent = o.job_title || o.role || o.schema_type;

          top.appendChild(nameWrap);
          top.appendChild(roleBadge);
          card.appendChild(top);

          if (o.description) {
            const desc = document.createElement("p");
            desc.className = "owner-org-desc";
            desc.textContent = o.description;
            card.appendChild(desc);
          }

          if (o.rating_summary) {
            const ratingEl = document.createElement("div");
            ratingEl.className = "owner-rating-line";
            ratingEl.textContent = `Rating: ${o.rating_summary}`;
            card.appendChild(ratingEl);
          }

          if (o.links && o.links.length > 0) {
            const linksRow = document.createElement("div");
            linksRow.className = "schema-links-row";
            o.links.slice(0, 5).forEach((lnk) => {
              linksRow.appendChild(createSafeLinkEl(lnk.label, lnk.url, "schema-link-pill"));
            });
            card.appendChild(linksRow);
          }

          ownerGrid.appendChild(card);
        });
      }
    }

    // 2. Deduplicated Human-Readable Schema Summary Cards with Hyperlinks
    const grid = document.getElementById("structuredEntitiesGrid");
    if (grid) {
      grid.innerHTML = "";
      const summaries = structured.entity_summaries || [];
      const fallbackEntities = structured.validated_entities || [];

      if (summaries.length === 0 && fallbackEntities.length === 0) {
        grid.innerHTML = `<div class="text-muted" style="padding: 0.75rem;">No Schema.org structured data was found on this page.</div>`;
      } else if (summaries.length > 0) {
        summaries.forEach((ent) => {
          const card = document.createElement("div");
          card.className = "entity-card";

          const header = document.createElement("div");
          header.className = "entity-header";

          const typeName = document.createElement("span");
          typeName.className = "entity-type-badge";
          typeName.textContent = ent.schema_type;

          const status = document.createElement("span");
          status.className = `badge-subtle ${ent.is_valid ? "text-success" : "text-danger"}`;
          status.textContent = ent.is_valid ? "Valid" : "Needs Review";

          header.appendChild(typeName);
          if ((ent.name && runtimeLdNames.has(String(ent.name))) || ent.added_at_runtime) {
            const rtBadge = document.createElement("span");
            rtBadge.className = "badge-runtime-injected";
            rtBadge.textContent = "Added at Runtime";
            header.appendChild(rtBadge);
          }
          header.appendChild(status);
          card.appendChild(header);

          if (ent.name) {
            const titleDiv = document.createElement("div");
            titleDiv.className = "entity-summary-title";
            if (ent.primary_url && isSafeHref(ent.primary_url)) {
              titleDiv.appendChild(createSafeLinkEl(ent.name, ent.primary_url, "entity-title-link"));
            } else {
              titleDiv.textContent = ent.name;
            }
            card.appendChild(titleDiv);
          }

          const table = document.createElement("div");
          table.className = "entity-props-table";
          (ent.facts || []).forEach((fact) => {
            const row = document.createElement("div");
            row.className = "entity-prop-row";

            const pk = document.createElement("span");
            pk.className = "entity-prop-name";
            pk.textContent = fact.label;

            const pv = document.createElement("span");
            pv.className = "entity-prop-val";
            if (isSafeHref(fact.value)) {
              pv.appendChild(createSafeLinkEl(fact.value, fact.value, "schema-inline-link"));
            } else {
              pv.textContent = fact.value;
              pv.title = fact.value;
            }

            row.appendChild(pk);
            row.appendChild(pv);
            table.appendChild(row);
          });
          card.appendChild(table);

          if (ent.links && ent.links.length > 0) {
            const linksWrap = document.createElement("div");
            linksWrap.className = "schema-links-row";
            ent.links.slice(0, 6).forEach((lnk) => {
              linksWrap.appendChild(createSafeLinkEl(lnk.label, lnk.url, "schema-link-pill"));
            });
            card.appendChild(linksWrap);
          }

          grid.appendChild(card);
        });
      }
    }

    // 3. Connected Entities & References (Human-readable with clickable links)
    const graphList = document.getElementById("schemaGraphList");
    if (graphList) {
      graphList.innerHTML = "";
      const relSummaries = structured.relationship_summaries || [];
      if (relSummaries.length === 0) {
        graphList.innerHTML = `<div class="text-muted" style="padding: 0.5rem;">No linked entity relationships detected.</div>`;
      } else {
        relSummaries.forEach((rel) => {
          const item = document.createElement("div");
          item.className = "graph-edge-item";

          const relTag = document.createElement("span");
          relTag.className = "graph-rel-tag";
          relTag.textContent = rel.relationship_label;

          const desc = document.createElement("span");
          desc.textContent = `${rel.source_label} → `;
          if (rel.target_url && isSafeHref(rel.target_url)) {
            desc.appendChild(createSafeLinkEl(rel.target_label, rel.target_url, "schema-inline-link"));
          } else {
            const tgtSpan = document.createElement("span");
            tgtSpan.textContent = rel.target_label;
            desc.appendChild(tgtSpan);
          }

          item.appendChild(relTag);
          item.appendChild(desc);
          graphList.appendChild(item);
        });
      }
    }
  }

  /**
   * Module 5: Render Form Bot Discovery & Interaction Log
   */
  function renderFormBot(formBot) {
    if (!formBot) return;

    const countBadge = document.getElementById("formsCountBadge");
    if (countBadge) countBadge.textContent = `${formBot.forms_count || 0}`;

    const modeBadge = document.getElementById("botModeBadge");
    if (modeBadge) modeBadge.textContent = "Read-Only Check";

    const formsList = document.getElementById("discoveredFormsList");
    if (formsList) {
      formsList.innerHTML = "";
      const forms = formBot.forms || [];

      if (forms.length === 0) {
        formsList.innerHTML = `<div class="text-muted" style="padding: 0.75rem;">No HTML forms discovered on this webpage.</div>`;
      } else {
        forms.forEach((f) => {
          const box = document.createElement("div");
          box.className = "form-item-box";

          const header = document.createElement("div");
          header.className = "form-item-header";

          const title = document.createElement("span");
          title.className = "font-bold font-mono";
          title.textContent = `form#${f.form_id || "unnamed"}`;

          const methodTag = document.createElement("span");
          methodTag.className = `form-method-tag ${f.method}`;
          methodTag.textContent = f.method;

          header.appendChild(title);
          header.appendChild(methodTag);

          const chipsWrap = document.createElement("div");
          chipsWrap.className = "form-fields-chips";

          (f.fields || []).forEach((field) => {
            const chip = document.createElement("span");
            chip.className = "field-chip";
            chip.textContent = `${field.name || field.input_type} (${field.input_type})`;
            chipsWrap.appendChild(chip);
          });

          box.appendChild(header);
          box.appendChild(chipsWrap);
          formsList.appendChild(box);
        });
      }
    }

    // Interaction log
    const logList = document.getElementById("botInteractionLogList");
    if (logList) {
      logList.innerHTML = "";
      const logs = formBot.interaction_log || [];

      if (logs.length === 0) {
        logList.innerHTML = `<div class="text-muted" style="padding: 0.75rem;">No bot interactions recorded yet.</div>`;
      } else {
        logs.forEach((log) => {
          const item = document.createElement("div");
          item.className = "log-step-item";

          const header = document.createElement("div");
          header.className = "log-step-header";

          const action = document.createElement("span");
          action.className = "log-action-tag";
          action.textContent = `Step ${log.step_number}: ${log.action}`;

          const status = document.createElement("span");
          status.className = `log-status-badge ${log.status}`;
          status.textContent = log.status;

          header.appendChild(action);
          header.appendChild(status);

          const notes = document.createElement("div");
          notes.className = "log-notes";
          notes.textContent = log.notes;

          item.appendChild(header);
          item.appendChild(notes);
          logList.appendChild(item);
        });
      }
    }
  }

  let livePollTimer = null;
  let liveStreamRunId = 0;

  /**
   * Live Page Load Preview Initializer (15 Snapshots every 5 Seconds across 75 Seconds strictly)
   */
  function initLiveAuditSection(url) {
    if (!url) return;
    liveSnapshots = [];
    currentSnapIndex = 0;
    liveStreamRunId += 1;
    pausePlayback();
    if (livePollTimer) {
      clearInterval(livePollTimer);
      livePollTimer = null;
    }

    const addrEl = document.getElementById("livePreviewAddress");
    if (addrEl) addrEl.textContent = url;

    const statusBadge = document.getElementById("livePreviewStatusBadge");
    if (statusBadge) statusBadge.textContent = "Ready";

    const imgEl = document.getElementById("snapScreenshotImg");
    const placeholderEl = document.getElementById("snapScreenshotPlaceholder");
    if (imgEl) {
      imgEl.src = "";
      imgEl.classList.add("hidden");
    }
    if (placeholderEl) placeholderEl.classList.remove("hidden");

    const notice = document.getElementById("liveAuditStatusNotice");
    if (notice) {
      notice.innerHTML = `<span class="dot-indicator green"></span><span>Click "Start Live Preview" to watch how this page loads across 15 snapshots (5-second intervals, 75s total).</span>`;
    }
  }

  function refreshTimelineTicks() {
    const ticksWrap = document.getElementById("snapshotTimelineTicks");
    if (!ticksWrap) return;
    ticksWrap.innerHTML = "";
    liveSnapshots.forEach((snap, idx) => {
      const seg = document.createElement("div");
      seg.className = `timeline-tick-seg ${snap.mutation_count > 0 ? "mutated" : ""} ${idx === currentSnapIndex ? "active" : ""}`;
      const sec = snap.elapsed_seconds !== undefined ? Number(snap.elapsed_seconds).toFixed(1) : ((idx + 1) * 5).toFixed(1);
      seg.title = `Snapshot #${snap.snapshot_number} (${sec}s): ${snap.page_title}`;
      seg.addEventListener("click", () => {
        pausePlayback();
        seekSnapshot(idx);
      });
      ticksWrap.appendChild(seg);
    });
  }

  /**
   * Trigger Live Preview Session (15 Snapshots @ 5s intervals across 75s strictly)
   */
  async function runLiveAuditSession() {
    if (!currentAuditData || !currentAuditData.summary?.final_url) {
      showToast("Please run an initial audit first.");
      return;
    }

    const qState = getCurrentQuotaDisplay();
    if ((qState.remaining?.live ?? 1) <= 0) {
      openQuotaExceededModal("live", qState);
      return;
    }

    const targetUrl = currentAuditData.summary.final_url;
    const btn = document.getElementById("btnTriggerLiveAudit");
    const notice = document.getElementById("liveAuditStatusNotice");
    const statusBadge = document.getElementById("livePreviewStatusBadge");

    if (livePollTimer) {
      clearInterval(livePollTimer);
      livePollTimer = null;
    }
    liveSnapshots = [];
    currentSnapIndex = 0;

    if (btn) btn.disabled = true;
    if (statusBadge) statusBadge.textContent = "Capturing...";
    if (notice) {
      notice.innerHTML = `<span class="dot-indicator amber"></span><span>Starting backend Virtual Browser for 15 snapshots (5s per snapshot, 75s total)...</span>`;
    }

    try {
      const headers = { "Content-Type": "application/json" };
      if (dpgSessionToken) headers.Authorization = `Bearer ${dpgSessionToken}`;

      const res = await fetch("/api/live-audit/start", {
        method: "POST",
        headers,
        cache: "no-store",
        credentials: "same-origin",
        body: JSON.stringify({
          url: targetUrl,
          session_id: currentAuditData.session_id,
          stream_steps: true
        })
      });

      if (!res.ok) {
        const errBody = await res.json().catch(() => ({}));
        if (errBody.error_type === "QuotaExceeded") {
          if (errBody.quota) applyQuotaResponse(errBody.quota);
          updateQuotaAndAuthUI();
          if (statusBadge) statusBadge.textContent = "Quota Reached";
          if (notice) {
            notice.textContent = "";
            const dot = document.createElement("span");
            dot.className = "dot-indicator red";
            const msgSpan = document.createElement("span");
            msgSpan.textContent = errBody.error || "Live Preview quota reached for your active plan.";
            notice.append(dot, msgSpan);
          }
          if (btn) btn.disabled = false;
          openQuotaExceededModal(errBody.quota_kind || "live", errBody.quota || null, errBody.error);
          return;
        }
        throw new Error(errBody.error || `Preview request failed with status ${res.status}`);
      }

      const startData = await res.json();
      if (startData.quota_status) {
        applyQuotaResponse(startData.quota_status);
      } else {
        recordGuestUsage("live");
      }
      updateQuotaAndAuthUI();

      if (startData.status === "completed") {
        liveSnapshots = startData.snapshots || [];
        if (liveSnapshotScrubber) {
          liveSnapshotScrubber.max = Math.max(0, liveSnapshots.length - 1);
        }
        refreshTimelineTicks();
        seekSnapshot(0);
        startPlayback();
        if (statusBadge) statusBadge.textContent = "Completed";
        if (notice) {
          notice.innerHTML = `<span class="dot-indicator green"></span><span>Preview ready: ${liveSnapshots.length} snapshots captured across 75 seconds (5s intervals).</span>`;
        }
        if (btn) btn.disabled = false;
        showToast("Live preview captured successfully!");
        return;
      }

      const liveSessionId = startData.session_id;
      const liveToken = startData.live_token || "";

      // Mode 1: Serverless 5s step-by-step Chromium/Virtual streaming (strictly 15 x 5s = 75s)
      if (startData.status === "streaming_steps") {
        liveStreamRunId += 1;
        const activeRunId = liveStreamRunId;
        liveSnapshots = Array.isArray(startData.snapshots) ? [...startData.snapshots] : [];
        if (liveSnapshotScrubber) liveSnapshotScrubber.max = 14;
        if (liveSnapshots.length > 0) {
          refreshTimelineTicks();
          seekSnapshot(0);
          if (notice) {
            notice.innerHTML = `<span class="dot-indicator amber"></span><span>Backend Virtual Browser: Snapshot 1 of 15 captured (5.0s / 75.0s)...</span>`;
          }
        }

        const getBestPrevShotB64 = () => {
          for (let i = liveSnapshots.length - 1; i >= 0; i--) {
            if (liveSnapshots[i]?.capture_engine === "virtual_browser" && liveSnapshots[i]?.screenshot_b64) {
              return liveSnapshots[i].screenshot_b64;
            }
          }
          for (let i = liveSnapshots.length - 1; i >= 0; i--) {
            if (liveSnapshots[i]?.screenshot_b64) return liveSnapshots[i].screenshot_b64;
          }
          return "";
        };

        (async () => {
          let lastCycleStart = Date.now();
          for (let stepToFetch = liveSnapshots.length + 1; stepToFetch <= 15; stepToFetch += 1) {
            if (activeRunId !== liveStreamRunId) return;

            const elapsedSinceLast = Date.now() - lastCycleStart;
            const waitMs = Math.max(350, 5000 - elapsedSinceLast);
            await new Promise((resolve) => setTimeout(resolve, waitMs));
            if (activeRunId !== liveStreamRunId) return;

            lastCycleStart = Date.now();
            const elapsedLabel = (stepToFetch * 5).toFixed(1);
            if (notice) {
              notice.innerHTML = `<span class="dot-indicator amber"></span><span>Capturing live preview: Snapshot ${stepToFetch} of 15 (${elapsedLabel}s / 75.0s)...</span>`;
            }

            const prevShotB64 = getBestPrevShotB64();
            let stepData = null;

            for (let attempt = 0; attempt < 2; attempt += 1) {
              if (activeRunId !== liveStreamRunId) return;
              try {
                const stepRes = await fetch("/api/live-audit/step", {
                  method: "POST",
                  headers: { "Content-Type": "application/json" },
                  body: JSON.stringify({
                    session_id: liveSessionId,
                    live_token: liveToken,
                    url: targetUrl,
                    step: stepToFetch,
                    prev_screenshot_b64: prevShotB64
                  })
                });
                if (stepRes.status === 403) {
                  if (statusBadge) statusBadge.textContent = "Quota Reached";
                  if (btn) btn.disabled = false;
                  const qErr = await stepRes.json().catch(() => ({}));
                  if (qErr.quota) applyQuotaResponse(qErr.quota);
                  updateQuotaAndAuthUI();
                  openQuotaExceededModal("live", qErr.quota || null, qErr.error);
                  return;
                }
                if (stepRes.ok) {
                  stepData = await stepRes.json();
                  if (stepData && stepData.snapshot) break;
                }
              } catch (_) {}
              if (attempt === 0) {
                await new Promise((resolve) => setTimeout(resolve, 900));
              }
            }

            if (activeRunId !== liveStreamRunId) return;

            let snapObj = stepData?.snapshot || null;
            if (!snapObj) {
              const baseSnap = liveSnapshots[liveSnapshots.length - 1] || {};
              snapObj = {
                ...baseSnap,
                snapshot_number: stepToFetch,
                elapsed_seconds: stepToFetch * 5.0,
                screenshot_b64: prevShotB64 || baseSnap.screenshot_b64 || "",
                stage_label: baseSnap.stage_label || "Visual Continuity",
                content_changed: false,
                dom_metrics: baseSnap.dom_metrics || { elements: 0, links: 0, scripts: 0, styles: 0, images: 0, load_state: "interactive" }
              };
            }

            liveSnapshots.push(snapObj);
            if (liveSnapshotScrubber) {
              liveSnapshotScrubber.max = Math.max(0, liveSnapshots.length - 1);
            }
            refreshTimelineTicks();
            seekSnapshot(liveSnapshots.length - 1);
          }

          if (activeRunId !== liveStreamRunId) return;
          if (statusBadge) statusBadge.textContent = "Completed";
          if (notice) {
            notice.innerHTML = `<span class="dot-indicator green"></span><span>Live capture finished! All ${liveSnapshots.length} snapshots (5s intervals, 75s total) are ready to replay.</span>`;
          }
          if (btn) btn.disabled = false;
          showToast("All 15 live snapshots (75s) captured!");
        })();
        return;
      }

      // Mode 2: Real Playwright Virtual Browser background thread streaming
      let lastRenderedCount = 0;
      livePollTimer = setInterval(async () => {
        try {
          const pollRes = await fetch(`/api/live-audit/status/${encodeURIComponent(liveSessionId)}`);
          if (!pollRes.ok) return;
          const pollData = await pollRes.json();
          const incoming = pollData.snapshots || [];

          if (incoming.length > lastRenderedCount) {
            liveSnapshots = incoming;
            lastRenderedCount = incoming.length;
            if (liveSnapshotScrubber) {
              liveSnapshotScrubber.max = Math.max(0, liveSnapshots.length - 1);
            }
            refreshTimelineTicks();
            seekSnapshot(liveSnapshots.length - 1);
            const curSec = incoming[incoming.length - 1]?.elapsed_seconds ?? (liveSnapshots.length * 5);
            if (notice) {
              notice.innerHTML = `<span class="dot-indicator amber"></span><span>Capturing live preview: Snapshot ${liveSnapshots.length} of 15 (${Number(curSec).toFixed(0)}s / 75s)...</span>`;
            }
          }

          if (pollData.status === "completed") {
            clearInterval(livePollTimer);
            livePollTimer = null;
            liveSnapshots = incoming;
            if (liveSnapshotScrubber) {
              liveSnapshotScrubber.max = Math.max(0, liveSnapshots.length - 1);
            }
            refreshTimelineTicks();
            if (statusBadge) statusBadge.textContent = "Completed";
            if (notice) {
              notice.innerHTML = `<span class="dot-indicator green"></span><span>Live capture finished! All ${liveSnapshots.length} snapshots (5s intervals, 75s total) are ready to replay.</span>`;
            }
            if (btn) btn.disabled = false;
            showToast("All 15 live snapshots captured!");
          }
        } catch (pollErr) {
          // Wait for next poll tick
        }
      }, 2000);
    } catch (err) {
      if (statusBadge) statusBadge.textContent = "Unavailable";
      if (notice) {
        notice.innerHTML = `<span class="dot-indicator red"></span><span>Live preview could not start (${err.message}). Please try again.</span>`;
      }
      if (btn) btn.disabled = false;
      showToast("Live preview encountered an issue.");
    }
  }

  function seekSnapshot(idx) {
    if (!liveSnapshots || liveSnapshots.length === 0) return;
    idx = Math.max(0, Math.min(liveSnapshots.length - 1, idx));
    currentSnapIndex = idx;
    renderSnapshot(idx);
  }

  function renderSnapshot(idx) {
    const snap = liveSnapshots[idx];
    if (!snap) return;

    if (liveSnapshotScrubber) liveSnapshotScrubber.value = idx;

    const sec = snap.elapsed_seconds !== undefined ? Number(snap.elapsed_seconds).toFixed(1) : ((idx + 1) * 5).toFixed(1);
    const totalCount = Math.max(15, liveSnapshots.length || 15);

    const timeIndicator = document.getElementById("snapshotTimestampIndicator");
    if (timeIndicator) {
      timeIndicator.textContent = `${sec}s / 75.0s \u2022 Snapshot ${idx + 1} of ${totalCount}`;
    }

    // Show backend-captured virtual screenshot
    const imgEl = document.getElementById("snapScreenshotImg");
    const placeholderEl = document.getElementById("snapScreenshotPlaceholder");
    if (imgEl && snap.screenshot_b64) {
      imgEl.src = snap.screenshot_b64;
      imgEl.classList.remove("hidden");
      if (placeholderEl) placeholderEl.classList.add("hidden");
    }

    const titleEl = document.getElementById("snapPageTitle");
    if (titleEl) titleEl.textContent = snap.page_title || "(No title shown)";

    const elemEl = document.getElementById("snapElementCount");
    if (elemEl) elemEl.textContent = `${snap.dom_element_count || 0} elements`;

    const elapsedEl = document.getElementById("snapElapsedTime");
    if (elapsedEl) elapsedEl.textContent = `${sec} seconds`;

    const readyEl = document.getElementById("snapReadyState");
    if (readyEl) {
      const rs = (snap.dom_ready_state || "complete").toLowerCase();
      readyEl.textContent = rs === "complete" ? "Loaded" : (rs === "interactive" ? "Interactive" : "Loading");
    }

    const mutBadge = document.getElementById("snapshotMutationBadge");
    if (mutBadge) {
      if (snap.mutation_count > 0) {
        mutBadge.textContent = "Content Updated";
        mutBadge.style.background = "var(--warning-bg)";
        mutBadge.style.color = "var(--warning-text)";
      } else {
        mutBadge.textContent = "Page Stable";
        mutBadge.style.background = "var(--bg-subtle)";
        mutBadge.style.color = "var(--text-muted)";
      }
    }

    // Highlight active tick
    const ticks = document.querySelectorAll(".timeline-tick-seg");
    ticks.forEach((t, i) => {
      if (i === idx) t.classList.add("active");
      else t.classList.remove("active");
    });
  }

  function togglePlayback() {
    if (isPlaying) {
      pausePlayback();
    } else {
      startPlayback();
    }
  }

  function startPlayback() {
    if (!liveSnapshots || liveSnapshots.length === 0) return;
    isPlaying = true;
    updatePlayPauseButton();

    if (playbackTimer) clearInterval(playbackTimer);
    playbackTimer = setInterval(() => {
      if (currentSnapIndex >= liveSnapshots.length - 1) {
        pausePlayback();
        return;
      }
      seekSnapshot(currentSnapIndex + 1);
    }, 900); // Smooth replay across 15 snapshots
  }

  function pausePlayback() {
    isPlaying = false;
    updatePlayPauseButton();
    if (playbackTimer) {
      clearInterval(playbackTimer);
      playbackTimer = null;
    }
  }

  function updatePlayPauseButton() {
    const icon = document.getElementById("playPauseIcon");
    if (!icon) return;
    if (isPlaying) {
      icon.innerHTML = `<rect x="6" y="4" width="4" height="16"></rect><rect x="14" y="4" width="4" height="16"></rect>`;
    } else {
      icon.innerHTML = `<polygon points="5 3 19 12 5 21 5 3"></polygon>`;
    }
  }

  /**
   * Export Source Bundle as ZIP
   */
  async function exportSourceBundleAsZip() {
    if (!currentAuditData || !currentAuditData.summary?.final_url) {
      showToast("Please run an audit before downloading the source bundle.");
      return;
    }

    try {
      showToast("Generating public source bundle ZIP...");
      const res = await fetch("/api/export/source-zip", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url: currentAuditData.summary.final_url })
      });

      if (!res.ok) throw new Error("Failed to export source ZIP");

      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      const host = new URL(currentAuditData.summary.final_url).hostname.replace(/[^a-z0-9]/gi, "_");
      a.href = url;
      a.download = `source-bundle-${host}.zip`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
      showToast("Source code bundle downloaded!");
    } catch (e) {
      showToast("Failed to download source bundle.");
    }
  }

  async function getCombinedHistoryRecords() {
    const ownerUid = getActiveOwnerUid();
    const localList = await AuditHistoryDB.getScopedAudits(ownerUid);
    const mergedMap = new Map();

    if (dpgSessionToken && ownerUid !== "guest") {
      const { ok, data } = await dpgProxyFetch("api/url-analyzer/audits", { method: "GET" });
      if (ok && Array.isArray(data.audits)) {
        for (const a of data.audits) {
          let parsedRaw = null;
          if (typeof a.rawJson === "string" && a.rawJson.trim()) {
            try { parsedRaw = JSON.parse(a.rawJson); } catch (_) { parsedRaw = null; }
          }
          const sessionSlug = (parsedRaw && (parsedRaw.session_slug || parsedRaw.id)) || a.session_slug || a.id;
          const rec = {
            id: sessionSlug,
            cloudId: a.id || a.auditId,
            session_slug: sessionSlug,
            owner_uid: ownerUid,
            url: (parsedRaw && parsedRaw.url) || a.url,
            slug: (parsedRaw && parsedRaw.slug) || "",
            title: a.title || (parsedRaw && parsedRaw.data?.metadata?.title) || a.url,
            timestamp: Number((parsedRaw && parsedRaw.timestamp) || a.timestamp || Date.now()),
            created_at: (parsedRaw && parsedRaw.created_at) || a.created_at || (a.timestamp ? new Date(a.timestamp).toLocaleString() : "Synced"),
            overall_score: Number(parsedRaw?.overall_score ?? a.score ?? 0),
            overall_rating: (parsedRaw && parsedRaw.overall_rating) || a.grade || "Rated",
            data: (parsedRaw && parsedRaw.data) || a.reportSnapshot || null
          };
          if (rec.data) {
            await AuditHistoryDB.upsertRecord({
              id: rec.id,
              session_slug: rec.session_slug,
              owner_uid: ownerUid,
              url: rec.url,
              slug: rec.slug,
              timestamp: rec.timestamp,
              created_at: rec.created_at,
              overall_score: rec.overall_score,
              overall_rating: rec.overall_rating,
              data: rec.data
            }, ownerUid);
          }
          const key = rec.session_slug || rec.id;
          if (key && !mergedMap.has(key)) mergedMap.set(key, rec);
        }
      }
    }

    for (const s of localList || []) {
      const key = s.session_slug || s.id;
      if (key && !mergedMap.has(key)) {
        mergedMap.set(key, {
          ...s,
          owner_uid: s.owner_uid || ownerUid,
          title: s.data?.metadata?.title || s.url
        });
      }
    }

    const finalList = Array.from(mergedMap.values());
    finalList.sort((a, b) => Number(b.timestamp || 0) - Number(a.timestamp || 0));
    return finalList;
  }

  /**
   * Audit History Modal (Responsive Visual Card View with Cloud Firestore Sync)
   */
  async function openHistoryModal() {
    if (!historyModal || !historyListContainer) return;
    historyModal.classList.remove("hidden");
    historyListContainer.innerHTML = `<div class="text-muted" style="padding: 1rem;">Loading saved reports...</div>`;

    try {
      const sessions = await getCombinedHistoryRecords();

      if (sessions.length === 0) {
        historyListContainer.innerHTML = `<div class="text-muted" style="padding: 1rem;">No saved reports yet. Check any website to save your first report!</div>`;
        return;
      }

      historyListContainer.innerHTML = "";
      sessions.forEach((s) => {
        const item = document.createElement("div");
        item.className = "history-item";

        const rawUrl = s.url || s.final_url || s.submitted_url || "https://example.com";
        let host = rawUrl;
        try { host = new URL(rawUrl).hostname; } catch (_) {}

        const scoreVal = Number(s.overall_score || 0);
        const scoreTier = scoreVal >= 80 ? "good" : (scoreVal >= 50 ? "fair" : "poor");
        const modeText = (s.data?.crawl_mode === "deep" || s.data?.site_architecture) ? "Full Review" : "Quick Check";

        const openAuditRecord = () => {
          historyModal.classList.add("hidden");
          const noticeBanner = document.getElementById("invalidKeyBanner");
          if (noticeBanner) noticeBanner.remove();
          const hero = document.getElementById("auditInputSection");
          if (hero) hero.style.display = "";

          if (s.data) {
            currentAuditData = s.data;
            currentAuditOwnerUid = getActiveOwnerUid();
            const reportsPath = s.data.routing?.reports_path || `/reports/${s.session_slug || s.id}`;
            window.history.pushState({ type: "report", slug: s.session_slug }, "", reportsPath);
            renderDashboard(s.data);
            resultsDashboard.classList.remove("hidden");
            resultsDashboard.scrollIntoView({ behavior: "smooth", block: "start" });
            showToast("Saved report opened.");
          } else {
            urlInput.value = rawUrl;
            runAudit(urlInput.value);
          }
        };

        const cardTop = document.createElement("div");
        cardTop.className = "hist-card-top";

        const badgesLeft = document.createElement("div");
        badgesLeft.className = "hist-badges-row";

        const domainChip = document.createElement("span");
        domainChip.className = "hist-domain-chip";
        domainChip.textContent = host;

        const modeChip = document.createElement("span");
        modeChip.className = "hist-mode-chip";
        modeChip.textContent = modeText;

        badgesLeft.appendChild(domainChip);
        badgesLeft.appendChild(modeChip);

        const scoreEl = document.createElement("span");
        scoreEl.className = `hist-score ${scoreTier}`;
        scoreEl.textContent = `${scoreVal}/100`;

        cardTop.appendChild(badgesLeft);
        cardTop.appendChild(scoreEl);

        const titleEl = document.createElement("div");
        titleEl.className = "hist-title-line";
        titleEl.textContent = s.title && s.title !== rawUrl ? s.title : host;

        const urlEl = document.createElement("div");
        urlEl.className = "hist-url";
        urlEl.textContent = rawUrl;

        const cardBottom = document.createElement("div");
        cardBottom.className = "hist-card-bottom";

        const metaEl = document.createElement("div");
        metaEl.className = "hist-meta";
        metaEl.textContent = `${s.created_at || "Recent"} \u2022 ${s.overall_rating || "Rated"}`;

        const actionsWrap = document.createElement("div");
        actionsWrap.className = "history-item-actions";

        const openBtn = document.createElement("button");
        openBtn.type = "button";
        openBtn.className = "btn-hist-open";
        openBtn.textContent = "Open";
        openBtn.addEventListener("click", (ev) => {
          ev.stopPropagation();
          openAuditRecord();
        });

        const delBtn = document.createElement("button");
        delBtn.type = "button";
        delBtn.className = "btn-hist-delete";
        delBtn.title = "Delete this audit record";
        delBtn.textContent = "Delete";
        delBtn.addEventListener("click", async (ev) => {
          ev.stopPropagation();
          const ok = await CustomModal.confirm("Delete Audit", `Remove saved audit for ${host}?`);
          if (!ok) return;
          if (dpgSessionToken && (s.cloudId || s.session_slug)) {
            await dpgProxyFetch(`api/url-analyzer/audits/${encodeURIComponent(s.cloudId || s.session_slug)}`, { method: "DELETE" });
          }
          if (s.session_slug || s.id) {
            await AuditHistoryDB.deleteAudit(s.session_slug || s.id);
          }
          await syncHistoryButtonVisibility();
          await openHistoryModal();
          showToast("Audit deleted.");
        });

        actionsWrap.appendChild(openBtn);
        actionsWrap.appendChild(delBtn);

        cardBottom.appendChild(metaEl);
        cardBottom.appendChild(actionsWrap);

        item.appendChild(cardTop);
        item.appendChild(titleEl);
        item.appendChild(urlEl);
        item.appendChild(cardBottom);
        item.addEventListener("click", openAuditRecord);

        historyListContainer.appendChild(item);
      });
    } catch (err) {
      historyListContainer.innerHTML = `<div class="text-danger" style="padding: 1rem;">Unable to load saved reports.</div>`;
    }
  }

  async function syncHistoryButtonVisibility() {
    if (!btnNavHistory) return;
    try {
      const records = await getCombinedHistoryRecords();
      if (records && records.length > 0) {
        btnNavHistory.classList.remove("hidden");
      } else {
        btnNavHistory.classList.add("hidden");
      }
    } catch (e) {
      // Leave button state untouched if storage unavailable
    }
  }

  // Clear All History Handler
  if (btnClearAllHistory) {
    btnClearAllHistory.addEventListener("click", async () => {
      const confirmed = await CustomModal.confirm(
        "Clear Audit History",
        "Are you sure you want to delete all saved website audit records?"
      );
      if (confirmed) {
        const ownerUid = getActiveOwnerUid();
        if (dpgSessionToken) {
          await dpgProxyFetch("api/url-analyzer/audits/clear", { method: "POST" });
        }
        await AuditHistoryDB.deleteAuditsByOwner(ownerUid);
        await syncHistoryButtonVisibility();
        if (historyListContainer) {
          historyListContainer.innerHTML = `<div class="text-muted" style="padding: 1rem;">All audit history has been cleared.</div>`;
        }
        showToast("Audit history cleared.");
      }
    });
  }

  let activeRedirectTimer = null;

  /**
   * Handle Initial Routing for Real URLs (/history, /analyzing/... and /reports/...)
   * Enforces backend token authentication before running any audit.
   */
  async function handleInitialRoute() {
    // Sync header Audit History button visibility on initial load
    await syncHistoryButtonVisibility();

    // 0. Check if server already marked session key or report as invalid/missing
    const invalidKeyBanner = document.getElementById("invalidKeyBanner");
    if (invalidKeyBanner || window.__INVALID_KEY_ERROR__) {
      startRedirectCountdown(window.__REDIRECT_DELAY__ || 5);
      return;
    }

    const pathname = window.location.pathname;

    // Auto-toggle Audit History on /history
    if (pathname === "/history" || pathname === "/history/" || window.__AUTO_OPEN_HISTORY__) {
      await openHistoryModal(true);
      return;
    }

    if (pathname.startsWith("/reports/")) {
      const sessionSlug = pathname.replace("/reports/", "").trim();
      if (!sessionSlug) {
        await renderMissingHistoryScreen();
        return;
      }

      const ownerUid = getActiveOwnerUid();
      let cached = await AuditHistoryDB.getAuditForOwner(sessionSlug, ownerUid);
      if (!cached && dpgSessionToken && ownerUid !== "guest") {
        const res = await dpgProxyFetch(`api/url-analyzer/audits/by-slug?slug=${encodeURIComponent(sessionSlug)}`, { method: "GET" });
        const aud = res.ok && res.data?.audit ? res.data.audit : null;
        if (aud) {
          let parsedRaw = null;
          if (typeof aud.rawJson === "string" && aud.rawJson.trim()) {
            try { parsedRaw = JSON.parse(aud.rawJson); } catch (_) { parsedRaw = null; }
          }
          cached = (parsedRaw && parsedRaw.data) || aud.reportSnapshot || null;
          if (cached && parsedRaw) {
            await AuditHistoryDB.upsertRecord({ ...parsedRaw, owner_uid: ownerUid }, ownerUid);
          }
        }
      }
      if (cached) {
        currentAuditData = cached;
        currentAuditOwnerUid = ownerUid;
        renderDashboard(cached);
        resultsDashboard.classList.remove("hidden");
        showToast("Loaded saved report.");
        return;
      } else {
        await renderMissingHistoryScreen();
        return;
      }
    } else if (pathname.startsWith("/analyzing/")) {
      const sessionSlug = pathname.replace("/analyzing/", "").trim();
      if (!sessionSlug) return;

      // Check local single-use history before hitting backend
      const actMatch = sessionSlug.match(/^(act_[a-f0-9_]+)-/i);
      if (actMatch && isActionConsumedLocally(actMatch[1])) {
        renderExpiredTokenScreen("This audit action token was already used for an audit. Each token works for one audit only.");
        return;
      }

      // Cryptographically validate session token with backend before any audit
      try {
        const valRes = await fetch("/api/session/validate-token", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ session_slug: sessionSlug, check_single_use: true })
        });

        if (!valRes.ok) {
          const errData = await valRes.json().catch(() => ({}));
          if (errData.error_type === "TokenExpiredOrUsed") {
            renderExpiredTokenScreen(errData.reason);
          } else {
            renderInvalidKeyScreen(errData.reason || "Invalid, forged, or expired authorization key.");
          }
          return;
        }

        const valData = await valRes.json();
        const meta = valData.meta || {};
        const domain = (meta.slug || "").replace(/_/g, ".");
        if (domain) {
          urlInput.value = `https://${domain}`;
          runAudit(`https://${domain}`, meta.action_id, meta.token_id, sessionSlug);
        }
      } catch (err) {
        renderInvalidKeyScreen("Authorization validation failed. Returning to homepage.");
      }
    }
  }

  function startRedirectCountdown(seconds = 5) {
    if (activeRedirectTimer) {
      clearInterval(activeRedirectTimer);
      activeRedirectTimer = null;
    }
    let count = seconds;
    const countEl = document.getElementById("invalidKeyCountdown");
    if (countEl) countEl.textContent = count;

    activeRedirectTimer = setInterval(() => {
      count -= 1;
      if (countEl) countEl.textContent = count;
      if (count <= 0) {
        clearInterval(activeRedirectTimer);
        activeRedirectTimer = null;
        window.location.href = "/";
      }
    }, 1000);
  }

  function renderNoticeBanner({ badge, title, message, showHistoryBtn = false }) {
    const main = document.querySelector(".main-content");
    const existing = document.getElementById("invalidKeyBanner");
    if (existing) existing.remove();

    const section = document.createElement("section");
    section.className = "invalid-key-section container";
    section.id = "invalidKeyBanner";
    section.innerHTML = `
      <div class="invalid-key-card">
        <div class="invalid-key-icon-wrap">
          <svg class="invalid-key-svg" width="36" height="36" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"></path>
            <line x1="12" y1="9" x2="12" y2="13"></line>
            <line x1="12" y1="17" x2="12.01" y2="17"></line>
          </svg>
        </div>
        <div class="invalid-key-badge"></div>
        <h2 class="invalid-key-title"></h2>
        <p class="invalid-key-desc"></p>
        <div class="invalid-key-timer">
          <span class="timer-spinner"></span>
          Redirecting to homepage in <strong id="invalidKeyCountdown" class="countdown-highlight">5</strong> seconds...
        </div>
        <div class="invalid-key-actions">
          <a href="/" class="btn btn-primary btn-sm">Return to Homepage Immediately</a>
          ${showHistoryBtn ? '<button type="button" class="btn btn-outline btn-sm" id="btnMissingViewHistory">View Saved History</button>' : ""}
        </div>
      </div>
    `;

    section.querySelector(".invalid-key-badge").textContent = badge;
    section.querySelector(".invalid-key-title").textContent = title;
    section.querySelector(".invalid-key-desc").textContent = message;

    const histBtn = section.querySelector("#btnMissingViewHistory");
    if (histBtn) {
      histBtn.addEventListener("click", () => {
        if (activeRedirectTimer) {
          clearInterval(activeRedirectTimer);
          activeRedirectTimer = null;
        }
        openHistoryModal(false);
      });
    }

    const hero = document.getElementById("auditInputSection");
    if (hero) hero.style.display = "none";
    if (resultsDashboard) resultsDashboard.classList.add("hidden");
    if (loaderSection) loaderSection.classList.add("hidden");

    if (main) {
      main.insertBefore(section, main.firstChild);
    }
    startRedirectCountdown(5);
  }

  function renderInvalidKeyScreen(reason) {
    renderNoticeBanner({
      badge: "Security Access Violation",
      title: "Invalid Authorization Key",
      message: reason || "The provided action-id or token-id is forged, expired, or invalid. Manual URL manipulation is not permitted.",
      showHistoryBtn: false
    });
  }

  function renderExpiredTokenScreen(reason) {
    document.title = "Action Token Expired | AI URL Analyzer";
    renderNoticeBanner({
      badge: "Action Token Expired",
      title: "Action Token Expired",
      message: reason || "This audit action token has already been used for a single audit and cannot be reused. Please start a fresh scan from the homepage.",
      showHistoryBtn: false
    });
  }

  async function renderMissingHistoryScreen() {
    let hasOtherRecords = false;
    try {
      const all = await AuditHistoryDB.getScopedAudits(getActiveOwnerUid());
      hasOtherRecords = Array.isArray(all) && all.length > 0;
    } catch (e) {
      hasOtherRecords = false;
    }

    document.title = "Audit History Not Found | AI URL Analyzer";
    renderNoticeBanner({
      badge: "Saved Record Missing",
      title: "Audit History Not Found",
      message: "No saved report matches this web address in your browser storage. Saved audit reports stay privately on the device where they were run, or your history may have been cleared.",
      showHistoryBtn: hasOtherRecords
    });
  }

  window.addEventListener("popstate", handleInitialRoute);
  async function exportAuditAsJson() {
    if (!currentAuditData) return;
    try {
      const res = await fetch("/api/export/json", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(currentAuditData)
      });
      const exportJson = await res.json();

      const blob = new Blob([JSON.stringify(exportJson, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      const host = new URL(currentAuditData.summary.final_url).hostname.replace(/[^a-z0-9]/gi, "_");
      a.href = url;
      a.download = `seo-audit-${host}.json`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
      showToast("Audit exported as JSON!");
    } catch (e) {
      showToast("Failed to export JSON report.");
    }
  }

  /**
   * Temporary Toast Notification
   */
  function showToast(msg) {
    toastMessage.textContent = msg;
    toastNotification.classList.remove("hidden");
    setTimeout(() => {
      toastNotification.classList.add("hidden");
    }, 2800);
  }

  updateQuotaAndAuthUI();
  loadInitialEnvironment();
  refreshDpgAccountAndSync();
  handleInitialRoute();
});
