import json
import os
import sys
from pathlib import Path
import requests


def load_input() -> dict:
    """Loads input configuration from environment, local store, or default fallback."""
    default_input = {"companySlug": "netflix"}

    input_val = os.getenv("APIFY_INPUT_VALUE")
    if input_val:
        try:
            parsed = json.loads(input_val)
            if isinstance(parsed, dict) and parsed:
                return parsed
        except Exception:
            pass

    input_file = Path("./storage/key_value_stores/default/INPUT.json")
    if input_file.exists():
        try:
            with open(input_file, "r", encoding="utf-8") as f:
                parsed = json.load(f)
                if isinstance(parsed, dict) and parsed:
                    return parsed
        except Exception:
            pass

    return default_input


def clean_company_slug(slug_input: str) -> str:
    """Extracts and cleans the company slug from potential URLs or user strings."""
    slug = str(slug_input).strip()
    if "/" in slug:
        slug = slug.rstrip("/").split("/")[-1]
    return slug


def fetch_lever_postings(company_slug: str) -> list:
    """Fetches job postings from Lever's public API."""
    url = f"https://api.lever.co/v0/postings/{company_slug}?mode=json"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "application/json",
    }

    response = requests.get(url, headers=headers, timeout=30)
    response.raise_for_status()

    data = response.json()
    if not isinstance(data, list):
        raise ValueError(f"Expected a list of postings from Lever API, got: {type(data)}")
    return data


def transform_job_posting(job: dict, company_slug: str) -> dict:
    """Transforms a raw Lever job posting object into a clean structured format."""
    categories = job.get("categories", {}) if isinstance(job.get("categories"), dict) else {}

    return {
        "id": job.get("id"),
        "text": job.get("text"),
        "companySlug": company_slug,
        "createdAt": job.get("createdAt"),
        "hostedUrl": job.get("hostedUrl"),
        "applyUrl": job.get("applyUrl"),
        "location": categories.get("location"),
        "department": categories.get("department"),
        "commitment": categories.get("commitment"),
        "team": categories.get("team"),
        "allCategories": categories,
        "description": job.get("description"),
        "descriptionPlain": job.get("descriptionPlain"),
        "additional": job.get("additional"),
        "additionalPlain": job.get("additionalPlain"),
        "lists": job.get("lists", []),
    }


def save_results(items: list) -> None:
    """Saves output items locally, pushes to Apify Dataset if env vars present, and logs count."""
    dataset_dir = Path("./storage/datasets/default")
    dataset_dir.mkdir(parents=True, exist_ok=True)

    for idx, item in enumerate(items, start=1):
        filename = f"{idx:09d}.json"
        filepath = dataset_dir / filename
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(item, f, ensure_ascii=False, indent=2)

    apify_token = os.getenv("APIFY_TOKEN")
    dataset_id = os.getenv("APIFY_DEFAULT_DATASET_ID")

    if apify_token and dataset_id:
        push_url = f"https://api.apify.com/v2/datasets/{dataset_id}/items?token={apify_token}"
        try:
            requests.post(
                push_url,
                json=items,
                headers={"Content-Type": "application/json"},
                timeout=30,
            )
        except Exception as e:
            sys.stderr.write(f"Failed to send data to Apify API: {e}\n")

    log_output = {
        "status": "COMPLETED",
        "APIFY_DATASET_COUNT": len(items),
    }
    sys.stdout.write(json.dumps(log_output) + "\n")
    sys.stdout.flush()


def main():
    input_data = load_input()
    raw_slug = input_data.get("companySlug", "netflix")
    company_slug = clean_company_slug(raw_slug)

    processed_items = []

    try:
        raw_postings = fetch_lever_postings(company_slug)
        for job in raw_postings:
            if isinstance(job, dict):
                processed_items.append(transform_job_posting(job, company_slug))

        if not processed_items:
            processed_items.append(
                {
                    "status": "NO_JOBS_FOUND",
                    "companySlug": company_slug,
                    "message": f"No active public job postings found for company '{company_slug}'.",
                }
            )

    except Exception as e:
        processed_items.append(
            {
                "status": "ERROR",
                "companySlug": company_slug,
                "error": str(e),
                "message": f"Failed to extract Lever postings for '{company_slug}'.",
            }
        )

    save_results(processed_items)


if __name__ == "__main__":
    main()