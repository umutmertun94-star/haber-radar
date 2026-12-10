"""Depolama + Anthropic API filtre katmanı + bülten + e-posta."""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import smtplib
from email.mime.text import MIMEText
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
DATA_FILE = ROOT / "data" / "items.json"
OUT_DIR = ROOT / "output"
ELENEN_FILE = ROOT / "data" / "elenenler.json"
KOSU_FILE = ROOT / "data" / "kosu-ozeti.json"

# USD / 1M token (girdi, çıktı); model adının başına göre eşleşir
FIYAT = {
    "claude-haiku-4-5": (1.0, 5.0),
    "claude-sonnet-4-5": (3.0, 15.0),
    "claude-opus-4": (15.0, 75.0),
    "claude-haiku": (1.0, 5.0),
    "claude-sonnet": (3.0, 15.0),
    "claude-fable": (3.0, 15.0),
}
LLM_STATS = {"cagri": 0, "girdi_token": 0, "cikti_token": 0, "model": None}


def llm_maliyet() -> float:
    """Bu koşunun yaklaşık LLM maliyeti (USD)."""
    model = LLM_STATS.get("model") or ""
    gi, ci = next((v for k, v in FIYAT.items() if model.startswith(k)), (3.0, 15.0))
    return round(LLM_STATS["girdi_token"] / 1e6 * gi + LLM_STATS["cikti_token"] / 1e6 * ci, 4)

CATEGORY_LABELS = {
    "yapay-zeka": "Yapay Zeka",
    "siber-guvenlik": "Siber Güvenlik",
    "kuantum": "Kuantum",
    "veri-merkezi": "Veri Merkezi",
    "ai-governance": "AI Governance",
    "merkez-bankaciligi": "Merkez Bankacılığı / Ödeme Sistemleri",
    "is-surekliligi": "İş Sürekliliği",
    "turkiye": "Türkiye",
    "genel-bt": "Genel BT",
    "gundem": "Teknoloji Gündemi",
}

# sources.yaml `kurallar:` bloğundan okunur (run.py doldurur); yoksa bu varsayılanlar
KURALLAR: dict = {
    "yanki_esik": 4,
    "gundem_kategoriler": ["yapay-zeka", "siber-guvenlik", "kuantum", "genel-bt", "gundem"],
}

# ------------------------------------------------------------------ depo
def load() -> dict[str, dict]:
    if DATA_FILE.exists():
        return {i["id"]: i for i in json.loads(DATA_FILE.read_text(encoding="utf-8"))}
    return {}


def save(items: dict[str, dict], keep_days: int = 45) -> None:
    cutoff = (dt.date.today() - dt.timedelta(days=keep_days)).isoformat()
    kept = [{k: v for k, v in i.items() if not k.startswith("_")}
            for i in items.values() if (i.get("first_seen") or "9999") >= cutoff]
    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    DATA_FILE.write_text(json.dumps(
        sorted(kept, key=lambda x: x.get("first_seen") or "", reverse=True),
        ensure_ascii=False, indent=1), encoding="utf-8")


def _anahtar(it: dict) -> str:
    """Kaynak ekinden arındırılmış, karşılaştırmaya uygun başlık.

    Google News başlıkları " - Site Adı" ile biter. Aynı haber hem sitenin
    kendi RSS'inden hem Google News'ten gelince bu ek yüzünden farklı
    görünüyordu (ör. IDEMIA/KT haberi üç kez girdi).
    """
    t = it.get("title") or ""
    site = it.get("site") or ""
    if site and t.endswith(" - " + site):
        t = t[: -len(site) - 3]
    elif " - " in t and it.get("source", "").startswith("gnews"):
        t = t.rsplit(" - ", 1)[0]
    return re.sub(r"[^\w]+", " ", t.lower()).strip()


def _site(it: dict) -> str:
    return (it.get("site") or it.get("source") or "").strip()


def yanki_ekle(kalan: dict, kopya: dict | str) -> None:
    """Aynı haberi yazan bir başka site görüldü: kalan kaydın yankı kümesine ekle."""
    site = kopya if isinstance(kopya, str) else _site(kopya)
    kume = kalan.setdefault("yanki_siteler", [])
    if not kume and _site(kalan):
        kume.append(_site(kalan))
    if site and site not in kume:
        kume.append(site)
    kalan["yanki"] = len(kume)


