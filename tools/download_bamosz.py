
import csv
import json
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


JSON_FILE = Path("data/funds.json")
OUTPUT_FILE = Path("data/bamosz-download-test.csv")

PAGE_URL = "https://www.bamosz.hu/web/guest/letoltesek"
DOWNLOAD_URL = (
    "https://www.bamosz.hu/"
    "bamosz-public-letoltes-portlet/data.download"
)


def main():
    if not JSON_FILE.exists():
        raise FileNotFoundError("Hiányzik a data/funds.json fájl.")

    with JSON_FILE.open("r", encoding="utf-8") as f:
        data = json.load(f)

    isins = [
        fund["isin"]
        for fund in data["funds"]
    ]

    if len(isins) != 40:
        raise ValueError(
            f"40 alap helyett {len(isins)} alap található."
        )

    print("BAMOSZ automatikus letöltési teszt")
    print("----------------------------------")
    print(f"Letöltendő alapok: {len(isins)}")

    cookies = CookieJar()
    opener = build_opener(
        HTTPCookieProcessor(cookies)
    )

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36"
        )
    }

    # 1. Új BAMOSZ munkamenet létrehozása.
    get_request = Request(
        PAGE_URL,
        headers=headers
    )

    with opener.open(get_request, timeout=60) as response:
        print(
            "BAMOSZ oldal válasza:",
            response.status
        )

    # 2. CSV letöltési paraméterek összeállítása.
    today = datetime.now().strftime("%Y.%m.%d")

    form_data = {
        "selectedAlap": ",".join(isins),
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

    # 3. CSV letöltése a BAMOSZ-tól.
    post_data = urlencode(form_data).encode("utf-8")

    post_headers = dict(headers)
    post_headers.update({
        "Content-Type": (
            "application/x-www-form-urlencoded"
        ),
        "Origin": "https://www.bamosz.hu",
        "Referer": PAGE_URL,
        "Accept": "*/*"
    })

    post_request = Request(
        DOWNLOAD_URL,
        data=post_data,
        headers=post_headers,
        method="POST"
    )

    with opener.open(
        post_request,
        timeout=120
    ) as response:
        csv_bytes = response.read()
        content_type = response.headers.get(
            "Content-Type", ""
        )

    print("Válasz típusa:", content_type)
    print("Letöltött fájl mérete:", len(csv_bytes))

    # 4. A letöltött CSV ellenőrzése.
    csv_text = csv_bytes.decode("iso-8859-2")

    rows = list(
        csv.reader(StringIO(csv_text))
    )

    if len(rows) < 6:
        raise ValueError(
            "A letöltött fájl nem tartalmaz megfelelő CSV-adatokat."
        )

    if len(rows[1]) < 2 or rows[1][0].strip() != "ISIN kód":
        raise ValueError(
            "A letöltött fájl fejlécének formátuma nem megfelelő."
        )

    downloaded_isins = [
        value.strip()
        for value in rows[1][1:]
        if value.strip()
    ]

    if set(downloaded_isins) != set(isins):
        raise ValueError(
            "A letöltött alapok ISIN-listája nem egyezik."
        )

    if len(downloaded_isins) != 40:
        raise ValueError(
            "A letöltött CSV nem pontosan 40 alapot tartalmaz."
        )

    if len(set(downloaded_isins)) != 40:
        raise ValueError(
            "Ismétlődő ISIN található a CSV-ben."
        )

    # 5. Tesztfájl mentése.
    OUTPUT_FILE.write_bytes(csv_bytes)

    print()
    print("SIKERES BAMOSZ LETÖLTÉS")
    print("-----------------------")
    print(f"Alapok száma: {len(downloaded_isins)}")
    print(f"CSV sorainak száma: {len(rows)}")
    print(f"CSV mérete: {len(csv_bytes)} byte")
    print(f"Tesztfájl: {OUTPUT_FILE}")

    print()
    print("A meglévő funds.json változatlan maradt.")
    print("A meglévő bamosz.csv változatlan maradt.")


if __name__ == "__main__":
    main()
