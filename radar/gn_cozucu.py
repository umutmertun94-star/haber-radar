"""Google News RSS yönlendirme bağlantısını gerçek makale adresine çözer.

GN kayıtlarının URL'si news.google.com/rss/articles/... biçiminde şifreli bir
yönlendirmedir; tekilleştirmeyi zayıflatır ve bültene gerçek adres yazılamaz.
Yalnızca filtreyi geçen haberler için çağrılır ki istek sayısı düşük kalsın.
Çözülemezse eski adres kalır; hiçbir hata koşuyu durdurmaz.

Yöntem: makale sayfasındaki data-n-a-sg / data-n-a-ts imzasıyla Google'ın
batchexecute uç noktasına "garturlreq" isteği (googlenewsdecoder'ın yaklaşımı).
Eski biçim bağlantılar (base64 içinde düz URL) doğrudan çözülür.
"""
from __future__ import annotations

import base64
import json
import re
import time

import requests

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
BATCH_URL = "https://news.google.com/_/DotsSplashUi/data/batchexecute"
MAX_COZUM = 80          # koşu başına üst sınır
BEKLEME = 0.8           # istekler arası saniye


def _gid(url: str) -> str | None:
    m = re.search(r"news\.google\.com/(?:rss/)?articles/([^?/#]+)", url or "")
    return m.group(1) if m else None


def _eski_bicim(gid: str) -> str | None:
    """2024 öncesi bağlantılar: base64 içinde düz http(s) adresi."""
    try:
        ham = base64.urlsafe_b64decode(gid + "=" * (-len(gid) % 4))
    except Exception:
        return None
    m = re.search(rb"https?://[\x21-\x7e]+", ham)
    if not m:
        return None
    adres = m.group(0).decode("ascii", "ignore")
    return adres if "news.google" not in adres else None


def coz(url: str, timeout: int = 20) -> str | None:
    gid = _gid(url)
    if not gid:
        return None
    eski = _eski_bicim(gid)
    if eski:
        return eski
    try:
        sayfa = requests.get(f"https://news.google.com/rss/articles/{gid}",
                             headers={"User-Agent": UA}, timeout=timeout).text
        sg = re.search(r'data-n-a-sg="([^"]+)"', sayfa)
        ts = re.search(r'data-n-a-ts="([^"]+)"', sayfa)
        if not (sg and ts):
            return None
        ic = json.dumps(["garturlreq", [
            ["en-US", "US", ["FINANCE_TOP_INDICES", "WEB_TEST_1_0_0"], None, None, 1, 1, "US:en",
             None, 180, None, None, None, None, None, 0, None, None, [1608992183, 723341000]],
            "en-US", "US", 1, [2, 3, 4, 8], 1, 0, "655000234", 0, 0, None, 0],
            gid, int(ts.group(1)), sg.group(1)])
        yanit = requests.post(BATCH_URL, data={"f.req": json.dumps([[["Fbv4je", ic, None, "generic"]]])},
                              headers={"User-Agent": UA,
                                       "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8"},
                              timeout=timeout).text
        govde = yanit.split("\n\n", 1)[1] if yanit.startswith(")]}'") else yanit
        veri = json.loads(govde)
        adres = json.loads(veri[0][2])[1]
        return adres if isinstance(adres, str) and adres.startswith("http") else None
    except Exception:
        return None


def toplu_coz(items: list[dict]) -> int:
    """Filtreyi geçen GN kayıtlarının url'sini çözer; eskisini gn_url'de saklar."""
    n = 0
    for it in items:
        if n >= MAX_COZUM:
            break
        if "news.google.com" not in (it.get("url") or "") or it.get("gn_url"):
            continue
        gercek = coz(it["url"])
        n += 1
        if gercek:
            it["gn_url"] = it["url"]
            it["url"] = gercek
        time.sleep(BEKLEME)
    cozulen = sum(1 for it in items if it.get("gn_url"))
    if n:
        print(f"[gn] {n} bağlantı denendi, {cozulen} tanesi gerçek adrese çözüldü")
    return cozulen
