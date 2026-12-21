import csv
import json
import math
from datetime import date
from pathlib import Path


METADATA_FILE = Path("data/funds_445_split_preview.json")
HISTORY_DIR = Path("data/funds_445_preview/history")
REPORT_FILE = Path("data/funds_445_validation_report.csv")


def anniversary(d, years):
    try:
        return d.replace(year=d.year - years)
    except ValueError:
        return d.replace(year=d.year - years, day=28)


def calculate_return(history, years, annualized=False):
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

    ratio = latest_nav / start["nav"]

    if annualized:
        result = (
            math.pow(ratio, 365.25 / days) - 1
        ) * 100
    else:
        result = (ratio - 1) * 100

    return round(result, 6)


def main():
    with METADATA_FILE.open(
        "r", encoding="utf-8"
    ) as f:
        metadata = json.load(f)

    funds = metadata["funds"]

    errors = []
    report = []

    for fund in funds:
        isin = fund["isin"]
        history_file = HISTORY_DIR / f"{isin}.json"

        problems = []

        if not history_file.exists():
            problems.append("HIÁNYZÓ HISTORY FÁJL")
            history = []
        else:
            with history_file.open(
                "r", encoding="utf-8"
            ) as f:
                history_data = json.load(f)

            if history_data.get("isin") != isin:
                problems.append("ISIN ELTÉRÉS")

            history = history_data.get("history", [])

        if not history:
            problems.append("ÜRES ÁRFOLYAMTÖRTÉNET")

        parsed_history = []

        for item in history:
            try:
                current_date = date.fromisoformat(
                    item["date"]
                )
                nav = float(item["nav"])

                if not math.isfinite(nav) or nav <= 0:
                    problems.append("HIBÁS ÁRFOLYAM")
                    continue

                parsed_history.append({
                    "date": current_date,
                    "nav": nav
                })

            except (ValueError, KeyError, TypeError):
                problems.append("HIBÁS ADATSOR")

        if parsed_history:
            dates = [
                item["date"]
                for item in parsed_history
            ]

            if dates != sorted(dates):
                problems.append("HIBÁS DÁTUMSORREND")

            if len(dates) != len(set(dates)):
                problems.append("ISMÉTLŐDŐ DÁTUM")

            latest = parsed_history[-1]

            if latest["date"].isoformat() != fund["latestDate"]:
                problems.append("LEGFRISSEBB DÁTUM ELTÉR")

            if round(latest["nav"], 6) != round(
                float(fund["latestNav"]), 6
            ):
                problems.append("LEGFRISSEBB ÁRFOLYAM ELTÉR")

            calculated = {
                "oneYear": calculate_return(
                    parsed_history, 1
                ),
                "threeYearAnnualized": calculate_return(
                    parsed_history, 3, annualized=True
                ),
                "fiveYearAnnualized": calculate_return(
                    parsed_history, 5, annualized=True
                )
            }

            for key, value in calculated.items():
                stored = fund["returns"].get(key)

                if value is None:
                    if stored is not None:
                        problems.append(
                            f"{key} HOZAM VÁRATLAN ÉRTÉK"
                        )
                elif stored is None or abs(
                    value - float(stored)
                ) > 0.000001:
                    problems.append(
                        f"{key} HOZAM ELTÉR"
                    )

        status = "RENDBEN" if not problems else "HIBA"

        report.append({
            "isin": isin,
            "name": fund["name"],
            "status": status,
            "priceCount": len(parsed_history),
            "firstDate": (
                parsed_history[0]["date"].isoformat()
                if parsed_history else ""
            ),
            "latestDate": (
                parsed_history[-1]["date"].isoformat()
                if parsed_history else ""
            ),
            "problems": "; ".join(sorted(set(problems)))
        })

        if problems:
            errors.append((isin, problems))

    with REPORT_FILE.open(
        "w", encoding="utf-8-sig", newline=""
    ) as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "isin",
                "name",
                "status",
                "priceCount",
                "firstDate",
                "latestDate",
                "problems"
            ]
        )
        writer.writeheader()
        writer.writerows(report)

    print("--------------------------------")
    print("445 ALAP ADATMINŐSÉGI ELLENŐRZÉS")
    print("--------------------------------")
    print(f"Vizsgált alapok: {len(funds)}")
    print(f"Hibás alapok: {len(errors)}")
    print(f"Hibátlan alapok: {len(funds) - len(errors)}")
    print(f"Riport: {REPORT_FILE}")

    if errors:
        print("\nHIBÁK:")
        for isin, problems in errors:
            print(isin, " | ".join(sorted(set(problems))))
        raise SystemExit(1)

    print("\nMINDEN ELLENŐRZÉS SIKERES")


if __name__ == "__main__":
    main()
