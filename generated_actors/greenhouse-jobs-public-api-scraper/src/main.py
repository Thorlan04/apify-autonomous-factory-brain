import json
import os
from pathlib import Path
import re
import sys
from datetime import datetime, timezone
import requests
from bs4 import BeautifulSoup

DEFAULT_INPUT = {"boardToken": "github"}
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/122.0.0.0 Safari/537.36"
)

def load_input() -> dict:
    """Loads actor input from Apify environment, local file, or default fallback."""
    env_input = os.environ.get("APIFY_INPUT_VALUE")
    if env_input:
        try:
            return json.loads(env_input)
        except Exception:
            pass

    input_file = Path("./storage/key_value_stores/default/INPUT.json")
    if input_file.exists():
        try:
            with open(input_file, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass

    return DEFAULT_INPUT

def extract_board_token(input_val: str) -> str:
    """Extracts board token even if user passed a full URL."""
    val = str(input_val).strip()
    if "boards.greenhouse.io" in val:
        match = re.search(r"boards\.greenhouse\.io/([^/?#]+)", val)
        if match:
            return match.group(1)
    return val.strip("/")

def clean_html_text(html_content: str) -> str:
    """Converts HTML job descriptions into clean, formatted plain text."""
    if not html_content:
        return ""
    soup = BeautifulSoup(html_content, "html.parser")
    for br in soup.find_all("br"):
        br.replace_with("\n")
    for p in soup.find_all(["p", "div", "h1", "h2", "h3", "h4", "li"]):
        p.append("\n")
    text = soup.get_text()
    lines = [line.strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)

def save_output(items: list) -> None:
    """Saves records to local Apify dataset storage and attempts remote sync."""
    dataset_dir = Path("./storage/datasets/default")
    dataset_dir.mkdir(parents=True, exist_ok=True)

    for index, item in enumerate(items, start=1):
        file_path = dataset_dir / f"{index:09d}.json"
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(item, f, ensure_ascii=False, indent=2)

    apify_token = os.environ.get("APIFY_TOKEN")
    apify_dataset_id = os.environ.get("APIFY_DEFAULT_DATASET_ID")

    if apify_token and apify_dataset_id:
        url = f"https://api.apify.com/v2/datasets/{apify_dataset_id}/items?token={apify_token}"
        try:
            headers = {"Content-Type": "application/json"}
            chunk_size = 500
            for i in range(0, len(items), chunk_size):
                chunk = items[i : i + chunk_size]
                requests.post(url, json=chunk, headers=headers, timeout=30)
        except Exception as e:
            print(f"Warning: Failed to sync with Apify dataset API: {e}", file=sys.stderr)

    log_payload = {
        "APIFY_DATASET_COUNT": len(items),
        "status": "SUCCESS",
        "message": f"Successfully extracted and stored {len(items)} records."
    }
    print(json.dumps(log_payload), flush=True)

def main():
    input_data = load_input()
    raw_token = input_data.get("boardToken") or input_data.get("board_token") or "github"
    board_token = extract_board_token(raw_token)

    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT, "Accept": "application/json"})

    jobs_url = f"https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs?content=true"
    departments_url = f"https://boards-api.greenhouse.io/v1/boards/{board_token}/departments"

    scraped_at = datetime.now(timezone.utc).isoformat()
    extracted_items = []

    try:
        dept_lookup = {}
        try:
            dept_res = session.get(departments_url, timeout=20)
            if dept_res.status_code == 200:
                dept_data = dept_res.json()
                for d in dept_data.get("departments", []):
                    dept_lookup[d.get("id")] = d.get("name")
        except Exception:
            pass

        response = session.get(jobs_url, timeout=30)
        
        if response.status_code != 200:
            error_item = {
                "error": True,
                "status_code": response.status_code,
                "board_token": board_token,
                "message": f"Failed to fetch jobs from Greenhouse API. HTTP Status: {response.status_code}",
                "scraped_at": scraped_at
            }
            extracted_items.append(error_item)
        else:
            data = response.json()
            jobs_list = data.get("jobs", [])

            if not jobs_list:
                extracted_items.append({
                    "board_token": board_token,
                    "jobs_count": 0,
                    "message": "No open positions found for this board token.",
                    "scraped_at": scraped_at
                })

            for job in jobs_list:
                job_id = str(job.get("id", ""))
                title = job.get("title", "").strip()
                location = job.get("location", {}).get("name") if isinstance(job.get("location"), dict) else ""
                url = job.get("absolute_url", "")
                updated_at = job.get("updated_at")
                requisition_id = job.get("requisition_id")
                
                departments = [
                    d.get("name") for d in job.get("departments", []) if d.get("name")
                ]
                offices = [
                    o.get("name") for o in job.get("offices", []) if o.get("name")
                ]
                
                content_html = job.get("content", "")
                content_text = clean_html_text(content_html)

                item = {
                    "id": job_id,
                    "board_token": board_token,
                    "title": title,
                    "location": location,
                    "url": url,
                    "requisition_id": requisition_id,
                    "departments": departments,
                    "offices": offices,
                    "updated_at": updated_at,
                    "content_html": content_html,
                    "content_text": content_text,
                    "scraped_at": scraped_at
                }
                extracted_items.append(item)

    except Exception as e:
        extracted_items.append({
            "error": True,
            "board_token": board_token,
            "message": f"Unhandled execution error: {str(e)}",
            "scraped_at": scraped_at
        })

    if not extracted_items:
        extracted_items.append({
            "error": True,
            "board_token": board_token,
            "message": "Extraction yielded empty results.",
            "scraped_at": scraped_at
        })

    save_output(extracted_items)

if __name__ == "__main__":
    main()