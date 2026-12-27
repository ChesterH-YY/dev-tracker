"""抓財政部關務署「每旬報關匯率」（政府開放資料 https://data.gov.tw/dataset/6708），存成 data/fx-customs.json 給成本表使用。
只有內容或狀態改變時才寫檔；抓取失敗時保留上一次成功的匯率。"""
import json, pathlib, re, socket, time, urllib.request
from datetime import datetime, timedelta, timezone

URL = "https://portal.sw.nat.gov.tw/APGQ/GC331!downLoad?formBean.downLoadFile=CURRENT_JSON"
OUT = pathlib.Path("data/fx-customs.json")

# GitHub 的主機沒有 IPv6，只用 IPv4 連線
_gai = socket.getaddrinfo
socket.getaddrinfo = lambda host, port, family=0, *a, **k: _gai(host, port, socket.AF_INET, *a, **k)


def iso(v):
    """20261221 / 1151221 / 2026-12-21 -> 2026-12-21"""
    d = re.sub(r"\D", "", str(v or ""))
    if len(d) == 7:
        d = str(int(d[:3]) + 1911) + d[3:]
    return f"{d[:4]}-{d[4:6]}-{d[6:]}" if len(d) == 8 else ""


def find(o, test):
    if isinstance(o, dict):
        if test(o):
            return o
        o = list(o.values())
    if isinstance(o, list):
        for x in o:
            r = find(x, test)
            if r:
                return r
    return None


def fetch():
    err = None
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(URL, headers={"User-Agent": "dev-tracker-fx/1.0"}), timeout=40) as r:
                return r.read().decode("utf-8-sig", "replace")
        except Exception as e:
            err = RuntimeError(f"{type(e).__name__}: {getattr(e, 'reason', e)!r}")
            time.sleep(8 * (i + 1))
    raise err


old = json.loads(OUT.read_text("utf-8")) if OUT.exists() else {}
stamp = old.pop("updatedAt", None)
new = dict(old)
try:
    raw = fetch()
    try:
        data = json.loads(raw)
        usd = find(data, lambda o: str(o.get("code", "")).strip().upper() == "USD")
        span = find(data, lambda o: "start" in o and "end" in o) or {}
        buy, sell = float(usd["buyValue"]), float(usd["sellValue"])
        start, end = iso(span.get("start")), iso(span.get("end"))
        assert 15 < buy <= sell < 60, f"USD out of range: {buy}/{sell}"
        assert start and end and start <= end, f"period not recognised: {span.get('start')}..{span.get('end')}"
        new = {"source": "財政部關務署 每旬報關匯率", "url": URL, "currency": "USD", "start": start, "end": end, "buy": buy, "sell": sell, "status": "ok"}
    except Exception as e:
        raise RuntimeError(f"unexpected content ({e!r}): {raw[:300]!r}")
except Exception as e:
    new["status"] = "error: " + str(e)[:500]
if new != old:
    new["updatedAt"] = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M")
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(new, ensure_ascii=False, indent=1) + "\n", "utf-8")
print(json.dumps(new, ensure_ascii=False))
