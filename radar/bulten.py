"""Bülten okuma sayfası (docs/bulten/).

Haftanın eşiği geçen haberlerini kategoriye göre gruplayıp başlık + kaynak +
link biçiminde yayınlar; her hafta için arşiv kopyası ve veri.json üretir.
"""
from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path

from . import core

ROOT = Path(__file__).resolve().parent.parent
BULTEN_DIR = ROOT / "docs" / "bulten"

SAYFA = """<!doctype html>
<html lang="tr"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Bülten — __HAFTA__</title>
<link href="https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@500;700&family=IBM+Plex+Sans:wght@400;600&family=IBM+Plex+Mono:wght@400;500&family=IBM+Plex+Serif:ital@0;1&display=swap" rel="stylesheet">
<style>
:root{--ink:#16273F;--paper:#F7F5F1;--accent:#8E2430;--mute:#66727F;--line:#E0DAD1}
*{box-sizing:border-box;margin:0}
body{background:var(--paper);color:var(--ink);font:17px/1.7 "IBM Plex Serif",serif}
header{border-bottom:3px double var(--ink);padding:34px 24px 22px}
.wrap{max-width:720px;margin:0 auto}
header h1{font:700 32px/1 "Space Grotesk",sans-serif;letter-spacing:.05em;text-transform:uppercase}
header .m{font:400 12.5px "IBM Plex Mono",monospace;color:var(--mute);margin-top:10px;display:flex;gap:18px;flex-wrap:wrap}
header a{color:var(--accent)}
main{padding:8px 24px 70px}
h2{font:700 14px "IBM Plex Mono",monospace;letter-spacing:.15em;text-transform:uppercase;
  color:var(--accent);margin:40px 0 6px;border-bottom:1px solid var(--line);padding-bottom:6px}
article{margin:22px 0}
article h3{font:600 19px/1.4 "IBM Plex Sans",sans-serif;margin-bottom:4px}
article h3 a{color:inherit;text-decoration:none}
article h3 a:hover{text-decoration:underline;text-decoration-color:var(--accent)}
article .kaynak{font:400 12px "IBM Plex Mono",monospace;color:var(--mute)}
h3.alt{font:600 15px "IBM Plex Sans",sans-serif;color:var(--ink);margin:26px 0 2px}
.sira article{margin:14px 0}
.sira article h3{font-size:17px}
.bayrak{margin-right:6px}
.neden{font:400 14px/1.5 "IBM Plex Sans",sans-serif;color:var(--mute);margin-top:2px}
</style></head><body>
<header><div class="wrap">
  <h1>Bülten</h1>
  <div class="m"><span>__HAFTA__</span><span>__SAYI__ haber</span>
  <span><a href="../index.html">← Radar</a></span><span>__ARSIV__</span></div>
</div></header>
<main class="wrap">__GOVDE__</main>
</body></html>
"""


def _madde(it: dict, bayrakli: bool = False) -> str:
    src = it.get("site") or it.get("source", "")
    on = f'<span class="bayrak">{core.bayrak(it)}</span>' if bayrakli else ""
    neden = f'<div class="neden">{it["neden"]}</div>' if bayrakli and it.get("buyuk_gelisme") and it.get("neden") else ""
    return "\n".join([
        "<article>",
        f'<h3>{on}<a href="{it["url"]}" target="_blank" rel="noopener">{it["title"]}</a></h3>',
        f'<div class="kaynak">{src} · {it.get("published") or it.get("first_seen", "")}</div>',
        neden, "</article>",
    ])


def bulten_sayfasi(items: list[dict]) -> Path:
    BULTEN_DIR.mkdir(parents=True, exist_ok=True)
    today = dt.date.today(); yil, hafta, _ = today.isocalendar()
    etiket = f"{yil} · {hafta}. hafta"
    govde = []
    sira = core.bulten_sirasi(items)
    if sira:
        govde.append('<section class="sira"><h2>Bülten sırası</h2>')
        for bolum, grup in sira.items():
            govde.append(f'<h3 class="alt">{core.BOLUM_ETIKET[bolum]}</h3>')
            govde += [_madde(i, bayrakli=True) for i in grup]
        govde.append("</section>")
    for cat, label in core.CATEGORY_LABELS.items():
        grup = [i for i in items if i["category"] == cat]
        if not grup:
            continue
        govde.append(f"<h2>{label}</h2>")
        govde += [_madde(i) for i in sorted(grup, key=lambda x: -(x.get("relevance") or 5))]
    arsiv_adi = f"arsiv-{yil}-H{hafta:02d}.html"
    eski = sorted(BULTEN_DIR.glob("arsiv-*.html"), reverse=True)[:8]
    arsiv_link = " ".join(f'<a href="{p.name}">{re.sub(r"arsiv-|.html","",p.name)}</a>' for p in eski) or "arşiv boş"
    html = (SAYFA.replace("__HAFTA__", etiket).replace("__SAYI__", str(len(items)))
                 .replace("__GOVDE__", "\n".join(govde) or "<p>Bu hafta bülteni geçen haber yok.</p>")
                 .replace("__ARSIV__", "arşiv: " + arsiv_link))
    out = BULTEN_DIR / "index.html"
    out.write_text(html, encoding="utf-8")
    (BULTEN_DIR / arsiv_adi).write_text(html, encoding="utf-8")
    (BULTEN_DIR / "veri.json").write_text(json.dumps([
        {"baslik": i["title"], "kaynak": i.get("site") or i.get("source"),
         "url": i["url"], "kategori": i["category"],
         "ozne": i.get("ozne"), "ulke": i.get("ulke"), "bolum": core.bolum_of(i),
         "yanki": i.get("yanki", 1), "buyuk_gelisme": bool(i.get("buyuk_gelisme")),
         "neden": i.get("neden")} for i in items],
        ensure_ascii=False, indent=1), encoding="utf-8")
    return out


# ------------------------------------------------------------- arşiv temizliği
HAFTA_DOSYASI = re.compile(r"(?:arsiv|bulten)-(\d{4})-H(\d{2})\.(?:html|md)$")


def arsiv_temizle(keep_days: int = 45, dry_run: bool = False) -> list[Path]:
    """Haftası keep_days'ten eski bülten dosyalarını siler.

    data/items.json'daki 45 günlük haber penceresiyle aynı mantık: haftanın
    son günü (pazar) sınırdan eskiyse docs/bulten/arsiv-YYYY-HWW.html ve
    output/bulten-YYYY-HWW.md silinir. Silinenlerin listesini döndürür.
    """
    cutoff = dt.date.today() - dt.timedelta(days=keep_days)
    silinen: list[Path] = []
    for p in list(BULTEN_DIR.glob("arsiv-*.html")) + list(core.OUT_DIR.glob("bulten-*.md")):
        m = HAFTA_DOSYASI.search(p.name)
        if not m:
            continue
        try:
            hafta_sonu = dt.date.fromisocalendar(int(m[1]), int(m[2]), 7)
        except ValueError:
            continue
        if hafta_sonu < cutoff:
            if not dry_run:
                p.unlink()
            silinen.append(p)
    return silinen
