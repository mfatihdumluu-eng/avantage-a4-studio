# Avantage Fatura Merkezi — bağımsız TEST

Bu dal (`feature/paddle-invoice-center`) ana İş Merkezi'ne bağlı değildir. `main` / GitHub Pages değiştirilmemelidir. Gerçek OCR motoru yalnızca PaddleOCR-VL 1.6'dır; başarılı olmayan işlem için sahte sonuç üretilmez. Sürüm seçimi: `pipeline_version="v1.6"`, PaddleOCR 3.6.0, PaddlePaddle 3.2.1. CPU başlangıç ayarıdır; donanım ve hız testi şarttır.

## Başlatma

1. Frankfurt'taki **avantage-invoice-eu** test DB'sinin *direct* PostgreSQL bağlantısını (SSL dahil) güvenli sunucu ortamında `DATABASE_URL` olarak tanımla. Pooled URL kullanma: worker oturum düzeyinde kilit kullanır. `cp .env.example .env`; gerçek .env hiçbir zaman GitHub'a girmez. `OCR_API_TOKEN` en az 24 karakter, tercihen `openssl rand -hex 32` ile oluşturulmalı.
2. `docker compose build`; sonra `docker compose run --rm web python migrate.py` (yalnızca test DB üzerinde). `docker compose up -d`.
3. Yerel adres `http://127.0.0.1:8000`. Uzak test için ayrı HTTPS reverse proxy/domain ve erişim kısıtlaması gerekir. Coolify'de `web:8000` dışarı açılır, worker ve document volume özel kalır. Tek worker replikası çalıştır.
4. Test erişim anahtarıyla giriş yap. Örnek fatura yükle. Arşivde kuyruğu yenile, OCR metnini ve orijinali kontrol et. Firma ve ürün kataloğunu oluştur, otomatik satır önerilerini kontrol et, miktar/birim çarpanı ve belge toplamlarını gir, gerektiğinde düzelt. Onaydan sonra araştırmada fiyat farkı kartları ve orijinal belge erişimi açılır.

## Akış / güvenlik
- SHA256 dosya deduplikasyonu; orijinaller özel `documents` volume'ünde, ham OCR JSON ve aranabilir metin PostgreSQL'de. TXT indirilebilir. Düzeltmeler orijinal ham metnin üzerine yazılmaz.
- İnsan onayı olmadan fiyat analizi yok. Satır ve toplam kontrolü temel matematiksel denetimdir; satır bazındaki indirim/masraf tutarları işaretli olarak manuel girilir. Orijinal fiyat değiştirilmez; kredi/iade alım fiyatı karşılaştırmasına girmez. Katalog birimi çarpanı elle doğrulanır.
- Ürün/marka alternatifleri isim bazlı adaylar, eşit ürün iddiası değil. Katalog ürün grupları ve OCR arama sözcükleri ayrı kaydedilebilir.
- Fatura görüntüleme/indirme API'si test anahtarı ister. Anahtar URL, GitHub, localStorage veya DB'ye konmaz. Bu yalnızca tek test yöneticisi içindir; üretim için mevcut Avantage oturumu, sunucuda şube/rol kontrolü ve denetim kaydı eklenmelidir.
- E-posta: yalnızca yetkili IMAP hesabını sunucu ortamındaki JSON'a `email, host, password, folder, since` alanlarıyla ekle. Gmail için izinli uygulama parolası olabilir; Outlook OAuth ve Gmail OAuth bu sürümde yok. IMAP TLS / read-only / BODY.PEEK, silme ve okundu işareti yok. PDF/JPG/PNG ekleri alınır; faturaya özel klasör önerilir. Başlangıç tarihi ve 100 mesajlık partiler, UIDVALIDITY/UID ve hash ile tekrar engelleme. Manuel tarama ve saatli tarama aynı persistent kuyrukta; kaçırılan saatten sonra ilk taramada eski UID'den devam eder. Uygulama yalnızca özel test hesabına bağlanmalı.
- 30 saniyelik worker döngüsü, uzun CPU OCR süresi ve PostgreSQL compute kullanımı ücretsiz Neon kotasını tüketebilir. Sürekli çalışmada VPS üzerinde PostgreSQL daha uygun olabilir. Zamanlayıcı anlık değildir; uzun OCR işi sıradaki taramayı geciktirebilir. Uyuyan ücretsiz web hizmeti bunu garanti edemez.
- Orijinal PDF için test arayüzü güvenli blob önizlemesi ve indirme sunar; tarayıcı PDF sandbox kısıtlarında önizleme olmayabilir. Sayfa referansı vardır, OCR satırının kutu koordinatıyla işaretlenmesi henüz yok.
- UBL/XML, OAuth, tam otomatik fatura alan/BTw ayrıştırma, e-posta bağlantı yönetimi, çok kullanıcılı yetkilendirme, gelişmiş çok dilli eşleştirme ve rapor Excel/PDF export henüz tamamlanmadı.

## Testler
`python -m unittest discover -s tests -v` ve `node --check ui.js`. Unit testlerde sentetik OCR JSON'ı yalnızca parser/validasyon testine kullanılır; gerçek motor performansı için `python smoke_ocr.py <yerel-test-faturası>` çalıştır. Gerçek belgeyi repoya koyma. Başarı kriteri: doğru ürün satırları, belge toplamları ve OCR sayfa sayısı; farklı faturalarla karşılaştırmalı doğruluk ayrıca ölçülmeli.

## Taşıma
İşlemci/ram ölçümü sonrası Coolify veya başka Docker hostuna taşınabilir. Aynı anda worker/web'i durdur; `pg_dump` + özel documents volume yedeği al. Yeni PostgreSQL'e geri yükle, volume'u taşı ve yeni direct bağlantı/secretları ayarla. Ana Avantage sistemine ancak ayrı HTTPS test adresinde doğrulama ve kullanıcı onayından sonra entegre et.
