import json
import math
import re
from datetime import datetime, timezone, timedelta
from pathlib import Path
import requests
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

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Referer": "https://finance.naver.com/",
}


def is_valid_close(val) -> bool:
    if val is None or isinstance(val, bool):
        return False
    try:
        num = float(val)
    except (TypeError, ValueError):
        return False
    return math.isfinite(num)


def load_existing_records(path: Path) -> dict:
    if not path.exists():
        return {}
    raw = path.read_text(encoding="utf-8")
    sanitized = re.sub(r":\s*(NaN|Infinity|-Infinity)\b", ": null", raw)
    try:
        existing = json.loads(sanitized)
    except Exception:
        return {}
    if not isinstance(existing, list):
        return {}
    records = {}
    for r in existing:
        if not isinstance(r, dict):
            continue
        d = r.get("date")
        sym = r.get("symbol")
        close = r.get("close")
        if d and sym and is_valid_close(close):
            records[(str(d), str(sym))] = {
                "date": str(d),
                "symbol": str(sym),
                "close": round(float(close), 2),
                "updated_at": str(r.get("updated_at") or ""),
            }
    return records


def fetch_yahoo(sym: str):
    hist = yf.Ticker(sym).history(period="5d", auto_adjust=False)
    if hist is None or hist.empty:
        return None
    series = hist["Close"].dropna()
    if series.empty:
        return None
    d = series.index[-1].strftime("%Y-%m-%d")
    c = float(series.iloc[-1])
    if not is_valid_close(c):
        return None
    return d, round(c, 2)


def fetch_naver_index(code: str):
    end = datetime.now(KST).strftime("%Y%m%d")
    start = (datetime.now(KST) - timedelta(days=10)).strftime("%Y%m%d")
    url = (
        f"https://api.finance.naver.com/siseJson.naver"
        f"?symbol={code}&requestType=1&startTime={start}&endTime={end}&timeframe=day"
    )
    res = requests.get(url, headers=HEADERS, timeout=15)
    res.raise_for_status()
    raw = res.text.replace("'", '"')
    rows = json.loads(raw)
    valid = [r for r in rows[1:] if isinstance(r, list) and len(r) >= 5 and is_valid_close(r[4])]
    if not valid:
        return None
    last = valid[-1]
    d_raw = str(last[0]).strip()
    d = f"{d_raw[:4]}-{d_raw[4:6]}-{d_raw[6:8]}"
    c = round(float(last[4]), 2)
    return d, c


def fetch_naver_stock(code: str):
    url = f"https://polling.finance.naver.com/api/realtime/domestic/stock/{code}"
    res = requests.get(url, headers=HEADERS, timeout=15)
    res.raise_for_status()
    data = res.json()
    datas = data.get("datas") or []
    if datas:
        item = datas[0]
        price_str = str(item.get("closePrice") or "").replace(",", "").strip()
        if is_valid_close(price_str):
            d = datetime.now(KST).strftime("%Y-%m-%d")
            return d, round(float(price_str), 2)

    html_url = f"https://finance.naver.com/item/sise_day.naver?code={code}"
    html = requests.get(html_url, headers=HEADERS, timeout=15).text
    m = re.search(r'(\d{4}\.\d{2}\.\d{2}).*?<span[^>]*>([\d,]+)</span>', html, re.S)
    if m:
        d = m.group(1).replace(".", "-")
        raw_c = m.group(2).replace(",", "")
        if is_valid_close(raw_c):
            return d, round(float(raw_c), 2)
    return None


def fetch_one(sym: str):
    try:
        res = fetch_yahoo(sym)
        if res:
            return (*res, "yahoo")
    except Exception as e:
        print(f"[YF-ERR] {sym}: {e}")

    try:
        if sym == "^KS11":
            res = fetch_naver_index("KOSPI")
        elif sym == "^KQ11":
            res = fetch_naver_index("KOSDAQ")
        else:
            code = sym.split(".")[0]
            res = fetch_naver_stock(code)
        if res:
            return (*res, "naver")
    except Exception as e:
        print(f"[NVR-ERR] {sym}: {e}")

    return None


def main():
    records = load_existing_records(JSON_PATH)
    had_existing = len(records) > 0
    now = datetime.now(KST).isoformat(timespec="seconds")

    ok, fail = [], []
    for sym in SYMBOLS:
        got = fetch_one(sym)
        if got:
            d, c, src = got
            if not is_valid_close(c):
                fail.append(sym)
                continue
            records[(d, sym)] = {
                "date": d,
                "symbol": sym,
                "close": round(float(c), 2),
                "updated_at": now,
            }
            ok.append(f"{sym}={c}({src})")
        else:
            fail.append(sym)

    if not ok and had_existing:
        print(f"[ABORT] 수집 성공 0건 — 기존 {JSON_PATH} 유지 (fail={len(fail)})")
        return

    sorted_rows = sorted(records.values(), key=lambda r: (r["date"], r["symbol"]))
    JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(sorted_rows, ensure_ascii=False, indent=2, allow_nan=False)
    JSON_PATH.write_text(payload, encoding="utf-8")

    print(f"[DONE] updated_at={now} ok={len(ok)} fail={len(fail)}")
    if fail:
        print("[FAIL]", ", ".join(fail))


if __name__ == "__main__":
    main()
