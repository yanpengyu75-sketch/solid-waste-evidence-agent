from __future__ import annotations

from scripts.retrieve_nature_source_data_pilot import (
    extract_source_data_links,
)


def test_extract_source_data_links_ignores_section_anchor() -> None:
    html = """
    <a data-track-label="section anchor" href="#Sec18">Source data</a>
    <a data-track-label="source data"
       href="/articles/example#Sec18">Source data</a>
    <a data-track-label="source data"
       href="https://static-content.springer.com/file.xlsx">
       Source Data (download XLSX)
    </a>
    """
    assert extract_source_data_links(
        html,
        base_url="https://www.nature.com/articles/example",
    ) == ["https://static-content.springer.com/file.xlsx"]


def test_extract_source_data_links_deduplicates_url() -> None:
    html = """
    <a data-track-label="source data" href="/data/source.xlsx">Source Data</a>
    <a data-track-label="source data" href="/data/source.xlsx">Source Data</a>
    """
    assert extract_source_data_links(
        html,
        base_url="https://www.nature.com/articles/example",
    ) == ["https://www.nature.com/data/source.xlsx"]
