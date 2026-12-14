#!/usr/bin/env python3
"""從證交所抓資料並整理成 data.js（window.DATA = {...}）。

- 只用標準函式庫，Python 3.8+ 即可。
- 所有內容都是原始回應，不做任何數值轉換或補值；抓不到的欄位為 null。
- 原始回應另存在 raw/ 資料夾，方便對照檢查。

用法：  python fetch_twse.py
若遇到 SSL 憑證錯誤（openapi.twse.com.tw 偶有此問題）：python fetch_twse.py --insecure
"""
import json
import ssl
import sys
import time
import urllib.request
from datetime import date
from pathlib import Path

OPENAPI = {
    "STOCK_DAY_ALL": "https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL",
    "MI_INDEX": "https://openapi.twse.com.tw/v1/exchangeReport/MI_INDEX",
    "BWIBBU_ALL": "https://openapi.twse.com.tw/v1/exchangeReport/BWIBBU_ALL",
    "t187ap04_L": "https://openapi.twse.com.tw/v1/opendata/t187ap04_L",
}
STOCK_DAY_URL = (
    "https://www.twse.com.tw/exchangeReport/STOCK_DAY"
    "?response=json&date={ym}01&stockNo={code}"
)
STOCKS = ["2330", "0050", "2317"]
SLEEP_SECONDS = 3

RAW = Path("raw")
RAW.mkdir(exist_ok=True)

ctx = ssl.create_default_context()
if "--insecure" in sys.argv:
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE


def fetch_json(url, retries=2):
    """回傳 (解析後 JSON 或 None, 原始文字或 None)。"""
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(
                url, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"}
            )
            with urllib.request.urlopen(req, timeout=30, context=ctx) as r:
                text = r.read().decode("utf-8")
            return json.loads(text), text
        except Exception as e:
            print(f"  失敗({attempt + 1}/{retries + 1}): {e}")
            time.sleep(SLEEP_SECONDS)
    return None, None


def last_12_months():
    """最近 12 個月（含本月），由舊到新，格式 YYYYMM。"""
    t = date.today()
    y, m = t.year, t.month
    out = []
    for _ in range(12):
        out.append(f"{y}{m:02d}")
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    return out[::-1]


def main():
    data = {"fetched_at": date.today().isoformat(), "openapi": {}, "stock_day": {}}

    # 1) OpenAPI 四份資料
    for name, url in OPENAPI.items():
        print(f"抓取 {name} ...")
        obj, text = fetch_json(url)
        if text is not None:
            (RAW / f"{name}.json").write_text(text, encoding="utf-8")
        data["openapi"][name] = obj  # 失敗則為 None -> null
        time.sleep(SLEEP_SECONDS)

    # 2) STOCK_DAY：每檔每月一次，間隔 3 秒
    months = last_12_months()
    for code in STOCKS:
        data["stock_day"][code] = {}
        for ym in months:
            print(f"抓取 STOCK_DAY {code} {ym} ...")
            obj, text = fetch_json(STOCK_DAY_URL.format(ym=ym, code=code))
            if text is not None:
                (RAW / f"STOCK_DAY_{code}_{ym}.json").write_text(text, encoding="utf-8")
            # 只接受 stat == "OK"，否則留空
            if obj is not None and obj.get("stat") == "OK":
                data["stock_day"][code][ym] = {
                    "fields": obj.get("fields"),
                    "data": obj.get("data"),
                }
            else:
                data["stock_day"][code][ym] = None
            time.sleep(SLEEP_SECONDS)

    # 3) 輸出 data.js
    js = "window.DATA = " + json.dumps(data, ensure_ascii=False, indent=1) + ";\n"
    Path("data.js").write_text(js, encoding="utf-8")

    missing = [
        f"{c} {ym}"
        for c, d in data["stock_day"].items()
        for ym, v in d.items()
        if v is None
    ]
    print("完成：data.js")
    if missing:
        print("以下月份沒抓到（已留空 null）：", ", ".join(missing))
    for k, v in data["openapi"].items():
        if v is None:
            print(f"{k} 沒抓到（已留空 null）")


if __name__ == "__main__":
    main()
