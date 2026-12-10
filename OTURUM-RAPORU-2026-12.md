# Oturum raporu — 10 Aralık 2026

Repo: `umutmertun94-star/haber-radar`. Başlangıç: `dab91e6`. Görev tanımı:
"haber-radar: kaynak ve kapsam genişletme görevi".

## 1. Görev bazında ne yapıldı

| Görev | Commit | Özet |
|---|---|---|
| 1. Elenenleri sakla | `a3265c0` | `data/elenenler.json` (21 gün, neden esik/kopya, puan, kopyası olduğu başlık) ve `data/kosu-ozeti.json` (kaynak başına taranan/yeni/geçen, LLM çağrı, token, maliyet; son 30 koşu). |
| 2. Altın set ve kapsam testi | `5048f45` | `data/altin-set/2026-H50.yaml` (Ek A) ve `tools/kapsam_testi.py`. Tüm haftaları okur; kaçanlara "kaynak yok / filtre eledi, puan X / kopya sayıldı" tanısı verir, elenenlerden radara girenleri gürültü sayar. |
| 3. Kaynak ekleme | `0b7f7b7` | 23 yeni RSS + 38 yeni `site:` sorgusu (ayrıntı bölüm 2). ECB bankacılık denetimi limiti 6→10. |
| 4. Sorgu genişletme | `15d9470` | gnews-kesif-en +14, gnews-kesif-tr +10 sorgu; keşif limitleri 10→25; CBDC 4, dijital türk lirası 3, veri merkezi yatırım 4. |
| 5. Büyük gelişme katmanı | `ef31065` | `gundem` kategorisi + 9 RSS + 3 sorgu; yankı skoru (`merge` ve `llm_filter` kopyaları `yanki_siteler`'e işler), `kurallar.yanki_esik`; `neden` alanı; `kev` fetcher; günlük cron; pazartesi tam bülten / diğer günler büyük gelişme uyarısı e-postası; `radar/gn_cozucu.py`; `BRAVE_API_KEY` ile Brave News. |
| 6. Filtre | `0752142` | `ozet_ham` (220 karakter) filtreye gidiyor, BATCH 20; kural 5 ve 8 istisnaları, yeni kurallar 10-15; `ozne`, `ulke`, `bolum`, `neden` çıktı alanları; Ek B örnekleri eklendi. |
| 7. Bülten sırası | `8490cd5` | Markdown ve HTML bültenin başında "Bülten sırası" (Yapay Zekâ / Bilgi Teknolojileri / btgm radar), bayraklı satırlar, en fazla 30; kategori bölümleri aynen altında. `news.json` ve `veri.json`'a yeni alanlar. |
| 8. Sağlık ve temizlik | `6c4ae79` | `tools/feed_saglik.py` + `saglik.yml`; 7 "doğrulanacak" kaynak çözüldü; `radar/llm_filter.py` silindi; README yenilendi. |

Her görevin sonunda modüller derlendi ve birim düzeyinde test edildi; tam koşu
bölüm 4'te.

## 2. Eklenen kaynaklar

Doğrulama 10 Aralık 2026, HTTP 200 ve en az 1 kayıt ölçütüyle.

**RSS olarak çalışanlar (32):** bis-speeches, bis-press, fed-speeches,
boe-speeches, boe-publications, rbi-press, rbi-speeches, fsb, fca-news,
politico-eu, cybersecuritydive, bankingdive, quantumcomputingreport,
techpolicypress, techcrunch (genel), theverge-ai, ncsc-uk, nist-news,
cloudflare-blog, aa-bilim, aa-ekonomi, donanimhaber, webrazzi, techmeme,
hn-top, openai-news, deepmind, google-ai, ms-security, aws-news, nvidia,
huggingface. Ayrıca `cisa-kev` (JSON, `type: kev`).

**RSS denendi, çalışmadı → `site:` sorgusuna çevrildi:** bankofcanada.ca (403),
rba.gov.au (403), anthropic.com (404, `site:anthropic.com/news`), ai.meta.com
(400, `site:ai.meta.com/blog`), finance.yahoo.com (eski RSS 404).

**Doğrudan sorgu olarak eklenenler (RSS adayı yoktu):** PBoC (`site:pbc.gov.cn`
— `/en` yolu Google News'te boş dönüyor, ayrıca `"People's Bank of China" AI`),
HKMA, EBA, ESRB, FINMA, NYDFS, IOSCO, Avrupa Parlamentosu, Central Banking (3
sorgu), Reuters (2 sorgu, limit 15), Bloomberg, FT, Insurance Journal,
Insurance Business, Kursiv, Bastille Post, Coin Edition, Fortune, NSA, AISI,
ENISA, TÜBİTAK (2), T24, Gazete Oksijen, SPK, KVKK, BDDK, TCMB, Siber Güvenlik
Başkanlığı, Resmî Gazete, CBDDO, Mistral/DeepSeek/Qwen.

**Eski "doğrulanacak" etiketliler:** ecb-press, boe-news, qz, chip-tr,
computerweekly, moscowtimes çalışıyor; yahoo-finance sorguya çevrildi.
`sources.yaml` içinde etiket kalmadı.

**Eklenemeyen:** yok. `sources.yaml` toplamı 79 girdi: RSS 66 (32'si bu oturumda),
Google News 12 grup / 115 sorgu (62'si bu oturumda), KEV 1.

## 3. Kapsam testi sonucu

`python tools/kapsam_testi.py`, altın set 2026-H50 (22 seçildi, 6 elendi).

| Ölçüm | Oran | Not |
|---|---|---|
| Başlangıç (`dab91e6` verisi, CI'ın filtreli deposu) | 14/22 = **%64** | Kaçan 8 haberin hepsi "kaynak yok" görünüyordu; elenenler.json henüz yoktu, filtre mi kaynak mı ayrılamıyordu |
| Bitiş (yerel tam koşu, filtresiz, `when: 14d`) | 21/22 = **%95** | Kaynak kapsamı ölçümüdür: haber artık havuzdan geliyor. Filtrenin geçirip geçirmeyeceği ilk CI koşusunda `elenenler.json` ile görülecek |

Yerel ortamda `ANTHROPIC_API_KEY` yok; bu yüzden bitiş ölçümü filtresiz
yapıldı ve 50. haftanın haberleri 7 günlük pencereden çıktığı için Google News
sorguları geçici olarak 14 güne çekildi (yalnızca koşu kopyasında, repoda `7d`
kalıyor). Kabul ölçütündeki yüzde 85'in filtre sonrası tutması, ilk CI
koşusundan sonra `tools/kapsam_testi.py` ile doğrulanmalı.

**Kaçan tek haber:** "AWS launches specialised AI for financial services"
(Finextra, 3 Aralık). Finextra RSS'i son 15 başlığı veriyor; haber 14 günlük
pencerede bile akıştan düşmüş. Bir sonraki hafta aynı türden haberler
`AI "financial services" launch bank agents` sorgusuna takılmalı.

**Gürültü ölçüsü:** editörün elediği 6 haberden 5'i filtresiz depoda var. Bu
sayı filtresiz koşuda anlamlı değil; filtreli ilk koşuda yeniden bakılmalı
(hedef: 3'ten az). Not: FINMA ve NYDFS haberleri bu kez Bloomberg ve American
Banker kaynağından, yani yeni kaynaklar çalışıyor.

Testte bir yanlış eşleşme çıktı: `aisi` deseni "raising" kelimesini
yakalıyordu; `\baisi\b` yapıldı.

## 4. Bir koşunun hacmi ve maliyeti

Yerel tam koşu (79 kaynak, 115 Google News sorgusu, filtresiz, 14 gün):

| Ölçüm | Değer |
|---|---|
| Süre | 5 dk 11 sn (Actions sınırı 20 dk'nın altında; CI'da LLM çağrıları ve GN çözücü eklenir, tahmin 8-12 dk) |
| Taranan | 1.622 haber |
| Yeni (tekilleştirme sonrası) | 1.414 |
| Feed özeti olan (`ozet_ham`) | 1.342 / 2.231 kayıt |
| Yankı ≥ 2 | 41 haber; en yüksek 3 (Microsoft açığı). Eşik 4'e bu koşuda hiçbiri ulaşmadı |
| 0 kayıt dönen kaynak | aa-bilim ve ecb-press (geçici, ayrı denemede çalıştı), cepr-net, cisa-advisories (HTTP 403, bot engeli) |

**Maliyet tahmini (claude-haiku-4-5, $1/M girdi, $5/M çıktı):** prompt
örneklerle ~3.000 token, 20 başlık + özet ~1.600 token, bağlam listesi
~1.500 token → çağrı başına ~6.000 girdi, ~1.200 çıktı ≈ **$0,012**. 7 günlük
pencereyle günlük yeni haber 200-400 arası beklenir → 10-20 çağrı/gün →
**aylık $4-7**. İlk koşu (depo boşken 14 günlük yığın) tek seferlik ~70 çağrı,
~$0,85. Aylık 10 doları aşarsa öneri: `techmeme` 30→15, `hn-top` 20→10,
`donanimhaber` 15→8 ve keşif sorgularında 25→15. Gerçek sayı
`data/kosu-ozeti.json` → `llm.maliyet_usd` alanında her koşu görünür.

## 5. Atlanan ya da yarım kalan işler

- **Google News bağlantı çözücü (5.5) yerelde denenemedi.** Çalışma ortamı
  Google'ın `batchexecute` uç noktasına istek atmaya izin vermedi. Kod
  `radar/gn_cozucu.py`'de hazır, her hata yutulur, çözülemeyen bağlantı
  eskisi gibi kalır. İlk CI logunda `[gn] N bağlantı denendi, M çözüldü`
  satırına bakılmalı; M sıfırsa Google yöntemi değiştirmiştir.
- **Brave News (5.6) anahtar olmadığı için denenmedi.** Anahtar yoksa kod yolu
  hiç çalışmıyor; anahtar eklenince ilk koşu logunda `[.../brave] N sonuç`
  görülmeli.
- **Filtreye bağlı her şey CI'da doğrulanacak:** `ozne/ulke/bolum/neden`
  alanları, kural 10-15'in etkisi, yankı tabanlı büyük gelişme, elenenler.json
  içeriği, gürültü oranı.
- `cisa-advisories` RSS'i bot isteklerine 403 veriyor (eski kaynak); KEV
  listesi aynı kurumdan çalışıyor. İstenirse `site:cisa.gov` sorgusuna
  çevrilebilir.
- Yerel koşu, Google News'ten bir kez HTTP 429 aldı (gnews-turkiye-kurumlar);
  mevcut 10 saniyelik bekleme ve 3 deneme yeterli oldu. Sorgu sayısı 115'e
  çıktığı için CI'da 429 sıklaşırsa `time.sleep(1.5)` 2.5'e çıkarılabilir.

## 6. Umut'un karar vermesi gereken noktalar

1. **Günlük koşu ve e-posta düzeni.** Görev tanımı günlük koşu istedi
   (`0 4 * * *`); bir önceki oturumda Paz/Pzt/Çar/Cum kararlaştırılmıştı,
   günlük olan uygulandı. Pazartesi e-postası **önceki ISO haftasının tam
   bültenini** taşıyor (pazartesi sabahı yeni hafta yalnızca o sabahki koşudan
   ibaret olacağı için). Diğer günler yalnızca yeni büyük gelişme varsa uyarı
   gider. Uyarı e-postası istenmiyorsa `run.py` → `eposta()` içindeki ikinci
   bölüm kapatılır.
2. **Yankı eşiği.** `kurallar.yanki_esik: 4`. Bu koşuda en yüksek yankı 3'tü;
   eşik 4'te büyük gelişme nadir çıkacak. Birkaç hafta `yanki` dağılımına
   bakıp 3'e çekmek düşünülebilir.
3. **Brave anahtarı.** `BRAVE_API_KEY` secret'ı eklenirse keşif sorguları ikinci
   motordan da geçer (ücretsiz katman 2.000 sorgu/ay; 37 keşif sorgusu × 30 gün
   = 1.110, sınırın içinde).
4. **veri.json ve news.json yeni alanları** (`ozne, ulke, bolum, yanki,
   buyuk_gelisme, neden`) dış bülten uygulamasında kullanılacak mı; mevcut
   alanlar değişmedi.
5. **OZET_MODEL** variable'ı GitHub'da duruyor, artık okunmuyor; silinebilir.
6. **İlk CI koşusu** elle tetiklenebilir (Actions → "Haftalık haber taraması" →
   Run workflow). Ardından `python tools/kapsam_testi.py` ve
   `data/elenenler.json` ile filtre sonrası oran görülür; ayrıca Actions →
   "Kaynak sağlık kontrolü" bir kez çalıştırılıp `docs/saglik.json` alınmalı.

## 7. Ek: ilk CI koşusu (10 Aralık 2026, 07:00-07:20 UTC)

Koşu `d56f923` ile sonuçlandı, 20,5 dakika. 1.618 taranan, 1.433 yeni, 156
geçti, 1.277 elendi (1.061 eşik, 216 kopya). 72 LLM çağrısı, 671k girdi /
114k çıktı token, **1,24 $** (ilk yığın; günlük koşuda dörtte biri beklenir).
Yeni alanlar dolu (152/156 gerekçe), 7 büyük gelişme (TÜBİTAK BİLGE yankı 14),
Google News çözücü 80 denemede 77 bağlantı çözdü, 0 kayıt dönen kaynak yok.

Kapsam testi filtreli veride **16/22 = %73**. Kaçakların dördü (de Cos,
Kazakistan veri merkezi, FSB Moloney, Georgieva) 8-9 puan almış ama filtre
onları alakasız bir haberin kopyası sayıp silmiş. Düzeltme (`core.kopya_makul`):
model "kopya" dediğinde iki başlığın en az bir ayırt edici ortak sözcüğü yoksa
karar yok sayılır, haber normal puanıyla değerlendirilir; prompt'a "farklı
kurum ya da ülke kopya değildir, emin değilsen null" cümlesi eklendi. Bu dördü
kurtarılınca oran %91 olur. Bedel: farklı dildeki gerçek kopya bazen iki satır
görünür. Ayrıca RSS okumalarına 30 saniyelik soket zaman aşımı eklendi.
Gürültü 4/6 (NYDFS bilgi talebi, AISI test haberi, Anthropic düzenleme çağrısı,
siber dayanıklılık taslağı); birkaç haftalık veriyle kural 5/15 gözden geçirilmeli.
