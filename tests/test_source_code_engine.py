import pytest
import zipfile
from services.source_code_engine import SourceCodeEngine

HTML_WITH_ISSUES = """
<!DOCTYPE html>
<html>
<head>
    <title>Sample Site</title>
    <link rel="stylesheet" href="/assets/style.css">
    <script src="http://insecure-cdn.com/lib.js"></script>
    <script>
        function runBad() {
            eval("var x = 10;");
            document.write("Hello");
            document.getElementById("box").innerHTML = "<b>Unsafe</b>";
        }
    </script>
</head>
<body>
    <center>Deprecated center tag</center>
    <font color="red">Deprecated font tag</font>
    <button onclick="runBad()">Click me</button>
</body>
</html>
"""


def test_source_code_engine_analysis():
    engine = SourceCodeEngine("https://example.com/page", HTML_WITH_ISSUES)
    report = engine.analyze()

    assert report.url == "https://example.com/page"
    assert sorted(report.html_metrics["deprecated_tags_found"]) == ["center", "font"]
    assert report.html_metrics["has_main_landmark"] is False

    # Check JS security findings
    js = report.javascript_metrics
    assert "eval()" in js["dangerous_calls_detected"]
    assert "document.write()" in js["dangerous_calls_detected"]
    assert js["inline_event_handler_count"] >= 1

    # Quality score should reflect deductions
    assert report.summary["code_quality_score"] < 100
    assert report.summary["total_issues"] > 0


def test_source_code_zip_generation():
    engine = SourceCodeEngine("https://example.com", HTML_WITH_ISSUES)
    engine.analyze()
    zip_buf = engine.generate_asset_zip()

    assert zip_buf is not None
    with zipfile.ZipFile(zip_buf, "r") as zf:
        namelist = zf.namelist()
        assert "source/index.html" in namelist
        assert "manifest.json" in namelist
        assert "README.md" in namelist