def merge(existing: dict[str, dict], fetched: list[dict]) -> list[dict]:
    """Yeni haberleri depoya ekler; aynı başlık ikinci kez gelirse atılır ama
    hangi sitede de çıktığı bilgisi kalan kaydın yankı skoruna işlenir."""
    today = dt.date.today().isoformat()
    gorulen = {_anahtar(i): i["id"] for i in existing.values()}
    new = []
    for it in fetched:
        if it["id"] in existing:
            yanki_ekle(existing[it["id"]], it)
            continue
        k = _anahtar(it)
        if k and k in gorulen:
            if gorulen[k] in existing:
                yanki_ekle(existing[gorulen[k]], it)
            continue
        gorulen[k] = it["id"]
        it["first_seen"] = today
        yanki_ekle(it, it)          # kendi sitesi 1 sayılır
        existing[it["id"]] = it
        new.append(it)
    return new


def yanki_kurali(it: dict) -> None:
    """Yankı eşiğini aşan gündem haberi: buyuk_gelisme=True, puan en az 8."""
    it["yanki"] = len(it.get("yanki_siteler") or [])
    esik = int(KURALLAR.get("yanki_esik", 4))
    katlar = KURALLAR.get("gundem_kategoriler") or []
    if it.get("category") in katlar and it["yanki"] >= esik:
        it["buyuk_gelisme"] = True
        if (it.get("relevance") or 0) < 8:
            it["relevance"] = 8
    else:
        it["buyuk_gelisme"] = False


def yanki_guncelle(existing: dict[str, dict]) -> int:
    """Koşu sonunda tüm depoya kuralı uygular; büyük gelişme sayısını döndürür."""
    for it in existing.values():
        yanki_kurali(it)
    return sum(1 for it in existing.values() if it.get("buyuk_gelisme"))


# --------------------------------------------------------------- tanılama
def _json_oku(path: Path) -> list:
    try:
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    except ValueError:
        return []


def elenenler_kaydet(elenen: list[dict], keep_days: int = 21) -> int:
    """Eşiği geçemeyen / kopya sayılan haberleri data/elenenler.json'a ekler.

    Kaçak analizi için: bir haber bültende yoksa kaynaktan mı gelmedi, filtre
    mi eledi, kopya mı sayıldı buradan anlaşılır. keep_days'ten eskisi düşer.
    """
    cutoff = (dt.date.today() - dt.timedelta(days=keep_days)).isoformat()
    mevcut = {e["id"]: e for e in _json_oku(ELENEN_FILE) if (e.get("first_seen") or "9999") >= cutoff}
    for it in elenen:
        mevcut[it["id"]] = {
            "id": it["id"], "title": it["title"], "url": it["url"],
            "site": it.get("site"), "source": it.get("source"), "category": it.get("category"),
            "relevance": it.get("relevance"), "dup_of_baslik": it.get("_dup_of_baslik"),
            "first_seen": it.get("first_seen"), "neden": it.get("_neden") or "esik",
        }
    ELENEN_FILE.write_text(json.dumps(
        sorted(mevcut.values(), key=lambda x: x.get("first_seen") or "", reverse=True),
        ensure_ascii=False, indent=1), encoding="utf-8")
    return len(mevcut)


def kosu_ozeti_kaydet(kaynaklar: dict[str, dict], elenen: int, keep: int = 30) -> dict:
    """Koşu başına kaynak sayaçları + LLM çağrı/token/maliyet; son keep koşu tutulur."""
    toplam = {k: sum(v.get(k, 0) for v in kaynaklar.values()) for k in ("taranan", "yeni", "gecen")}
    toplam["elenen"] = elenen
    kayit = {
        "tarih": dt.datetime.now().strftime("%Y-%m-%dT%H:%M"),
        "toplam": toplam,
        "llm": {**LLM_STATS, "maliyet_usd": llm_maliyet()},
        "kaynaklar": kaynaklar,
    }
    kosu = (_json_oku(KOSU_FILE) + [kayit])[-keep:]
    KOSU_FILE.write_text(json.dumps(kosu, ensure_ascii=False, indent=1), encoding="utf-8")
    return kayit

