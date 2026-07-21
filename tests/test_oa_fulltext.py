from __future__ import annotations

from solid_waste_lci_agent.oa_fulltext import (
    location_pmc_ids,
    parse_pmc_oa_package_url,
    publisher_fallback_urls,
    validate_pdf_bytes,
)


def test_location_pmc_ids_accepts_openalex_ncbi_location() -> None:
    locations = [
        {
            "landing_page_url": (
                "https://www.ncbi.nlm.nih.gov/pmc/articles/7729631"
            ),
            "pdf_url": None,
        }
    ]
    assert location_pmc_ids(locations) == ["PMC7729631"]


def test_parse_pmc_oa_package_converts_ftp_to_https() -> None:
    xml = b"""<OA><records><record id="PMC1">
    <link format="tgz"
    href="ftp://ftp.ncbi.nlm.nih.gov/pub/pmc/test.tar.gz" />
    </record></records></OA>"""
    assert parse_pmc_oa_package_url(xml) == (
        "https://ftp.ncbi.nlm.nih.gov/pub/pmc/test.tar.gz"
    )


def test_pdf_validation_requires_header_size_and_eof() -> None:
    valid = b"%PDF-1.7\n" + (b"x" * 11_000) + b"\n%%EOF"
    assert validate_pdf_bytes(valid) == (True, "verified_pdf")
    assert validate_pdf_bytes(b"<html>blocked</html>")[1] == (
        "non_pdf_response"
    )


def test_mdpi_fallback_uses_primary_url_coordinates() -> None:
    urls = publisher_fallback_urls(
        "10.3390/ma13235576",
        (
            "https://www.mdpi.com/1996-1944/13/23/5576/pdf"
            "?version=1607352501"
        ),
    )
    assert urls[0] == (
        "https://mdpi-res.com/d_attachment/materials/"
        "materials-13-05576/article_deploy/materials-13-05576.pdf"
    )
    assert urls[1].endswith("materials-13-05576-v2.pdf")


def test_mdpi_fallback_can_parse_doi_without_primary_pdf_url() -> None:
    assert publisher_fallback_urls(
        "10.3390/buildings14113520",
        "",
    )[0] == (
        "https://mdpi-res.com/d_attachment/buildings/"
        "buildings-14-03520/article_deploy/buildings-14-03520.pdf"
    )
    assert publisher_fallback_urls(
        "10.3390/su141911817",
        "",
    )[0] == (
        "https://mdpi-res.com/d_attachment/sustainability/"
        "sustainability-14-11817/article_deploy/"
        "sustainability-14-11817.pdf"
    )
    assert publisher_fallback_urls(
        "10.3390/molecules30173557",
        "",
    )[0] == (
        "https://mdpi-res.com/d_attachment/molecules/"
        "molecules-30-03557/article_deploy/molecules-30-03557.pdf"
    )
    assert publisher_fallback_urls(
        "10.3390/resources14110176",
        "",
    )[0] == (
        "https://mdpi-res.com/d_attachment/resources/"
        "resources-14-00176/article_deploy/resources-14-00176.pdf"
    )


def test_publisher_fallback_ignores_non_mdpi_doi() -> None:
    assert publisher_fallback_urls(
        "10.1016/j.dib.2020.105961",
        "https://example.org/article.pdf",
    ) == []
