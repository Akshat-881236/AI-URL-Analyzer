# AI URL Analyzer — Java High-Throughput Engine Subsystem

## Overview
This enterprise Java subsystem implements high-throughput concurrent web crawling, Merkle DOM Hash Tree generation, and Playwright Java browser automation for the AI URL Analyzer 4.0 platform.

## Architecture
- **`ConcurrentCrawlerEngine.java`**: Implements asynchronous multi-level link exploration (Level 0 through Level 3) using an `ExecutorService` thread pool and `CompletableFuture` task orchestration.
- **`MerkleDomTreeCalculator.java`**: Computes cryptographic SHA-256 Merkle DOM Hash Trees across normalized DOM nodes. Filters volatile nonces, dynamic React IDs, and timestamps to ensure deterministic hashing.
- **`PlaywrightHeadlessAuditor.java`**: Microsoft Playwright Java integration for live browser execution, console error recording, and 500ms temporal snapshot capture.
- **`dto/`**: Strongly typed Data Transfer Objects for cross-runtime JSON interoperability between Java and Python.

## Build & Integration
```bash
mvn clean compile package
```
Dependencies:
- `org.jsoup:jsoup:1.17.2`
- `com.microsoft.playwright:playwright:1.42.0`
- `com.fasterxml.jackson.core:jackson-databind:2.16.1`
