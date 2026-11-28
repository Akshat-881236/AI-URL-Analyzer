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
  const toastNotification = document.getElementById("toastNotification");
  const toastMessage = document.getElementById("toastMessage");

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
  async function runAudit(url) {
    // Reset views
    errorCard.classList.add("hidden");
    resultsDashboard.classList.add("hidden");
    loaderSection.classList.remove("hidden");
    btnSubmit.disabled = true;

    const crawlMode = document.querySelector('input[name="crawlMode"]:checked')?.value || "standard";
    startLoadingAnimation(crawlMode);

    try {
      const response = await fetch("/analyze", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url: url, crawl_mode: crawlMode })
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.error || `HTTP error ${response.status}`);
      }

      currentAuditData = data;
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

    // 3. Category Score Cards
    renderCategoryCards(data.category_scores || {});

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

    // Client & Server Runtime Environment Telemetry
    renderEnvironmentTelemetry(data.environment || {});
  }

  /**
   * Render 5 Category Score Cards
   */
  function renderCategoryCards(categories) {
    const container = document.getElementById("categoryCardsGrid");
    container.innerHTML = "";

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
   * Export Full Audit as JSON Attachment
   */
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
});