# ------------------------------------------------- Anthropic API: filtre
API_URL = "https://api.anthropic.com/v1/messages"
DEFAULT_MODEL = "claude-haiku-4-5-20251001"
BATCH = 20          # özet metni eklendi, istek boyu büyümesin
THRESHOLD = 6

PROMPT_BASE = """Bir merkez bankasının Yenilikçi Teknolojiler birimi için haftalık haber taraması yapıyorsun.
Editörün seçim çizgisi (gerçek seçim geçmişinden çıkarılmıştır):

1. ÖZNE HİYERARŞİSİ belirleyicidir: haberin öznesi bir merkez bankası, finansal
   düzenleyici veya uluslararası kuruluşsa (BIS, IMF, ECB, Fed, BoE, MAS, RBI,
   FSB, EBA/ESMA, G7...) puan yüksektir.
2. centralbanking.com kaynaklı yapay zeka içeriği HER ZAMAN 8+ puan alır — editör
   bu kaynaktan AI içeriği kaçırmak istemiyor.
3. Türkiye teknoloji/kamu haberleri (yerli AI, TÜBİTAK, SSB, kuantum, siber
   düzenleme) yüksek puan alır.
4. Düzenleme/yönetişim haberleri (AI Act, çerçeveler, denetim, yasalar) yüksek puan alır.
5. Büyük teknoloji şirketi haberleri YALNIZCA kurumsal/finansal/güvenlik sonucu
   varsa girer (model güvenliği, düzenleyici etki, finans sektörü bağlantısı,
   büyük yapısal kırılma). Ürün lansmanı, tüketici özelliği, uygulama güncellemesi,
   şirket magazini DÜŞÜK puan alır.
   İSTİSNA: kurumların kendi altyapısında çalıştırabileceği modeller (açık
   ağırlıklı, kurum içi kurulabilen) ve doğrudan finans sektörüne yönelik ürün
   ya da araç duyuruları 7+ puan alır. Yapay zekâ şirketlerinin lobi, halka arz,
   yatırım turu, yönetici açıklaması ve kurum içi politika haberleri düşük kalır.
6. Siber güvenlik: finansal sisteme/kurumlara dokunan olay ve politikalar yüksek.
   İSTİSNA: internetin temel altyapısını etkileyen KRİTİK açıklar (PHP, OpenSSL,
   Apache, nginx, Linux çekirdeği, yaygın VPN/güvenlik duvarı ürünleri gibi)
   aktif istismar, acil yama, CISA/NSA/ulusal CERT uyarısı ya da kitlesel etki
   varsa 8+ puan alır. Bunlar her kurumun BT ekibini doğrudan ilgilendirir.
   Rutin CVE duyuruları, tek ürünlü sıradan yamalar ve tüketici güvenliği düşük.
7. Kuantum: politika, finans sektörü etkisi ve PQC yüksek; salt donanım/akademik
   ilerleme orta.
8. Veri merkezi: yatırım/enerji magazini düşük. Politika ve düzenleme boyutu
   varsa orta. İSTİSNA: bir merkez bankasının ya da finansal düzenleyicinin kendi
   veri merkezi, bulut ya da yapay zekâ altyapısı kararı 8+ puan alır.
9. Teknoloji dünyasının gündemini belirleyen büyük olaylar (küresel çaplı kesinti,
   büyük bulut/CDN arızası, kritik altyapı açığı, sektörü etkileyen büyük ihlal)
   finansla doğrudan bağlantısı olmasa da 8+ puan alır.
10. Bir merkez bankasının kendi içinde yapay zekâ kullanımı (iç platform, personel
    kullanımı, analiz ve denetim araçları) ve başkan ya da başkan yardımcısı
    düzeyindeki yapay zekâ, siber risk, kuantum konuşmaları 8+ puan alır. Konuşmanın
    resmî metni ve onu aktaran haber aynı olaydır, biri kopya sayılır.
11. Finans kuruluşlarına, ödeme altyapılarına ya da kamu kurumlarına yönelik yapay
    zekâ destekli saldırılar ve düzenleyicinin sektörü alarma geçirmesi 8+ puan alır.
12. Kuantuma dayanıklı şifrelemeye geçiş: düzenleyici ya da merkez bankası takvimi,
    ulusal güvenlik kurumu tavsiyesi, tarayıcı ve sertifika kararları 8+ puan alır.
13. Türkiye: yerli yapay zekâ modeli ve kamu yapay zekâ projeleri (TÜBİTAK vb.),
    SPK, BDDK, KVKK, TCMB, Siber Güvenlik Başkanlığı ve Resmî Gazete kaynaklı
    yapay zekâ, siber ve bilişim düzenlemeleri 8+ puan alır.
14. Yalnızca ödeme ürünü ya da ödeme sistemi işleyişi haberleri (anlık ödeme
    sistemi kuralları, sınır ötesi ödeme, kart ve cüzdan özellikleri) ve dijital
    merkez bankası parası haberleri en fazla 4 puan alır. Kesinti, siber olay ya da
    yapay zekâ boyutu varsa bu sınır uygulanmaz.
15. Sponsorlu içerik, ürün tanıtımı niteliğindeki danışmanlık yazıları ve
    liste/derleme haberleri en fazla 4 puan alır.

{ORNEKLER}
Aşağıdaki başlıkları değerlendir. Başlığın ardında "—" ile kaynağın kendi özeti
varsa onu da dikkate al (Google News kayıtlarında çoğu zaman yoktur).
- relevance: 0-10 (yukarıdaki çizgiye göre)
- dup_of: bu başlık AYNI OLAYI anlatan başka bir başlığın kopyasıysa onun numarası,
  değilse null. İki durumu da kontrol et:
  (a) aşağıdaki listede daha önceki bir başlık → o başlığın numarası (ör. 3)
  (b) "BU HAFTA ZATEN BÜLTENDE" listesindeki bir başlık → "E" + numara (ör. "E12")
  Aynı olayın farklı sitelerde, farklı dillerde ya da farklı günlerde çıkan
  haberleri kopyadır. Aynı konudaki FARKLI gelişmeler kopya değildir; farklı
  kurum ya da farklı ülke söz konusuysa kopya değildir. Emin değilsen null.

Başlığın yanındaki [yankı N] aynı haberi N farklı sitenin yazdığını gösterir;
yüksek yankı teknoloji gündemini belirleyen bir gelişmenin işaretidir.
- neden: relevance 8 ve üstü için tek satırlık gerekçe (en fazla 12 kelime), yoksa null.
- ozne: haberin öznesi — "merkez-bankasi" | "uluslararasi-kurulus" (BIS, IMF, FSB,
  G7, OECD...) | "duzenleyici" (FCA, SPK, EBA, NYDFS, CISA, NSA...) | "kamu" (bakanlık,
  TÜBİTAK, parlamento...) | "sirket" | "diger"
- ulke: öznenin ülkesi, ISO 3166 iki harf (TR, GB, US...); AB kurumları için "EU",
  uluslararası kuruluşsa "INT", belirsizse null
- bolum: "yz" (yapay zekâ haberi) | "bt" (yapay zekâ dışı merkez bankası, siber,
  kuantum, bilişim haberi) | "radar" (şirket ve ürün haberi)

SADECE şu JSON ile yanıt ver:
{{"results": [{{"i": 0, "relevance": 8, "dup_of": null, "neden": "...",
               "ozne": "merkez-bankasi", "ulke": "GB", "bolum": "yz"}}, ...]}}

Başlıklar:
"""

