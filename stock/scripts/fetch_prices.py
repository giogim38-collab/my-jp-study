import json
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


def fetch_yahoo(sym: str):
    hist = yf.Ticker(sym).history(period="5d", auto_adjust=False)
    if hist is None or hist.empty:
        return None
    d = hist.index[-1].strftime("%Y-%m-%d")
    c = round(float(hist["Close"].iloc[-1]), 2)
    return d, c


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
    valid = [r for r in rows[1:] if isinstance(r, list) and len(r) >= 5 and r[4] is not None]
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
        if price_str:
            d = datetime.now(KST).strftime("%Y-%m-%d")
            return d, round(float(price_str), 2)

    # 폴백: 일별 시세 페이지
    html_url = f"https://finance.naver.com/item/sise_day.naver?code={code}"
    html = requests.get(html_url, headers=HEADERS, timeout=15).text
    m = re.search(r'(\d{4}\.\d{2}\.\d{2}).*?<span[^>]*>([\d,]+)</span>', html, re.S)
    if m:
        d = m.group(1).replace(".", "-")
        c = round(float(m.group(2).replace(",", "")), 2)
        return d, c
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
    existing = json.loads(JSON_PATH.read_text(encoding="utf-8")) if JSON_PATH.exists() else []
    records = {(r["date"], r["symbol"]): r for r in existing}
    now = datetime.now(KST).isoformat(timespec="seconds")

    ok, fail = [], []
    for sym in SYMBOLS:
        got = fetch_one(sym)
        if got:
            d, c, src = got
            records[(d, sym)] = {
                "date": d,
                "symbol": sym,
                "close": c,
                "updated_at": now,
            }
            ok.append(f"{sym}={c}({src})")
        else:
            fail.append(sym)

    sorted_rows = sorted(records.values(), key=lambda r: (r["date"], r["symbol"]))
    JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
    JSON_PATH.write_text(json.dumps(sorted_rows, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"[DONE] updated_at={now} ok={len(ok)} fail={len(fail)}")
    if fail:
        print("[FAIL]", ", ".join(fail))


if __name__ == "__main__":
    main()
