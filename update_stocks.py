import json
import os
import urllib.request
from datetime import datetime, timezone, timedelta

# 台灣時區 UTC+8
TW_TZ = timezone(timedelta(hours=8))
NOW = datetime.now(TW_TZ)
DATE_STR = NOW.strftime("%Y-%m-%d")
TIME_STR = NOW.strftime("%H:%M")

# 追蹤的候選股票清單 (上市用 tse_ / 上櫃用 otc_)
# 你可以在這裡隨時新增或刪減想要每天 13:10 掃描的代號
WATCH_CANDIDATES = [
    ("2330", "台積電", "上市", "半導體", ["晶圓代工", "先進製程", "CoWoS"]),
    ("2317", "鴻海", "上市", "AI 伺服器", ["GB200", "電動車", "蘋概股"]),
    ("2454", "聯發科", "上市", "半導體", ["IC設計龍頭", "邊緣AI"]),
    ("2345", "智邦", "上市", "AI 伺服器", ["800G交換器", "AI資料中心"]),
    ("3017", "奇鋐", "上市", "AI 伺服器", ["水冷散熱", "AI伺服器"]),
    ("3324", "雙鴻", "上櫃", "AI 伺服器", ["水冷散熱", "GB200供應鏈"]),
    ("2486", "一詮", "上市", "半導體", ["均熱片", "先進封裝", "AI散熱"]),
    ("4979", "華星光", "上櫃", "光通訊", ["CPO矽光子", "800G光收發"]),
    ("3363", "上詮", "上櫃", "光通訊", ["CPO矽光子", "光纖連接器"]),
    ("3450", "聯鈞", "上市", "光通訊", ["光通訊封裝", "AI資料中心"]),
    ("5439", "高技", "上櫃", "PCB", ["AI伺服器板", "高層數PCB"]),
    ("2383", "台光電", "上市", "PCB", ["銅箔基板CCL", "AI伺服器"]),
    ("3037", "欣興", "上市", "PCB", ["ABF載板", "CoWoS載板"]),
    ("2344", "華邦電", "上市", "半導體", ["利基型記憶體", "NOR Flash"]),
    ("3529", "力旺", "上櫃", "半導體", ["矽智財IP", "PQC後量子密碼"]),
    ("6139", "亞翔", "上市", "廠務工程", ["先進製程廠務", "無塵室工程"]),
    ("1519", "華城", "上市", "重電綠能", ["變壓器龍頭", "美國電網"]),
    ("6443", "元晶", "上市", "光電業", ["太陽能模組", "綠能電廠"]),
    ("2327", "國巨", "上市", "被動元件", ["高階被動元件", "車用電子"]),
    ("3034", "聯詠", "上市", "半導體", ["驅動IC", "高殖利率"]),
    ("4953", "緯致", "上櫃", "資安", ["資安防禦", "企業雲端"]),
    ("6690", "安碁資訊", "上櫃", "資安", ["SOC資安監控", "資安龍頭"]),
    ("2374", "佳能", "上市", "光電業", ["光學鏡頭", "AI機器視覺"]),
    ("3481", "群創", "上市", "光電業", ["面板", "FOPLP"]),
    ("3105", "穩懋", "上櫃", "半導體", ["PA功率放大器", "Wi-Fi 7"]),
    ("2465", "麗臺", "上市", "AI 伺服器", ["輝達顯卡", "AI工作站"]),
]

def fetch_twse_quotes(candidates):
    ex_chs = []
    for sym, name, market, sector, themes in candidates:
        prefix = "otc" if market == "上櫃" else "tse"
        ex_chs.append(f"{prefix}_{sym}.tw")
    ex_ch_str = "|".join(ex_chs)
    url = f"https://mis.twse.com.tw/stock/api/getStockInfo.jsp?ex_ch={ex_ch_str}&json=1&delay=0"
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    })
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data.get("msgArray", [])

def safe_float(val, default=0.0):
    try:
        if val is None or val in ("-", ""):
            return default
        return float(val)
    except Exception:
        return default

