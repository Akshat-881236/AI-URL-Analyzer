package com.aiurlanalyzer.crawler.dto;

import java.io.Serializable;
import java.util.ArrayList;
import java.util.List;

/**
 * Data Transfer Object representing an individual temporal snapshot (from the 45-second / 90-snapshot engine).
 */
public class DomSnapshotDTO implements Serializable {
    private static final long serialVersionUID = 1L;

    private int snapshotNumber;
    private long timestampMs;
    private String isoTimestamp;
    private String url;
    private String pageTitle;
    private String domReadyState;
    private int domElementCount;
    private String rootMerkleHash;
    private int scriptCount;
    private int stylesheetCount;
    private int imageCount;
    private int linkCount;
    private int formCount;
    private int mutationCount;
    private List<String> consoleErrors;
    private NodeHashDTO rootNode;

    public DomSnapshotDTO() {
        this.consoleErrors = new ArrayList<>();
    }

    public int getSnapshotNumber() { return snapshotNumber; }
    public void setSnapshotNumber(int snapshotNumber) { this.snapshotNumber = snapshotNumber; }

    public long getTimestampMs() { return timestampMs; }
    public void setTimestampMs(long timestampMs) { this.timestampMs = timestampMs; }

    public String getIsoTimestamp() { return isoTimestamp; }
    public void setIsoTimestamp(String isoTimestamp) { this.isoTimestamp = isoTimestamp; }

    public String getUrl() { return url; }
    public void setUrl(String url) { this.url = url; }

    public String getPageTitle() { return pageTitle; }
    public void setPageTitle(String pageTitle) { this.pageTitle = pageTitle; }

    public String getDomReadyState() { return domReadyState; }
    public void setDomReadyState(String domReadyState) { this.domReadyState = domReadyState; }

    public int getDomElementCount() { return domElementCount; }
    public void setDomElementCount(int domElementCount) { this.domElementCount = domElementCount; }

    public String getRootMerkleHash() { return rootMerkleHash; }
    public void setRootMerkleHash(String rootMerkleHash) { this.rootMerkleHash = rootMerkleHash; }

    public int getScriptCount() { return scriptCount; }
    public void setScriptCount(int scriptCount) { this.scriptCount = scriptCount; }

    public int getStylesheetCount() { return stylesheetCount; }
    public void setStylesheetCount(int stylesheetCount) { this.stylesheetCount = stylesheetCount; }

    public int getImageCount() { return imageCount; }
    public void setImageCount(int imageCount) { this.imageCount = imageCount; }

    public int getLinkCount() { return linkCount; }
    public void setLinkCount(int linkCount) { this.linkCount = linkCount; }

    public int getFormCount() { return formCount; }
    public void setFormCount(int formCount) { this.formCount = formCount; }

    public int getMutationCount() { return mutationCount; }
    public void setMutationCount(int mutationCount) { this.mutationCount = mutationCount; }

    public List<String> getConsoleErrors() { return consoleErrors; }
    public void setConsoleErrors(List<String> consoleErrors) { this.consoleErrors = consoleErrors; }

    public NodeHashDTO getRootNode() { return rootNode; }
    public void setRootNode(NodeHashDTO rootNode) { this.rootNode = rootNode; }
}
