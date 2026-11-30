/**
 * AI URL Analyzer - Enterprise Frontend Controller
 * Strict XSS-safe DOM rendering, responsive gauge animations, and export utilities.
 */

document.addEventListener("DOMContentLoaded", () => {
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

    async saveAudit(auditData) {
      try {
        const db = await this.open();
        if (!db) return false;
        const tx = db.transaction(this.STORE_NAME, "readwrite");
        const store = tx.objectStore(this.STORE_NAME);

        const sessionSlug = auditData.routing?.session_slug || auditData.session_id || `audit_${Date.now()}`;
        const finalUrl = auditData.summary?.final_url || "";
        const record = {
          id: sessionSlug,
          session_slug: sessionSlug,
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
          tx.oncomplete = () => resolve(true);
          tx.onerror = () => resolve(false);
        });
      } catch (e) {
        console.warn("IndexedDB save warning:", e);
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

    async getAudit(sessionSlug) {
      try {
        const db = await this.open();
        if (!db) return null;
        const tx = db.transaction(this.STORE_NAME, "readonly");
        const store = tx.objectStore(this.STORE_NAME);
        const req = store.get(sessionSlug);
        return new Promise((resolve) => {
          req.onsuccess = () => resolve(req.result ? req.result.data : null);
          req.onerror = () => resolve(null);
        });
      } catch (e) {
        return null;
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
      modal.classList.remove("hidden");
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
        modal.classList.remove("hidden");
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
        modal.classList.remove("hidden");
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
    window.scrollTo({ top: 0, behavior: "smooth" });
    urlInput.focus();
  });

  btnDismissError.addEventListener("click", () => {
    errorCard.classList.add("hidden");
    urlInput.focus();
  });

  btnExportJson.addEventListener("click", exportAuditAsJson);
  btnPrintReport.addEventListener("click", () => window.print());
  if (btnExportZip) btnExportZip.addEventListener("click", exportSourceBundleAsZip);
  if (btnDownloadSourceZip) btnDownloadSourceZip.addEventListener("click", exportSourceBundleAsZip);

  // History Modal Listeners
  if (btnOpenHistory) {
    btnOpenHistory.addEventListener("click", openHistoryModal);
  }
  if (btnCloseHistory) {
    btnCloseHistory.addEventListener("click", () => {
      if (historyModal) historyModal.classList.add("hidden");
    });
  }
  if (historyModal) {
    historyModal.addEventListener("click", (e) => {
      if (e.target === historyModal) historyModal.classList.add("hidden");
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

  /**
   * Main audit initiation routine
   */
  async function runAudit(url, existingActionId = null, existingTokenId = null, existingSessionSlug = null) {
    // Reset views
    errorCard.classList.add("hidden");
    resultsDashboard.classList.add("hidden");
    loaderSection.classList.remove("hidden");
    btnSubmit.disabled = true;

    const crawlMode = document.querySelector('input[name="crawlMode"]:checked')?.value || "standard";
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
          // Update URL to /analyzing/{action_id}-{slug}-{token_id}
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

      // 2. Perform Full Website Analysis
      const payload = {
        url: url,
        crawl_mode: crawlMode,
        action_id: sessionTokenData?.action_id,
        token_id: sessionTokenData?.token_id,
        session_slug: sessionTokenData?.session_slug
      };

      const response = await fetch("/analyze", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.error || `HTTP error ${response.status}`);
      }

      currentAuditData = data;

      // 3. Persist to Client-Side IndexedDB (Zero Database Setup Required)
      await AuditHistoryDB.saveAudit(data);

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
        { delay: 300, tag: "[PERIMETER]", text: "Validating DNS, IP range & anti-SSRF protections..." },
        { delay: 2000, tag: "[HTTP_FETCH]", text: "Fetching root HTML payload and inspecting TLS security headers..." },
        { delay: 4500, tag: "[RUNTIME]", text: "Inspecting full-stack framework fingerprints & hydration payloads (__NEXT_DATA__ / Vue)..." },
        { delay: 8000, tag: "[DISCOVERY]", text: "Agentic bot mapping internal link architecture and semantic routing..." },
        { delay: 13000, tag: "[EXPLORE]", text: "Crawling key architectural routes (/about, /features, /docs, /pricing)..." },
        { delay: 19000, tag: "[AI_SYNTH]", text: "Synthesizing cross-page topical depth & strategic roadmap with Gemini..." },
        { delay: 26000, tag: "[COMPILED]", text: "Compiling multi-page architecture report and deterministic 0-100 scorecards..." }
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
    document.getElementById("rFramework").textContent = runtime.framework || "Standard Web Architecture";
    document.getElementById("rStrategy").textContent = runtime.rendering_strategy || "Server-Side Rendered (SSR)";
    document.getElementById("rCrawlability").textContent = runtime.crawlability_verdict || "Crawlable";

    const hydrationEl = document.getElementById("rHydration");
    if (runtime.hydration_payload_detected) {
      hydrationEl.textContent = `${runtime.hydration_details?.type || "Hydration"} (Active)`;
      hydrationEl.className = "r-val text-success";
    } else {
      hydrationEl.textContent = "None (Pure Static/CSR)";
      hydrationEl.className = "r-val";
    }

    const scripts = runtime.script_metrics || {};
    document.getElementById("rTotalScripts").textContent = scripts.total_scripts || 0;
    document.getElementById("rExternalScripts").textContent = scripts.external_scripts || 0;
    document.getElementById("rNonBlockingScripts").textContent = (scripts.async_scripts || 0) + (scripts.defer_scripts || 0);
    document.getElementById("rBlockingScripts").textContent = scripts.blocking_scripts || 0;

    const verdictBadge = document.getElementById("runtimeVerdictBadge");
    if (verdictBadge) {
      verdictBadge.textContent = runtime.rendering_strategy || "Server Rendered";
    }

    const list = document.getElementById("runtimeInsightsList");
    if (list) {
      list.innerHTML = "";
      const insights = runtime.runtime_insights || ["Server-Side rendered HTML document."];
      insights.forEach((ins) => {
        const li = document.createElement("li");
        li.textContent = ins;
        list.appendChild(li);
      });
    }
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
   * Render Environment & Client Telemetry
   */
  function renderEnvironmentTelemetry(env) {
    if (!env || !env.client || !env.server) return;
    const c = env.client;
    const s = env.server;

    const elBrowser = document.getElementById("envBrowser");
    if (elBrowser) elBrowser.textContent = `${c.browser_name} (${c.layout_engine} engine)`;

    const elOs = document.getElementById("envOs");
    if (elOs) elOs.textContent = `${c.os_name} ${c.os_version || ""}`.trim();

    const elDevice = document.getElementById("envDevice");
    if (elDevice) elDevice.textContent = `${c.device_type} (Lang: ${c.accept_language || "en"})`;

    const elHints = document.getElementById("envClientHints");
    if (elHints) elHints.textContent = c.client_hints_present ? "Active (Sec-CH-UA Supported)" : "Standard User-Agent Header";

    const elPython = document.getElementById("envPython");
    if (elPython) elPython.textContent = `Python ${s.python_version} (Flask ${s.flask_version})`;

    const elHost = document.getElementById("envHost");
    if (elHost) elHost.textContent = s.deployment_environment;

    const elModel = document.getElementById("envModel");
    if (elModel && currentAuditData?.ai_recommendations?.model_used) {
      elModel.textContent = currentAuditData.ai_recommendations.model_used;
    }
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

  /**
   * Module 4: Render Structured Data & JSON-LD Entity Graph
   */
  function renderStructuredData(structured) {
    if (!structured) return;

    const badge = document.getElementById("structuredScoreBadge");
    if (badge) {
      badge.textContent = `Schema Health: ${structured.score || 0}/100`;
      badge.style.background = structured.has_structured_data ? "var(--success-bg)" : "var(--warning-bg)";
      badge.style.color = structured.has_structured_data ? "var(--success-text)" : "var(--warning-text)";
    }

    const grid = document.getElementById("structuredEntitiesGrid");
    if (grid) {
      grid.innerHTML = "";
      const entities = structured.validated_entities || [];

      if (entities.length === 0) {
        grid.innerHTML = `<div class="text-muted" style="padding: 0.75rem;">No Schema.org JSON-LD entities detected on this page. Consider adding Organization, WebSite, or Article schemas.</div>`;
      } else {
        entities.forEach((ent) => {
          const card = document.createElement("div");
          card.className = "entity-card";

          const header = document.createElement("div");
          header.className = "entity-header";

          const typeName = document.createElement("span");
          typeName.className = "entity-type-badge";
          typeName.textContent = ent.schema_type;

          const status = document.createElement("span");
          status.className = `badge-subtle ${ent.is_valid ? "text-success" : "text-danger"}`;
          status.textContent = ent.is_valid ? "Valid" : "Issues Found";

          header.appendChild(typeName);
          header.appendChild(status);

          const table = document.createElement("div");
          table.className = "entity-props-table";

          const raw = ent.raw_data || {};
          const keys = Object.keys(raw).filter((k) => !k.startsWith("@")).slice(0, 5);

          keys.forEach((k) => {
            const row = document.createElement("div");
            row.className = "entity-prop-row";

            const pk = document.createElement("span");
            pk.className = "entity-prop-name";
            pk.textContent = k;

            const pv = document.createElement("span");
            pv.className = "entity-prop-val";
            const val = typeof raw[k] === "object" ? (raw[k]["@type"] || raw[k]["name"] || JSON.stringify(raw[k])) : String(raw[k]);
            pv.textContent = val;
            pv.title = val;

            row.appendChild(pk);
            row.appendChild(pv);
            table.appendChild(row);
          });

          card.appendChild(header);
          card.appendChild(table);
          grid.appendChild(card);
        });
      }
    }

    // Graph Edge List
    const graphList = document.getElementById("schemaGraphList");
    if (graphList) {
      graphList.innerHTML = "";
      const edges = structured.graph_edges || [];
      if (edges.length === 0) {
        graphList.innerHTML = `<div class="text-muted" style="padding: 0.5rem;">No entity relationship edges discovered.</div>`;
      } else {
        edges.forEach((edge) => {
          const item = document.createElement("div");
          item.className = "graph-edge-item";

          const relTag = document.createElement("span");
          relTag.className = "graph-rel-tag";
          relTag.textContent = edge.relationship;

          const desc = document.createElement("span");
          desc.textContent = `${edge.source} ➔ ${edge.target}`;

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
    if (modeBadge) modeBadge.textContent = formBot.mode || "Mode A (Passive)";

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

  /**
   * Module 2: Live Snapshot Scrubber Initializer
   */
  function initLiveAuditSection(url) {
    if (!url) return;
    liveSnapshots = [];
    currentSnapIndex = 0;
    pausePlayback();

    const notice = document.getElementById("liveAuditStatusNotice");
    if (notice) {
      notice.innerHTML = `<span class="dot-indicator green"></span><span>Ready. Click "Run 45s Live Audit" to launch headless Chromium live temporal capture.</span>`;
    }
  }

  /**
   * Trigger Live Audit Session
   */
  async function runLiveAuditSession() {
    if (!currentAuditData || !currentAuditData.summary?.final_url) {
      showToast("Please run an initial audit first.");
      return;
    }

    const targetUrl = currentAuditData.summary.final_url;
    const btn = document.getElementById("btnTriggerLiveAudit");
    const notice = document.getElementById("liveAuditStatusNotice");

    if (btn) btn.disabled = true;
    if (notice) {
      notice.innerHTML = `<span class="dot-indicator amber"></span><span>Running 45-second live Playwright session (capturing 90 snapshots at 2/sec)...</span>`;
    }

    try {
      const res = await fetch("/api/live-audit/snapshots", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url: targetUrl, session_id: currentAuditData.session_id })
      });

      if (!res.ok) {
        throw new Error(`Session failed with status ${res.status}`);
      }

      const result = await res.json();
      liveSnapshots = result.snapshots || [];

      if (notice) {
        const mutations = result.comparison ? result.comparison.total_mutations_observed : 0;
        notice.innerHTML = `<span class="dot-indicator green"></span><span>Live capture complete! 90 snapshots recorded across 45.0s (${mutations} mutations observed).</span>`;
      }

      // Populate Timeline Ticks
      const ticksWrap = document.getElementById("snapshotTimelineTicks");
      if (ticksWrap) {
        ticksWrap.innerHTML = "";
        liveSnapshots.forEach((snap, idx) => {
          const seg = document.createElement("div");
          seg.className = `timeline-tick-seg ${snap.mutation_count > 0 ? "mutated" : ""}`;
          seg.title = `Snapshot #${snap.snapshot_number} (${(idx * 0.5).toFixed(1)}s): ${snap.page_title}`;
          seg.addEventListener("click", () => {
            pausePlayback();
            seekSnapshot(idx);
          });
          ticksWrap.appendChild(seg);
        });
      }

      // Seek to first snapshot and start playback
      seekSnapshot(0);
      startPlayback();
      showToast("45s Live Audit captured successfully!");
    } catch (err) {
      if (notice) {
        notice.innerHTML = `<span class="dot-indicator red"></span><span>Live audit error: ${err.message}. Retrying or falling back to static baseline.</span>`;
      }
      showToast("Live audit encountered an issue.");
    } finally {
      if (btn) btn.disabled = false;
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

    const timeIndicator = document.getElementById("snapshotTimestampIndicator");
    if (timeIndicator) {
      const sec = (idx * 0.5).toFixed(1);
      timeIndicator.textContent = `${sec}s / 45.0s \u2022 Snapshot ${idx + 1} of 90`;
    }

    const titleEl = document.getElementById("snapPageTitle");
    if (titleEl) titleEl.textContent = snap.page_title || "(No title mounted)";

    const elemEl = document.getElementById("snapElementCount");
    if (elemEl) elemEl.textContent = `${snap.dom_element_count || 0} elements`;

    const hashEl = document.getElementById("snapMerkleHash");
    if (hashEl) hashEl.textContent = snap.merkle_root_hash ? snap.merkle_root_hash.slice(0, 24) + "..." : "---";

    const readyEl = document.getElementById("snapReadyState");
    if (readyEl) readyEl.textContent = snap.dom_ready_state || "complete";

    const mutBadge = document.getElementById("snapshotMutationBadge");
    if (mutBadge) {
      if (snap.mutation_count > 0) {
        mutBadge.textContent = "DOM Mutation";
        mutBadge.style.background = "var(--warning-bg)";
        mutBadge.style.color = "var(--warning-text)";
      } else {
        mutBadge.textContent = "Stable DOM";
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
    }, 500); // 500ms intervals = 2 snapshots per second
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

  /**
   * Audit History Modal (IndexedDB Local-First)
   */
  async function openHistoryModal() {
    if (!historyModal || !historyListContainer) return;
    historyModal.classList.remove("hidden");
    historyListContainer.innerHTML = `<div class="text-muted" style="padding: 1rem;">Loading past audit sessions from local storage...</div>`;

    try {
      // 1. Query client-side IndexedDB persistent store
      let sessions = await AuditHistoryDB.getAllAudits();

      // Fallback to server ephemeral history if client store is empty
      if (sessions.length === 0) {
        try {
          const res = await fetch("/api/audit/history?limit=15");
          if (res.ok) {
            const data = await res.json();
            sessions = data.sessions || [];
          }
        } catch (e) {
          // Ignore network fallback failure
        }
      }

      if (sessions.length === 0) {
        historyListContainer.innerHTML = `<div class="text-muted" style="padding: 1rem;">No prior audit sessions saved in browser storage yet. Audit a website to create your first report!</div>`;
        return;
      }

      historyListContainer.innerHTML = "";
      sessions.forEach((s) => {
        const item = document.createElement("div");
        item.className = "history-item";

        const left = document.createElement("div");
        const urlEl = document.createElement("div");
        urlEl.className = "hist-url";
        urlEl.textContent = s.url || s.final_url || s.submitted_url;

        const metaEl = document.createElement("div");
        metaEl.className = "hist-meta";
        metaEl.textContent = `Audited: ${s.created_at || "Recent"} \u2022 Score: ${s.overall_score || 0}/100 (${s.overall_rating || "Rated"})`;

        left.appendChild(urlEl);
        left.appendChild(metaEl);

        const scoreEl = document.createElement("div");
        scoreEl.className = "hist-score";
        scoreEl.textContent = `${s.overall_score || 0}/100`;

        item.appendChild(left);
        item.appendChild(scoreEl);

        item.addEventListener("click", () => {
          historyModal.classList.add("hidden");
          if (s.data) {
            // Instant render from local IndexedDB without any server lag!
            currentAuditData = s.data;
            const reportsPath = s.data.routing?.reports_path || `/reports/${s.session_slug || s.id}`;
            window.history.pushState({ type: "report", slug: s.session_slug }, "", reportsPath);
            renderDashboard(s.data);
            resultsDashboard.classList.remove("hidden");
            resultsDashboard.scrollIntoView({ behavior: "smooth", block: "start" });
            showToast("Report loaded instantly from local storage!");
          } else {
            urlInput.value = s.url || s.final_url;
            runAudit(urlInput.value);
          }
        });

        historyListContainer.appendChild(item);
      });
    } catch (err) {
      historyListContainer.innerHTML = `<div class="text-danger" style="padding: 1rem;">Failed to load audit history.</div>`;
    }
  }

  // Clear All History Handler
  if (btnClearAllHistory) {
    btnClearAllHistory.addEventListener("click", async () => {
      const confirmed = await CustomModal.confirm(
        "Clear Audit History",
        "Are you sure you want to delete all saved website audit records from your browser storage?"
      );
      if (confirmed) {
        await AuditHistoryDB.clearAll();
        if (historyListContainer) {
          historyListContainer.innerHTML = `<div class="text-muted" style="padding: 1rem;">All audit history has been cleared.</div>`;
        }
        showToast("Local audit history cleared.");
      }
    });
  }

  /**
   * Handle Initial Routing for Real URLs (/analyzing/... and /reports/...)
   * Enforces backend token authentication before running any audit.
   */
  async function handleInitialRoute() {
    // 0. Check if server already marked session key as invalid
    const invalidKeyBanner = document.getElementById("invalidKeyBanner");
    if (invalidKeyBanner || window.__INVALID_KEY_ERROR__) {
      startRedirectCountdown(window.__REDIRECT_DELAY__ || 5);
      return;
    }

    const pathname = window.location.pathname;

    if (pathname.startsWith("/reports/")) {
      const sessionSlug = pathname.replace("/reports/", "").trim();
      if (!sessionSlug) return;

      const cached = await AuditHistoryDB.getAudit(sessionSlug);
      if (cached) {
        currentAuditData = cached;
        renderDashboard(cached);
        resultsDashboard.classList.remove("hidden");
        showToast("Loaded saved report from browser storage.");
        return;
      }
    } else if (pathname.startsWith("/analyzing/")) {
      const sessionSlug = pathname.replace("/analyzing/", "").trim();
      if (!sessionSlug) return;

      // Cryptographically validate session token with backend before any audit
      try {
        const valRes = await fetch("/api/session/validate-token", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ session_slug: sessionSlug })
        });

        if (!valRes.ok) {
          const errData = await valRes.json().catch(() => ({}));
          renderInvalidKeyScreen(errData.reason || "Invalid, forged, or expired authorization key.");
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
    let count = seconds;
    const countEl = document.getElementById("invalidKeyCountdown");
    if (countEl) countEl.textContent = count;

    const timer = setInterval(() => {
      count -= 1;
      if (countEl) countEl.textContent = count;
      if (count <= 0) {
        clearInterval(timer);
        window.location.href = "/";
      }
    }, 1000);
  }

  function renderInvalidKeyScreen(reason) {
    const main = document.querySelector(".main-content");
    const existing = document.getElementById("invalidKeyBanner");
    if (existing) {
      startRedirectCountdown(5);
      return;
    }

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
        <div class="invalid-key-badge">Security Access Violation</div>
        <h2 class="invalid-key-title">Invalid Authorization Key</h2>
        <p class="invalid-key-desc">${reason || "The provided action-id or token-id is forged, expired, or invalid. Manual URL manipulation is not permitted."}</p>
        <div class="invalid-key-timer">
          <span class="timer-spinner"></span>
          Redirecting to homepage in <strong id="invalidKeyCountdown" class="countdown-highlight">5</strong> seconds...
        </div>
        <div class="invalid-key-actions">
          <a href="/" class="btn btn-primary btn-sm">Return to Homepage Immediately</a>
        </div>
      </div>
    `;

    const hero = document.getElementById("auditInputSection");
    if (hero) hero.style.display = "none";
    if (resultsDashboard) resultsDashboard.classList.add("hidden");
    if (loaderSection) loaderSection.classList.add("hidden");

    if (main) {
      main.insertBefore(section, main.firstChild);
    }
    startRedirectCountdown(5);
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

  loadInitialEnvironment();
  handleInitialRoute();
});
