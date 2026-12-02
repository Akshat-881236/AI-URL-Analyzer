const crypto = require("crypto");
const fs = require("fs");
const net = require("net");
const chromium = require("@sparticuz/chromium");
const puppeteer = require("puppeteer-core");

function getSigningSecret() {
  return (
    process.env.AIUA_BROWSER_SECRET ||
    process.env.AUDIT_TOKEN_SECRET ||
    process.env.SECRET_KEY ||
    "ai-url-analyzer-dpgnotes-bridge-secret-2026"
  );
}

function verifyRequestSignature(req, url) {
  const sig = String(req.headers["x-aiua-browser-sig"] || "").trim();
  const ts = String(req.headers["x-aiua-browser-ts"] || "").trim();
  if (!sig || !ts) return false;
  const ageSec = Math.abs(Math.floor(Date.now() / 1000) - Number(ts));
  if (!Number.isFinite(ageSec) || ageSec > 300) return false;
  const expected = crypto
    .createHmac("sha256", getSigningSecret())
    .update(`${url}|${ts}`)
    .digest("hex");
  try {
    return crypto.timingSafeEqual(Buffer.from(sig), Buffer.from(expected));
  } catch (_) {
    return false;
  }
}

function isBlockedHost(hostname) {
  const host = String(hostname || "").toLowerCase().trim();
  if (!host || host === "localhost" || host.endsWith(".local") || host.endsWith(".internal")) {
    return true;
  }
  if (net.isIP(host)) {
    if (
      host.startsWith("127.") ||
      host.startsWith("10.") ||
      host.startsWith("192.168.") ||
      host.startsWith("169.254.") ||
      host === "::1" ||
      host.startsWith("fc") ||
      host.startsWith("fd") ||
      host.startsWith("fe80")
    ) {
      return true;
    }
    const parts = host.split(".").map(Number);
    if (parts.length === 4 && parts[0] === 172 && parts[1] >= 16 && parts[1] <= 31) {
      return true;
    }
  }
  return false;
}

function validatePublicUrl(rawUrl) {
  let parsed;
  try {
    parsed = new URL(String(rawUrl || "").trim());
  } catch (_) {
    return null;
  }
  if (parsed.protocol !== "http:" && parsed.protocol !== "https:") return null;
  if (isBlockedHost(parsed.hostname)) return null;
  return parsed.toString();
}

function findLocalExecutablePath() {
  const candidates = [
    process.env.CHROMIUM_PATH,
    "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
    "C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe",
    "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
    "/usr/bin/google-chrome",
  ].filter(Boolean);
  for (const p of candidates) {
    try {
      if (fs.existsSync(p)) return p;
    } catch (_) {}
  }
  return null;
}

async function launchBrowser() {
  const isServerless = Boolean(process.env.VERCEL || process.env.AWS_LAMBDA_FUNCTION_NAME);
  if (isServerless) {
    const executablePath = await chromium.executablePath();
    return puppeteer.launch({
      args: [...chromium.args, "--no-sandbox", "--disable-setuid-sandbox", "--disable-dev-shm-usage"],
      defaultViewport: { width: 1280, height: 800 },
      executablePath,
      headless: chromium.headless,
    });
  }
  const localPath = findLocalExecutablePath();
  if (localPath) {
    return puppeteer.launch({
      args: ["--no-sandbox", "--disable-setuid-sandbox", "--disable-dev-shm-usage"],
      defaultViewport: { width: 1280, height: 800 },
      executablePath: localPath,
      headless: true,
    });
  }
  const executablePath = await chromium.executablePath();
  return puppeteer.launch({
    args: [...chromium.args, "--no-sandbox", "--disable-setuid-sandbox"],
    defaultViewport: { width: 1280, height: 800 },
    executablePath,
    headless: chromium.headless,
  });
}

