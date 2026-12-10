"""Kapsam testi: radar, elle derlenen bülteni ne kadar karşılıyor?

Kullanım:  python tools/kapsam_testi.py [--hafta 2026-H50] [--json]

data/altin-set/*.yaml içindeki her haftayı okur. Her haber için sırayla bakar:
  (a) data/items.json'da var mı          → "geçti"
  (b) data/elenenler.json'da var mı      → "filtre eledi, puan X" / "kopya sayıldı"
  (c) hiçbirinde yok                     → "kaynak yok"
Eşleştirme: `ara` düzenli ifadesi başlıkta (ya da Google News olmayan URL'de),
ya da altın set URL'sinin alan adı + yolu radar kaydının URL'sinde.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.parse
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
SET_DIR = ROOT / "data" / "altin-set"
ITEMS = ROOT / "data" / "items.json"
ELENEN = ROOT / "data" / "elenenler.json"


def _oku(p: Path) -> list[dict]:
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []
    except ValueError:
        return []


def _alan(url: str) -> str:
    host = urllib.parse.urlsplit(url if "://" in url else "https://" + url).netloc.lower()
    return host[4:] if host.startswith("www.") else host


def eslesir(altin: dict, kayit: dict) -> bool:
    desen = re.compile(altin.get("ara") or "(?!)", re.I)
    if desen.search(kayit.get("title") or ""):
        return True
    url = kayit.get("url") or ""
    if "news.google.com" in url:
        return False
    if desen.search(url):
        return True
    a_url = altin.get("url") or ""
    if "/" in a_url.split("://")[-1].strip("/"):      # tam adres verilmiş
        yol = urllib.parse.urlsplit(a_url if "://" in a_url else "https://" + a_url).path.rstrip("/")
        return _alan(url) == _alan(a_url) and yol and yol in url
    return False


def tani(altin: dict, items: list[dict], elenen: list[dict]) -> tuple[str, str, dict | None]:
    """(durum, açıklama, eşleşen kayıt). durum: gecti | filtre | kopya | yok"""
    for it in items:
        if eslesir(altin, it):
            return "gecti", f"geçti, puan {it.get('relevance')}", it
    for e in elenen:
        if eslesir(altin, e):
            if e.get("neden") == "kopya":
                return "kopya", f"kopya sayıldı → {e.get('dup_of_baslik') or '?'}", e
            return "filtre", f"filtre eledi, puan {e.get('relevance')}", e
    return "yok", "kaynak yok", None


def hafta_raporu(dosya: Path, items: list[dict], elenen: list[dict]) -> dict:
    cfg = yaml.safe_load(dosya.read_text(encoding="utf-8")) or {}
    haberler = cfg.get("haberler") or []
    satirlar = []
    for h in haberler:
        durum, aciklama, kayit = tani(h, items, elenen)
        satirlar.append({**h, "durum": durum, "aciklama": aciklama,
                         "radar_baslik": (kayit or {}).get("title")})
    secildi = [s for s in satirlar if s["karar"] == "secildi"]
    yakalanan = [s for s in secildi if s["durum"] == "gecti"]
    elendi = [s for s in satirlar if s["karar"] == "elendi"]
    gurultu = [s for s in elendi if s["durum"] == "gecti"]
    return {
        "hafta": cfg.get("hafta") or dosya.stem,
        "secildi": len(secildi), "yakalanan": len(yakalanan),
        "oran": round(100 * len(yakalanan) / len(secildi)) if secildi else None,
        "elendi": len(elendi), "gurultu": len(gurultu),
        "kacanlar": [s for s in secildi if s["durum"] != "gecti"],
        "gurultu_listesi": gurultu,
        "satirlar": satirlar,
    }


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):      # Windows konsolu cp125x olabilir
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--hafta", help="yalnızca bu hafta (ör. 2026-H50)")
    ap.add_argument("--json", action="store_true", help="makine okunur çıktı")
    ap.add_argument("--hepsi", action="store_true", help="her satırı yazdır")
    a = ap.parse_args()

    items, elenen = _oku(ITEMS), _oku(ELENEN)
    dosyalar = sorted(SET_DIR.glob("*.yaml"))
    if a.hafta:
        dosyalar = [d for d in dosyalar if d.stem == a.hafta]
    if not dosyalar:
        print("altın set dosyası yok:", SET_DIR); return 2

    raporlar = [hafta_raporu(d, items, elenen) for d in dosyalar]
    if a.json:
        print(json.dumps(raporlar, ensure_ascii=False, indent=1)); return 0

    for r in raporlar:
        print(f"== {r['hafta']} ==  seçildi {r['secildi']} / yakalanan {r['yakalanan']} "
              f"→ %{r['oran']}   |  gürültü: elenen {r['elendi']} haberden {r['gurultu']} tanesi radarda")
        if r["kacanlar"]:
            print("  kaçanlar:")
            for s in r["kacanlar"]:
                print(f"   - [{s['aciklama']}] {s.get('not') or s['ara']}")
        if r["gurultu_listesi"]:
            print("  gürültü (editör çıkardı, radar geçirdi):")
            for s in r["gurultu_listesi"]:
                print(f"   - {s.get('not') or s['ara']}  ← {s['radar_baslik']}")
        if a.hepsi:
            print("  tüm satırlar:")
            for s in r["satirlar"]:
                print(f"   {s['karar']:12s} {s['durum']:7s} {s.get('not') or s['ara']}")
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
