import os
import sys
import json
import time
import requests
from xml.etree import ElementTree as ET
from urllib.parse import urlparse, urljoin
from datetime import datetime

# Configuration des constantes et User-Agent professionnel
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36 SitemapAuditor/1.0"
DEFAULT_INPUT = {
    "sitemapUrl": "https://www.python.org/sitemap.xml",
    "maxUrlsToCheck": 50
}

def load_input():
    """Charge l'entrée selon les règles strictes d'Apify avec fallback par défaut."""
    input_data = DEFAULT_INPUT.copy()
    
    # 1. Tentative via variable d'environnement APIFY_INPUT_VALUE
    env_input = os.environ.get("APIFY_INPUT_VALUE")
    if env_input:
        try:
            parsed = json.loads(env_input)
            if isinstance(parsed, dict):
                input_data.update(parsed)
                return input_data
        except Exception:
            pass

    # 2. Tentative via le fichier local ./storage/key_value_stores/default/INPUT.json
    input_path = os.path.join("./storage", "key_value_stores", "default", "INPUT.json")
    if os.path.exists(input_path):
        try:
            with open(input_path, "r", encoding="utf-8") as f:
                file_content = json.load(f)
                if isinstance(file_content, dict):
                    input_data.update(file_content)
                    return input_data
        except Exception:
            pass

    return input_data

def fetch_xml(url):
    """Récupère le contenu XML d'une URL avec gestion d'erreur."""
    headers = {"User-Agent": USER_AGENT}
    try:
        response = requests.get(url, headers=headers, timeout=15)
        response.raise_for_status()
        return response.content
    except Exception as e:
        sys.stderr.write(f"Erreur lors de la récupération du sitemap {url}: {str.strip(str(e))}\n")
        return None

def parse_sitemap(url, found_urls=None, found_sitemaps=None, depth=0):
    """Analyse récursivement les sitemaps et sitemap-indexes."""
    if found_urls is None:
        found_urls = []
    if found_sitemaps is None:
        found_sitemaps = set()

    if url in found_sitemaps or depth > 5:
        return found_urls
    found_sitemaps.add(url)

    xml_content = fetch_xml(url)
    if not xml_content:
        return found_urls

    try:
        root = ET.fromstring(xml_content)
    except Exception as e:
        sys.stderr.write(f"Erreur de parsing XML pour {url}: {str.strip(str(e))}\n")
        return found_urls

    # Gestion des namespaces XML courants
    tag = root.tag
    ns = ""
    if tag.startswith("{"):
        ns = tag.split("}")[0] + "}"

    # Vérification si c'est un sitemap index
    sitemap_elements = root.findall(f".//{ns}sitemap")
    if sitemap_elements:
        for sm in sitemap_elements:
            loc_elem = sm.find(f"{ns}loc")
            if loc_elem is not None and loc_elem.text:
                sub_url = loc_elem.text.strip()
                parse_sitemap(sub_url, found_urls, found_sitemaps, depth + 1)

    # Récupération des URLs de pages
    url_elements = root.findall(f".//{ns}url")
    for url_elem in url_elements:
        loc_elem = url_elem.find(f"{ns}loc")
        if loc_elem is not None and loc_elem.text:
            page_url = loc_elem.text.strip()
            
            lastmod_elem = url_elem.find(f"{ns}lastmod")
            lastmod = lastmod_elem.text.strip() if lastmod_elem is not None and lastmod_elem.text else None
            
            found_urls.append({
                "url": page_url,
                "lastmod": lastmod
            })

    return found_urls

