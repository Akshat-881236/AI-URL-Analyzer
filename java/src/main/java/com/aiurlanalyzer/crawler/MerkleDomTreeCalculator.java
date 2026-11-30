package com.aiurlanalyzer.crawler;

import com.aiurlanalyzer.crawler.dto.NodeHashDTO;
import org.jsoup.Jsoup;
import org.jsoup.nodes.Document;
import org.jsoup.nodes.Element;
import org.jsoup.nodes.Node;
import org.jsoup.nodes.TextNode;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.Arrays;
import java.util.HashSet;
import java.util.Set;

/**
 * Enterprise Merkle-style DOM Hash Tree Calculator.
 * Produces cryptographic SHA-256 digests for individual elements and recursive parent hashes.
 * Normalizes volatile attributes (dynamic IDs, nonces, timestamps) to ensure structural stability.
 */
public class MerkleDomTreeCalculator {

    private static final Set<String> VOLATILE_ATTRIBUTES = new HashSet<>(Arrays.asList(
            "data-reactid", "nonce", "data-timestamp", "aria-describedby", "data-seed", "csrf-token"
    ));

    private final MessageDigest digest;

    public MerkleDomTreeCalculator() {
        try {
            this.digest = MessageDigest.getInstance("SHA-256");
        } catch (NoSuchAlgorithmException e) {
            throw new RuntimeException("SHA-256 algorithm unavailable in JVM runtime", e);
        }
    }

    /**
     * Parses raw HTML and constructs the full Merkle DOM Hash Tree.
     *
     * @param html Raw or browser-rendered HTML string.
     * @return Root NodeHashDTO containing child tree and the root Merkle hash.
     */
    public NodeHashDTO computeTree(String html) {
        if (html == null || html.trim().isEmpty()) {
            return new NodeHashDTO("document", "#root", sha256("empty"), "");
        }

        Document document = Jsoup.parse(html);
        Element rootElement = document.root();
        return processElement(rootElement);
    }

    private NodeHashDTO processElement(Element element) {
        String tagName = element.tagName().toLowerCase();
        StringBuilder normalizedAttrs = new StringBuilder();

        element.attributes().asList().stream()
                .filter(attr -> !VOLATILE_ATTRIBUTES.contains(attr.getKey().toLowerCase()))
                .sorted((a, b) -> a.getKey().compareToIgnoreCase(b.getKey()))
                .forEach(attr -> normalizedAttrs.append(attr.getKey()).append("=").append(attr.getValue().trim()).append(";"));

        NodeHashDTO dto = new NodeHashDTO();
        dto.setNodeType("element");
        dto.setTagName(tagName);
        dto.setNormalizedContent(normalizedAttrs.toString());

        StringBuilder childrenHashesCombined = new StringBuilder();

        for (Node child : element.childNodes()) {
            if (child instanceof Element) {
                NodeHashDTO childDto = processElement((Element) child);
                dto.addChild(childDto);
                childrenHashesCombined.append(childDto.getNodeHash());
            } else if (child instanceof TextNode) {
                String text = ((TextNode) child).text().trim();
                if (!text.isEmpty()) {
                    String textHash = sha256("text:" + text);
                    NodeHashDTO textDto = new NodeHashDTO("text", "#text", textHash, text);
                    dto.addChild(textDto);
                    childrenHashesCombined.append(textHash);
                }
            }
        }

        String rawPayload = tagName + ":" + normalizedAttrs + "[" + childrenHashesCombined + "]";
        dto.setNodeHash(sha256(rawPayload));
        return dto;
    }

    private synchronized String sha256(String input) {
        byte[] encodedHash = digest.digest(input.getBytes(StandardCharsets.UTF_8));
        StringBuilder hexString = new StringBuilder(2 * encodedHash.length);
        for (byte b : encodedHash) {
            String hex = Integer.toHexString(0xff & b);
            if (hex.length() == 1) {
                hexString.append('0');
            }
            hexString.append(hex);
        }
        return hexString.toString();
    }
}
