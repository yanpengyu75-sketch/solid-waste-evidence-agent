from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import asdict, dataclass
from pathlib import Path

import openpyxl


IMPACT_SPECS = {
    "gwp100": (
        "CML v4.8 2016 no LT",
        "climate change no LT",
        "global warming potential (GWP100) no LT",
        "kg CO2-Eq",
    ),
    "adp_fossil": (
        "CML v4.8 2016 no LT",
        "energy resources: non-renewable no LT",
        "abiotic depletion potential (ADP): fossil fuels no LT",
        "MJ",
    ),
    "htp_inf": (
        "CML v4.8 2016 no LT",
        "human toxicity no LT",
        "human toxicity (HTP inf) no LT",
        "kg 1,4-DCB-Eq",
    ),
    "adp_elements": (
        "CML v4.8 2016 no LT",
        "material resources: metals/minerals no LT",
        "abiotic depletion potential (ADP): elements (ultimate reserves) no LT",
        "kg Sb-Eq",
    ),
}

ALIASES = {
    "electricity": "electricity",
    "power": "electricity",
    "naoh": "sodium hydroxide",
    "caustic soda": "sodium hydroxide",
    "water glass": "sodium silicate",
    "cement": "cement",
    "opc": "cement portland",
    "sand": "sand",
    "gravel": "gravel",
    "aggregate": "aggregate",
    "alumina": "aluminium oxide",
    "bauxite": "bauxite",
    "fly ash": "fly ash",
    "steel slag": "basic oxygen furnace slag",
    "copper slag": "copper slag",
    "truck": "transport freight lorry",
    "lorry": "transport freight lorry",
}

UNIT_ALIASES = {
    "kg": "kg",
    "kilogram": "kg",
    "kilograms": "kg",
    "kwh": "kwh",
    "kilowatt hour": "kwh",
    "m3": "m3",
    "cubic meter": "m3",
    "metric ton km": "tkm",
    "tkm": "tkm",
    "tonne kilometer": "tkm",
}


def normalize_name(value: str) -> str:
    value = value.casefold().replace("&", " and ")
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return " ".join(value.split())


def expand_query(value: str) -> str:
    normalized = normalize_name(value)
    return ALIASES.get(normalized, normalized)


def normalize_unit(value: str | None) -> str:
    if not value:
        return ""
    normalized = normalize_name(value)
    return UNIT_ALIASES.get(normalized, normalized)


def _impact_columns(ws) -> dict[str, int]:
    headers = list(ws.iter_rows(min_row=1, max_row=4, values_only=True))
    found: dict[str, int] = {}
    for index in range(6, ws.max_column):
        triple = (
            headers[0][index],
            headers[1][index],
            headers[2][index],
        )
        for key, spec in IMPACT_SPECS.items():
            if triple == spec[:3]:
                found[key] = index
    missing = set(IMPACT_SPECS) - set(found)
    if missing:
        raise KeyError(f"Missing impact columns: {sorted(missing)}")
    return found


def create_schema(connection: sqlite3.Connection) -> None:
    connection.executescript(
        """
        DROP TABLE IF EXISTS activities;
        DROP TABLE IF EXISTS impacts;
        DROP TABLE IF EXISTS metadata;
        CREATE TABLE activities (
            id INTEGER PRIMARY KEY,
            dataset_id TEXT NOT NULL,
            activity_name TEXT NOT NULL,
            geography TEXT NOT NULL,
            reference_product TEXT NOT NULL,
            unit TEXT NOT NULL,
            reference_amount REAL NOT NULL,
            normalized_activity TEXT NOT NULL,
            normalized_product TEXT NOT NULL,
            is_market INTEGER NOT NULL,
            is_treatment INTEGER NOT NULL,
            is_waste_reference INTEGER NOT NULL
        );
        CREATE TABLE impacts (
            activity_id INTEGER NOT NULL,
            impact_key TEXT NOT NULL,
            value REAL NOT NULL,
            numerator_unit TEXT NOT NULL,
            PRIMARY KEY(activity_id, impact_key)
        );
        CREATE TABLE metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE INDEX idx_activity_norm ON activities(normalized_activity);
        CREATE INDEX idx_product_norm ON activities(normalized_product);
        CREATE INDEX idx_geography ON activities(geography);
        """
    )


