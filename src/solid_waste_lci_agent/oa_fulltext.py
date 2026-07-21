from __future__ import annotations

import hashlib
import io
import json
import re
import tarfile
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Iterable


USER_AGENT = "solid-waste-lci-agent-open-fulltext/1.1"

MDPI_JOURNAL_SLUGS = {
    "agronomy": "agronomy",
    "antibiotics": "antibiotics",
    "app": "applsci",
    "biom": "biomolecules",
    "buildings": "buildings",
    "c": "c",
    "catal": "catalysts",
    "coatings": "coatings",
    "cryst": "crystals",
    "electronics": "electronics",
    "en": "energies",
    "ijerph": "ijerph",
    "ijms": "ijms",
    "ma": "materials",
    "membranes": "membranes",
    "met": "metals",
    "min": "minerals",
    "mining": "mining",
    "molecules": "molecules",
    "nano": "nanomaterials",
    "polym": "polymers",
    "pr": "processes",
    "recycling": "recycling",
    "resources": "resources",
    "su": "sustainability",
    "suschem": "suschem",
    "toxics": "toxics",
    "w": "water",
}


def safe_pdf_name(value: str) -> str:
    compact = re.sub(r"[^a-zA-Z0-9._-]+", "_", value).strip("_")
    digest = hashlib.sha256(value.encode("utf-8")).hexdigest()[:10]
    return f"{compact[:80]}_{digest}.pdf"


def validate_pdf_bytes(content: bytes) -> tuple[bool, str]:
    if not content.startswith(b"%PDF"):
        return False, "non_pdf_response"
    if len(content) <= 10_000:
        return False, "invalid_pdf_size"
    if b"%%EOF" not in content[-4096:]:
        return False, "pdf_missing_eof"
    return True, "verified_pdf"


