from __future__ import annotations

import csv
import json
from pathlib import Path

from solid_waste_lci_agent.fulltext_screening import (
    load_metadata,
    metadata_for_pdf,
    screen_fulltext,
    write_screening_outputs,
)


ROOT = Path(__file__).resolve().parents[1]
FULLTEXT_ROOT = ROOT / "data/corpus/fulltext/cementitious_v1/open"
DISCOVERY_ROOT = ROOT / "data/corpus/discovery/cementitious_v1"
METADATA = DISCOVERY_ROOT / "candidate_metadata.csv"
DOWNLOAD_MANIFEST = DISCOVERY_ROOT / "open_pdf_download_manifest.csv"
OUTPUT = DISCOVERY_ROOT / "fulltext_screening"


def main() -> int:
    metadata_index = load_metadata(METADATA)
    with DOWNLOAD_MANIFEST.open(
        newline="", encoding="utf-8-sig"
    ) as stream:
        download_rows = list(csv.DictReader(stream))
    screens = []
    for pdf_path in sorted(FULLTEXT_ROOT.glob("*.pdf")):
        relative = pdf_path.relative_to(ROOT)
        metadata = metadata_for_pdf(
            relative,
            download_rows=download_rows,
            metadata_index=metadata_index,
        )
        screens.append(screen_fulltext(relative, metadata=metadata))
    audit = write_screening_outputs(screens, OUTPUT)
    print(json.dumps(audit, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
