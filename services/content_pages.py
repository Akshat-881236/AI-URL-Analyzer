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
                    "Every completed scan for guests is kept privately inside your own web browser so you can reopen past results whenever you return. If you sign in with a verified DPGNotes account, your past reports sync cleanly to your cloud workspace and any saved reports from this browser move with your account automatically.",
                    "You can visit /history directly to view, open, remove individual items, or clear your saved reports. You can also manage or remove synced history directly inside your DPGNotes Contributor Dashboard."
                ],
                "bullets": [
                    "Click Audit History in the header or report bar to switch between past scans.",
                    "Delete single reports individually or click Clear All to remove saved history.",
                    "Click Print / PDF for a printer-friendly layout without extra navigation clutter."
                ]
            },
            {
                "id": "quotas-and-plans",
                "title": "5. Free Allowances & Optional Paid Plans",
                "paragraphs": [
                    "Every visitor gets generous monthly access without paying: up to 3 Quick Checks per month, 1 Full Site Review per month, and up to 5 Live Previews per month (with up to 1 Live Preview per day).",
                    "Need higher daily limits? Sign in with DPGNotes to upgrade for 30 days using earned DPGCoins (800 DPGCoins equal 1 INR, activated automatically right away) or manual UPI verification through official DPGNotes channels."
                ],
                "bullets": [
                    "Go Plan (99 INR or 79,200 DPGCoins / 30 days): 5 Quick Checks, 1 Live Preview, and 3 Full Site Reviews daily.",
                    "Pro Plan (199 INR or 1,59,200 DPGCoins / 30 days): 15 Quick Checks, 5 Live Previews, and 8 Full Site Reviews daily.",
                    "Plus Plan (399 INR or 3,19,200 DPGCoins / 30 days): 25 Quick Checks, 10 Live Previews, and 14 Full Site Reviews daily."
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
                "title": "2. Information Used During a Scan or Sign-In",
                "paragraphs": [
                    "When you submit a public website link, we retrieve the publicly available page content at that address to measure titles, headings, links, images, and readability.",
                    "If you choose to sign in with your DPGNotes account (using DPGNotes verification or your registered email, ID, and password), DPGNotes verifies your identity and links your Contributor profile so your audit reports, quota balance, and DPGCoins purchases sync across devices cleanly."
                ],
                "bullets": [
                    "Submitted public URLs are fetched only to generate the requested report.",
                    "Guests never need an account to run monthly free scans; signed-in DPGNotes users enjoy cloud-synced report history.",
                    "We never sell, rent, or trade your browsing activity, credentials, or audit results to third-party advertisers."
                ]
            },
            {
                "id": "local-history",
                "title": "3. Managing or Deleting Your Report History",
                "paragraphs": [
                    "For guests, completed reports are saved locally in your own web browser. When you sign in with DPGNotes, any saved reports in your current browser automatically transfer into your DPGNotes cloud history so you can open them later from either site.",
                    "You remain in full control of your saved records at every step:"
                ],
                "bullets": [
                    "Remove any single report or click Clear All anytime from Audit History on this site.",
                    "View, open, or delete your synced reports from the DPGNotes Contributor Dashboard under Audit History & Plans.",
                    "Guest users can also remove local reports directly by clearing browser site storage."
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
                "title": "3. Quotas, Paid Plans & DPGCoins Purchases",
                "paragraphs": [
                    "Freemium visitors receive up to 3 Quick Checks per month, 1 Full Site Review per month, and up to 5 Live Previews per month (capped at 1 Live Preview per day). Each single-use audit session token authorizes one scan and expires automatically once used.",
                    "Signed-in DPGNotes users may upgrade for 30 days to Go (99 INR or 79,200 DPGCoins), Pro (199 INR or 1,59,200 DPGCoins), or Plus (399 INR or 3,19,200 DPGCoins), calculated at 800 DPGCoins per 1 INR. Upgrades redeemed with DPGCoins activate automatically right away and transfer the redeemed coins directly to the platform admin vault. Manual INR payments must be sent only through the official DPGNotes payment channel (UPI 9953854901@ybl or phone 9953854901) with proof shared via akshatpsd2005@gmail.com or its.akshatnetworkhub23@gmail.com for admin review."
                ]
            },
            {
                "id": "guidance-notice",
                "title": "4. Informational Guidance Only",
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
                    "Essential Audit History Storage: Keeps copies of recent reports on your device so guests can reopen past scans quickly.",
                    "Signed-In Session Storage: Keeps your verified DPGNotes session and synced cloud preference active safely.",
                    "No Third-Party Ad Trackers: We do not place cross-site behavioral advertising cookies or sell audience profiles."
                ]
            },
            {
                "id": "managing-storage",
                "title": "3. Managing or Clearing Your Data",
                "paragraphs": [
                    "You stay in complete control of your saved reports. You can remove individual audits or clear all saved records at any time:"
                ],
                "bullets": [
                    "Open Audit History inside the app and remove single records or click Clear All.",
                    "If signed in with DPGNotes, manage or delete synced history from either platform.",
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
                    "Attempting to bypass access controls, reuse expired single-use action tokens, manipulate session addresses, or embed the tool without permission.",
                    "Trying to evade free monthly or daily quota limits, submitting falsified payment references, or bypassing official verification.",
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
