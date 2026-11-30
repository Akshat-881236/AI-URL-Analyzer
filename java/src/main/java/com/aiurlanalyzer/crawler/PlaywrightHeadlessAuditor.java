package com.aiurlanalyzer.crawler;

import com.aiurlanalyzer.crawler.dto.DomSnapshotDTO;
import com.aiurlanalyzer.crawler.dto.NodeHashDTO;
import com.microsoft.playwright.*;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.time.Instant;
import java.util.ArrayList;
import java.util.List;

/**
 * Headless Browser Auditor backed by Microsoft Playwright Java.
 * Executes live JavaScript runtime hydration, captures DOM readiness metrics,
 * tracks console errors, and produces Merkle DOM trees for runtime-rendered applications.
 */
public class PlaywrightHeadlessAuditor {

    private static final Logger logger = LoggerFactory.getLogger(PlaywrightHeadlessAuditor.class);

    private final MerkleDomTreeCalculator treeCalculator;

    public PlaywrightHeadlessAuditor() {
        this.treeCalculator = new MerkleDomTreeCalculator();
    }

    /**
     * Executes a headless live browser session and captures temporal DOM state.
     *
     * @param targetUrl Website URL to audit.
     * @param observationSeconds Duration to observe dynamic rendering.
     * @return List of timestamped DomSnapshotDTO records.
     */
    public List<DomSnapshotDTO> auditLiveSession(String targetUrl, int observationSeconds) {
        List<DomSnapshotDTO> snapshots = new ArrayList<>();
        List<String> consoleErrors = new ArrayList<>();

        try (Playwright playwright = Playwright.create()) {
            Browser browser = playwright.chromium().launch(new BrowserType.LaunchOptions().setHeadless(true));
            BrowserContext context = browser.newContext(new Browser.NewContextOptions()
                    .setUserAgent("AI-URL-Analyzer/4.0 (Windows NT 10.0; Win64; x64) Playwright-Java"));

            Page page = context.newPage();

            page.onConsoleMessage(msg -> {
                if ("error".equalsIgnoreCase(msg.type())) {
                    consoleErrors.add(msg.text());
                }
            });

            logger.info("Navigating headless browser to: {}", targetUrl);
            page.navigate(targetUrl, new Page.NavigateOptions().setTimeout(30000));
            page.waitForLoadState();

            long startTime = System.currentTimeMillis();
            long endTime = startTime + (observationSeconds * 1000L);
            int snapshotIndex = 1;

            while (System.currentTimeMillis() <= endTime && snapshotIndex <= 90) {
                String currentHtml = page.content();
                String title = page.title();
                String url = page.url();

                NodeHashDTO tree = treeCalculator.computeTree(currentHtml);

                DomSnapshotDTO snap = new DomSnapshotDTO();
                snap.setSnapshotNumber(snapshotIndex);
                snap.setTimestampMs(System.currentTimeMillis());
                snap.setIsoTimestamp(Instant.now().toString());
                snap.setUrl(url);
                snap.setPageTitle(title);
                snap.setRootMerkleHash(tree.getNodeHash());
                snap.setRootNode(tree);
                snap.setConsoleErrors(new ArrayList<>(consoleErrors));

                Integer elementCount = (Integer) page.evaluate("() => document.querySelectorAll('*').length");
                snap.setDomElementCount(elementCount != null ? elementCount : 0);

                snapshots.add(snap);
                snapshotIndex++;

                try {
                    Thread.sleep(500); // 2 snapshots per second interval
                } catch (InterruptedException e) {
                    Thread.currentThread().interrupt();
                    break;
                }
            }

            browser.close();
        } catch (Exception e) {
            logger.error("Playwright Java live session failed for {}: {}", targetUrl, e.getMessage());
        }

        return snapshots;
    }
}