const OBSERVER_INIT_SCRIPT = `(() => {
  if (window.__aiuaRuntimeObserver) return;
  const obsState = {
    startedAt: Date.now(),
    domContentLoadedAt: null,
    initialScriptsCaptured: false,
    staticScriptSigs: new Set(),
    staticLdSigs: new Set(),
    runtimeAddedScripts: [],
    runtimeAddedLd: [],
    mutationsCount: 0
  };

  function sigScript(el) {
    const src = el.getAttribute("src") || "";
    if (src) return "src:" + src.trim();
    const txt = (el.textContent || "").trim().slice(0, 120);
    return "inline:" + txt.length + ":" + txt;
  }

  function sigLd(el) {
    return "ld:" + (el.textContent || "").trim().slice(0, 200);
  }

  function snapshotInitialBaselines() {
    if (obsState.initialScriptsCaptured) return;
    obsState.initialScriptsCaptured = true;
    obsState.domContentLoadedAt = Date.now();
    document.querySelectorAll("script").forEach((s) => {
      const t = (s.getAttribute("type") || "").toLowerCase();
      if (t.includes("ld+json")) {
        obsState.staticLdSigs.add(sigLd(s));
      } else {
        obsState.staticScriptSigs.add(sigScript(s));
      }
    });
  }

  function recordNodeIfDynamic(node) {
    if (!node || node.nodeType !== 1) return;
    const tag = (node.tagName || "").toLowerCase();
    if (tag === "script") {
      const t = (node.getAttribute("type") || "").toLowerCase();
      if (t.includes("ld+json")) {
        const key = sigLd(node);
        if (obsState.initialScriptsCaptured && !obsState.staticLdSigs.has(key)) {
          obsState.runtimeAddedLd.push({
            raw: (node.textContent || "").trim(),
            addedAtMs: Date.now() - obsState.startedAt
          });
        }
      } else {
        const key = sigScript(node);
        if (obsState.initialScriptsCaptured && !obsState.staticScriptSigs.has(key)) {
          const src = node.getAttribute("src") || "";
          obsState.runtimeAddedScripts.push({
            src: src ? new URL(src, window.location.href).toString() : "",
            is_inline: !src,
            script_type: node.getAttribute("type") || "text/javascript",
            async: node.hasAttribute("async"),
            defer: node.hasAttribute("defer"),
            inline_preview: src ? "" : (node.textContent || "").trim().slice(0, 140),
            added_at_ms: Date.now() - obsState.startedAt
          });
        }
      }
    } else if (node.querySelectorAll) {
      node.querySelectorAll("script").forEach(recordNodeIfDynamic);
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", snapshotInitialBaselines, { once: true });
  } else {
    snapshotInitialBaselines();
  }

  try {
    const mo = new MutationObserver((mutations) => {
      obsState.mutationsCount += mutations.length;
      for (const m of mutations) {
        if (m.type === "childList" && m.addedNodes) {
          m.addedNodes.forEach(recordNodeIfDynamic);
        }
      }
    });
    mo.observe(document.documentElement, { childList: true, subtree: true });
  } catch (_) {}

  window.__aiuaRuntimeObserver = obsState;
})();`;

async function waitForPageHydration(page, maxWaitMs = 5500, requireSettled = true) {
  const deadline = Date.now() + maxWaitMs;
  let lastSig = "";
  let stableTicks = 0;
  while (Date.now() < deadline) {
    await new Promise((r) => setTimeout(r, 400));
    let state;
    try {
      state = await page.evaluate(() => {
        const bodyTxt = (document.body?.innerText || "").trim();
        const lowerTxt = bodyTxt.toLowerCase();
        const t = document.title || "";
        const d = document.querySelector('meta[name="description"]')?.getAttribute("content") || "";
        const ld = document.querySelectorAll('script[type*="ld+json"]').length;
        const stillLoadingText =
          lowerTxt.includes("loading secure document") ||
          lowerTxt.includes("loading relevant resources") ||
          t.toLowerCase().includes("loading");
        return {
          t,
          d,
          ld,
          len: bodyTxt.length,
          rs: document.readyState,
          stillLoading: stillLoadingText
        };
      });
    } catch (_) {
      continue;
    }

    if (!requireSettled && state.len > 60 && !state.stillLoading) {
      break;
    }

    const curSig = `${state.t}|${state.d}|${state.ld}|${Math.floor(state.len / 60)}|${state.stillLoading}`;
    if (!state.stillLoading && state.rs === "complete" && curSig === lastSig) {
      stableTicks += 1;
      if (stableTicks >= 2) break;
    } else {
      stableTicks = 0;
    }
    lastSig = curSig;
  }
}