def build_stock_entry(item, meta):
    sym, name, market, sector, themes = meta
    prev_close = safe_float(item.get("y"))
    last_price = safe_float(item.get("z"))
    if last_price == 0:
        # 盤中若 z 尚未撮合，改用買一或賣一價
        b_list = [safe_float(x) for x in item.get("b", "").split("_") if x]
        last_price = b_list[0] if b_list and b_list[0] > 0 else prev_close
    if prev_close <= 0 or last_price <= 0:
        return None

    high_p = safe_float(item.get("h"), last_price)
    low_p = safe_float(item.get("l"), last_price)
    vol = int(safe_float(item.get("v"), 0))
    change_pct = round(((last_price - prev_close) / prev_close) * 100, 2)

    # 簡易策略分類邏輯 (可依個人習慣調整)
    if change_pct >= 3.5 and vol >= 1500:
        strategy = "overnight"
        alert_tag = "隔日沖警示"
        bonus = "尾盤強勢爆量 +7"
        adj = 7
    elif change_pct >= 2.0 and vol >= 3000:
        strategy = "daytrade"
        alert_tag = "當沖熱門"
        bonus = "盤中動能轉強 +5"
        adj = 5
    elif change_pct >= 0.5 and last_price >= (high_p + low_p) / 2:
        strategy = "shortterm"
        alert_tag = "不追漲停"
        bonus = "守穩均價偏多 +4"
        adj = 4
    elif change_pct < 0 and change_pct > -3.5:
        strategy = "rebound"
        alert_tag = "拉回測撐"
        bonus = "回測支撐觀察 +2"
        adj = 2
    else:
        strategy = "swing"
        alert_tag = ""
        bonus = "波段追蹤 +3"
        adj = 3

    # 自動計算 A/B 劇本參考點位
    dec = 1 if last_price >= 100 else 2
    entry_low = round(last_price * 0.992, dec)
    entry_high = round(last_price * 1.005, dec)
    stop_p = round(max(low_p, last_price * 0.97), dec)
    t1 = round(last_price * 1.03, dec)
    t2 = round(last_price * 1.055, dec)
    trig = round(min(high_p, last_price * 1.012), dec)
    chase = round(last_price * 1.035, dec)

    # 簡易模擬分數 (真實法人籌碼需另接 T86/三大法人 API，此處先以價量換算)
    chip_pts = round(min(38.0, 24.0 + min(vol / 1000, 12.0)), 1)
    tech_pts = round(min(29.0, 18.0 + max(0.0, change_pct) * 1.8), 1)
    theme_pts = 24.0 if sector in ("AI 伺服器", "光通訊", "半導體") else 21.0

    return {
        "date": DATE_STR,
        "symbol": sym,
        "name": item.get("n") or name,
        "market": market,
        "sector": sector,
        "themes": themes,
        "strategy": strategy,
        "alertTag": alert_tag,
        "price": round(last_price, dec),
        "changePct": change_pct,
        "chipPoints": chip_pts,
        "techPoints": tech_pts,
        "themePoints": theme_pts,
        "stratAdj": adj,
        "bonusTag": bonus,
        "badNews": False,
        "vol": vol,
        "volRatio": round(min(3.5, max(0.8, vol / 4000)), 2),
        "instTotal": 0, "margin": 0, "foreign": 0, "trust": 0, "dealer": 0,
        "support": stop_p, "resist": t2,
        "planA": {
            "title": "A 尾盤/回測進場",
            "entry": f"{entry_low}–{entry_high}",
            "stop": str(stop_p),
            "target": f"{t1}–{t2}"
        },
        "planB": {
            "title": "B 突破試單",
            "trigger": str(trig),
            "stop": "隔天開盤低點下方",
            "chaseMax": str(chase),
            "note": "衝高逾上限勿追，等回測"
        },
        "reason": f"{TIME_STR} 即時抓取：漲跌幅 {change_pct:+.2f}%、成交量 {vol:,} 張（高 {high_p} / 低 {low_p}）。",
        "fund": {
            "cap": f"{market} · {sector}",
            "revYoY": "詳見 Goodinfo", "cumRevYoY": "—", "gm": "—", "opm": "—",
            "eps4q": "—", "pe": "—", "pos": "即時更新",
            "summary": f"{name}（{sym}），族群：{sector}，題材：{'、'.join(themes)}。"
        }
    }

def main():
    meta_map = {c[0]: c for c in WATCH_CANDIDATES}
    msg_array = fetch_twse_quotes(WATCH_CANDIDATES)
    stocks = []
    for item in msg_array:
        sym = item.get("c")
        if sym in meta_map:
            entry = build_stock_entry(item, meta_map[sym])
            if entry:
                stocks.append(entry)

    # 依漲跌幅由高到低排序
    stocks.sort(key=lambda x: x["changePct"], reverse=True)

    payload = {
        "updatedAt": NOW.strftime("%Y-%m-%d %H:%M:%S"),
        "dateBadge": f"{NOW.strftime('%m/%d')} {TIME_STR} 自動更新",
        "source": "TWSE 即時資訊 API",
        "stocks": stocks
    }

    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    print(f"Updated data.json with {len(stocks)} stocks at {payload['updatedAt']}")

if __name__ == "__main__":
    main()