ORNEK_DOSYA = ROOT / "data" / "ornek-secimler.md"


def _prompt() -> str:
    ornek = ""
    if ORNEK_DOSYA.exists():
        ornek = ("GERÇEK ÖRNEKLER (editörün geçmiş kararları):\n"
                 + ORNEK_DOSYA.read_text(encoding="utf-8") + "\n")
    return PROMPT_BASE.format(ORNEKLER=ornek)


BAGLAM_MAX = 150   # filtreye bağlam olarak verilecek en fazla önceki başlık


def _dup_baslik(d, batch: list[dict], baglam: list[dict]) -> str | None:
    """dup_of değerini (3 ya da "E12") kopyası olduğu başlığa çevirir."""
    k = _dup_kayit(d, batch, baglam)
    return k["title"] if k else None


def _dup_kayit(d, batch: list[dict], baglam: list[dict]) -> dict | None:
    """dup_of değerinin işaret ettiği kaydı (parti içi ya da bağlamdaki) döndürür."""
    try:
        if isinstance(d, str) and d.upper().startswith("E"):
            return baglam[-BAGLAM_MAX:][int(d[1:])]
        return batch[int(d)]
    except (ValueError, IndexError, TypeError):
        return None


OZNELER = {"merkez-bankasi", "uluslararasi-kurulus", "duzenleyici", "kamu", "sirket", "diger"}
BOLUMLER = {"yz", "bt", "radar"}


