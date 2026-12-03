
import csv
import json
import sys
from decimal import Decimal
from datetime import datetime
from pathlib import Path


CSV_FILE = Path("data/bamosz.csv")
JSON_FILE = Path("data/funds.json")

TEST_ISIN = "HU0000721774"
TEST_DATE = "2026-11-27"
TEST_VALUE = Decimal("2.035560")


def convert_nav(raw):
    """BAMOSZ árfolyam átalakítása hat tizedesjegyes számmá."""
    raw = raw.strip().replace('"', "")

    if not raw:
        return None

    digits = "".join(c for c in raw if c.isdigit())

    if not digits:
        raise ValueError(f"Nem értelmezhető árfolyam: {raw}")

    if len(digits) > 7:
        raise ValueError(f"Váratlanul hosszú árfolyam: {raw}")

    integer_part = digits[0]
    decimal_part = digits[1:].ljust(6, "0")

    return Decimal(integer_part + "." + decimal_part)


def main():
    if not CSV_FILE.exists():
        print(f"Nem található a CSV: {CSV_FILE}")
        print("A tesztfájl helye: data/bamosz.csv")
        sys.exit(1)

    if not JSON_FILE.exists():
        print(f"Nem található a JSON: {JSON_FILE}")
        sys.exit(1)

    with JSON_FILE.open("r", encoding="utf-8") as f:
        existing = json.load(f)

    with CSV_FILE.open(
        "r", encoding="iso-8859-2", newline=""
    ) as f:
        rows = list(csv.reader(f))

    if len(rows) < 6:
        raise ValueError("A CSV nem tartalmaz elegendő sort.")

    isins = rows[1][1:]
    prices = {}

    for row in rows[5:]:
        if not row or not row[0].strip():
            continue

        try:
            date = datetime.strptime(
                row[0].strip(), "%d/%m/%Y"
            ).strftime("%Y-%m-%d")
        except ValueError:
            continue

        for column, isin in enumerate(isins, start=1):
            if column >= len(row):
                continue

            raw = row[column].strip()

            if not raw:
                continue

            value = convert_nav(raw)
            prices.setdefault(isin, {})[date] = value

    print("BAMOSZ CSV teszt")
    print("----------------")
    print(f"ISIN oszlopok száma: {len(isins)}")
    print(f"Feldolgozott alapok: {len(prices)}")

    total = sum(len(history) for history in prices.values())
    print(f"Árfolyamadatok száma: {total}")

    print("\nEllenőrző példa:")
    print(f"ISIN: {TEST_ISIN}")
    print(f"Dátum: {TEST_DATE}")

    actual = prices.get(TEST_ISIN, {}).get(TEST_DATE)

    if actual is None:
        print("FIGYELEM: az ellenőrző adat nem található.")
    else:
        print(f"CSV-ből átalakított érték: {actual}")
        print(f"Elvárt érték: {TEST_VALUE}")

        if actual == TEST_VALUE:
            print("SIKERES: az átalakítás helyes.")
        else:
            print("ELTÉRÉS: további ellenőrzés szükséges.")

    print("\nA meglévő funds.json fájl nem változott.")


if __name__ == "__main__":
    main()
