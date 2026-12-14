
import csv
import json
from pathlib import Path

INPUT_FILE = Path("data/isin_lista.csv")

def main():
    if not INPUT_FILE.exists():
        raise FileNotFoundError(
            "Nem található a data/isin_lista.csv fájl."
        )

    with INPUT_FILE.open(
        "r", encoding="utf-8-sig", newline=""
    ) as f:
        reader = csv.DictReader(f)
        rows = list(reader)

    required_columns = {"isin", "name", "manager"}

    if not reader.fieldnames or not required_columns.issubset(
        set(reader.fieldnames)
    ):
        raise ValueError(
            "A CSV fejlécének isin,name,manager oszlopokat kell tartalmaznia."
        )

    isins = [row["isin"].strip() for row in rows]

    if any(not isin for isin in isins):
        raise ValueError("Üres ISIN található a listában.")

    if len(isins) != len(set(isins)):
        raise ValueError("Ismétlődő ISIN található a listában.")

    print("ISIN-LISTA ELLENŐRZÉSE")
    print("----------------------")
    print(f"Feldolgozott sorok: {len(rows)}")
    print(f"Egyedi ISIN-ek: {len(set(isins))}")

    print("\nAlapkezelők szerinti megoszlás:")

    managers = {}
    for row in rows:
        manager = row["manager"].strip()
        managers[manager] = managers.get(manager, 0) + 1

    for manager, count in sorted(managers.items()):
        print(f"{manager}: {count}")

    print("\nAz ISIN-lista szerkezeti ellenőrzése sikeres.")

if __name__ == "__main__":
    main()

