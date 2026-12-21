
import csv
import time
from datetime import datetime, date
from io import StringIO
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import (
    Request,
    HTTPCookieProcessor,
    build_opener
)
from http.cookiejar import CookieJar


INPUT_FILE = Path("data/isin_lista.csv")
OUTPUT_FILE = Path("data/fund_price_check.csv")

PAGE_URL = "https://www.bamosz.hu/web/guest/letoltesek"
DOWNLOAD_URL = (
    "https://www.bamosz.hu/"
    "bamosz-public-letoltes-portlet/data.download"
)

BATCH_SIZE = 40
STALE_DAYS = 30
SHORT_HISTORY_DAYS = 365 * 5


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

    rows = list(
        csv.reader(StringIO(csv_text))
    )

    if len(rows) < 6:
        raise ValueError(
            "A BAMOSZ válasza nem tartalmaz megfelelő CSV-adatokat."
        )

    if len(rows[1]) < 2 or rows[1][0].strip() != "ISIN kód":
        raise ValueError(
            "Nem megfelelő BAMOSZ CSV-fejléc."
        )

    downloaded_isins = [
        value.strip()
        for value in rows[1][1:]
        if value.strip()
    ]

    if not downloaded_isins:
        raise ValueError(
            "A BAMOSZ nem adott vissza ISIN-listát."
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
        isin: []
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

            if raw.count(",") == 0:
                if not raw.isdigit():
                    raise ValueError(
                        f"Nem megfelelő árfolyam: {isin}, "
                        f"{current_date}, {raw}"
                    )

                nav = float(raw)

            elif raw.count(",") == 1:
                left, right = raw.split(",")

                if not left.isdigit() or not right.isdigit():
                    raise ValueError(
                        f"Nem megfelelő árfolyam: {isin}, "
                        f"{current_date}, {raw}"
                    )

                if len(right) > 12:
                    raise ValueError(
                        f"Túl sok tizedesjegy: {isin}, "
                        f"{current_date}, {raw}"
                    )

                nav = float(left + "." + right)

            else:
                raise ValueError(
                    f"Nem támogatott árfolyamformátum: "
                    f"{isin}, {current_date}, {raw}"
                )
            if nav <= 0:
                continue

            prices[isin].append(current_date)

    return downloaded_isins, prices


def main():
    if not INPUT_FILE.exists():
        raise FileNotFoundError(
            "Nem található a data/isin_lista.csv fájl."
        )

    with INPUT_FILE.open(
        "r", encoding="utf-8-sig", newline=""
    ) as f:
        reader = csv.DictReader(f)
        funds = list(reader)

    required = {"isin", "name", "manager"}

    if not reader.fieldnames or not required.issubset(
        set(reader.fieldnames)
    ):
        raise ValueError(
            "Hiányzó CSV-oszlop. Szükséges: isin,name,manager"
        )

    for fund in funds:
        fund["isin"] = fund["isin"].strip()
        fund["name"] = fund["name"].strip()
        fund["manager"] = fund["manager"].strip()

    if len(funds) != len({
        fund["isin"] for fund in funds
    }):
        raise ValueError(
            "Ismétlődő ISIN található a listában."
        )

    if not funds or any(not fund["isin"] for fund in funds):
        raise ValueError(
            "Üres ISIN vagy üres lista található."
        )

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

    get_request = Request(
        PAGE_URL,
        headers=headers
    )

    with opener.open(get_request, timeout=60) as response:
        print(
            "BAMOSZ oldal válasza:",
            response.status
        )

    results = []
    today = date.today()

    print()
    print("BAMOSZ ÁRFOLYAMADAT-ELLENŐRZÉS")
    print("--------------------------------")
    print(f"Vizsgált alapok: {len(funds)}")
    print(f"Lekérdezési csomagok: {len(batches)}")

    for batch_number, batch in enumerate(batches, start=1):
        print(
            f"\nCsomag {batch_number}/{len(batches)} "
            f"({len(batch)} alap)"
        )

        downloaded_isins, prices = download_batch(
            batch, opener, headers
        )

        returned_set = set(downloaded_isins)

        for fund in batch:
            isin = fund["isin"]

            if isin not in returned_set:
                dates = []
            else:
                dates = sorted(prices.get(isin, []))

            if not dates:
                status = "NINCS ÁRFOLYAMADAT"
                first_date = ""
                latest_date = ""
                point_count = 0
            else:
                first = dates[0]
                latest = dates[-1]
                point_count = len(dates)

                first_date = first.isoformat()
                latest_date = latest.isoformat()

                flags = []

                if (today - latest).days > STALE_DAYS:
                    flags.append("ELAVULT ADAT")

                if (latest - first).days < SHORT_HISTORY_DAYS:
                    flags.append("RÖVID ÁRFOLYAMTÖRTÉNET")

                status = (
                    "; ".join(flags)
                    if flags else "RENDBEN"
                )

            results.append({
                "isin": isin,
                "name": fund["name"],
                "manager": fund["manager"],
                "status": status,
                "firstDate": first_date,
                "latestDate": latest_date,
                "priceCount": point_count
            })

        print(
            f"A csomag feldolgozva. "
            f"Összesített eredmény: {len(results)}/{len(funds)}"
        )

        time.sleep(2)

    with OUTPUT_FILE.open(
        "w", encoding="utf-8-sig", newline=""
    ) as f:
        fieldnames = [
            "isin",
            "name",
            "manager",
            "status",
            "firstDate",
            "latestDate",
            "priceCount"
        ]

        writer = csv.DictWriter(
            f, fieldnames=fieldnames
        )
        writer.writeheader()
        writer.writerows(results)

    status_counts = {}

    for result in results:
        status = result["status"]
        status_counts[status] = (
            status_counts.get(status, 0) + 1
        )

    print("\nELLENŐRZÉS BEFEJEZVE")
    print("--------------------")
    print(f"Vizsgált alapok: {len(results)}")

    for status, count in sorted(status_counts.items()):
        print(f"{status}: {count}")

    print(f"\nRiport: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()

