import os
from PIL import Image, ImageDraw, ImageFont

def create_lean_canvas(output_path="static/img/lean-canvas.png"):
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    
    # High-resolution Canvas
    width = 1920
    height = 1180
    image = Image.new("RGBA", (width, height), "#f1f5f9")
    draw = ImageDraw.Draw(image)
    
    # Fonts
    font_path_bold = "C:/Windows/Fonts/segoeuib.ttf"
    font_path_regular = "C:/Windows/Fonts/segoeui.ttf"
    font_path_semibold = "C:/Windows/Fonts/segoeuisl.ttf" if os.path.exists("C:/Windows/Fonts/segoeuisl.ttf") else font_path_regular

    font_title = ImageFont.truetype(font_path_bold, 36)
    font_subtitle = ImageFont.truetype(font_path_regular, 16)
    font_badge = ImageFont.truetype(font_path_bold, 13)
    font_box_header = ImageFont.truetype(font_path_bold, 18)
    font_sub_header = ImageFont.truetype(font_path_bold, 14)
    font_body = ImageFont.truetype(font_path_regular, 13)
    font_body_bold = ImageFont.truetype(font_path_bold, 13)
    font_footer = ImageFont.truetype(font_path_regular, 12)

    # Colors
    c_header_bg = "#0f172a"
    c_card_bg = "#ffffff"
    c_border = "#cbd5e1"
    c_text_main = "#0f172a"
    c_text_muted = "#475569"
    c_brand = "#4f46e5"
    c_accent_green = "#059669"
    c_accent_amber = "#d97706"
    c_accent_rose = "#e11d48"
    c_accent_blue = "#0284c7"
    c_badge_bg = "#ede9fe"
    c_badge_text = "#5b21b6"

    # Top Banner Header
    draw.rectangle([(0, 0), (width, 100)], fill=c_header_bg)
    draw.text((40, 20), "LEAN CANVAS — AI URL ANALYZER", fill="#ffffff", font=font_title)
    draw.text((40, 64), "AI-Powered Website SEO Audit & Recommendation Engine | Strategic Business & Technical Model", fill="#94a3b8", font=font_subtitle)
    
    # Right Header Badge
    draw.rounded_rectangle([(width - 340, 28), (width - 40, 72)], radius=8, fill="#1e293b", outline="#334155", width=1)
    draw.text((width - 325, 38), "PROJECT VERSION 2.0 • PORTFOLIO READY", fill="#38bdf8", font=font_badge)

    # Helper function to draw rounded cards
    def draw_card(x, y, w, h, title, badge_text, items, sub_section=None):
        x, y, w, h = int(x), int(y), int(w), int(h)
        draw.rounded_rectangle([(x, y), (x + w, y + h)], radius=10, fill=c_card_bg, outline=c_border, width=2)
        
        # Header strip
        draw.rounded_rectangle([(x, y), (x + w, y + 46)], radius=10, fill="#f8fafc")
        draw.rectangle([(x, y + 36), (x + w, y + 46)], fill="#f8fafc") # square bottom of header
        draw.line([(x, y + 46), (x + w, y + 46)], fill="#e2e8f0", width=1)
        
        # Header title & badge
        draw.text((x + 16, y + 13), title, fill=c_text_main, font=font_box_header)
        
        if badge_text:
            badge_w = int(font_badge.getlength(badge_text)) + 16
            draw.rounded_rectangle([(x + w - badge_w - 14, y + 12), (x + w - 14, y + 34)], radius=11, fill=c_badge_bg)
            draw.text((x + w - badge_w - 6, y + 15), badge_text, fill=c_badge_text, font=font_badge)
            
        # Draw items
        curr_y = y + 58
        for it in items:
            prefix = "• "
            if isinstance(it, tuple):
                bold_part, regular_part = it
                if bold_part:
                    draw.text((x + 16, curr_y), prefix + bold_part + ": ", fill=c_brand, font=font_body_bold)
                    bold_w = int(font_body_bold.getlength(prefix + bold_part + ": "))
                    draw.text((x + 16 + bold_w, curr_y), regular_part, fill=c_text_muted, font=font_body)
                else:
                    draw.text((x + 30, curr_y), regular_part, fill=c_text_muted, font=font_body)
            else:
                draw.text((x + 16, curr_y), prefix + it, fill=c_text_muted, font=font_body)
            curr_y += 24

        # Draw sub-section (like Existing Alternatives, Early Adopters, etc.)
        if sub_section:
            sub_title, sub_items = sub_section
            line_y = y + h - (len(sub_items) * 23 + 46)
            draw.line([(x + 16, line_y), (x + w - 16, line_y)], fill="#e2e8f0", width=1)
            draw.text((x + 16, line_y + 10), sub_title, fill=c_text_main, font=font_sub_header)
            sub_y = line_y + 32
            for sit in sub_items:
                draw.text((x + 16, sub_y), "▸ " + sit, fill=c_text_muted, font=font_body)
                sub_y += 23

    # Layout Calculations
    margin = 35
    gap = 16
    grid_y = 120
    top_grid_h = 740
    bottom_grid_h = 240
    
    col_w = (width - 2 * margin - 4 * gap) / 5
    row_h_half = (top_grid_h - gap) / 2

    # 1. Column 1: Problem (Full height)
    x1 = margin
    draw_card(
        x=x1, y=grid_y, w=col_w, h=top_grid_h,
        title="1. Problem", badge_text="Critical Gaps",
        items=[
            ("Expensive Tools", "Semrush/Ahrefs cost $99-$499/mo,"),
            ("", "prohibitive for freelancers and students."),
            ("AI Hallucinations", "Generic LLMs invent traffic,"),
            ("", "backlinks, and ranks without crawl data."),
            ("Opaque Metrics", "Black-box SEO scores without"),
            ("", "transparent formulas or explanations."),
            ("SSRF Vulnerabilities", "Scrapers often leak internal"),
            ("", "cloud metadata (169.254.169.254)."),
            ("Analysis Paralysis", "Raw 50-page SEO reports"),
            ("", "overwhelm non-technical site owners.")
        ],
        sub_section=("Existing Alternatives", [
            "Screaming Frog (Desktop only, 500 cap)",
            "Manual Chrome DevTools inspection",
            "ChatGPT prompt audits (unverified data)",
            "Surface-level meta tag checkers"
        ])
    )

    # 2. Column 2: Solution (Top) + Key Metrics (Bottom)
    x2 = x1 + col_w + gap
    draw_card(
        x=x2, y=grid_y, w=col_w, h=row_h_half,
        title="4. Solution", badge_text="Core Capabilities",
        items=[
            ("Safe Web Fetcher", "Anti-SSRF stream client"),
            ("", "with IP validation & redirect check."),
            ("Deterministic Score", "0-100 score based on"),
            ("", "16 rules across 5 categories."),
            ("Grounded Gemini AI", "Synthesizes data,"),
            ("", "actionable fixes & copy suggestions."),
            ("Deep Telemetry", "JSON-LD, robots.txt,"),
            ("", "headings hierarchy & Flesch score."),
            ("Dual Export", "Clean JSON & print PDF.")
        ]
    )
    draw_card(
        x=x2, y=grid_y + row_h_half + gap, w=col_w, h=row_h_half,
        title="8. Key Metrics", badge_text="Growth Drivers",
        items=[
            ("Daily Active Audits", "Total unique URLs"),
            ("", "audited per day/week."),
            ("Audit Execution Time", "Target < 3.5s"),
            ("", "end-to-end response latency."),
            ("Export Conversion Rate", "% of users"),
            ("", "downloading JSON or PDF reports."),
            ("AI Error / Fallback Rate", "Target < 0.5%"),
            ("", "via automated retry engine."),
            ("User Retention", "Repeat weekly scans.")
        ]
    )

    # 3. Column 3: Unique Value Proposition (Full height)
    x3 = x2 + col_w + gap
    draw_card(
        x=x3, y=grid_y, w=col_w, h=top_grid_h,
        title="3. Unique Value Prop.", badge_text="Core Pitch",
        items=[
            ("Instant SEO Truth", "100% grounded, verified"),
            ("", "SEO diagnostics and deterministic 0-100"),
            ("", "scoring in under 4 seconds."),
            ("No Hallucination AI", "Gemini AI constrained"),
            ("", "strictly to inspected HTML telemetry."),
            ("Enterprise Anti-SSRF", "Safe for public"),
            ("", "multi-tenant hosting out of the box."),
            ("Zero Bloat Frontend", "Fast Vanilla JS & CSS3"),
            ("", "without React/Webpack overhead."),
            ("1-Click Copy Assets", "Instant AI-optimized"),
            ("", "titles, descriptions & H1 tags.")
        ],
        sub_section=("High-Level Concept", [
            "'Grammarly meets Screaming Frog,",
            "powered by Google Gemini.'",
            "Transparent • Fast • Security-Hardened"
        ])
    )

    # 4. Column 4: Unfair Advantage (Top) + Channels (Bottom)
    x4 = x3 + col_w + gap
    draw_card(
        x=x4, y=grid_y, w=col_w, h=row_h_half,
        title="9. Unfair Advantage", badge_text="Moat",
        items=[
            ("Hybrid AI Engine", "Deterministic rule math"),
            ("", "blended with generative synthesis."),
            ("Hardened SSRF Shield", "RFC 1918 blocklist,"),
            ("", "DNS re-validation on every redirect."),
            ("Zero Offline Failure", "Automatic fallback"),
            ("", "generator if Gemini API is offline."),
            ("Zero Cost Base", "Runs efficiently on low-cost"),
            ("", "VPS or serverless containers.")
        ]
    )
    draw_card(
        x=x4, y=grid_y + row_h_half + gap, w=col_w, h=row_h_half,
        title="5. Channels", badge_text="Go-To-Market",
        items=[
            ("Open Source & GitHub", "Portfolio & stars"),
            ("", "across Python & developer repos."),
            ("Dev Communities", "Showcases on Dev.to,"),
            ("", "Reddit r/webdev & HackerNews."),
            ("Product Hunt", "SaaS & developer launch."),
            ("Free SEO Web Tool", "Self-hosted live demo"),
            ("", "ranking for 'free website audit'."),
            ("Internship & Interviews", "Live portfolio demo.")
        ]
    )

    # 5. Column 5: Customer Segments (Full height)
    x5 = x4 + col_w + gap
    draw_card(
        x=x5, y=grid_y, w=col_w, h=top_grid_h,
        title="2. Customer Segments", badge_text="Target Users",
        items=[
            ("Freelancers & Agencies", "Conduct fast pre-sales"),
            ("", "audits for prospective clients."),
            ("Small Business Owners", "Understand SEO issues"),
            ("", "without hiring expensive consultants."),
            ("Frontend & Fullstack Devs", "Check site quality,"),
            ("", "JSON-LD & accessibility pre-launch."),
            ("Students & Job Seekers", "High-impact project"),
            ("", "for technical portfolio interviews."),
            ("Bloggers & Marketers", "Optimize meta tags.")
        ],
        sub_section=("Early Adopters", [
            "Solo freelance web developers",
            "BCA / Computer Science students",
            "Bootcamp graduates building web apps",
            "Indie hackers launching new products"
        ])
    )

    # Bottom Row: Cost Structure (Left 50%) & Revenue Streams (Right 50%)
    bottom_y = grid_y + top_grid_h + gap
    bottom_w = (width - 2 * margin - gap) / 2

    # Cost Structure
    draw_card(
        x=margin, y=bottom_y, w=bottom_w, h=bottom_grid_h,
        title="7. Cost Structure", badge_text="Operational Expenses",
        items=[
            ("Cloud Hosting", "VPS / Railway / Docker / Google Cloud Run (~$7 - $20 / month)."),
            ("Gemini AI API", "Gemini 2.5 Flash (~$0.0001 per audit, free tier covers ~15 req/min)."),
            ("Domain & Security", "Custom domain ($12/year), free TLS certificate via Let's Encrypt."),
            ("Developer & Maintenance", "Automated GitHub Actions CI/CD and Pytest test runners.")
        ]
    )

    # Revenue Streams
    draw_card(
        x=margin + bottom_w + gap, y=bottom_y, w=bottom_w, h=bottom_grid_h,
        title="6. Revenue Streams", badge_text="Monetization Strategy",
        items=[
            ("Freemium Tier", "Free individual audits up to 10 scans/day with standard JSON/print reports."),
            ("Pro Tier ($12/mo)", "Unlimited scans, scheduled weekly monitoring, bulk CSV batch audits."),
            ("Agency White-Label ($29/mo)", "Custom agency logos, branded PDF reports, and shareable client links."),
            ("Developer API Tier", "Pay-per-scan headless API access for CI/CD deployment pipelines.")
        ]
    )

    # Footer note
    draw.text((margin, height - 25), "AI URL Analyzer © 2026 • Built with Python, Flask, BeautifulSoup, SSRF Shield & Gemini 2.5 Flash • Full-Stack Architecture", fill="#94a3b8", font=font_footer)
    draw.text((width - margin - 220, height - 25), "Format: Ash Maurya Lean Canvas", fill="#94a3b8", font=font_footer)

    image.save(output_path, "PNG", quality=95)
    print(f"Lean Canvas saved successfully to {output_path}")

    # Also save to docs
    docs_path = "docs/lean-canvas.png"
    image.save(docs_path, "PNG", quality=95)
    print(f"Lean Canvas saved successfully to {docs_path}")

if __name__ == "__main__":
    create_lean_canvas()
