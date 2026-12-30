import os
import sys
import json
import datetime
from urllib.parse import urlparse
import requests
from bs4 import BeautifulSoup


def load_input() -> dict:
    """Loads actor input from Apify environment variables, local storage, or defaults."""
    default_input = {"pageUrl": "https://stripe.com"}

    # 1. Check APIFY_INPUT_VALUE environment variable
    env_input = os.getenv("APIFY_INPUT_VALUE")
    if env_input:
        try:
            parsed = json.loads(env_input)
            if isinstance(parsed, dict) and parsed:
                return parsed
        except Exception:
            pass

    # 2. Check local storage input file
    file_path = os.path.join(".", "storage", "key_value_stores", "default", "INPUT.json")
    if os.path.exists(file_path):
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                parsed = json.load(f)
                if isinstance(parsed, dict) and parsed:
                    return parsed
        except Exception:
            pass

    # 3. Default fallback
    return default_input


def extract_types_from_json(obj, found_types: set):
    """Recursively extracts @type fields from parsed JSON-LD structures."""
    if isinstance(obj, dict):
        if "@type" in obj:
            t = obj["@type"]
            if isinstance(t, list):
                for item in t:
                    if isinstance(item, str):
                        found_types.add(item)
            elif isinstance(t, str):
                found_types.add(t)
        for value in obj.values():
            extract_types_from_json(value, found_types)
    elif isinstance(obj, list):
        for item in obj:
            extract_types_from_json(item, found_types)


def parse_page_data(url: str) -> dict:
    """Fetches HTML content and extracts JSON-LD and Microdata structured elements."""
    timestamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }

    scraped_data = {
        "pageUrl": url,
        "scrapedAt": timestamp,
        "statusCode": None,
        "isSuccess": False,
        "jsonLd": [],
        "microdata": [],
        "schemasFound": [],
        "validationSummary": {
            "jsonLdBlocksCount": 0,
            "jsonLdParseErrors": 0,
            "microdataItemsCount": 0,
            "hasProduct": False,
            "hasOrganization": False,
            "hasEvent": False,
            "hasFAQPage": False,
            "hasArticle": False,
        },
        "error": None,
    }

    try:
        response = requests.get(url, headers=headers, timeout=20, allow_redirects=True)
        scraped_data["statusCode"] = response.status_code
        response.raise_for_status()
        scraped_data["isSuccess"] = True

        soup = BeautifulSoup(response.text, "html.parser")
        schemas_found = set()

        # Extract JSON-LD
        json_ld_scripts = soup.find_all("script", type="application/ld+json")
        for script in json_ld_scripts:
            if not script.string:
                continue
            content = script.string.strip()
            if not content:
                continue

            try:
                parsed_json = json.loads(content)
                scraped_data["jsonLd"].append(parsed_json)
                extract_types_from_json(parsed_json, schemas_found)
            except Exception as parse_err:
                scraped_data["validationSummary"]["jsonLdParseErrors"] += 1
                scraped_data["jsonLd"].append({
                    "_rawContent": content,
                    "_parseError": str(parse_err)
                })

        # Extract Microdata
        microdata_elements = soup.find_all(attrs={"itemscope": True})
        for elem in microdata_elements:
            item_type = elem.get("itemtype", "")
            if item_type:
                type_name = item_type.split("/")[-1]
                schemas_found.add(type_name)

                props = {}
                for prop_elem in elem.find_all(attrs={"itemprop": True}):
                    prop_name = prop_elem.get("itemprop")
                    prop_val = prop_elem.get("content") or prop_elem.get("href") or prop_elem.get_text(strip=True)
                    if prop_name:
                        props[prop_name] = prop_val

                scraped_data["microdata"].append({
                    "itemtype": item_type,
                    "typeName": type_name,
                    "properties": props
                })

        # Summarize types
        type_list = sorted(list(schemas_found))
        scraped_data["schemasFound"] = type_list
        scraped_data["validationSummary"]["jsonLdBlocksCount"] = len(scraped_data["jsonLd"])
        scraped_data["validationSummary"]["microdataItemsCount"] = len(scraped_data["microdata"])
        scraped_data["validationSummary"]["hasProduct"] = "Product" in schemas_found
        scraped_data["validationSummary"]["hasOrganization"] = "Organization" in schemas_found
        scraped_data["validationSummary"]["hasEvent"] = "Event" in schemas_found
        scraped_data["validationSummary"]["hasFAQPage"] = "FAQPage" in schemas_found
        scraped_data["validationSummary"]["hasArticle"] = "Article" in schemas_found or "NewsArticle" in schemas_found or "BlogPosting" in schemas_found

    except requests.exceptions.RequestException as req_err:
        scraped_data["error"] = f"HTTP Request Error: {str(req_err)}"
    except Exception as err:
        scraped_data["error"] = f"Extraction Error: {str(err)}"

    return scraped_data


def save_results(results: list):
    """Saves output to local datasets directory and pushes to Apify Dataset standard API if available."""
    # Local Datasets Saving
    dataset_dir = os.path.join(".", "storage", "datasets", "default")
    os.makedirs(dataset_dir, exist_ok=True)

    for idx, item in enumerate(results, start=1):
        filename = f"{str(idx).zfill(9)}.json"
        filepath = os.path.join(dataset_dir, filename)
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(item, f, ensure_ascii=False, indent=2)

    consolidated_path = os.path.join(dataset_dir, "results.json")
    with open(consolidated_path, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    # Remote Apify Dataset Export
    apify_token = os.getenv("APIFY_TOKEN")
    apify_dataset_id = os.getenv("APIFY_DEFAULT_DATASET_ID")

    if apify_token and apify_dataset_id:
        endpoint = f"https://api.apify.com/v2/datasets/{apify_dataset_id}/items?token={apify_token}"
        try:
            requests.post(
                endpoint,
                json=results,
                headers={"Content-Type": "application/json"},
                timeout=15
            )
        except Exception as api_err:
            sys.stderr.write(f"Warning: Failed to sync to Apify Dataset API: {api_err}\n")


def main():
    input_data = load_input()
    page_url = input_data.get("pageUrl")

    if not page_url or not isinstance(page_url, str):
        page_url = "https://stripe.com"

    # Normalize protocol
    parsed = urlparse(page_url)
    if not parsed.scheme:
        page_url = f"https://{page_url}"

    record = parse_page_data(page_url)
    dataset = [record]

    save_results(dataset)

    # Final log structured JSON required output
    log_output = {
        "APIFY_DATASET_COUNT": len(dataset),
        "status": "COMPLETED",
        "targetUrl": page_url,
        "schemasDetected": record.get("schemasFound", [])
    }
    sys.stdout.write(json.dumps(log_output, ensure_ascii=False) + "\n")
    sys.stdout.flush()


if __name__ == "__main__":
    main()