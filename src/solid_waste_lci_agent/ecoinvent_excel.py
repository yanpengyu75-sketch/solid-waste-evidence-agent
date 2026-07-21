from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

import openpyxl


@dataclass(frozen=True)
class CumulativeImpactRecord:
    dataset_id: str
    activity_name: str
    geography: str
    reference_product: str
    unit: str
    reference_amount: float
    impact_value: float
    method: str
    category: str
    indicator: str


def _impact_column(
    worksheet,
    *,
    method: str,
    category: str,
    indicator: str,
) -> int:
    header_rows = list(
        worksheet.iter_rows(min_row=1, max_row=3, values_only=True)
    )
    for index in range(6, worksheet.max_column):
        if (
            header_rows[0][index] == method
            and header_rows[1][index] == category
            and header_rows[2][index] == indicator
        ):
            return index
    raise KeyError(f"LCIA indicator not found: {method} / {category} / {indicator}")


def find_cumulative_impacts(
    workbook_path: str | Path,
    selectors: Iterable[dict[str, Any]],
    *,
    method: str = "IPCC 2021 no LT",
    category: str = "climate change no LT",
    indicator: str = "global warming potential (GWP100) no LT",
) -> dict[str, CumulativeImpactRecord]:
    workbook = openpyxl.load_workbook(
        workbook_path, read_only=True, data_only=True
    )
    worksheet = workbook["LCIA"]
    impact_index = _impact_column(
        worksheet,
        method=method,
        category=category,
        indicator=indicator,
    )
    selector_list = list(selectors)
    candidates: dict[str, dict[str, list[CumulativeImpactRecord]]] = {
        selector["factor_key"]: {} for selector in selector_list
    }
    for row in worksheet.iter_rows(min_row=5, values_only=True):
        activity = str(row[1] or "")
        geography = str(row[2] or "")
        product = str(row[3] or "")
        for selector in selector_list:
            key = selector["factor_key"]
            accepted_geographies = selector.get("geographies")
            if accepted_geographies is None:
                accepted_geographies = [selector["geography"]]
            if (
                activity == selector["activity_name"]
                and geography in accepted_geographies
                and product == selector["reference_product"]
            ):
                record = CumulativeImpactRecord(
                    dataset_id=str(row[0] or ""),
                    activity_name=activity,
                    geography=geography,
                    reference_product=product,
                    unit=str(row[4] or ""),
                    reference_amount=float(row[5]),
                    impact_value=float(row[impact_index]),
                    method=method,
                    category=category,
                    indicator=indicator,
                )
                candidates[key].setdefault(geography, []).append(record)
    workbook.close()

    results: dict[str, CumulativeImpactRecord] = {}
    for selector in selector_list:
        key = selector["factor_key"]
        accepted_geographies = selector.get("geographies")
        if accepted_geographies is None:
            accepted_geographies = [selector["geography"]]
        for geography in accepted_geographies:
            matches = candidates[key].get(geography, [])
            if len(matches) > 1:
                dataset_ids = ", ".join(record.dataset_id for record in matches)
                raise ValueError(
                    f"Selector {key!r} matched multiple datasets at preferred "
                    f"geography {geography!r}: {dataset_ids}"
                )
            if matches:
                results[key] = matches[0]
                break
    return results


def find_cumulative_impact_matrix(
    workbook_path: str | Path,
    selectors: Iterable[dict[str, Any]],
    indicators: Iterable[dict[str, str]],
) -> dict[tuple[str, str], CumulativeImpactRecord]:
    """Extract several LCIA indicators for the same exact activity selectors.

    The cumulative-result workbooks are large. Reading the activity rows once
    for a set of indicators is substantially faster than reopening and scanning
    the workbook separately for every impact category.
    """
    workbook = openpyxl.load_workbook(
        workbook_path, read_only=True, data_only=True
    )
    worksheet = workbook["LCIA"]
    indicator_list = list(indicators)
    impact_indexes = {
        spec["impact_key"]: _impact_column(
            worksheet,
            method=spec["method"],
            category=spec["category"],
            indicator=spec["indicator"],
        )
        for spec in indicator_list
    }
    selector_list = list(selectors)
    candidates: dict[
        tuple[str, str], dict[str, list[CumulativeImpactRecord]]
    ] = {
        (selector["factor_key"], spec["impact_key"]): {}
        for selector in selector_list
        for spec in indicator_list
    }
    for row in worksheet.iter_rows(min_row=5, values_only=True):
        activity = str(row[1] or "")
        geography = str(row[2] or "")
        product = str(row[3] or "")
        for selector in selector_list:
            accepted_geographies = selector.get("geographies")
            if accepted_geographies is None:
                accepted_geographies = [selector["geography"]]
            if (
                activity != selector["activity_name"]
                or geography not in accepted_geographies
                or product != selector["reference_product"]
            ):
                continue
            for spec in indicator_list:
                impact_key = spec["impact_key"]
                record = CumulativeImpactRecord(
                    dataset_id=str(row[0] or ""),
                    activity_name=activity,
                    geography=geography,
                    reference_product=product,
                    unit=str(row[4] or ""),
                    reference_amount=float(row[5]),
                    impact_value=float(row[impact_indexes[impact_key]]),
                    method=spec["method"],
                    category=spec["category"],
                    indicator=spec["indicator"],
                )
                candidates[
                    (selector["factor_key"], impact_key)
                ].setdefault(geography, []).append(record)
    workbook.close()

    results: dict[tuple[str, str], CumulativeImpactRecord] = {}
    for selector in selector_list:
        accepted_geographies = selector.get("geographies")
        if accepted_geographies is None:
            accepted_geographies = [selector["geography"]]
        for spec in indicator_list:
            key = (selector["factor_key"], spec["impact_key"])
            for geography in accepted_geographies:
                matches = candidates[key].get(geography, [])
                if len(matches) > 1:
                    dataset_ids = ", ".join(
                        record.dataset_id for record in matches
                    )
                    raise ValueError(
                        f"Selector {selector['factor_key']!r} and impact "
                        f"{spec['impact_key']!r} matched multiple datasets at "
                        f"preferred geography {geography!r}: {dataset_ids}"
                    )
                if matches:
                    results[key] = matches[0]
                    break
    return results
