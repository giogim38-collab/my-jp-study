import csv
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path
import yfinance as yf

ROOT = Path(__file__).resolve().parents[1]
WATCHLIST_PATH = ROOT / "config" / "watchlist.json"
JSON_PATH = ROOT / "data" / "prices.json"
CSV_PATH = ROOT / "data" / "prices.csv"
KST = timezone(timedelta(hours=9))


def load_existing() -> dict[tuple[str, str], dict]:
    if not JSON_PATH.exists():
        return {}
    rows = json.loads(JSON_PATH.read_text(encoding="utf-8"))
    return {(r["date"], r["symbol"]): r for r in rows}


def main() -> None:
    watchlist = json.loads(WATCHLIST_PATH.read_text(encoding="utf-8"))
    records = load_existing()
    now_kst = datetime.now(KST).isoformat(timespec="seconds")

    for item in watchlist.get("kr", []):
        symbol = item["symbol"]
        if "REPLACE_CODE" in symbol:
            continue

        try:
            hist = yf.Ticker(symbol).history(period="5d", auto_adjust=False)
            if hist is None or hist.empty:
                continue
            trade_date = hist.index[-1].strftime("%Y-%m-%d")
            close_price = round(float(hist["Close"].iloc[-1]), 2)

            records[(trade_date, symbol)] = {
                "date": trade_date,
                "name": item["name"],
                "symbol": symbol,
                "close": close_price,
                "updated_at": now_kst,
            }
        except Exception as e:
            print(f"[SKIP] {item['name']} ({symbol}): {e}")

    sorted_rows = sorted(records.values(), key=lambda r: (r["date"], r["symbol"]))
    JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
    JSON_PATH.write_text(json.dumps(sorted_rows, ensure_ascii=False, indent=2), encoding="utf-8")

    with CSV_PATH.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=["date", "name", "symbol", "close", "updated_at"])
        writer.writeheader()
        writer.writerows(sorted_rows)


if __name__ == "__main__":
    main()