# kopya kararı için başlık benzerliği koruması
_DURAK = {
    "the", "and", "for", "with", "from", "that", "this", "after", "over", "into", "says", "said",
    "will", "could", "would", "should", "about", "amid", "than", "more", "news", "report", "reports",
    "bank", "banks", "central", "merkez", "bankası", "bankasi", "yapay", "zeka", "zekâ", "artificial",
    "intelligence", "için", "icin", "olan", "olarak", "yeni", "sonra", "karşı", "karsi", "üzerine",
    "hakkında", "hakkinda", "ile", "veya", "ancak", "ama", "gibi", "daha", "kadar", "bir",
}


def _anlamli(baslik: str) -> set[str]:
    """Başlığın ayırt edici sözcükleri: ≥4 harf, durak dışı, küçük harf; sayılar da sayılır."""
    import unicodedata
    t = unicodedata.normalize("NFKD", (baslik or "").lower())
    t = "".join(c for c in t if not unicodedata.combining(c)).replace("ı", "i")
    toks = set(re.findall(r"[a-z0-9]+", t))
    return {w for w in toks if (len(w) >= 4 or w.isdigit()) and w not in _DURAK}


def kopya_makul(a: dict | None, b: dict | None) -> bool:
    """Model 'kopya' dediğinde iki başlığın en az bir ayırt edici ortak sözcüğü
    olmalı; yoksa karar yok sayılır ve haber normal puanıyla değerlendirilir.

    Neden: ilk koşuda de Cos / Kazakistan / FSB / Georgieva haberleri alakasız
    haberlerin kopyası sayılıp silindi. Bedel: farklı dildeki gerçek kopya
    bazen iki satır olur; bu, haberi tamamen kaybetmekten ucuz.
    """
    if not a or not b or a is b:
        return False
    return bool(_anlamli(a.get("title", "")) & _anlamli(b.get("title", "")))


def _satir(j: int, it: dict) -> str:
    satir = f'{j}. [{it["category"]}] {it["title"]} ({_site(it) or it["source"]})'
    if (it.get("yanki") or 0) >= 2:
        satir += f' [yankı {it["yanki"]}]'
    if it.get("ozet_ham"):
        satir += f' — {it["ozet_ham"]}'
    return satir


def _etiketle(it: dict, s: dict) -> None:
    """Filtrenin döndürdüğü özne/ülke/bölüm alanlarını doğrulayıp kayda yazar."""
    ozne = s.get("ozne")
    it["ozne"] = ozne if ozne in OZNELER else "diger"
    ulke = s.get("ulke")
    it["ulke"] = ulke.upper() if isinstance(ulke, str) and 2 <= len(ulke) <= 3 else None
    bolum = s.get("bolum")
    it["bolum"] = bolum if bolum in BOLUMLER else ("radar" if it["ozne"] == "sirket" else "bt")