def build_ecoinvent_index(
    workbook_path: str | Path,
    output_path: str | Path,
) -> dict[str, object]:
    workbook_path = Path(workbook_path).resolve()
    output_path = Path(output_path).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(output_path)
    create_schema(connection)
    workbook = openpyxl.load_workbook(
        workbook_path, read_only=True, data_only=True
    )
    ws = workbook["LCIA"]
    impact_columns = _impact_columns(ws)
    activity_rows = []
    impact_rows = []
    for row_number, row in enumerate(
        ws.iter_rows(min_row=5, values_only=True), start=1
    ):
        dataset_id = str(row[0] or "")
        activity = str(row[1] or "")
        geography = str(row[2] or "")
        product = str(row[3] or "")
        unit = str(row[4] or "")
        amount = float(row[5])
        normalized_activity = normalize_name(activity)
        normalized_product = normalize_name(product)
        activity_rows.append(
            (
                row_number,
                dataset_id,
                activity,
                geography,
                product,
                unit,
                amount,
                normalized_activity,
                normalized_product,
                int(activity.casefold().startswith("market")),
                int(
                    "treatment of" in activity.casefold()
                    or "disposal" in activity.casefold()
                ),
                int(amount < 0),
            )
        )
        for impact_key, column in impact_columns.items():
            value = row[column]
            if value is None:
                continue
            impact_rows.append(
                (
                    row_number,
                    impact_key,
                    float(value),
                    IMPACT_SPECS[impact_key][3],
                )
            )
        if len(activity_rows) >= 1000:
            connection.executemany(
                "INSERT INTO activities VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                activity_rows,
            )
            connection.executemany(
                "INSERT INTO impacts VALUES (?,?,?,?)", impact_rows
            )
            connection.commit()
            activity_rows.clear()
            impact_rows.clear()
    if activity_rows:
        connection.executemany(
            "INSERT INTO activities VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            activity_rows,
        )
        connection.executemany(
            "INSERT INTO impacts VALUES (?,?,?,?)", impact_rows
        )
    metadata = {
        "source_file": str(workbook_path),
        "source_size": workbook_path.stat().st_size,
        "activity_count": ws.max_row - 4,
        "impact_keys": sorted(IMPACT_SPECS),
        "license_note": (
            "Local authorized use only; derived factors must not be "
            "redistributed without an applicable ecoinvent licence."
        ),
    }
    connection.executemany(
        "INSERT INTO metadata VALUES (?,?)",
        [(key, json.dumps(value)) for key, value in metadata.items()],
    )
    connection.commit()
    workbook.close()
    connection.close()
    return {**metadata, "output": str(output_path)}


@dataclass(frozen=True)
class BackgroundQuery:
    name: str
    unit: str | None = None
    geographies: tuple[str, ...] = ("CN", "RoW", "GLO")
    role: str = "product"  # product / waste / treatment
    activity_name_hint: str | None = None
    reference_product_hint: str | None = None


@dataclass(frozen=True)
class BackgroundCandidate:
    dataset_id: str
    activity_name: str
    geography: str
    reference_product: str
    unit: str
    reference_amount: float
    score: float
    impacts: dict[str, float]
    reasons: tuple[str, ...]
    exact_activity: bool
    exact_product: bool
    unit_match: bool
    geography_rank: int | None


@dataclass(frozen=True)
class Resolution:
    query: BackgroundQuery
    status: str
    selected: BackgroundCandidate | None
    candidates: tuple[BackgroundCandidate, ...]
    message: str

    def to_dict(self) -> dict[str, object]:
        return {
            "query": asdict(self.query),
            "status": self.status,
            "selected": asdict(self.selected) if self.selected else None,
            "candidates": [asdict(item) for item in self.candidates],
            "message": self.message,
        }


