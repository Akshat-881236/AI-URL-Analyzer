package com.aiurlanalyzer.crawler.dto;

import java.io.Serializable;
import java.util.ArrayList;
import java.util.List;

/**
 * Data Transfer Object representing the outcome of a multi-level concurrent crawl.
 */
public class CrawlResultDTO implements Serializable {
    private static final long serialVersionUID = 1L;

    private String targetUrl;
    private int maxDepth;
    private int totalPagesCrawled;
    private long executionDurationMs;
    private List<String> discoveredUrls;
    private List<String> brokenUrls;
    private List<DomSnapshotDTO> snapshots;

    public CrawlResultDTO() {
        this.discoveredUrls = new ArrayList<>();
        this.brokenUrls = new ArrayList<>();
        this.snapshots = new ArrayList<>();
    }

    public String getTargetUrl() { return targetUrl; }
    public void setTargetUrl(String targetUrl) { this.targetUrl = targetUrl; }

    public int getMaxDepth() { return maxDepth; }
    public void setMaxDepth(int maxDepth) { this.maxDepth = maxDepth; }

    public int getTotalPagesCrawled() { return totalPagesCrawled; }
    public void setTotalPagesCrawled(int totalPagesCrawled) { this.totalPagesCrawled = totalPagesCrawled; }

    public long getExecutionDurationMs() { return executionDurationMs; }
    public void setExecutionDurationMs(long executionDurationMs) { this.executionDurationMs = executionDurationMs; }

    public List<String> getDiscoveredUrls() { return discoveredUrls; }
    public void setDiscoveredUrls(List<String> discoveredUrls) { this.discoveredUrls = discoveredUrls; }

    public List<String> getBrokenUrls() { return brokenUrls; }
    public void setBrokenUrls(List<String> brokenUrls) { this.brokenUrls = brokenUrls; }

    public List<DomSnapshotDTO> getSnapshots() { return snapshots; }
    public void setSnapshots(List<DomSnapshotDTO> snapshots) { this.snapshots = snapshots; }
}