def llm_filter(items: list[dict], onceki: list[dict] | None = None) -> list[dict]:
    """ANTHROPIC_API_KEY tanımlıysa puanla + mükerrer ele; yoksa hepsi geçer.

    onceki: bu hafta daha önce bültene girmiş haber kayıtları. Her partiye
    bağlam olarak verilir, önceki partilerde geçenler de listeye eklenir.
    Böylece kopyalar parti ve koşu sınırını aşınca da yakalanır; kopyanın
    sitesi kalan haberin yankı skoruna işlenir.
    """
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key or not items:
        for it in items:
            yanki_kurali(it)
        return items
    model = os.environ.get("ANTHROPIC_MODEL") or DEFAULT_MODEL
    baglam: list[dict] = list(onceki or [])
    kept: list[dict] = []
    for i in range(0, len(items), BATCH):
        batch = items[i:i + BATCH]
        listing = "\n".join(_satir(j, it) for j, it in enumerate(batch))
        if baglam:
            son = baglam[-BAGLAM_MAX:]
            listing += ("\n\nBU HAFTA ZATEN BÜLTENDE (puanlama, sadece kopya kontrolü için):\n"
                        + "\n".join(f"E{k}. {t['title']}" for k, t in enumerate(son)))
        try:
            r = requests.post(API_URL, timeout=90, headers={
                "x-api-key": key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            }, json={
                "model": model, "max_tokens": 4000,
                "messages": [{"role": "user", "content": _prompt() + listing}],
            })
            r.raise_for_status()
            yanit = r.json()
            kullanim = yanit.get("usage", {})
            LLM_STATS["cagri"] += 1
            LLM_STATS["girdi_token"] += kullanim.get("input_tokens", 0)
            LLM_STATS["cikti_token"] += kullanim.get("output_tokens", 0)
            LLM_STATS["model"] = yanit.get("model") or model
            text = "".join(b.get("text", "") for b in yanit["content"])
            text = text.replace("```json", "").replace("```", "").strip()
            start = text.find("{")
            data, _ = json.JSONDecoder().raw_decode(text[start:])
            scores = {x["i"]: x for x in data["results"]}
        except Exception as ex:
            detail = getattr(getattr(ex, "response", None), "text", "") or ""
            print(f"[llm] hata, parti filtrelenmeden geçiyor: {ex} | detay: {detail[:300]}")
            for it in batch:
                yanki_kurali(it)
            kept += batch
            continue
        kopya = sahte_kopya = 0
        for j, it in enumerate(batch):
            s = scores.get(j, {})
            it["relevance"] = s.get("relevance")
            if s.get("neden"):
                it["neden"] = str(s["neden"])[:160]
            _etiketle(it, s)
            d = s.get("dup_of")
            kalan = _dup_kayit(d, batch, baglam) if d is not None and d != j else None
            if d is not None and d != j and not kopya_makul(it, kalan):
                sahte_kopya += 1          # alakasız başlık: kopya kararı yok sayılır
                kalan = None
            if kalan is not None:
                kopya += 1
                it["_neden"] = "kopya"
                it["_dup_of_baslik"] = kalan["title"]
                yanki_ekle(kalan, it)
                yanki_kurali(kalan)
                continue
            yanki_kurali(it)                 # yankı eşiğini aşan gündem haberi 8'e çekilir
            if (it.get("relevance") if it.get("relevance") is not None else 10) >= THRESHOLD:
                kept.append(it)
                baglam.append(it)
            else:
                it["_neden"] = "esik"
        if kopya or sahte_kopya:
            print(f"[llm] parti {i // BATCH + 1}: {kopya} kopya elendi, "
                  f"{sahte_kopya} kopya kararı benzerlik koruması yüzünden yok sayıldı")
    print(f"[llm] {len(items)} haberden {len(kept)} tanesi bültene girdi")
    return kept


# ------------------------------------------------- bülten sırası (Görev 7)
BOLUM_ETIKET = {"yz": "Yapay Zekâ", "bt": "Bilgi Teknolojileri", "radar": "btgm radar"}
BULTEN_SIRASI_MAX = 30


def bolum_of(it: dict) -> str:
    """Filtre bölüm vermediyse (anahtarsız koşu, eski kayıt) kategoriden türet."""
    b = it.get("bolum")
    if b in BOLUM_ETIKET:
        return b
    if it.get("ozne") == "sirket":
        return "radar"
    return "yz" if it.get("category") in ("yapay-zeka", "ai-governance", "gundem") else "bt"


def bayrak(it: dict) -> str:
    """ulke kodundan bayrak emojisi; INT → 🌐; radar bölümünde 🤖."""
    if bolum_of(it) == "radar":
        return "🤖"
    u = (it.get("ulke") or "").upper()
    if u == "INT":
        return "🌐"
    if u == "EU":
        return "🇪🇺"
    if len(u) == 2 and u.isalpha():
        return "".join(chr(0x1F1E6 + ord(c) - ord("A")) for c in u)
    return "▫️"


def _grup(it: dict) -> int:
    if it.get("buyuk_gelisme"):
        return 0
    ozne = it.get("ozne")
    if ozne == "merkez-bankasi":
        return 1
    if (it.get("ulke") or "").upper() == "TR" or it.get("category") == "turkiye":
        return 2
    if ozne == "uluslararasi-kurulus":
        return 3
    if ozne in ("duzenleyici", "kamu"):
        return 4
    return 5


