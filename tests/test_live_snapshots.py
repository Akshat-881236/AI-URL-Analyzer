import pytest
from services.live_snapshot_engine import MerkleDomTree, SnapshotComparisonEngine, DomSnapshot

SAMPLE_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <title>Original Title</title>
</head>
<body>
    <header class="navbar"><h1>Brand Header</h1></header>
    <main id="content">
        <p>Static article text.</p>
    </main>
</body>
</html>
"""

SAMPLE_MUTATED_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <title>Updated Dynamic Title</title>
</head>
<body>
    <header class="navbar"><h1>Brand Header</h1></header>
    <main id="content">
        <p>Static article text.</p>
        <div class="dynamic-widget"><span>Hydrated content</span></div>
    </main>
</body>
</html>
"""


def test_merkle_tree_computation():
    root = MerkleDomTree.compute(SAMPLE_HTML)
    assert root is not None
    assert root.node_type in ["element", "document"]
    assert len(root.node_hash) == 64  # SHA-256


def test_merkle_tree_mutation_detection():
    root1 = MerkleDomTree.compute(SAMPLE_HTML)
    root2 = MerkleDomTree.compute(SAMPLE_MUTATED_HTML)
    assert root1.node_hash != root2.node_hash


def test_volatile_attribute_normalization():
    # Volatile attributes like nonce and data-reactid should produce identical Merkle hashes
    html_with_nonce = '<html><head></head><body><div nonce="12345" data-reactid="abc">Hello</div></body></html>'
    html_with_other_nonce = '<html><head></head><body><div nonce="99999" data-reactid="xyz">Hello</div></body></html>'
    
    root1 = MerkleDomTree.compute(html_with_nonce)
    root2 = MerkleDomTree.compute(html_with_other_nonce)
    assert root1.node_hash == root2.node_hash


def test_snapshot_comparison():
    s1 = DomSnapshot(
        snapshot_number=1,
        timestamp_iso="2026-01-01T00:00:00Z",
        timestamp_ms=0,
        url="https://example.com",
        page_title="Title A",
        dom_ready_state="loading",
        document_visibility="visible",
        dimensions={"width": 1280, "height": 800},
        dom_element_count=10,
        resource_count=5,
        script_count=2,
        stylesheet_count=1,
        image_count=0,
        link_count=2,
        form_count=0,
        mutation_count=0,
        console_errors=[],
        merkle_root_hash="hash1",
        root_node=None
    )
    s2 = DomSnapshot(
        snapshot_number=2,
        timestamp_iso="2026-01-01T00:00:00.5Z",
        timestamp_ms=500,
        url="https://example.com",
        page_title="Title B",
        dom_ready_state="complete",
        document_visibility="visible",
        dimensions={"width": 1280, "height": 800},
        dom_element_count=25,
        resource_count=8,
        script_count=3,
        stylesheet_count=1,
        image_count=1,
        link_count=5,
        form_count=0,
        mutation_count=1,
        console_errors=[],
        merkle_root_hash="hash2",
        root_node=None
    )

    comparison = SnapshotComparisonEngine.compare_timeline([s1, s2])
    assert comparison["total_snapshots"] == 2
    assert comparison["total_mutations_observed"] == 1
    assert comparison["title_mutated_dynamically"] is True
    assert comparison["elements_delta"] == 15


def test_15_snapshots_at_4s_interval_and_virtual_screenshot():
    from services.live_snapshot_engine import LiveSnapshotEngine
    engine = LiveSnapshotEngine(observation_seconds=60, interval_seconds=4.0)
    assert engine.expected_snapshots == 15

    snaps = engine._run_hydration_simulation("https://example.com", SAMPLE_HTML)
    assert len(snaps) == 15
    assert snaps[0].elapsed_seconds == 0.0
    assert snaps[1].elapsed_seconds == 4.0
    assert snaps[-1].elapsed_seconds == 56.0
    # Virtual screenshot rendered in backend via Pillow
    assert snaps[-1].screenshot_b64.startswith("data:image/jpeg;base64,")
    # Compact payload omits recursive root_node
    as_json = snaps[-1].to_dict()
    assert "root_node" not in as_json
    assert "screenshot_b64" in as_json
