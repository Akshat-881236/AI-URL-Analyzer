package com.aiurlanalyzer.crawler.dto;

import java.io.Serializable;
import java.util.ArrayList;
import java.util.List;

/**
 * Node in the Merkle-style DOM Hash Tree.
 */
public class NodeHashDTO implements Serializable {
    private static final long serialVersionUID = 1L;

    private String nodeType;
    private String tagName;
    private String nodeHash;
    private String normalizedContent;
    private List<NodeHashDTO> children;

    public NodeHashDTO() {
        this.children = new ArrayList<>();
    }

    public NodeHashDTO(String nodeType, String tagName, String nodeHash, String normalizedContent) {
        this.nodeType = nodeType;
        this.tagName = tagName;
        this.nodeHash = nodeHash;
        this.normalizedContent = normalizedContent;
        this.children = new ArrayList<>();
    }

    public String getNodeType() { return nodeType; }
    public void setNodeType(String nodeType) { this.nodeType = nodeType; }

    public String getTagName() { return tagName; }
    public void setTagName(String tagName) { this.tagName = tagName; }

    public String getNodeHash() { return nodeHash; }
    public void setNodeHash(String nodeHash) { this.nodeHash = nodeHash; }

    public String getNormalizedContent() { return normalizedContent; }
    public void setNormalizedContent(String normalizedContent) { this.normalizedContent = normalizedContent; }

    public List<NodeHashDTO> getChildren() { return children; }
    public void setChildren(List<NodeHashDTO> children) { this.children = children; }

    public void addChild(NodeHashDTO child) {
        if (this.children == null) this.children = new ArrayList<>();
        this.children.add(child);
    }
}
