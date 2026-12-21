
import csv
import json
import math
import time
from decimal import Decimal
from datetime import datetime
from io import StringIO
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import (
    Request,
    HTTPCookieProcessor,
    build_opener
)
from http.cookiejar import CookieJar


INPUT_FILE = Path("data/isin_lista_445_rendben.csv")

OUTPUT_FILE = Path("data/funds_445_split_preview.json")
HISTORY_DIR = Path("data/funds_445_preview/history")

PAGE_URL = "https://www.bamosz.hu/web/guest/letoltesek"
DOWNLOAD_URL = (
    "https://www.bamosz.hu/"
    "bamosz-public-letoltes-portlet/data.download"
)

BATCH_SIZE = 40


def parse_date(value):
    value = value.strip()

    for date_format in ("%d/%m/%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(
                value, date_format
            ).date()
        except ValueError:
            pass

    return None


def convert_nav(raw):
    raw = raw.strip()

    if not raw:
        return None

    # Új formátum: egy tizedesvessző, mögötte 6 vagy 12 számjegy.
    if raw.count(",") == 1:
        left, right = raw.split(",")

        if left.isdigit() and right.isdigit() and len(right) in (6, 12):
            nav = Decimal(left + "." + right)

        else:
            raise ValueError(
                f"Nem egyértelmű árfolyamformátum: {raw}"
            )

    # Régi BAMOSZ-formátum: például 2,028,675.
    elif raw.count(",") == 2:
        parts = raw.split(",")

        if not all(part.isdigit() for part in parts):
            raise ValueError(
                f"Nem megfelelő árfolyam: {raw}"
            )

        digits = "".join(parts)

        if len(digits) < 2 or len(digits) > 20:
            raise ValueError(
                f"Nem megfelelő árfolyam: {raw}"
            )

        nav = Decimal(digits[0] + "." + digits[1:].ljust(6, "0"))

    else:
        raise ValueError(
            f"Nem támogatott árfolyamformátum: {raw}"
        )

    if nav <= 0:
        return None

    return nav


def anniversary(d, years):
    try:
        return d.replace(year=d.year - years)
    except ValueError:
        return d.replace(year=d.year - years, day=28)


def calculate_return(history, years, annualized=False):
    if not history:
        return None

    latest_date = history[-1]["date"]
    latest_nav = history[-1]["nav"]
    target_date = anniversary(latest_date, years)

    candidates = [
        item for item in history
        if item["date"] <= target_date
    ]

    if not candidates:
        return None

    start = candidates[-1]
    days = (latest_date - start["date"]).days

    if days <= 0 or start["nav"] <= 0:
        return None

    ratio = float(latest_nav / start["nav"])

    if annualized:
        result = (
            math.pow(ratio, 365.25 / days) - 1
        ) * 100
    else:
        result = (ratio - 1) * 100

    return round(result, 6)


def download_batch(batch, opener, headers):
    today = datetime.now().strftime("%Y.%m.%d")

    form_data = {
        "selectedAlap": ",".join(
            item["isin"] for item in batch
        ),
        "selectedData": "arfolyam",
        "selectedHozams": "",
        "selectedOption": (
            "idointervallumraVonatkozoStatisztika"
        ),
        "intervallumraDateStart": "2001.01.01",
        "intervallumraDateEnd": today,
        "idopontraDate": today,
        "sortDirection": "dec",
        "separator": "vesszo"
    }

    post_headers = dict(headers)
    post_headers.update({
        "Content-Type": (
            "application/x-www-form-urlencoded"
        ),
        "Origin": "https://www.bamosz.hu",
        "Referer": PAGE_URL,
        "Accept": "*/*"
    })

    request = Request(
        DOWNLOAD_URL,
        data=urlencode(form_data).encode("utf-8"),
        headers=post_headers,
        method="POST"
    )

    with opener.open(request, timeout=120) as response:
        csv_bytes = response.read()

    csv_text = csv_bytes.decode("iso-8859-2")
    rows = list(csv.reader(StringIO(csv_text)))

    if len(rows) < 6:
        raise ValueError(
            "A BAMOSZ válasza nem tartalmaz megfelelő CSV-adatokat."
        )

    if len(rows[1]) < 2 or rows[1][0].strip() != "ISIN kód":
        raise ValueError("Nem megfelelő BAMOSZ CSV-fejléc.")

    downloaded_isins = [
        value.strip()
        for value in rows[1][1:]
        if value.strip()
    ]

    if set(downloaded_isins) != {
        item["isin"] for item in batch
    }:
        raise ValueError(
            "A BAMOSZ által visszaadott ISIN-lista eltér a kért listától."
        )

    date_header_index = next(
        (
            i for i, row in enumerate(rows)
            if len(row) >= 2
            and row[0].strip().lower() == "dátum"
            and row[1].strip().lower() == "árfolyam"
        ),
        None
    )

    if date_header_index is None:
        raise ValueError(
            "Nem található az árfolyamtáblázat fejléce."
        )

    prices = {
        isin: {}
        for isin in downloaded_isins
    }

    for row in rows[date_header_index + 1:]:
        if not row or not row[0].strip():
            continue

        current_date = parse_date(row[0])

        if current_date is None:
            continue

        for column, isin in enumerate(
            downloaded_isins, start=1
        ):
            if column >= len(row):
                continue

            raw = row[column].strip()

            if not raw:
                continue

            nav = convert_nav(raw)

            if nav is not None:
                prices[isin][current_date] = nav

    return prices


