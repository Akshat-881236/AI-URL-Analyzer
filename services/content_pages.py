"""
services/content_pages.py
=========================
Human-written editorial copy for informational pages (User Manual, Privacy Policy,
Terms of Use, Cookies Policy, Code of Conduct) and friendly HTTP error pages.
Avoids internal technical details, implementation notes, and business logic.
"""

from __future__ import annotations

from typing import Any, Dict


INFO_PAGES: Dict[str, Dict[str, Any]] = {
    "user-manual": {
        "slug": "user-manual",
        "title": "User Manual | AI URL Analyzer",
        "heading": "User Manual & Quick Guide",
        "subtitle": "Everything you need to run a website check, read your report, and act on what matters.",
        "meta_description": "Learn how to check any public webpage, review your score, explore page structure, watch live page loading, and save reports in your browser.",
        "updated_at": "December 2026",
        "sections": [
            {
                "id": "getting-started",
                "title": "1. Checking Your First Webpage",
                "paragraphs": [
                    "Start on the homepage by typing or pasting any public web address into the search box. You can include https:// or simply type a domain name such as example.com.",
                    "Next, choose how deep you want the review to go. Quick Check reviews the single page you entered in just a few seconds. Full Site Review also follows key links on the same website—such as About, Resources, or Guides—so you can see how your pages connect."
                ],
                "bullets": [
                    "Paste any public webpage link and select Quick Check or Full Site Review.",
                    "Click Audit Website and wait while the page is loaded and reviewed.",
                    "Review your overall 0 to 100 score, category breakdown, and step-by-step improvement ideas."
                ]
            },
            {
                "id": "reading-your-score",
                "title": "2. Understanding Your Report",
                "paragraphs": [
                    "Your report opens with an overall health score out of 100 alongside a letter grade. Higher scores mean your page is clear, easy to read, mobile-friendly, and well organized for search engines.",
                    "Below the score card, you will find individual score tiles for areas like page titles, headings, page speed, images, links, security, and structured data. Clicking any tile jumps straight to that part of the report."
                ],
                "bullets": [
                    "Search Snippet Preview: Shows how your page title and summary are likely to look in search results.",
                    "Checklist Filters: Filter findings by Passed, Warnings, or Failed so you can tackle high-priority fixes first.",
                    "Heading Outline: Displays your page headings in order from H1 down to H6 so you can spot skipped heading levels.",
                    "Structured Data & Owner Info: Summarizes author, organization, and site details along with clickable reference links."
                ]
            },
            {
                "id": "live-preview",
                "title": "3. Using the Live Page Load Preview",
                "paragraphs": [
                    "Some modern websites load titles, text, or cards only after the page opens in a visitor's browser. Inside the Live Page Load Preview panel, click Start Live Preview to watch how your page renders across 15 snapshots taken every 4 seconds.",
                    "Use the playback button or drag the timeline slider to move between snapshots, check the visible page title at each moment, and confirm that visitors see complete content."
                ],
                "bullets": [
                    "Press Play to step automatically through all 15 frames.",
                    "Click any marker along the timeline bar to jump directly to a specific timestamp.",
                    "Check whether your page title and content settle cleanly within the first few seconds."
                ]
            },
            {
                "id": "saving-and-exporting",
                "title": "4. Saving History, Printing & Exporting",
                "paragraphs": [
                    "Every completed scan is kept privately inside your own web browser so you can reopen past results whenever you return. When saved records exist on your device, the Audit History button appears right in the top bar.",
                    "You can also visit /history directly to open your saved reports list, download a JSON copy for your records, or print a clean PDF summary to share with your team or clients."
                ],
                "bullets": [
                    "Click Audit History in the header or report bar to switch between past scans.",
                    "Use Clear All inside the history window whenever you want to wipe saved browser records.",
                    "Click Print / PDF for a printer-friendly layout without extra navigation clutter."
                ]
            }
        ]
    },
    "privacy": {
        "slug": "privacy",
        "title": "Privacy Policy | AI URL Analyzer",
        "heading": "Privacy Policy",
        "subtitle": "How we handle web addresses you check and how your saved reports stay in your control.",
        "meta_description": "Read the AI URL Analyzer Privacy Policy. Learn what information is used during a webpage check and how your report history stays on your device.",
        "updated_at": "December 2026",
        "sections": [
            {
                "id": "overview",
                "title": "1. Our Approach to Privacy",
                "paragraphs": [
                    "AI URL Analyzer is designed so you can review public websites without creating an account, sharing your name, or handing over personal files. We keep data collection minimal and focus solely on inspecting the public web address you ask us to check."
                ]
            },
            {
                "id": "what-we-process",
                "title": "2. Information Used During a Scan",
                "paragraphs": [
                    "When you submit a public website link, we retrieve the publicly available page content at that address in order to measure titles, headings, links, images, and page readability. Once your report is returned to your browser, you control what happens next.",
                    "We do not ask for passwords, private logins, payment card numbers, or private account credentials, and you should never enter private or restricted links into this tool."
                ],
                "bullets": [
                    "Submitted public URLs are fetched only to generate the requested report.",
                    "Basic request rate protections help keep the service reliable for everyone.",
                    "We never sell, rent, or trade your browsing activity or audit results to third-party advertisers."
                ]
            },
            {
                "id": "local-history",
                "title": "3. Reports Saved in Your Browser",
                "paragraphs": [
                    "Your past audit reports are saved locally inside your own web browser so you can reopen them later without signing in. Because those records live on your device rather than a shared public directory, opening a report link on a different browser or after clearing browser storage will show an Audit History Not Found notice."
                ],
                "bullets": [
                    "You can delete saved reports anytime using the Clear All button in Audit History.",
                    "Clearing site data in your browser settings also removes saved reports immediately."
                ]
            },
            {
                "id": "third-party-links",
                "title": "4. External Links & Website Previews",
                "paragraphs": [
                    "Reports may display links found on the website you scanned—such as social profiles, author pages, or organization links. Before opening unfamiliar third-party websites directly from our pages, a confirmation notice lets you review the destination domain and policy links first."
                ]
            },
            {
                "id": "policy-updates",
                "title": "5. Changes to This Policy",
                "paragraphs": [
                    "We may refine this Privacy Policy as features evolve. Any updates take effect as soon as they are published on this page with an updated revision date."
                ]
            }
        ]
    },
    "terms": {
        "slug": "terms",
        "title": "Terms of Use | AI URL Analyzer",
        "heading": "Terms of Use",
        "subtitle": "Simple, fair terms for using AI URL Analyzer to inspect public websites.",
        "meta_description": "Review the Terms of Use for AI URL Analyzer, including acceptable website scanning, report guidance disclaimers, and service availability.",
        "updated_at": "December 2026",
        "sections": [
            {
                "id": "acceptance",
                "title": "1. Accepting These Terms",
                "paragraphs": [
                    "By visiting or using AI URL Analyzer, you agree to follow these Terms of Use. If you do not agree with any part of these terms, please stop using the website."
                ]
            },
            {
                "id": "permitted-use",
                "title": "2. Responsible Website Scanning",
                "paragraphs": [
                    "You may use this tool to inspect websites you own, manage, or are otherwise permitted to review publicly. You remain fully responsible for the web addresses you submit."
                ],
                "bullets": [
                    "Only submit valid, publicly accessible websites.",
                    "Do not use automated scripts or repeated high-volume requests to overload this tool or any target website.",
                    "Do not attempt to probe private networks, restricted admin portals, or hidden internal addresses."
                ]
            },
            {
                "id": "informational-nature",
                "title": "3. Informational Guidance Only",
                "paragraphs": [
                    "Audit scores, checklist notices, and improvement suggestions are offered as helpful guidance based on what was observed on the public webpage at the time of your scan. Search engines frequently update how they rank pages, so no audit tool can promise a specific search position or traffic outcome."
                ]
            },
            {
                "id": "intellectual-property",
                "title": "4. Website Content & Ownership",
                "paragraphs": [
                    "The AI URL Analyzer interface, layout, and original guide content belong to their respective owners. Content, images, titles, and structured metadata displayed from scanned websites remain the property of those third-party website owners."
                ]
            },
            {
                "id": "availability",
                "title": "5. Service Availability & Liability",
                "paragraphs": [
                    "We work hard to keep this tool accurate and fast, but it is provided on an 'as is' and 'as available' basis. We are not responsible for downtime on target websites, network interruptions, or business decisions made solely from a report."
                ]
            }
        ]
    },
    "cookies-policy": {
        "slug": "cookies-policy",
        "title": "Cookies Policy | AI URL Analyzer",
        "heading": "Cookies & Browser Storage Policy",
        "subtitle": "Clear details on how browser storage works here—with zero advertising trackers.",
        "meta_description": "Learn how AI URL Analyzer uses strictly necessary browser storage to save your audit history locally without invasive tracking cookies.",
        "updated_at": "December 2026",
        "sections": [
            {
                "id": "what-we-use",
                "title": "1. How We Use Browser Storage",
                "paragraphs": [
                    "Instead of loading your browser with marketing or ad-tracking cookies, AI URL Analyzer keeps things light. We rely on standard built-in browser storage purely to remember your own completed website reports on your device so you can revisit them quickly."
                ]
            },
            {
                "id": "categories",
                "title": "2. Types of Storage Used",
                "paragraphs": [
                    "Only essential functionality uses storage in your browser:"
                ],
                "bullets": [
                    "Essential Audit History Storage: Keeps copies of the reports you generate so your Audit History list works instantly without an account.",
                    "No Third-Party Ad Trackers: We do not place cross-site behavioral advertising cookies or sell audience profiles."
                ]
            },
            {
                "id": "managing-storage",
                "title": "3. Managing or Clearing Your Data",
                "paragraphs": [
                    "You stay in complete control of what stays on your device. You can delete saved audit history at any time in two ways:"
                ],
                "bullets": [
                    "Open Audit History inside the app and click Clear All.",
                    "Open your web browser's Privacy or Site Data settings and clear storage for this site."
                ]
            },
            {
                "id": "third-party-fonts",
                "title": "4. External Assets & Fonts",
                "paragraphs": [
                    "Standard web typography may be loaded cleanly from trusted font delivery providers when you view pages. Those requests follow your browser's normal caching rules."
                ]
            }
        ]
    },
    "code-of-conduct": {
        "slug": "code-of-conduct",
        "title": "Code of Conduct | AI URL Analyzer",
        "heading": "Code of Conduct",
        "subtitle": "Our shared standards for respectful, safe, and ethical web analysis.",
        "meta_description": "Read the AI URL Analyzer Code of Conduct outlining ethical website auditing, respect for site owners, and safe community behavior.",
        "updated_at": "December 2026",
        "sections": [
            {
                "id": "our-pledge",
                "title": "1. Respectful & Constructive Purpose",
                "paragraphs": [
                    "AI URL Analyzer exists to help website owners, students, writers, and developers build cleaner, faster, and more accessible pages. We expect everyone using this service to act ethically and respect the websites they review."
                ]
            },
            {
                "id": "expected-behavior",
                "title": "2. Expected Conduct",
                "paragraphs": [
                    "When auditing websites or sharing feedback, please follow these practical principles:"
                ],
                "bullets": [
                    "Scan only public webpages that you own or have a legitimate reason to review.",
                    "Use recommendations constructively to improve accessibility, readability, and user experience.",
                    "Respect site owners' privacy, terms of service, and published contact guidelines.",
                    "Share reports responsibly without misrepresenting automated suggestions as guaranteed search promises."
                ]
            },
            {
                "id": "unacceptable-behavior",
                "title": "3. Unacceptable Behavior",
                "paragraphs": [
                    "The following activities are strictly unwelcome on this platform:"
                ],
                "bullets": [
                    "Attempting to bypass access controls, alter session addresses manually, or embed the tool without permission.",
                    "Using repeated automated scans to harass, disrupt, or slow down another person's website.",
                    "Uploading, requesting, or distributing harmful links, malware hosts, or unlawful content.",
                    "Harassing contributors, website owners, or fellow users in feedback or issue reports."
                ]
            },
            {
                "id": "enforcement",
                "title": "4. Keeping the Service Safe",
                "paragraphs": [
                    "Requests that violate these guidelines may be blocked automatically to protect users and third-party site owners. Thank you for helping keep web auditing helpful, transparent, and safe for everyone."
                ]
            }
        ]
    },
}


