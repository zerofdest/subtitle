"""Remove IP information and automatic_captions from info.json files recursively.
Remove selected authentication and tracking cookies from TwitCasting records.
Twitch VOD IDs (v followed by at least seven digits) are skipped.
Files are overwritten without backup. Requires Python 3.9+."""

import ipaddress
import json
import os
import re
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

FOLDER = Path(__file__).resolve().parent
IP_FIELDS = {
    "ip", "ip_address", "ipaddr", "ipv4", "ipv6", "ipv4_address",
    "ipv6_address", "client_ip", "remote_ip", "public_ip", "local_ip",
    "source_ip", "server_ip", "origin_ip", "proxy_ip", "external_ip",
    "x-forwarded-for", "x-real-ip", "true-client-ip", "cf-connecting-ip",
}
IP_PARAM = re.compile(
    r"([?&])(?:ip|ip_address|ipv4|ipv6|client_ip|remote_ip|public_ip)=[^&#]*",
    re.IGNORECASE,
)
IPV4 = re.compile(r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?![\w.])")
IPV6 = re.compile(
    r"(?<![\w])(?:[0-9a-fA-F]{0,4}:){2,}(?:[0-9a-fA-F]{0,4})?(?![\w])"
)


TWITCASTING_COOKIES = {"tc_ss", "tc_id", "did", "mfadid"}
COOKIE_ATTRIBUTES = {
    "domain", "path", "expires", "max-age", "secure", "httponly",
    "samesite", "priority", "partitioned", "version", "comment",
}


def is_twitcasting(data):
    if not re.fullmatch(r"[0-9]+", str(data.get("id", ""))):
        return False
    for key in ("extractor", "extractor_key"):
        if str(data.get(key, "")).lower() in {"twitcasting", "twitcastinglive"}:
            return True
    domain = str(data.get("webpage_url_domain", "")).lower().rstrip(".")
    if domain == "twitcasting.tv" or domain.endswith(".twitcasting.tv"):
        return True
    for key in ("webpage_url", "original_url"):
        try:
            host = (urlsplit(str(data.get(key, ""))).hostname or "").lower().rstrip(".")
        except ValueError:
            continue
        if host == "twitcasting.tv" or host.endswith(".twitcasting.tv"):
            return True
    return False


def scrub_cookie_string(value):
    # yt-dlp serializes multiple cookies and their attributes in one string.
    kept = []
    dropping = False
    removed = False
    for part in value.split(";"):
        token = part.strip()
        name, sep, _ = token.partition("=")
        name = name.strip().lower()
        if not token:
            if not dropping:
                kept.append(part)
            continue
        if name in TWITCASTING_COOKIES and sep:
            dropping = True
            removed = True
            continue
        if dropping and name in COOKIE_ATTRIBUTES:
            continue
        dropping = False
        kept.append(part)
    if not removed:
        return value
    return "; ".join(part.strip() for part in kept if part.strip())


def scrub_twitcasting_cookies(value, in_cookie=False):
    if isinstance(value, dict):
        return {
            key: scrub_twitcasting_cookies(
                item, in_cookie or key.lower() in {"cookies", "cookie"}
            )
            for key, item in value.items()
            if key.lower() not in TWITCASTING_COOKIES
        }
    if isinstance(value, list):
        return [scrub_twitcasting_cookies(item, in_cookie) for item in value]
    if isinstance(value, str) and in_cookie:
        return scrub_cookie_string(value)
    return value


def scrub_string(value):
    value = IP_PARAM.sub(lambda m: "?" if m.group(1) == "?" else "", value)
    value = value.replace("?&", "?")
    value = re.sub(r"\?(?=#|$)", "", value)

    def replace_address(match):
        candidate = match.group()
        try:
            ipaddress.ip_address(candidate)
        except ValueError:
            return candidate
        return "[IP_REMOVED]"

    return IPV6.sub(replace_address, IPV4.sub(replace_address, value))


def scrub(value):
    if isinstance(value, dict):
        return {
            key: scrub(item)
            for key, item in value.items()
            if key.lower() not in IP_FIELDS
        }
    if isinstance(value, list):
        return [scrub(item) for item in value]
    if isinstance(value, str):
        return scrub_string(value)
    return value


def process(path):
    text = path.read_text(encoding="utf-8-sig")
    data = json.loads(text)
    # Inspect the top-level ID regardless of JSON formatting or field order.
    if re.fullmatch(r"v[0-9]{7,}", str(data.get("id", ""))):
        return

    cleaned = scrub(data)
    if is_twitcasting(data):
        cleaned = scrub_twitcasting_cookies(cleaned)
    cleaned.pop("automatic_captions", None)
    if cleaned == data:
        return

    # A temporary output file prevents partial JSON writes; no backup is kept.
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", suffix=".tmp", prefix="ipclean_",
            dir=path.parent, delete=False
        ) as output:
            tmp = Path(output.name)
            json.dump(cleaned, output, ensure_ascii=False, indent=2)
            output.write("\n")
        os.replace(tmp, path)
    finally:
        if tmp and tmp.exists():
            tmp.unlink()
    print(f"CLEANED: {path.relative_to(FOLDER)}")


def main():
    paths = sorted(FOLDER.rglob("info.json"))
    if not paths:
        print("No info.json files found.")
        return
    for path in paths:
        try:
            process(path)
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            print(f"ERROR: {path.relative_to(FOLDER)}: {exc}")


if __name__ == "__main__":
    main()
