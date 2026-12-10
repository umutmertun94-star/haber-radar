"""Haber kaynakları: Google News RSS (anahtar kelime keşfi) + site RSS'leri
+ CISA KEV listesi + (anahtar varsa) Brave News araması."""
from __future__ import annotations

import datetime as dt
import hashlib
import os
import re
import time
import urllib.parse

import feedparser
import requests

UA = "haber-radar/0.1"
# Google News, bot gibi görünen UA ve art arda gelen sorgularda sessizce boş yanıt verebiliyor
GN_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
         "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def make_item(title: str, url: str, category: str, source: str,
              published: str | None = None, site: str | None = None) -> dict | None:
    title = re.sub(r"<[^>]+>", "", title or "").strip()
    if not title or not url:
        return None
    return {
        "id": hashlib.sha1(_norm(title).encode()).hexdigest()[:16],
        "title": title,
        "url": url,
        "category": category,
        "source": source,
        "site": site,
        "published": published,   # ISO tarih (varsa)
    }


def _parse_feed(feed_url: str, category: str, source: str, limit: int,
                agent: str = UA, retries: int = 0) -> list[dict]:
    for deneme in range(retries + 1):
        feed = feedparser.parse(feed_url, agent=agent)
        status = getattr(feed, "status", None)
        if feed.entries or status in (200, 304):
            break
        # 429/503 vb. → feedparser hata vermeden boş döner; logla ve bekleyip tekrar dene
        print(f"  [{source}] boş yanıt (HTTP {status}), deneme {deneme + 1}/{retries + 1}")
        if deneme < retries:
            time.sleep(10 * (deneme + 1))
    items: list[dict] = []
    for e in feed.entries[:limit]:
        pub = None
        if getattr(e, "published_parsed", None):
            t = e.published_parsed
            pub = f"{t.tm_year:04d}-{t.tm_mon:02d}-{t.tm_mday:02d}"
        site = getattr(getattr(e, "source", None), "title", None)  # Google News kaynak sitesi
        it = make_item(getattr(e, "title", ""), getattr(e, "link", ""),
                       category, source, pub, site)
        if it:
            ozet = _ozet_ham(getattr(e, "summary", "") or getattr(e, "description", ""))
            if ozet:
                it["ozet_ham"] = ozet
            items.append(it)
    return items


OZET_HAM_MAX = 220


def _ozet_ham(html: str) -> str:
    """Feed özetini HTML'den arındırıp ilk 220 karakterini döndürür (filtreye bağlam).

    Google News özeti çoğu zaman başlığın kendisi ya da bir bağlantı listesi;
    o zaman boş döner, yalnızca başlık gider.
    """
    metin = re.sub(r"<[^>]+>", " ", html or "")
    metin = re.sub(r"&nbsp;|&#160;", " ", metin)
    metin = re.sub(r"&amp;", "&", metin)
    metin = re.sub(r"\s+", " ", metin).strip()
    if len(metin) < 40:
        return ""
    return metin[:OZET_HAM_MAX].rstrip()


def fetch_google_news(src: dict) -> list[dict]:
    """Anahtar kelime başına bir Google News RSS sorgusu.

    'Görmediğim siteleri de görsün' ihtiyacının cevabı: sorguya takılan
    haber, takip listesinde olmayan bir sitede çıksa da yakalanır.
    """
    items: list[dict] = []
    hl = src.get("lang", "tr")
    params = {"tr": "hl=tr&gl=TR&ceid=TR:tr", "en": "hl=en-US&gl=US&ceid=US:en"}[hl]
    for kw in src.get("keywords", []):
        q = urllib.parse.quote(kw["q"])
        when = kw.get("when", "7d")   # son 7 gün
        url = f"https://news.google.com/rss/search?q={q}+when:{when}&{params}"
        items += _parse_feed(url, kw.get("category", "genel-bt"),
                             src["id"], kw.get("limit", 15), agent=GN_UA, retries=2)
        time.sleep(1.5)   # 40+ sorguyu tek seferde ateşlemeyelim
    if _brave_enabled() and src.get("brave", True):
        items += fetch_brave_news(src)
    return items


