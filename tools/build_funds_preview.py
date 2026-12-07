
import csv
import json
import math
from decimal import Decimal
from datetime import datetime, date
from pathlib import Path


CSV_FILE = Path("data/bamosz-download-test.csv")
JSON_FILE = Path("data/funds.json")
OUTPUT_FILE = Path("data/funds.json")

EXPECTED_FUNDS = 40
PRECISION = Decimal("0.000001")


def convert_nav(raw):
    """BAMOSZ egész számú árfolyamának átalakítása."""
    raw = raw.strip()

    if not raw:
        return None

    digits = "".join(c for c in raw if c.isdigit())

    if not digits or len(digits) > 7:
        raise ValueError(f"Nem megfelelő árfolyam: {raw}")

    integer_part = digits[0]
    decimal_part = digits[1:].ljust(6, "0")

    return Decimal(integer_part + "." + decimal_part)


def anniversary(d, years):
    """Évforduló meghatározása, február 29. kezelésével."""
    try:
        return d.replace(year=d.year - years)
    except ValueError:
        return d.replace(year=d.year - years, day=28)


def calculate_return(history, years, annualized=False):
    """Hozam számítása az évfordulót megelőző legközelebbi árfolyamból."""
    if not history:
        return None

    latest_date = history[-1]["_date"]
    latest_nav = history[-1]["_nav"]
    target_date = anniversary(latest_date, years)

    candidates = [
        item for item in history
        if item["_date"] <= target_date
    ]

    if not candidates:
        return None

    start = candidates[-1]
    days = (latest_date - start["_date"]).days

    if days <= 0 or start["_nav"] <= 0:
        return None

    ratio = float(latest_nav / start["_nav"])

    if annualized:
        result = (math.pow(ratio, 365.25 / days) - 1) * 100
    else:
        result = (ratio - 1) * 100

    return round(result, 6)


def main():
    if not CSV_FILE.exists():
        raise FileNotFoundError("Hiányzik a data/bamosz.csv fájl.")

    if not JSON_FILE.exists():
        raise FileNotFoundError("Hiányzik a data/funds.json fájl.")

    with JSON_FILE.open("r", encoding="utf-8") as f:
        original = json.load(f)

    with CSV_FILE.open(
        "r", encoding="iso-8859-2", newline=""
    ) as f:
        rows = list(csv.reader(f))

    if len(rows) < 6:
        raise ValueError("A CSV szerkezete nem megfelelő.")

    isins = [x.strip() for x in rows[1][1:] if x.strip()]

    if len(isins) != EXPECTED_FUNDS:
        raise ValueError(
            f"40 alap helyett {len(isins)} alap található."
        )

    if len(set(isins)) != len(isins):
        raise ValueError("Ismétlődő ISIN található a CSV-ben.")

    funds_by_isin = {
        fund["isin"]: fund for fund in original["funds"]
    }

    missing_from_json = set(isins) - set(funds_by_isin)
    missing_from_csv = set(funds_by_isin) - set(isins)

    if missing_from_json:
        raise ValueError(
            f"A CSV-ben szereplő alap hiányzik a JSON-ból: {sorted(missing_from_json)}"
            )

    for isin in missing_from_csv:
        print(f"Kihagyott, CSV-ben nem szereplő alap: {isin}")
        funds_by_isin.pop(isin)

    prices = {isin: {} for isin in isins}

    print("CSV SZERKEZET ELLENŐRZÉSE:")

    for index, debug_row in enumerate(rows):
        if debug_row and any(
            word in debug_row[0].lower()
            for word in ("dátum", "datum", "árfolyam")
        ):
            print("Talált sor:", index)
            print(repr(debug_row[:8]))
        
    for row in rows[5:]:
        if not row or not row[0].strip():
            continue

        try:
            current_date = datetime.strptime(
                row[0].strip(), "%d/%m/%Y"
            ).date()
        except ValueError:
            continue

        for column, isin in enumerate(isins, start=1):
            if column >= len(row):
                continue

            raw = row[column].strip()

            if not raw:
                continue

            value = convert_nav(raw)

            if value <= 0:
                raise ValueError(
                    f"Nulla vagy negatív árfolyam: {isin}, {current_date}"
                )

            prices[isin][current_date] = value

    result = []
    total_points = 0

    for isin in isins:
        old_fund = funds_by_isin[isin]
        daily_prices = prices[isin]

        if not daily_prices:
            raise ValueError(f"Nincs árfolyamadat: {isin}")

        ordered_dates = sorted(daily_prices)

        history = [
            {
                "_date": d,
                "_nav": daily_prices[d]
            }
            for d in ordered_dates
        ]

        total_points += len(history)

        # Ellenőrzés a meglévő JSON legutóbbi ismert adatával.
        old_date = date.fromisoformat(old_fund["latestDate"])

        if old_date not in daily_prices:
            raise ValueError(
                f"A régi legutóbbi dátum hiányzik a CSV-ből: {isin}"
            )

        old_nav = Decimal(str(old_fund["latestNav"])).quantize(PRECISION)
        csv_nav = daily_prices[old_date].quantize(PRECISION)

        if old_nav != csv_nav:
            raise ValueError(
                f"Árfolyameltérés: {isin}, {old_date}, "
                f"JSON={old_nav}, CSV={csv_nav}"
            )

        latest = history[-1]

        if latest["_date"] < old_date:
            raise ValueError(
                f"Régebbi adat érkezett a CSV-ben: {isin}"
            )

        # A frontend által használt struktúra.
        fund = dict(old_fund)

        fund["latestDate"] = latest["_date"].isoformat()
        fund["latestNav"] = float(latest["_nav"])

        fund["history"] = [
            {
                "date": item["_date"].isoformat(),
                "nav": float(item["_nav"])
            }
            for item in history
        ]

        fund["returns"] = {
            "oneYear": calculate_return(history, 1),
            "threeYearAnnualized": calculate_return(
                history, 3, annualized=True
            ),
            "fiveYearAnnualized": calculate_return(
                history, 5, annualized=True
            )
        }

        result.append(fund)

    output = dict(original)
    output["funds"] = result
    output["asOf"] = max(
        fund["latestDate"] for fund in result
    )
    output["updatedAt"] = datetime.now().astimezone().strftime(
        "%Y.%m.%d."
    )

    with OUTPUT_FILE.open("w", encoding="utf-8") as f:
        json.dump(
            output,
            f,
            ensure_ascii=False,
            indent=2,
            allow_nan=False
        )

    print("BAMOSZ ADATFELDOLGOZÁS SIKERES")
    print("--------------------------------")
    print(f"Feldolgozott alapok: {len(result)}")
    print(f"Árfolyamadatok: {total_points}")
    print(f"Legfrissebb dátum: {output['asOf']}")
    print(f"Előnézeti fájl: {OUTPUT_FILE}")

    print("\nHozamellenőrzés az első alapnál:")
    print(json.dumps(result[0]["returns"], indent=2))

    print("\nMinden régi legutóbbi árfolyam ellenőrzése sikeres.")
    print("Az eredeti funds.json változatlan maradt.")


if __name__ == "__main__":
    main()
