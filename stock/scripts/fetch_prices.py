import json
from datetime import datetime, timezone, timedelta
from pathlib import Path
import yfinance as yf

ROOT = Path(__file__).resolve().parents[1]
JSON_PATH = ROOT / "data" / "prices.json"
KST = timezone(timedelta(hours=9))

SYMBOLS = [
    "^KS11", "^KQ11",
    "000660.KS", "005380.KS", "005930.KS", "0120G0.KS",
    "0174B0.KS", "066570.KS", "069500.KS", "122630.KS",
    "287840.KQ", "402340.KS", "475150.KS", "476040.KQ",
]

def main():
    existing = json.loads(JSON_PATH.read_text(encoding="utf-8")) if JSON_PATH.exists() else []
    records = {(r["date"], r["symbol"]): r for r in existing}
    now = datetime.now(KST).isoformat(timespec="seconds")

    for sym in SYMBOLS:
        try:
            hist = yf.Ticker(sym).history(period="5d", auto_adjust=False)
            if hist is not None and not hist.empty:
                d = hist.index[-1].strftime("%Y-%m-%d")
                c = round(float(hist["Close"].iloc[-1]), 2)
                records[(d, sym)] = {"date": d, "symbol": sym, "close": c, "updated_at": now}
        except Exception as e:
            print(f"[SKIP] {sym}: {e}")

    sorted_rows = sorted(records.values(), key=lambda r: (r["date"], r["symbol"]))
    JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
    JSON_PATH.write_text(json.dumps(sorted_rows, ensure_ascii=False, indent=2), encoding="utf-8")

if __name__ == "__main__":
    main()
