import os
import sys
import json
import socket
import ssl
import re
import urllib.parse
import urllib.request
from datetime import datetime, timezone


def load_input() -> dict:
    """
    Loads actor input from local storage, environment variables, or defaults.
    """
    default_input = {"hostname": "github.com", "port": 443}

    # 1. Try local storage file
    local_path = "./storage/key_value_stores/default/INPUT.json"
    if os.path.exists(local_path):
        try:
            with open(local_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    return data
        except Exception:
            pass

    # 2. Try environment variable
    env_input = os.environ.get("APIFY_INPUT_VALUE")
    if env_input:
        try:
            data = json.loads(env_input)
            if isinstance(data, dict):
                return data
        except Exception:
            pass

    # 3. Fallback to default input
    return default_input


def clean_hostname(raw_hostname: str) -> str:
    """
    Normalizes input hostname to extract pure domain/IP without scheme, path, or port.
    """
    if not raw_hostname:
        return "github.com"
    
    hostname = str(raw_hostname).strip()
    if hostname.startswith("http://") or hostname.startswith("https://"):
        parsed = urllib.parse.urlparse(hostname)
        hostname = parsed.hostname or hostname

    if "/" in hostname:
        hostname = hostname.split("/")[0]

    if ":" in hostname and not hostname.startswith("["):
        hostname = hostname.split(":")[0]

    return hostname


def parse_rdn_sequence(rdn_sequence) -> dict:
    """
    Converts SSL RDN tuple sequence (subject/issuer) to a clean dictionary.
    """
    result = {}
    if not rdn_sequence:
        return result
    for rdn in rdn_sequence:
        for key, value in rdn:
            result[key] = value
    return result


def parse_ssl_date(date_str: str) -> datetime:
    """
    Parses SSL certificate date string into a UTC datetime object.
    """
    normalized_str = re.sub(r"\s+", " ", date_str.strip())
    dt = datetime.strptime(normalized_str, "%b %d %H:%M:%S %Y %Z")
    return dt.replace(tzinfo=timezone.utc)


def assess_cipher_strength(bits: int) -> str:
    """
    Categorizes cipher bit strength.
    """
    if bits >= 256:
        return "STRONG"
    elif bits >= 128:
        return "MODERATE"
    return "WEAK"


def assess_tls_version(version_str: str) -> str:
    """
    Categorizes TLS version security standing.
    """
    if version_str == "TLSv1.3":
        return "EXCELLENT"
    elif version_str == "TLSv1.2":
        return "GOOD"
    elif version_str in ["TLSv1.1", "TLSv1.0", "SSLv3", "SSLv2"]:
        return "DEPRECATED_INSECURE"
    return "UNKNOWN"


def audit_ssl_tls(hostname: str, port: int) -> dict:
    """
    Performs SSL/TLS socket handshake and evaluates certificate & cipher suite details.
    """
    timestamp = datetime.now(timezone.utc).isoformat()
    base_result = {
        "hostname": hostname,
        "port": port,
        "timestamp": timestamp,
        "status": "UNKNOWN",
        "is_valid_certificate": False,
    }

    verified_context = ssl.create_default_context()
    cert_data = None
    cipher_info = None
    tls_version = None
    verification_error = None

    try:
        with socket.create_connection((hostname, port), timeout=10.0) as sock:
            with verified_context.wrap_socket(sock, server_hostname=hostname) as ssl_sock:
                cert_data = ssl_sock.getpeercert()
                cipher_info = ssl_sock.cipher()
                tls_version = ssl_sock.version()
                base_result["is_valid_certificate"] = True
    except ssl.SSLError as e:
        verification_error = f"SSL Verification Failed: {e.reason if hasattr(e, 'reason') else str(e)}"
    except socket.gaierror:
        return {
            **base_result,
            "status": "ERROR",
            "error_message": f"DNS resolution failed for hostname '{hostname}'",
        }
    except (socket.timeout, TimeoutError):
        return {
            **base_result,
            "status": "ERROR",
            "error_message": f"Connection timed out while reaching {hostname}:{port}",
        }
    except Exception as e:
        return {
            **base_result,
            "status": "ERROR",
            "error_message": f"Network or Socket Error: {str(e)}",
        }

    # If standard verification failed, attempt unverified connection to retrieve cipher and server SSL parameters
    if not base_result["is_valid_certificate"]:
        try:
            unverified_context = ssl._create_unverified_context()
            with socket.create_connection((hostname, port), timeout=10.0) as sock:
                with unverified_context.wrap_socket(sock, server_hostname=hostname) as ssl_sock:
                    cipher_info = ssl_sock.cipher()
                    tls_version = ssl_sock.version()
        except Exception as e:
            return {
                **base_result,
                "status": "ERROR",
                "error_message": f"{verification_error}. Secondary unverified connection failed: {str(e)}",
            }

    now_utc = datetime.now(timezone.utc)
    cert_details = {}

    if cert_data:
        not_before_dt = parse_ssl_date(cert_data.get("notBefore", ""))
        not_after_dt = parse_ssl_date(cert_data.get("notAfter", ""))
        days_remaining = (not_after_dt - now_utc).days
        is_expired = days_remaining <= 0

        subject_dict = parse_rdn_sequence(cert_data.get("subject", ()))
        issuer_dict = parse_rdn_sequence(cert_data.get("issuer", ()))

        sans = [item[1] for item in cert_data.get("subjectAltName", ()) if item[0] == "DNS"]

        expiration_status = "OK"
        if is_expired:
            expiration_status = "EXPIRED"
        elif days_remaining <= 14:
            expiration_status = "CRITICAL"
        elif days_remaining <= 30:
            expiration_status = "WARNING"

        cert_details = {
            "subject_common_name": subject_dict.get("commonName"),
            "subject": subject_dict,
            "issuer_organization": issuer_dict.get("organizationName"),
            "issuer": issuer_dict,
            "serial_number": cert_data.get("serialNumber"),
            "version": cert_data.get("version"),
            "valid_from": not_before_dt.isoformat(),
            "valid_until": not_after_dt.isoformat(),
            "days_remaining": days_remaining,
            "is_expired": is_expired,
            "expiration_status": expiration_status,
            "subject_alternative_names": sans,
        }

    cipher_name, cipher_protocol, secret_bits = cipher_info if cipher_info else (None, None, 0)

    tls_audit = {
        "tls_version": tls_version,
        "tls_version_rating": assess_tls_version(tls_version or ""),
        "cipher_name": cipher_name,
        "cipher_protocol": cipher_protocol,
        "cipher_bits": secret_bits,
        "cipher_strength": assess_cipher_strength(secret_bits),
    }

    return {
        **base_result,
        "status": "SUCCESS" if base_result["is_valid_certificate"] else "WARNING",
        "verification_notes": verification_error if verification_error else "Certificate and chain are valid.",
        "certificate": cert_details,
        "tls_cipher_suite": tls_audit,
    }


def save_results(items: list) -> None:
    """
    Saves results to local Apify storage structure and pushes to Apify Dataset API if configured.
    """
    dataset_dir = "./storage/datasets/default"
    os.makedirs(dataset_dir, exist_ok=True)

    for index, item in enumerate(items, start=1):
        file_path = os.path.join(dataset_dir, f"{index:09d}.json")
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(item, f, indent=2, ensure_ascii=False)

    consolidated_path = os.path.join(dataset_dir, "results.json")
    with open(consolidated_path, "w", encoding="utf-8") as f:
        json.dump(items, f, indent=2, ensure_ascii=False)

    apify_token = os.environ.get("APIFY_TOKEN")
    dataset_id = os.environ.get("APIFY_DEFAULT_DATASET_ID")

    if apify_token and dataset_id:
        url = f"https://api.apify.com/v2/datasets/{dataset_id}/items?token={apify_token}"
        try:
            req = urllib.request.Request(
                url,
                data=json.dumps(items).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=15) as response:
                pass
        except Exception as e:
            sys.stderr.write(f"Failed to push items to Apify Dataset API: {e}\n")

    log_output = {
        "APIFY_DATASET_COUNT": len(items),
        "status": "SUCCESS" if any(i.get("status") == "SUCCESS" for i in items) else "FAILED",
    }
    print(json.dumps(log_output))


def main() -> None:
    raw_input = load_input()

    raw_hostname = raw_input.get("hostname", "github.com")
    hostname = clean_hostname(raw_hostname)

    try:
        port = int(raw_input.get("port", 443))
    except (ValueError, TypeError):
        port = 443

    audit_result = audit_ssl_tls(hostname, port)
    save_results([audit_result])


if __name__ == "__main__":
    main()