class BackgroundFactorResolver:
    def __init__(self, index_path: str | Path):
        self.index_path = Path(index_path)

    def metadata(self) -> dict[str, object]:
        if not self.index_path.exists():
            raise FileNotFoundError(
                "Background-factor index not found: "
                f"{self.index_path}. Build it with "
                "scripts/build_ecoinvent_search_index.py."
            )
        connection = sqlite3.connect(self.index_path)
        try:
            rows = connection.execute(
                "SELECT key,value FROM metadata"
            ).fetchall()
        finally:
            connection.close()
        return {
            str(key): json.loads(value)
            for key, value in rows
        }

    def resolve(
        self,
        query: BackgroundQuery,
        *,
        limit: int = 5,
    ) -> Resolution:
        normalized = expand_query(query.name)
        activity_hint = normalize_name(query.activity_name_hint or "")
        product_hint = normalize_name(query.reference_product_hint or "")
        search_text = " ".join(
            item
            for item in (normalized, activity_hint, product_hint)
            if item
        )
        tokens = sorted(
            {
                token
                for token in search_text.split()
                if len(token) > 1
            }
        )
        if not tokens:
            return Resolution(
                query,
                "no_match",
                None,
                (),
                "The normalized query contains no searchable token",
            )
        if not self.index_path.exists():
            raise FileNotFoundError(
                "Background-factor index not found: "
                f"{self.index_path}. Build it with "
                "scripts/build_ecoinvent_search_index.py."
            )
        connection = sqlite3.connect(self.index_path)
        connection.row_factory = sqlite3.Row
        where = " OR ".join(
            [
                "normalized_activity LIKE ?",
                "normalized_product LIKE ?",
            ]
            * len(tokens)
        )
        parameters: list[str] = []
        for token in tokens:
            parameters.extend([f"%{token}%", f"%{token}%"])
        rows = connection.execute(
            f"SELECT * FROM activities WHERE {where}",
            parameters,
        ).fetchall()
        scored_rows: list[tuple[float, sqlite3.Row, list[str], bool, bool, bool, int | None]] = []
        geography_rank = {
            geography: len(query.geographies) - index
            for index, geography in enumerate(query.geographies)
        }
        for row in rows:
            activity = row["normalized_activity"]
            product = row["normalized_product"]
            matched = sum(
                token in activity or token in product for token in tokens
            )
            if not tokens or matched == 0:
                continue
            score = 55.0 * matched / len(tokens)
            reasons = [f"token coverage {matched}/{len(tokens)}"]
            if normalized == product:
                score += 25
                reasons.append("exact reference product")
            elif normalized in product:
                score += 15
                reasons.append("reference product contains query")
            if normalized == activity:
                score += 15
                reasons.append("exact activity")
            elif normalized in activity:
                score += 8
                reasons.append("activity contains query")
            exact_activity = bool(
                activity_hint and activity == activity_hint
            )
            exact_product = bool(
                product_hint and product == product_hint
            )
            if exact_activity:
                score += 45
                reasons.append("exact activity hint")
            elif activity_hint and activity_hint in activity:
                score += 20
                reasons.append("activity contains hint")
            if exact_product:
                score += 45
                reasons.append("exact product hint")
            elif product_hint and product_hint in product:
                score += 20
                reasons.append("product contains hint")
            rank = geography_rank.get(row["geography"])
            if rank is not None:
                bonus = rank * 5
                score += bonus
                reasons.append(f"preferred geography +{bonus}")
            else:
                score -= 8
                reasons.append("non-preferred geography")
            unit_match = (
                query.unit is None
                or normalize_unit(query.unit)
                == normalize_unit(row["unit"])
            )
            if query.unit:
                if unit_match:
                    score += 10
                    reasons.append("unit match")
                else:
                    score -= 25
                    reasons.append("unit mismatch")
            if query.role == "product" and row["is_market"]:
                score += 6
                reasons.append("market activity")
            if query.role == "product" and (
                row["is_treatment"] or row["is_waste_reference"]
            ):
                score -= 40
                reasons.append("waste/treatment penalty")
            if query.role in {"waste", "treatment"} and (
                row["is_treatment"] or row["is_waste_reference"]
            ):
                score += 15
                reasons.append("waste/treatment role match")
            scored_rows.append(
                (
                    score,
                    row,
                    reasons,
                    exact_activity,
                    exact_product,
                    unit_match,
                    rank,
                )
            )
        shortlisted = sorted(
            scored_rows, key=lambda item: item[0], reverse=True
        )[: max(limit, 20)]
        candidates: list[BackgroundCandidate] = []
        for (
            score,
            row,
            reasons,
            exact_activity,
            exact_product,
            unit_match,
            rank,
        ) in shortlisted:
            impact_rows = connection.execute(
                "SELECT impact_key,value FROM impacts WHERE activity_id=?",
                (row["id"],),
            ).fetchall()
            candidates.append(
                BackgroundCandidate(
                    dataset_id=row["dataset_id"],
                    activity_name=row["activity_name"],
                    geography=row["geography"],
                    reference_product=row["reference_product"],
                    unit=row["unit"],
                    reference_amount=row["reference_amount"],
                    score=round(score, 3),
                    impacts={
                        item["impact_key"]: item["value"]
                        for item in impact_rows
                    },
                    reasons=tuple(reasons),
                    exact_activity=exact_activity,
                    exact_product=exact_product,
                    unit_match=unit_match,
                    geography_rank=rank,
                )
            )
        connection.close()
        ranked = tuple(
            sorted(candidates, key=lambda item: item.score, reverse=True)[
                :limit
            ]
        )
        if not ranked:
            return Resolution(
                query, "no_match", None, ranked, "No candidate found"
            )
        top = ranked[0]
        gap = top.score - (ranked[1].score if len(ranked) > 1 else 0)
        role_ok = not (
            query.role == "product" and top.reference_amount < 0
        )
        explicit_exact = (
            top.exact_activity
            and top.exact_product
            and top.geography_rank is not None
        )
        if (
            top.unit_match
            and role_ok
            and (
                explicit_exact
                or (top.score >= 95 and gap >= 8)
            )
        ):
            return Resolution(
                query,
                "auto_selected",
                top,
                ranked,
                f"High-confidence match; score gap {gap:.1f}",
            )
        return Resolution(
            query,
            "needs_review",
            None,
            ranked,
            f"Ambiguous or incomplete match; top score {top.score:.1f}, gap {gap:.1f}",
        )

    def resolve_many(
        self,
        queries: list[BackgroundQuery],
    ) -> list[Resolution]:
        return [self.resolve(query) for query in queries]