def main():
    if not INPUT_FILE.exists():
        raise FileNotFoundError(
            f"Nem található: {INPUT_FILE}"
        )

    with INPUT_FILE.open(
        "r", encoding="utf-8-sig", newline=""
    ) as f:
        reader = csv.DictReader(f)
        funds = list(reader)
        fieldnames = reader.fieldnames or []

    required = {"isin", "name", "manager"}

    if not required.issubset(set(fieldnames)):
        raise ValueError(
            "Hiányzó CSV-oszlop. Szükséges: isin,name,manager"
        )

    for fund in funds:
        for key in required:
            fund[key] = (fund[key] or "").strip()

    isins = [fund["isin"] for fund in funds]

    if not funds or any(not isin for isin in isins):
        raise ValueError("Üres alaplista vagy ISIN található.")

    if len(isins) != len(set(isins)):
        raise ValueError("Ismétlődő ISIN található.")

    batches = [
        funds[i:i + BATCH_SIZE]
        for i in range(0, len(funds), BATCH_SIZE)
    ]

    cookies = CookieJar()
    opener = build_opener(
        HTTPCookieProcessor(cookies)
    )

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 Chrome/120.0.0.0 "
            "Safari/537.36"
        )
    }

    get_request = Request(PAGE_URL, headers=headers)

    with opener.open(get_request, timeout=60) as response:
        print("BAMOSZ oldal válasza:", response.status)

    results = []
    total_points = 0

    HISTORY_DIR.mkdir(parents=True, exist_ok=True)

    print("\n445 ALAPOS SZÉTVÁLASZTOTT TESZT")
    print("--------------------------------")
    print(f"Vizsgált alapok: {len(funds)}")
    print(f"Lekérdezési csomagok: {len(batches)}")

    for batch_number, batch in enumerate(batches, start=1):
        print(
            f"\nCsomag {batch_number}/{len(batches)} "
            f"({len(batch)} alap)"
        )

        prices = download_batch(batch, opener, headers)

        for fund in batch:
            isin = fund["isin"]
            daily_prices = prices.get(isin, {})

            if not daily_prices:
                raise ValueError(
                    f"Nincs feldolgozható árfolyamadat: {isin}"
                )

            ordered_dates = sorted(daily_prices)

            history = [
                {
                    "date": d,
                    "nav": daily_prices[d]
                }
                for d in ordered_dates
            ]

            total_points += len(history)
            latest = history[-1]

            history_output = {
                "isin": isin,
                "history": [
                    {
                        "date": item["date"].isoformat(),
                        "nav": float(item["nav"])
                    }
                    for item in history
                ]
            }

            history_file = HISTORY_DIR / f"{isin}.json"

            with history_file.open(
                "w", encoding="utf-8"
            ) as f:
                json.dump(
                    history_output,
                    f,
                    ensure_ascii=False,
                    separators=(",", ":"),
                    allow_nan=False
                )

            results.append({
                "name": fund["name"],
                "isin": isin,
                "manager": fund["manager"],
                "firstPriceDate": history[0]["date"].isoformat(),
                "latestNav": float(latest["nav"]),
                "latestDate": latest["date"].isoformat(),
                "returns": {
                    "oneYear": calculate_return(history, 1),
                    "threeYearAnnualized": calculate_return(
                        history, 3, annualized=True
                    ),
                    "fiveYearAnnualized": calculate_return(
                        history, 5, annualized=True
                    )
                },
                "historyFile": f"funds_445_preview/history/{isin}.json"
            })

        print(
            f"Feldolgozva: {len(results)}/{len(funds)} alap"
        )

        time.sleep(2)

    output = {
        "updatedAt": datetime.now().astimezone().strftime(
            "%Y.%m.%d."
        ),
        "asOf": max(
            fund["latestDate"] for fund in results
        ),
        "mode": "preview",
        "source": "BAMOSZ export – több alapkezelő",
        "funds": results
    }

    with OUTPUT_FILE.open("w", encoding="utf-8") as f:
        json.dump(
            output,
            f,
            ensure_ascii=False,
            indent=2,
            allow_nan=False
        )

    print("\nSZÉTVÁLASZTOTT TESZTFELDOLGOZÁS SIKERES")
    print("----------------------------------------")
    print(f"Feldolgozott alapok: {len(results)}")
    print(f"Árfolyamadatpontok: {total_points}")
    print(f"Legfrissebb dátum: {output['asOf']}")
    print(f"Metaadatfájl: {OUTPUT_FILE}")
    print(f"Árfolyamtörténetek: {HISTORY_DIR}")


if __name__ == "__main__":
    main()