def sha256_bytes(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _mdpi_article_coordinates(
    doi: str,
    primary_pdf_url: str,
) -> list[tuple[str, str, str]]:
    doi_match = re.fullmatch(
        r"10\.3390/([a-z]+)(\d+)",
        doi.strip().lower(),
    )
    if not doi_match:
        return []
    journal_code, numeric_suffix = doi_match.groups()
    journal_slug = MDPI_JOURNAL_SLUGS.get(journal_code)
    if not journal_slug:
        return []

    coordinates: list[tuple[str, str, str]] = []
    parsed = urllib.parse.urlparse(primary_pdf_url)
    path_match = re.search(
        r"/(\d+)/(\d+)/(\d+)/pdf(?:/|$)",
        parsed.path,
        flags=re.IGNORECASE,
    )
    if path_match:
        volume, _issue, article = path_match.groups()
        coordinates.append((journal_slug, volume, article))

    # MDPI DOI suffixes normally concatenate volume, two-digit issue and
    # article number. Article numbers may contain four or five digits.
    for article_digits in (4, 5):
        if len(numeric_suffix) <= article_digits + 2:
            continue
        volume = numeric_suffix[: -(article_digits + 2)]
        issue = numeric_suffix[-(article_digits + 2) : -article_digits]
        article = numeric_suffix[-article_digits:]
        if not volume or not volume.isdigit():
            continue
        if not 1 <= int(volume) <= 100:
            continue
        if not 1 <= int(issue) <= 53:
            continue
        candidate = (journal_slug, volume, article)
        if candidate not in coordinates:
            coordinates.append(candidate)
    return coordinates


def publisher_fallback_urls(
    doi: str,
    primary_pdf_url: str,
) -> list[str]:
    urls: list[str] = []
    for journal_slug, volume, article in _mdpi_article_coordinates(
        doi,
        primary_pdf_url,
    ):
        stem = f"{journal_slug}-{int(volume):02d}-{int(article):05d}"
        base = (
            "https://mdpi-res.com/d_attachment/"
            f"{journal_slug}/{stem}/article_deploy/"
        )
        for suffix in ("", "-v2", "-v3"):
            url = f"{base}{stem}{suffix}.pdf"
            if url not in urls:
                urls.append(url)
    return urls


def _request_bytes(url: str, *, timeout: int = 90) -> bytes:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/pdf,application/octet-stream;q=0.9,*/*;q=0.5",
        },
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def fetch_openalex_locations(doi: str) -> list[dict[str, Any]]:
    work_id = "https://doi.org/" + doi.strip().lower()
    url = (
        "https://api.openalex.org/works/"
        + urllib.parse.quote(work_id, safe=":/")
    )
    request = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT},
    )
    with urllib.request.urlopen(request, timeout=45) as response:
        payload = json.load(response)
    return list(payload.get("locations") or [])


def location_pdf_urls(locations: Iterable[dict[str, Any]]) -> list[str]:
    urls: list[str] = []
    for location in locations:
        url = str(location.get("pdf_url") or "").strip()
        if url and url not in urls:
            urls.append(url)
    return urls


def location_pmc_ids(locations: Iterable[dict[str, Any]]) -> list[str]:
    ids: list[str] = []
    for location in locations:
        for key in ("landing_page_url", "pdf_url"):
            url = str(location.get(key) or "")
            match = re.search(
                r"/pmc/articles/(?:PMC)?(\d+)",
                url,
                flags=re.IGNORECASE,
            )
            if match:
                value = f"PMC{match.group(1)}"
                if value not in ids:
                    ids.append(value)
    return ids


def parse_pmc_oa_package_url(xml_bytes: bytes) -> str:
    root = ET.fromstring(xml_bytes)
    for link in root.findall(".//link"):
        if link.attrib.get("format") == "tgz":
            url = str(link.attrib.get("href") or "")
            if url.startswith("ftp://"):
                return "https://" + url[len("ftp://") :]
            return url
    return ""


def fetch_pmc_pdf(pmc_id: str) -> tuple[bytes, str]:
    api_url = (
        "https://www.ncbi.nlm.nih.gov/pmc/utils/oa/oa.fcgi?id="
        + urllib.parse.quote(pmc_id)
    )
    package_url = parse_pmc_oa_package_url(_request_bytes(api_url))
    if not package_url:
        raise ValueError(f"PMC OA package is unavailable for {pmc_id}")
    archive = _request_bytes(package_url, timeout=180)
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as bundle:
        pdf_members = [
            member
            for member in bundle.getmembers()
            if member.isfile() and member.name.lower().endswith(".pdf")
        ]
        if not pdf_members:
            raise ValueError(f"PMC package contains no PDF for {pmc_id}")
        member = max(pdf_members, key=lambda item: item.size)
        stream = bundle.extractfile(member)
        if stream is None:
            raise ValueError(f"cannot read PDF member for {pmc_id}")
        content = stream.read()
    valid, reason = validate_pdf_bytes(content)
    if not valid:
        raise ValueError(f"invalid PMC PDF for {pmc_id}: {reason}")
    return content, package_url


def retrieve_open_pdf(
    *,
    paper_id: str,
    doi: str,
    primary_pdf_url: str,
    destination: str | Path,
) -> dict[str, Any]:
    destination = Path(destination)
    attempts: list[dict[str, str]] = []
    if destination.exists():
        content = destination.read_bytes()
        valid, verification = validate_pdf_bytes(content)
        if valid:
            return {
                "status": "already_downloaded",
                "download_verification": verification,
                "retrieval_method": "existing_file",
                "resolved_url": "",
                "bytes": len(content),
                "sha256": sha256_bytes(content),
                "error": "",
                "attempt_log": attempts,
            }
        destination.unlink(missing_ok=True)

    locations: list[dict[str, Any]] = []
    location_error = ""
    if doi:
        try:
            locations = fetch_openalex_locations(doi)
        except Exception as exc:
            location_error = f"{type(exc).__name__}: {exc}"

    direct_urls = []
    for url in [primary_pdf_url, *location_pdf_urls(locations)]:
        if url and url not in direct_urls:
            direct_urls.append(url)
    for url in direct_urls:
        try:
            content = _request_bytes(url)
            valid, verification = validate_pdf_bytes(content)
            attempts.append(
                {
                    "method": "direct_pdf_url",
                    "url": url,
                    "result": verification,
                }
            )
            if not valid:
                continue
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(content)
            return {
                "status": "downloaded",
                "download_verification": verification,
                "retrieval_method": "direct_pdf_url",
                "resolved_url": url,
                "bytes": len(content),
                "sha256": sha256_bytes(content),
                "error": "",
                "attempt_log": attempts,
            }
        except Exception as exc:
            attempts.append(
                {
                    "method": "direct_pdf_url",
                    "url": url,
                    "result": f"{type(exc).__name__}: {exc}",
                }
            )

    for url in publisher_fallback_urls(doi, primary_pdf_url):
        if url in direct_urls:
            continue
        try:
            content = _request_bytes(url)
            valid, verification = validate_pdf_bytes(content)
            attempts.append(
                {
                    "method": "publisher_fallback",
                    "url": url,
                    "result": verification,
                }
            )
            if not valid:
                continue
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(content)
            return {
                "status": "downloaded",
                "download_verification": verification,
                "retrieval_method": "publisher_fallback",
                "resolved_url": url,
                "bytes": len(content),
                "sha256": sha256_bytes(content),
                "error": "",
                "attempt_log": attempts,
            }
        except Exception as exc:
            attempts.append(
                {
                    "method": "publisher_fallback",
                    "url": url,
                    "result": f"{type(exc).__name__}: {exc}",
                }
            )

    for pmc_id in location_pmc_ids(locations):
        try:
            content, package_url = fetch_pmc_pdf(pmc_id)
            attempts.append(
                {
                    "method": "pmc_oa_package",
                    "url": package_url,
                    "result": "verified_pdf",
                }
            )
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(content)
            return {
                "status": "downloaded",
                "download_verification": "verified_pdf",
                "retrieval_method": "pmc_oa_package",
                "resolved_url": package_url,
                "bytes": len(content),
                "sha256": sha256_bytes(content),
                "error": "",
                "attempt_log": attempts,
            }
        except Exception as exc:
            attempts.append(
                {
                    "method": "pmc_oa_package",
                    "url": pmc_id,
                    "result": f"{type(exc).__name__}: {exc}",
                }
            )

    return {
        "status": "failed",
        "download_verification": "retrieval_exhausted",
        "retrieval_method": "",
        "resolved_url": "",
        "bytes": 0,
        "sha256": "",
        "error": location_error or "all open-location retrieval attempts failed",
        "attempt_log": attempts,
    }
