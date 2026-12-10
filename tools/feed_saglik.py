"""Kaynak sağlık kontrolü: sources.yaml'daki her kaynağı dener, docs/saglik.json yazar.

Kullanım:  python tools/feed_saglik.py [--hizli]
  --hizli : Google News gruplarında yalnızca ilk 3 sorguyu dener.

Çıktı satırı: id, durum (ok | bos | hata), kayit_sayisi, son_kayit_tarihi.
Google News grupları sorgu başına ayrı satır alır (id: grup/sorgu).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from radar.fetchers import FETCHERS  # noqa: E402

OUT = ROOT / "docs" / "saglik.json"


def _dene(fn, src: dict) -> dict:
    try:
        kayitlar = fn(src)
    except Exception as ex:          # noqa: BLE001
        return {"durum": "hata", "kayit_sayisi": 0, "son_kayit_tarihi": None, "hata": str(ex)[:120]}
    tarihler = sorted(k.get("published") or "" for k in kayitlar)
    return {"durum": "ok" if kayitlar else "bos", "kayit_sayisi": len(kayitlar),
            "son_kayit_tarihi": tarihler[-1] or None if tarihler else None}


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--hizli", action="store_true")
    a = ap.parse_args()

    cfg = yaml.safe_load((ROOT / "sources.yaml").read_text(encoding="utf-8"))
    satirlar: list[dict] = []
    for src in cfg["sources"]:
        if not src.get("enabled", True):
            continue
        fn = FETCHERS.get(src["type"])
        if not fn:
            satirlar.append({"id": src["id"], "durum": "hata", "kayit_sayisi": 0,
                             "son_kayit_tarihi": None, "hata": "bilinmeyen tür"})
            continue
        if src["type"] == "google_news":
            kws = src.get("keywords", [])[:3] if a.hizli else src.get("keywords", [])
            for kw in kws:
                r = _dene(fn, {**src, "keywords": [kw]})
                satirlar.append({"id": f"{src['id']}/{kw['q']}", **r})
                print(f"{r['durum']:5s} {r['kayit_sayisi']:4d}  {src['id']}/{kw['q'][:60]}")
        else:
            r = _dene(fn, src)
            satirlar.append({"id": src["id"], **r})
            print(f"{r['durum']:5s} {r['kayit_sayisi']:4d}  {src['id']}")
            time.sleep(0.3)

    bos = [s["id"] for s in satirlar if s["durum"] != "ok"]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"tarih": dt.datetime.now().strftime("%Y-%m-%dT%H:%M"),
                               "toplam": len(satirlar), "sorunlu": len(bos), "kaynaklar": satirlar},
                              ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n{len(satirlar)} kaynak denendi, {len(bos)} tanesi 0 kayıt ya da hata → {OUT.relative_to(ROOT)}")
    for b in bos:
        print("  -", b)
    return 0


if __name__ == "__main__":
    sys.exit(main())