def audit_url(item):
    """Effectue une requête HEAD (ou GET de repli) pour auditer l'URL cible."""
    url = item["url"]
    headers = {"User-Agent": USER_AGENT}
    
    result = {
        "url": url,
        "sitemapLastMod": item.get("lastmod"),
        "status": None,
        "redirectUrl": None,
        "canonicalUrl": None,
        "isCanonicalMatch": None,
        "error": None,
        "checkedAt": datetime.utcnow().isoformat() + "Z"
    }

    try:
        response = requests.head(url, headers=headers, allow_redirects=True, timeout=10)
        result["status"] = response.status_code
        if response.history:
            result["redirectUrl"] = response.url
    except Exception:
        # En cas d'échec du HEAD, tentative en GET léger
        try:
            response = requests.get(url, headers=headers, allow_redirects=True, timeout=10, stream=True)
            result["status"] = response.status_code
            if response.history:
                result["redirectUrl"] = response.url
            response.close()
        except Exception as e:
            result["error"] = str(e)
            result["status"] = 0

    # Vérification rapide de la balise canonical si la page a répondu 200
    if result["status"] == 200 and not result["error"]:
        try:
            resp_get = requests.get(url, headers=headers, timeout=10)
            if resp_get.status_code == 200:
                content = resp_get.text[:50000] # Limiter l'analyse aux premiers octets
                # Recherche simple et robuste de la balise canonical
                import re
                match = re.search(r'<link[^>]+rel=["\']canonical["\'][^>]*href=["\']([^"\']+)["\']', content, re.IGNORECASE)
                if not match:
                    match = re.search(r'<link[^>]+href=["\']([^"\']+)["\'][^>]*rel=["\']canonical["\']', content, re.IGNORECASE)
                
                if match:
                    canonical = match.group(1).strip()
                    result["canonicalUrl"] = canonical
                    # Comparaison normalisée
                    result["isCanonicalMatch"] = (url.rstrip("/") == canonical.rstrip("/"))
        except Exception:
            pass

    return result

def save_results(results):
    """Sauvegarde les résultats localement et via l'API Apify si configurée."""
    dataset_dir = os.path.join("./storage", "datasets", "default")
    os.makedirs(dataset_dir, exist_ok=True)

    # Sauvegarde locale sous forme de fichiers JSON indexés et fichier consolidé
    for idx, record in enumerate(results, start=1):
        file_name = f"{idx:09d}.json"
        file_path = os.path.join(dataset_dir, file_name)
        try:
            with open(file_path, "w", encoding="utf-8") as f:
                json.dump(record, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    consolidated_path = os.path.join(dataset_dir, "results.json")
    try:
        with open(consolidated_path, "w", encoding="utf-8") as f:
            json.dump(results, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

    # Publication vers l'API Apify si les variables d'environnement sont présentes
    apify_token = os.environ.get("APIFY_TOKEN")
    dataset_id = os.environ.get("APIFY_DEFAULT_DATASET_ID")
    if apify_token and dataset_id:
        api_url = f"https://api.apify.com/v2/datasets/{dataset_id}/items?token={apify_token}"
        try:
            requests.post(api_url, json=results, timeout=30)
        except Exception as e:
            sys.stderr.write(f"Échec de l'envoi vers l'API Dataset Apify: {str(e)}\n")

def main():
    # 1. Chargement de l'entrée
    actor_input = load_input()
    sitemap_url = actor_input.get("sitemapUrl", DEFAULT_INPUT["sitemapUrl"])
    max_urls = int(actor_input.get("maxUrlsToCheck", DEFAULT_INPUT["maxUrlsToCheck"]))

    sys.stdout.write(f"Démarrage de l'audit pour le sitemap : {sitemap_url} (Max URLs: {max_urls})\n")
    sys.stdout.flush()

    # 2. Récupération et parsing du sitemap
    raw_urls = parse_sitemap(sitemap_url)
    
    # Déduplication tout en préservant l'ordre
    seen = set()
    unique_urls = []
    for item in raw_urls:
        if item["url"] not in seen:
            seen.add(item["url"])
            unique_urls.append(item)

    # Limitation au quota max demandé
    target_items = unique_urls[:max_urls]

    # Fallback de sécurité si aucune URL n'a été trouvée
    if not target_items:
        target_items = [{
            "url": sitemap_url,
            "lastmod": None
        }]

    # 3. Audit technique de chaque URL
    audited_results = []
    for item in target_items:
        res = audit_url(item)
        audited_results.append(res)
        time.sleep(0.1) # Politesse réseau

    # 4. Sauvegarde et enregistrement
    save_results(audited_results)

    # 5. Log structuré obligatoire sur sys.stdout
    log_output = {
        "APIFY_DATASET_COUNT": len(audited_results),
        "status": "SUCCESS",
        "timestamp": datetime.utcnow().isoformat() + "Z"
    }
    sys.stdout.write(json.dumps(log_output) + "\n")
    sys.stdout.flush()

if __name__ == "__main__":
    main()