async function applyStepViewportBehavior(page, stepNum) {
  if (stepNum >= 7 && stepNum <= 13) {
    await page.evaluate((s) => {
      const maxScroll = Math.max(0, (document.documentElement.scrollHeight || 800) - 800);
      if (maxScroll > 100) {
        const frac = (s - 6) / 8;
        window.scrollTo({ top: Math.round(maxScroll * frac), behavior: "instant" });
      }
    }, stepNum);
    await new Promise((r) => setTimeout(r, 250));
  } else if (stepNum >= 14) {
    await page.evaluate(() => {
      window.scrollTo({ top: 0, behavior: "instant" });
    });
    await new Promise((r) => setTimeout(r, 220));
  }
}

async function collectLiveMetrics(page) {
  return page.evaluate(() => {
    const obs = window.__aiuaRuntimeObserver || {};
    return {
      url: window.location.href,
      title: document.title || "Untitled Page",
      readyState: document.readyState || "loading",
      elements: document.querySelectorAll("*").length,
      scripts: document.querySelectorAll("script").length,
      styles: document.querySelectorAll('link[rel="stylesheet"]').length,
      images: document.querySelectorAll("img").length,
      links: document.querySelectorAll("a").length,
      forms: document.querySelectorAll("form").length,
      bodyLen: (document.body?.innerText || "").trim().length,
      ldCount: document.querySelectorAll('script[type*="ld+json"]').length,
      runtimeScriptsCount: Array.isArray(obs.runtimeAddedScripts) ? obs.runtimeAddedScripts.length : 0,
      runtimeLdCount: Array.isArray(obs.runtimeAddedLd) ? obs.runtimeAddedLd.length : 0
    };
  });
}

