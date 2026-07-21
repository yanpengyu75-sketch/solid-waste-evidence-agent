from __future__ import annotations

import csv
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
DOWNLOAD_MANIFEST = (
    ROOT
    / "data/corpus/discovery/evidence_readiness_v3"
    / "retrieval_pilot_download_manifest.csv"
)
OUTPUT_DIR = (
    ROOT
    / "data/corpus/fulltext/evidence_readiness_v3"
    / "retrieval_pilot_development/source_data"
)
OUTPUT_MANIFEST = (
    ROOT
    / "data/corpus/discovery/evidence_readiness_v3"
    / "retrieval_pilot_source_data_manifest.csv"
)
OUTPUT_AUDIT = (
    ROOT
    / "results/evidence_readiness_v3"
    / "retrieval_pilot_source_data_audit.json"
)


class AnchorParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.current: dict[str, Any] | None = None
        self.anchors: list[dict[str, str]] = []

    def handle_starttag(
        self,
        tag: str,
        attrs: list[tuple[str, str | None]],
    ) -> None:
        if tag != "a":
            return
        values = {key: value or "" for key, value in attrs}
        self.current = {
            "href": values.get("href", ""),
            "track_label": values.get("data-track-label", ""),
            "text": [],
        }

    def handle_data(self, data: str) -> None:
        if self.current is not None:
            self.current["text"].append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag != "a" or self.current is None:
            return
        self.anchors.append(
            {
                "href": self.current["href"],
                "track_label": self.current["track_label"],
                "text": " ".join(
                    "".join(self.current["text"]).split()
                ),
            }
        )
        self.current = None


def extract_source_data_links(
    html: str,
    *,
    base_url: str,
) -> list[str]:
    parser = AnchorParser()
    parser.feed(html)
    links: list[str] = []
    for anchor in parser.anchors:
        text = anchor["text"].casefold()
        label = anchor["track_label"].casefold()
        if "source data" not in text and label != "source data":
            continue
        href = anchor["href"]
        if not href or href.startswith("#"):
            continue
        url = urljoin(base_url, href)
        parsed = urlparse(url)
        base = urlparse(base_url)
        if (
            parsed.netloc == base.netloc
            and parsed.path == base.path
            and parsed.fragment
        ):
            continue
        if Path(parsed.path).suffix.casefold() not in {
            ".xlsx",
            ".xls",
            ".zip",
            ".csv",
            ".json",
        }:
            continue
        if url not in links:
            links.append(url)
    return links


def _request(url: str) -> bytes:
    request = Request(
        url,
        headers={
            "User-Agent": "solid-waste-evidence-readiness/1.0"
        },
    )
    with urlopen(request, timeout=90) as response:
        return response.read()


def _sha(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _extension(url: str, content: bytes) -> str:
    suffix = Path(url.split("?", 1)[0]).suffix.casefold()
    if suffix in {".xlsx", ".xls", ".zip", ".csv", ".json"}:
        return suffix
    if content.startswith(b"PK\x03\x04"):
        return ".zip"
    if content.startswith(b"\xd0\xcf\x11\xe0"):
        return ".xls"
    return ".bin"


def main() -> int:
    with DOWNLOAD_MANIFEST.open(
        encoding="utf-8-sig",
        newline="",
    ) as stream:
        rows = list(csv.DictReader(stream))
    nature_rows = [
        row
        for row in rows
        if row["download_verification"] == "verified_pdf"
        and row["doi"].startswith("10.1038/")
    ]
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    results: list[dict[str, Any]] = []
    for row in nature_rows:
        for existing in OUTPUT_DIR.glob(
            f"{row['paper_id']}__source_data_*"
        ):
            existing.unlink()
        slug = row["doi"].split("/", 1)[1]
        article_url = f"https://www.nature.com/articles/{slug}"
        try:
            html = _request(article_url).decode(
                "utf-8",
                errors="replace",
            )
            links = extract_source_data_links(
                html,
                base_url=article_url,
            )
        except Exception as exc:
            results.append(
                {
                    "paper_id": row["paper_id"],
                    "doi": row["doi"],
                    "article_url": article_url,
                    "status": "article_page_retrieval_failed",
                    "source_data_url": "",
                    "local_path": "",
                    "bytes": 0,
                    "sha256": "",
                    "error": f"{type(exc).__name__}: {exc}",
                    "pilot_role": "retrieval_pilot_development",
                    "eligible_for_formal_evaluation": False,
                }
            )
            continue
        if not links:
            results.append(
                {
                    "paper_id": row["paper_id"],
                    "doi": row["doi"],
                    "article_url": article_url,
                    "status": "no_source_data_link_on_article_page",
                    "source_data_url": "",
                    "local_path": "",
                    "bytes": 0,
                    "sha256": "",
                    "error": "",
                    "pilot_role": "retrieval_pilot_development",
                    "eligible_for_formal_evaluation": False,
                }
            )
            continue
        for index, link in enumerate(links, start=1):
            try:
                content = _request(link)
                extension = _extension(link, content)
                if extension == ".bin" or len(content) <= 1000:
                    raise ValueError(
                        "source data response is not a verified tabular archive"
                    )
                destination = (
                    OUTPUT_DIR
                    / f"{row['paper_id']}__source_data_{index}{extension}"
                )
                destination.write_bytes(content)
                status = "verified_source_data_file"
                error = ""
                local_path = str(destination.relative_to(ROOT))
                size = len(content)
                digest = _sha(content)
            except Exception as exc:
                status = "source_data_download_failed"
                error = f"{type(exc).__name__}: {exc}"
                local_path = ""
                size = 0
                digest = ""
            results.append(
                {
                    "paper_id": row["paper_id"],
                    "doi": row["doi"],
                    "article_url": article_url,
                    "status": status,
                    "source_data_url": link,
                    "local_path": local_path,
                    "bytes": size,
                    "sha256": digest,
                    "error": error,
                    "pilot_role": "retrieval_pilot_development",
                    "eligible_for_formal_evaluation": False,
                }
            )

    OUTPUT_MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_MANIFEST.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=list(results[0]),
        )
        writer.writeheader()
        writer.writerows(results)
    audit = {
        "audit_id": "evidence_readiness_nature_source_data_pilot_v1",
        "generated_at": "2026-07-16",
        "nature_verified_pdf_papers": len(nature_rows),
        "manifest_rows": len(results),
        "verified_source_data_files": sum(
            row["status"] == "verified_source_data_file"
            for row in results
        ),
        "papers_with_verified_source_data": len(
            {
                row["paper_id"]
                for row in results
                if row["status"] == "verified_source_data_file"
            }
        ),
        "no_source_data_link": sum(
            row["status"]
            == "no_source_data_link_on_article_page"
            for row in results
        ),
        "download_failures": sum(
            row["status"] == "source_data_download_failed"
            for row in results
        ),
        "formal_reconstruction_completed": False,
        "eligible_for_formal_evaluation": False,
        "interpretation": (
            "Verified source-data files are development inputs for testing "
            "the generic reconstruction engine. Their presence does not make "
            "an article formally included or an Agent result correct."
        ),
    }
    OUTPUT_AUDIT.write_text(
        json.dumps(audit, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(audit, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
