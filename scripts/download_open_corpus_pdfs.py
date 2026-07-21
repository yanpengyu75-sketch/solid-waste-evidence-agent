from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import time
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def safe_name(value: str) -> str:
    compact = re.sub(r"[^a-zA-Z0-9._-]+", "_", value).strip("_")
    digest = hashlib.sha256(value.encode("utf-8")).hexdigest()[:10]
    return f"{compact[:80]}_{digest}.pdf"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Download and verify PDFs explicitly marked open in metadata."
    )
    parser.add_argument(
        "--queue",
        default=(
            "data/corpus/discovery/cementitious_v1/open_pdf_queue.csv"
        ),
    )
    parser.add_argument(
        "--output-dir",
        default="data/corpus/fulltext/cementitious_v1/open",
    )
    parser.add_argument(
        "--manifest",
        default=(
            "data/corpus/discovery/cementitious_v1/"
            "open_pdf_download_manifest.csv"
        ),
    )
    parser.add_argument(
        "--failures",
        default=(
            "data/corpus/discovery/cementitious_v1/"
            "open_pdf_download_failures.csv"
        ),
    )
    parser.add_argument(
        "--summary",
        default=(
            "data/corpus/discovery/cementitious_v1/"
            "open_pdf_download_audit.json"
        ),
    )
    parser.add_argument("--limit", type=int, default=50)
    parser.add_argument("--delay", type=float, default=0.2)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    queue_path = (ROOT / args.queue).resolve()
    output_dir = (ROOT / args.output_dir).resolve()
    manifest_path = (ROOT / args.manifest).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    rows = list(csv.DictReader(queue_path.open(encoding="utf-8-sig")))
    if args.limit > 0:
        rows = rows[: args.limit]

    results = []
    for row in rows:
        paper_id = row["paper_id"]
        url = row["pdf_url"]
        destination = output_dir / safe_name(paper_id)
        status = "failed"
        error = ""
        verification = "not_attempted"
        try:
            if destination.exists() and destination.stat().st_size > 10_000:
                status = "already_downloaded"
                verification = "verified_pdf"
            else:
                request = urllib.request.Request(
                    url,
                    headers={
                        "User-Agent": (
                            "solid-waste-lci-agent-open-fulltext/1.0"
                        )
                    },
                )
                with urllib.request.urlopen(request, timeout=90) as response:
                    content = response.read()
                if not content.startswith(b"%PDF"):
                    verification = "non_pdf_response"
                    raise ValueError("response is not a PDF")
                if len(content) <= 10_000:
                    verification = "invalid_pdf_size"
                    raise ValueError("PDF is unexpectedly small")
                destination.write_bytes(content)
                status = "downloaded"
                verification = "verified_pdf"
        except urllib.error.HTTPError as exc:
            verification = "blocked_http"
            error = f"HTTPError {exc.code}: {exc.reason}"
            destination.unlink(missing_ok=True)
        except Exception as exc:  # network endpoints fail independently
            error = f"{type(exc).__name__}: {exc}"
            if verification == "not_attempted":
                verification = (
                    "network_error"
                    if isinstance(
                        exc,
                        (
                            TimeoutError,
                            urllib.error.URLError,
                        ),
                    )
                    else "download_error"
                )
            destination.unlink(missing_ok=True)
        results.append(
            {
                "paper_id": paper_id,
                "doi": row["doi"],
                "title": row["title"],
                "pdf_url": url,
                "status": status,
                "local_path": (
                    str(destination.relative_to(ROOT))
                    if destination.exists()
                    else ""
                ),
                "bytes": (
                    destination.stat().st_size
                    if destination.exists()
                    else 0
                ),
                "sha256": (
                    sha256_file(destination)
                    if destination.exists()
                    else ""
                ),
                "error": error,
                "oa_metadata_claim": "open",
                "download_verification": verification,
                "access_classification": "not_assessed_as_paywall",
                "read_status": "not_read",
            }
        )
        if args.delay:
            time.sleep(args.delay)

    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    with manifest_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(results[0]))
        writer.writeheader()
        writer.writerows(results)
    failures_path = (ROOT / args.failures).resolve()
    failures = [
        row
        for row in results
        if row["download_verification"] != "verified_pdf"
    ]
    failures_path.parent.mkdir(parents=True, exist_ok=True)
    with failures_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(results[0]))
        writer.writeheader()
        writer.writerows(failures)
    summary_path = (ROOT / args.summary).resolve()
    summary = {
        "attempted": len(results),
        "verified_pdf": sum(
            row["download_verification"] == "verified_pdf"
            for row in results
        ),
        "failure_count": len(failures),
        "failure_reason_counts": dict(
            sorted(
                Counter(
                    row["download_verification"] for row in failures
                ).items()
            )
        ),
        "interpretation": (
            "Download failure is not evidence of paywall, non-open status, "
            "or full-text absence. OpenAlex metadata and byte-level PDF "
            "verification are recorded separately."
        ),
        "read_status": "not_read",
    }
    summary_path.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    downloaded = sum(
        row["status"] in {"downloaded", "already_downloaded"}
        for row in results
    )
    print(
        f"verified PDFs: {downloaded}/{len(results)}; "
        f"manifest: {manifest_path}; failures: {failures_path}; "
        f"summary: {summary_path}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
