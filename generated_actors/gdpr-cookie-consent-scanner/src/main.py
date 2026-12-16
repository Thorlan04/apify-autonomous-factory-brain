import os
import sys
import json
import re
from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import urlparse
import requests
from bs4 import BeautifulSoup

# Counter for dataset items stored locally
ITEM_COUNTER = 0

def load_input() -> dict:
    """Loads input configuration following Apify resolution order."""
    default_input = {"url": "https://wikipedia.org"}
    
    # 1. Try local storage file
    local_input_path = Path("./storage/key_value_stores/default/INPUT.json")
    if local_input_path.exists():
        try:
            with open(local_input_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                if data and isinstance(data, dict):
                    return data
        except Exception:
            pass

    # 2. Try environment variable
    env_input = os.environ.get("APIFY_INPUT_VALUE")
    if env_input:
        try:
            parsed = json.loads(env_input)
            if parsed and isinstance(parsed, dict):
                return parsed
        except Exception:
            pass

    return default_input


def push_item(item: dict) -> None:
    """Saves item locally and optionally pushes to Apify cloud dataset if configured."""
    global ITEM_COUNTER
    ITEM_COUNTER += 1

    # Local storage creation
    dataset_dir = Path("./storage/datasets/default")
    dataset_dir.mkdir(parents=True, exist_ok=True)
    
    file_name = f"{ITEM_COUNTER:09d}.json"
    file_path = dataset_dir / file_name
    with open(file_path, "w", encoding="utf-8") as f:
        json.dump(item, f, indent=2, ensure_ascii=False)

    # Remote API push if running on Apify environment
    token = os.environ.get("APIFY_TOKEN")
    dataset_id = os.environ.get("APIFY_DEFAULT_DATASET_ID")
    if token and dataset_id:
        url = f"https://api.apify.com/v2/datasets/{dataset_id}/items?token={token}"
        try:
            requests.post(url, json=item, timeout=10)
        except Exception as e:
            sys.stderr.write(f"Failed to post item to Apify Dataset: {e}\n")

    # Required structured log
    print(json.dumps({
        "event": "ITEM_SAVED",
        "APIFY_DATASET_COUNT": ITEM_COUNTER,
        "url": item.get("url")
    }), flush=True)


def parse_raw_cookies(cookie_headers: list, target_domain: str) -> list:
    """Parses raw Set-Cookie header strings and flags pre-consent risks."""
    parsed_cookies = []
    
    # Known tracker cookie prefixes/names
    known_analytics = ["_ga", "_gid", "_gat", "_clck", "_clsk", "pk_id", "pk_ses", "matomo", "_hjid", "_hj"]
    known_marketing = ["_fbp", "_fbc", "fr", "tr", "IDE", "test_cookie", "_gcl_au", "muc_ads", "personalization_id"]

    for raw_header in cookie_headers:
        parts = [p.strip() for p in raw_header.split(";")]
        if not parts or "=" not in parts[0]:
            continue

        name_val = parts[0].split("=", 1)
        name = name_val[0].strip()
        val = name_val[1].strip() if len(name_val) > 1 else ""

        attributes = {}
        for attr in parts[1:]:
            if "=" in attr:
                k, v = attr.split("=", 1)
                attributes[k.lower().strip()] = v.strip()
            else:
                attributes[attr.lower().strip()] = True

        cookie_domain = attributes.get("domain", target_domain)
        is_httponly = attributes.get("httponly", False) is True
        is_secure = attributes.get("secure", False) is True
        samesite = attributes.get("samesite", "NotSpecified")

        # Categorization logic
        category = "Necessary/Unknown"
        risk = "LOW"

        if any(name.startswith(prefix) for prefix in known_analytics):
            category = "Analytics"
            risk = "HIGH"
        elif any(name.startswith(prefix) for prefix in known_marketing):
            category = "Marketing/Tracking"
            risk = "CRITICAL"
        elif cookie_domain and not target_domain.endswith(cookie_domain.lstrip(".")):
            category = "Third-Party"
            risk = "HIGH"

        parsed_cookies.append({
            "name": name,
            "value_preview": val[:15] + "..." if len(val) > 15 else val,
            "domain": cookie_domain,
            "path": attributes.get("path", "/"),
            "httponly": is_httponly,
            "secure": is_secure,
            "samesite": samesite,
            "category": category,
            "pre_consent_risk": risk
        })

    return parsed_cookies


def detect_trackers(soup: BeautifulSoup, html_content: str) -> list:
    """Scans HTML scripts and inline code for active tracking signatures."""
    signatures = [
        {"name": "Google Analytics 4", "type": "Analytics", "pattern": r"googletagmanager\.com/gtag/js|gtag\(['\"]config['\"],\s*['\"]G-"},
        {"name": "Google Tag Manager", "type": "Tag Manager", "pattern": r"googletagmanager\.com/gtm\.js"},
        {"name": "Universal Analytics (Legacy)", "type": "Analytics", "pattern": r"google-analytics\.com/analytics\.js|ga\(['\"]create['\"]"},
        {"name": "Meta/Facebook Pixel", "type": "Marketing", "pattern": r"connect\.facebook\.net/[^/]+/fbevents\.js|fbq\(['\"]init['\"]"},
        {"name": "Hotjar Analytics", "type": "Behavioral", "pattern": r"static\.hotjar\.com/c/hotjar-|hj\(['\"]init['\"]"},
        {"name": "TikTok Pixel", "type": "Marketing", "pattern": r"analytics\.tiktok\.com/i18n/pixel/sdk\.js|ttq\.load"},
        {"name": "LinkedIn Insight Tag", "type": "Marketing", "pattern": r"snap\.licdn\.com/li\.lms-analytics/insight\.min\.js|_linkedin_data_partner_ids"},
        {"name": "HubSpot Tracking", "type": "Analytics/CRM", "pattern": r"js\.hs-scripts\.com|js\.hsanalytics\.net"},
        {"name": "Microsoft Clarity", "type": "Behavioral", "pattern": r"www\.clarity\.ms/tag"},
        {"name": "Yandex Metrika", "type": "Analytics", "pattern": r"mc\.yandex\.ru/metrika/tag\.js"},
        {"name": "Criteo Tracking", "type": "Marketing", "pattern": r"static\.criteo\.net/js/ld/ld\.js"}
    ]

    detected = []
    
    # 1. Inspect external script tags
    scripts = soup.find_all("script")
    script_sources = [s.get("src", "") for s in scripts if s.get("src")]

    for sig in signatures:
        found = False
        evidence = ""

        # Search in external SRCs
        for src in script_sources:
            if re.search(sig["pattern"], src, re.IGNORECASE):
                found = True
                evidence = f"Script SRC: {src}"
                break

        # Search in inline code if not found yet
        if not found and re.search(sig["pattern"], html_content, re.IGNORECASE):
            found = True
            evidence = "Inline JavaScript match"

        if found:
            detected.append({
                "name": sig["name"],
                "type": sig["type"],
                "evidence": evidence
            })

    return detected


def main():
    input_data = load_input()
    raw_url = input_data.get("url", "https://wikipedia.org")

    if not raw_url.startswith("http://") and not raw_url.startswith("https://"):
        url = "https://" + raw_url
    else:
        url = raw_url

    parsed_url = urlparse(url)
    domain = parsed_url.netloc or parsed_url.path

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
        "Cache-Control": "no-cache",
        "Pragma": "no-cache"
    }

    scan_timestamp = datetime.now(timezone.utc).isoformat()

    try:
        session = requests.Session()
        response = session.get(url, headers=headers, timeout=15, allow_redirects=True)
        
        # Capture raw Set-Cookie headers accurately
        raw_cookie_headers = []
        if hasattr(response.raw, "headers"):
            raw_cookie_headers = response.raw.headers.getlist("Set-Cookie")
        if not raw_cookie_headers and "Set-Cookie" in response.headers:
            raw_cookie_headers = [response.headers["Set-Cookie"]]

        cookies_found = parse_raw_cookies(raw_cookie_headers, domain)

        # Parse HTML for trackers
        soup = BeautifulSoup(response.text, "html.parser")
        trackers_found = detect_trackers(soup, response.text)

        # Formulate compliance evaluation
        high_risk_cookies = [c for c in cookies_found if c["pre_consent_risk"] in ["HIGH", "CRITICAL"]]
        violations = []

        for c in high_risk_cookies:
            violations.append(f"Pre-consent cookie dropped: '{c['name']}' (Category: {c['category']})")

        for t in trackers_found:
            violations.append(f"Pre-consent tracking script executed: '{t['name']}' ({t['type']})")

        is_compliant = len(violations) == 0
        status = "COMPLIANT" if is_compliant else "NON_COMPLIANT"

        result = {
            "url": url,
            "final_url": response.url,
            "scanned_at": scan_timestamp,
            "status": status,
            "http_status": response.status_code,
            "summary": {
                "total_pre_consent_cookies": len(cookies_found),
                "high_risk_cookies_count": len(high_risk_cookies),
                "trackers_detected_count": len(trackers_found),
                "compliance_score": 100 if is_compliant else max(0, 100 - (len(high_risk_cookies) * 20 + len(trackers_found) * 15))
            },
            "cookies_detected": cookies_found,
            "trackers_detected": trackers_found,
            "violations": violations,
            "error": None
        }

    except Exception as err:
        # Fallback record ensuring Actor execution reliability
        result = {
            "url": url,
            "final_url": url,
            "scanned_at": scan_timestamp,
            "status": "ERROR",
            "http_status": None,
            "summary": {
                "total_pre_consent_cookies": 0,
                "high_risk_cookies_count": 0,
                "trackers_detected_count": 0,
                "compliance_score": 0
            },
            "cookies_detected": [],
            "trackers_detected": [],
            "violations": [],
            "error": str(err)
        }

    push_item(result)

if __name__ == "__main__":
    main()