def bulten_sirasi(items: list[dict], max_n: int = BULTEN_SIRASI_MAX) -> dict[str, list[dict]]:
    """Bülten düzenine en yakın sıra: bölüm → [haberler].

    Bölüm içinde: büyük gelişmeler, merkez bankaları (art arda), Türkiye,
    uluslararası kuruluşlar, diğer düzenleyici/kamu, şirketler; grup içinde
    puana göre azalan. Toplam en fazla max_n haber.
    """
    sirali = sorted(items, key=lambda i: (_grup(i), -(i.get("relevance") or 5), i.get("title") or ""))
    secim = sirali[:max_n]
    out: dict[str, list[dict]] = {b: [] for b in BOLUM_ETIKET}
    for it in secim:
        out[bolum_of(it)].append(it)
    return {b: v for b, v in out.items() if v}


# ---------------------------------------------------------------- bülten
def bulten_metni(new_items: list[dict], year: int, week: int) -> str:
    """Haftalık markdown bülten gövdesi (dosyaya yazmaz)."""
    lines = [f"# Haber Radarı — {year} / {week}. Hafta", ""]
    sira = bulten_sirasi(new_items)
    if sira:
        lines.append("## Bülten sırası")
        for bolum, grup in sira.items():
            lines.append(f"### {BOLUM_ETIKET[bolum]}")
            for it in grup:
                src = it.get("site") or it["source"]
                date = it.get("published") or it.get("first_seen") or ""
                lines.append(f"- {bayrak(it)} [{it['title']}]({it['url']}) — {src}, {date}")
            lines.append("")
    ordered = sorted(new_items, key=lambda x: -(x.get("relevance") or 5))
    for cat, label in CATEGORY_LABELS.items():
        group = [i for i in ordered if i["category"] == cat]
        if not group:
            continue
        lines.append(f"## {label}")
        for it in group:
            src = it.get("site") or it["source"]
            date = it.get("published") or it.get("first_seen") or ""
            lines.append(f"- [{it['title']}]({it['url']}) — {src}, {date}")
        lines.append("")
    if not new_items:
        lines.append("Bu hafta eşiği geçen haber bulunamadı.")
    return "\n".join(lines)


def write_bulletin(new_items: list[dict]) -> tuple[Path, str]:
    year, week, _ = dt.date.today().isocalendar()
    path = OUT_DIR / f"bulten-{year}-H{week:02d}.md"
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    body = bulten_metni(new_items, year, week)
    path.write_text(body, encoding="utf-8")
    return path, body


def hafta_haberleri(existing: dict[str, dict], yil: int, hafta: int) -> list[dict]:
    """Verilen ISO haftasında ilk görülen ve eşiği geçen haberler."""
    out = []
    for i in existing.values():
        try:
            yh = dt.date.fromisoformat(i.get("first_seen") or "").isocalendar()[:2]
        except ValueError:
            continue
        if yh == (yil, hafta) and (i.get("relevance") is None or i["relevance"] >= THRESHOLD):
            out.append(i)
    return out


# --------------------------------------------------------------- e-posta
def send_email(subject: str, markdown_body: str) -> None:
    """SMTP secrets tanımlıysa bülteni e-postayla gönderir, yoksa atlar.

    Gerekli secrets: SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASS, MAIL_TO
    (Gmail için: SMTP_HOST=smtp.gmail.com, SMTP_PORT=587, uygulama şifresi)
    """
    host = os.environ.get("SMTP_HOST")
    if not host:
        print("[eposta] SMTP tanımlı değil, atlanıyor")
        return
    msg = MIMEText(markdown_body, "plain", "utf-8")
    msg["Subject"] = subject
    msg["From"] = os.environ["SMTP_USER"]
    msg["To"] = os.environ["MAIL_TO"]
    try:
        with smtplib.SMTP(host, int(os.environ.get("SMTP_PORT", 587))) as s:
            s.starttls()
            s.login(os.environ["SMTP_USER"], os.environ["SMTP_PASS"])
            s.send_message(msg)
        print(f"[eposta] gönderildi → {os.environ['MAIL_TO']}")
    except Exception as ex:
        print(f"[eposta] gönderilemedi: {ex}")