module.exports = async function handler(req, res) {
  if (req.method !== "POST") {
    return res.status(405).json({ success: false, error: "Method not allowed" });
  }

  const body = typeof req.body === "object" && req.body ? req.body : {};
  const validUrl = validatePublicUrl(body.url);
  if (!validUrl) {
    return res.status(400).json({ success: false, error: "Valid public HTTP/HTTPS URL required" });
  }
  if (!verifyRequestSignature(req, validUrl)) {
    return res.status(403).json({ success: false, error: "Invalid browser worker signature" });
  }

  const action = String(body.action || "inspect").toLowerCase();
  const step = Math.max(1, Math.min(15, Number(body.step || 1)));
  const stepsList = Array.isArray(body.steps) ? body.steps.map(Number).filter((n) => n >= 1 && n <= 15) : null;
  const waitMs = Math.max(1200, Math.min(10000, Number(body.waitMs || 5500)));

  let browser = null;
  try {
    browser = await launchBrowser();
    const page = await browser.newPage();
    await page.setViewport({ width: 1280, height: 800, deviceScaleFactor: 1 });
    await page.setUserAgent(
      "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    );
    await page.evaluateOnNewDocument(OBSERVER_INIT_SCRIPT);

    const consoleErrors = [];
    page.on("console", (msg) => {
      if (msg.type() === "error" && consoleErrors.length < 15) {
        consoleErrors.push(msg.text());
      }
    });

    await page.setRequestInterception(true);
    page.on("request", (intercepted) => {
      const rType = intercepted.resourceType();
      if (rType === "media") {
        intercepted.abort();
      } else {
        intercepted.continue();
      }
    });

    await page.goto(validUrl, { waitUntil: "domcontentloaded", timeout: 24000 });

    if (action === "live_window" && stepsList && stepsList.length > 0) {
      // Capture up to 3 continuous 5-second snapshots in ONE persistent Chromium page (keeps hydration/PDF alive!)
      const frames = [];
      const firstStep = stepsList[0];
      const initWait = firstStep === 1 ? 2600 : 6200;
      await waitForPageHydration(page, initWait, firstStep > 1);

      for (let idx = 0; idx < stepsList.length; idx++) {
        const curStep = stepsList[idx];
        if (idx > 0) {
          await new Promise((r) => setTimeout(r, 4200));
        }
        await applyStepViewportBehavior(page, curStep);
        const shotB64 = await page.screenshot({ type: "jpeg", quality: 80, encoding: "base64" });
        const metrics = await collectLiveMetrics(page);
        frames.push({
          step: curStep,
          screenshot_b64: `data:image/jpeg;base64,${shotB64}`,
          metrics,
          console_errors: [...consoleErrors],
        });
      }
      return res.status(200).json({ success: true, action: "live_window", frames });
    }

    if (action === "live_step") {
      // Wait cleanly for real dynamic content/PDF hydration before capturing
      const settleTargetMs = step <= 2 ? 2600 : 6200;
      await waitForPageHydration(page, settleTargetMs, step > 2);
      await applyStepViewportBehavior(page, step);

      const shotB64 = await page.screenshot({ type: "jpeg", quality: 80, encoding: "base64" });
      const metrics = await collectLiveMetrics(page);

      return res.status(200).json({
        success: true,
        action: "live_step",
        step,
        screenshot_b64: `data:image/jpeg;base64,${shotB64}`,
        metrics,
        console_errors: consoleErrors,
      });
    }

    // Default action === "inspect": full DOM, metadata, OG, Twitter, runtime scripts & runtime JSON-LD
    await waitForPageHydration(page, waitMs, true);

    const inspectPayload = await page.evaluate(() => {
      const metaMap = {};
      const ogMeta = {};
      const twitterMeta = {};
      document.querySelectorAll("meta").forEach((m) => {
        const prop = (m.getAttribute("property") || "").trim().toLowerCase();
        const name = (m.getAttribute("name") || "").trim().toLowerCase();
        const content = (m.getAttribute("content") || "").trim();
        if (!content) return;
        const key = prop || name;
        if (key) metaMap[key] = content;
        if (key.startsWith("og:")) ogMeta[key] = content;
        if (key.startsWith("twitter:")) twitterMeta[key] = content;
      });

      const canonicalEl = document.querySelector('link[rel="canonical"]');
      const obs = window.__aiuaRuntimeObserver || {};

      const allScripts = Array.from(document.querySelectorAll("script"))
        .filter((s) => !(s.getAttribute("type") || "").toLowerCase().includes("ld+json"))
        .map((s, idx) => {
          const srcAttr = s.getAttribute("src") || "";
          const absSrc = srcAttr ? new URL(srcAttr, window.location.href).toString() : "";
          const txt = (s.textContent || "").trim();
          const sig = absSrc ? `src:${srcAttr.trim()}` : `inline:${txt.slice(0, 120).length}:${txt.slice(0, 120)}`;
          const addedAtRuntime = Array.isArray(obs.runtimeAddedScripts)
            ? obs.runtimeAddedScripts.some((r) => (r.src && r.src === absSrc) || (!r.src && txt.startsWith(r.inline_preview || "__never__")))
            : false;
          return {
            index: idx + 1,
            src: absSrc,
            is_inline: !absSrc,
            origin: absSrc
              ? (new URL(absSrc).host === window.location.host ? "Same-Origin" : "Third-Party")
              : "Inline",
            script_type: s.getAttribute("type") || "text/javascript",
            async: s.hasAttribute("async"),
            defer: s.hasAttribute("defer"),
            inline_preview: absSrc ? "" : txt.slice(0, 140),
            added_at_runtime: addedAtRuntime,
            sig
          };
        });

      const allJsonLd = Array.from(document.querySelectorAll('script[type*="ld+json"]')).map((s, idx) => {
        const raw = (s.textContent || "").trim();
        let parsed = null;
        try { parsed = JSON.parse(raw); } catch (_) {}
        const addedAtRuntime = Array.isArray(obs.runtimeAddedLd)
          ? obs.runtimeAddedLd.some((r) => r.raw === raw)
          : false;
        return {
          index: idx + 1,
          raw,
          parsed,
          added_at_runtime: addedAtRuntime
        };
      });

      return {
        url: window.location.href,
        runtime_title: (document.title || "").trim(),
        runtime_description: metaMap.description || "",
        canonical_url: canonicalEl ? new URL(canonicalEl.getAttribute("href") || "", window.location.href).toString() : "",
        og_meta: ogMeta,
        twitter_meta: twitterMeta,
        all_scripts: allScripts,
        runtime_added_scripts: Array.isArray(obs.runtimeAddedScripts) ? obs.runtimeAddedScripts : [],
        all_json_ld: allJsonLd,
        observer_mutations: obs.mutationsCount || 0
      };
    });

    const renderedHtml = await page.content();
    return res.status(200).json({
      success: true,
      action: "inspect",
      runtime_rendered: true,
      rendered_html: renderedHtml,
      ...inspectPayload
    });
  } catch (err) {
    console.error("Browser worker error:", err);
    return res.status(502).json({
      success: false,
      error: err.message || "Virtual browser failed to render target page"
    });
  } finally {
    if (browser) {
      await browser.close().catch(() => {});
    }
  }
};