ERROR_PAGES: Dict[int, Dict[str, str]] = {
    400: {
        "code": "400",
        "badge": "Invalid Request",
        "title": "We Could Not Understand That Request",
        "message": "The link or request details sent to this page appear incomplete. Double-check the web address and try again from the homepage.",
    },
    401: {
        "code": "401",
        "badge": "Sign-In Required",
        "title": "Authorization Required",
        "message": "You do not have permission to open this page directly. Return to the homepage to start a fresh website check.",
    },
    403: {
        "code": "403",
        "badge": "Access Restricted",
        "title": "Access to This Page Is Restricted",
        "message": "This link cannot be opened directly or embedded from an unauthorized location. Please start safely from the homepage.",
    },
    404: {
        "code": "404",
        "badge": "Page Not Found",
        "title": "We Could Not Find That Page",
        "message": "The page you are looking for may have moved, changed address, or no longer exists. Use the buttons below to return to the analyzer or browse the User Manual.",
    },
    429: {
        "code": "429",
        "badge": "Too Many Requests",
        "title": "Please Slow Down for a Moment",
        "message": "You have run several website checks in a short period. Wait about a minute and try your scan again.",
    },
    500: {
        "code": "500",
        "badge": "Temporary Issue",
        "title": "Something Went Wrong on Our Side",
        "message": "We ran into an unexpected hiccup while loading this page. Your saved browser history is safe—please return to the homepage and try again.",
    },
    503: {
        "code": "503",
        "badge": "Temporarily Unavailable",
        "title": "Service Is Temporarily Busy",
        "message": "Our page checker is briefly catching up or undergoing maintenance. Please wait a short moment and refresh the page.",
    },
}
