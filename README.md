# Haber Radarı

BT gündemini (yapay zeka, AI governance, siber güvenlik, kuantum,
veri merkezi, ödeme sistemleri/CBDC, iş sürekliliği, Türkiye, teknoloji
gündemi) her gün otomatik tarayıp haftalık bülten üreten, e-postayla bildiren
sistem. Etkinlik Radarı'nın kardeşi — aynı kurulum mantığı, aynı
"bilgisayarda hiçbir şey çalışmaz" prensibi.

## Nasıl çalışır

- **Google News RSS**: her anahtar kelime binlerce siteyi tarar — takip
  listenizde olmayan sitelerdeki haberleri yakalayan keşif motoru budur
- **Site RSS'leri**: düzenli okuduğunuz kaynaklar (`sources.yaml`'a eklenir).
  Merkez bankaları, düzenleyiciler, basın, güvenlik kurumları, Türkiye ve
  teknoloji gündemi grupları var; her kaynağın yanında ekleme tarihi yazar
- **CISA KEV**: aktif istismar edilen açıklar listesinden son 7 günün kayıtları
  (`type: kev`)
- **Anthropic API filtresi**: başlık + feed özetini 0-10 önem puanıyla eler,
  aynı olayın farklı sitelerdeki kopyalarını tekilleştirir, her habere özne
  (merkez bankası / uluslararası kuruluş / düzenleyici / kamu / şirket), ülke
  ve bölüm (yapay zekâ / bilgi teknolojileri / radar) etiketi yazar
  (anahtar yoksa filtresiz çalışır)
- **Yankı skoru**: aynı haberi kaç farklı site yazdıysa `yanki` o kadar. Gündem
  kategorilerinde `yanki >= kurallar.yanki_esik` (sources.yaml, varsayılan 4)
  ise haber **büyük gelişme** sayılır, puanı en az 8'e çekilir, dashboard'da
  rozet ve gerekçeyle görünür
- **Çıktı**: haftalık markdown bülten (`output/`), GitHub Pages dashboard
  (`docs/index.html`), bülten okuma sayfası (`docs/bulten/`) ve e-posta.
  Bülten "Bülten sırası" ile açılır: bölüm → büyük gelişmeler → merkez
  bankaları → Türkiye → uluslararası kuruluşlar → düzenleyici/kamu → şirketler,
  başında ülke bayrağı. `docs/news.json` ve `docs/bulten/veri.json` dış
  uygulamalara beslenebilir
- **Zamanlama**: her gün 07:00 TSİ (`weekly.yml`). Bülten ISO haftasının tüm
  geçen haberlerinden kurulur, günlük koşular üstüne ekler. Pazartesi koşusu
  önceki haftanın tam bültenini e-postalar; diğer günler yalnızca yeni bir
  büyük gelişme varsa kısa uyarı e-postası gider
- **Saklama**: haber kayıtları, bülten arşiv sayfaları ve markdown bültenler
  45 gün tutulur; daha eskisi bir sonraki taramada otomatik silinir

## Tanılama ve ölçüm

- `data/elenenler.json`: eşiği geçemeyen ya da kopya sayılan haberler, puanı ve
  nedeniyle (21 gün). Bir haber bültende yoksa kaynaktan mı gelmedi, filtre mi
  eledi buradan anlaşılır
- `data/kosu-ozeti.json`: her koşu için kaynak başına taranan/yeni/geçen, LLM
  çağrı ve token sayısı, yaklaşık maliyet (son 30 koşu)
- `data/altin-set/<hafta>.yaml`: elle derlenen bültenin o haftaki son hâli.
  `python tools/kapsam_testi.py` radarın bu seti ne kadar karşıladığını ve
  kaçanların nedenini yazar. Her hafta yeni bir dosya eklenebilir
- `python tools/feed_saglik.py` (ya da Actions → "Kaynak sağlık kontrolü")
  her kaynağı dener, `docs/saglik.json` yazar. Normal koşunun logu da 0 kayıt
  dönen kaynakları sonda tek blokta listeler

## Kurulum (Etkinlik Radarı ile aynı: repo → dosya yükle → Actions → Pages)

Ek olarak secrets (repo → Settings → Secrets and variables → Actions):

**LLM filtresi** (önerilir):
- `ANTHROPIC_API_KEY` — console.anthropic.com'dan alınır
- İsteğe bağlı `ANTHROPIC_MODEL` variable'ı (varsayılan: claude-haiku-4-5).
  Günlük koşuyla aylık maliyet `kosu-ozeti.json`'dan izlenir

**E-posta bildirimi** (opsiyonel):
- `SMTP_HOST` (Gmail: smtp.gmail.com), `SMTP_PORT` (587)
- `SMTP_USER` (gönderen adres), `SMTP_PASS` (Gmail'de "uygulama şifresi":
  myaccount.google.com/apppasswords), `MAIL_TO` (alıcı — iş adresiniz olabilir)

**İkinci keşif motoru** (opsiyonel): `BRAVE_API_KEY` tanımlıysa keşif sorguları
Brave News aramasından da geçer (son 7 gün). Anahtar yoksa hiçbir şey değişmez.

Secrets tanımlanmazsa sistem yine çalışır: filtresiz tarar, e-posta atlar,
sonuçları repo ve dashboard'a yazar.

## Anahtar kelime ve kural ayarı

`sources.yaml` bültenin kalitesini belirleyen yerdir. Keşif sorgularında `limit`
yüksek tutulur (25), kesme işini filtre yapar; yalnızca kapsam dışı konular
(salt ödeme sistemi, CBDC, veri merkezi yatırımı) düşük limitle kalır.
`when: 7d` parametresi son 7 günü tarar. Yeni bir RSS eklemeden önce
`tools/feed_saglik.py` ile doğrulayın; RSS vermeyen siteyi `site:` sorgusuna
çevirin.

`kurallar:` bloğu filtre dışı kuralları tutar: `yanki_esik` (büyük gelişme için
site sayısı) ve `gundem_kategoriler`. Editoryal çizgi `data/ornek-secimler.md`
ile ayarlanır: iyi bulduğunuz başlıkları SEÇİLDİ'ye, "bu girmemeliydi"
dediklerinizi ELENDİ'ye ekleyin; kod değişikliği gerekmez.