# ------------------------------------------------------ Brave News (isteğe bağlı)
BRAVE_URL = "https://api.search.brave.com/res/v1/news/search"
BRAVE_PAUSE = 1.1            # ücretsiz katman 1 sorgu/sn


def _brave_enabled() -> bool:
    """ANTHROPIC_API_KEY deseninin aynısı: anahtar yoksa özellik sessizce kapalı."""
    return bool(os.environ.get("BRAVE_API_KEY"))


def fetch_brave_news(src: dict) -> list[dict]:
    """Keşif sorgularını Brave News aramasından da geçirir (son 7 gün).

    Google News'ün göstermediği siteleri yakalamak için ikinci bir keşif
    motoru. Gerçek makale adresi döner, yönlendirme bağlantısı yok.
    """
    headers = {"Accept": "application/json", "X-Subscription-Token": os.environ["BRAVE_API_KEY"],
               "User-Agent": UA}
    lang = src.get("lang", "tr")
    items: list[dict] = []
    for n, kw in enumerate(src.get("keywords", [])):
        if n:
            time.sleep(BRAVE_PAUSE)
        try:
            r = requests.get(BRAVE_URL, headers=headers, timeout=25, params={
                "q": kw["q"], "count": min(kw.get("limit", 15), 20), "freshness": "pw",
                "search_lang": lang, "country": "tr" if lang == "tr" else "us"})
            r.raise_for_status()
            sonuclar = r.json().get("results", [])
        except Exception as ex:
            print(f"  [{src['id']}/brave] {kw['q'][:40]}: {ex}")
            continue
        for x in sonuclar:
            pub = (x.get("page_age") or "")[:10] or None
            it = make_item(x.get("title", ""), x.get("url", ""), kw.get("category", "genel-bt"),
                           src["id"] + "-brave", pub, (x.get("meta_url") or {}).get("hostname"))
            if it:
                items.append(it)
    if items:
        print(f"  [{src['id']}/brave] {len(items)} sonuç")
    return items


def fetch_rss(src: dict) -> list[dict]:
    """Takip edilen sitelerin kendi RSS'leri."""
    return _parse_feed(src["url"], src["category"], src["id"], src.get("limit", 20))


# --------------------------------------------------- CISA KEV (aktif istismar)
KEV_URL = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"


def fetch_kev(src: dict) -> list[dict]:
    """CISA Known Exploited Vulnerabilities: son `days` günde eklenen kayıtlar.

    Haftada 5-20 kayıt; hangisinin bültene gireceğine filtre karar verir
    (kural 6: internetin temel altyapısını etkileyen açıklar).
    """
    days = int(src.get("days", 7))
    sinir = (dt.date.today() - dt.timedelta(days=days)).isoformat()
    try:
        r = requests.get(src.get("url") or KEV_URL, timeout=40, headers={"User-Agent": UA})
        r.raise_for_status()
        kayitlar = r.json().get("vulnerabilities", [])
    except Exception as ex:
        print(f"  [{src['id']}] KEV alınamadı: {ex}")
        return []
    items: list[dict] = []
    for v in kayitlar:
        if (v.get("dateAdded") or "") < sinir:
            continue
        cve = v.get("cveID", "")
        baslik = f"CISA KEV: {v.get('vendorProject', '')} {v.get('product', '')}, {v.get('vulnerabilityName', '')}"
        it = make_item(baslik, f"https://nvd.nist.gov/vuln/detail/{cve}", src.get("category", "siber-guvenlik"),
                       src["id"], v.get("dateAdded"), "CISA KEV")
        if it:
            it["ozet_ham"] = (v.get("shortDescription") or "")[:220]
            items.append(it)
    return items[: src.get("limit", 40)]


FETCHERS = {"google_news": fetch_google_news, "rss": fetch_rss, "kev": fetch_kev}
