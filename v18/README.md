# İş Merkezi V18 | İzole test

Bu dalın kökündeki eski sayfalar kaynak girdileridir. Test için yalnızca `preview/` dizinini sunun. Kaynakları doğrudan yayınlamayın.

```sh
python -m pip install flask playwright
python -m playwright install chromium
npm install --no-save @electric-sql/pglite@0.6.3
python v18/build.py
python v18/check.py
node v18/db.mjs
# Remote Control deposunun 864ebfe91605adf3cabfaee07c191b1094d11656 sürümü
PYTHONPATH=../avantage-remote-control python v18/integration.py
```

CHROME ile kurulu Chromium dosyasının yolu belirtilebilir. Tarayıcı testleri dış istekleri yakalar. Entegrasyon testi gerçek Flask yönlendirmelerini kullanır. Üyelik, cihaz, veri bağlantısı ve ekran gönderen taraf test verileridir.

Manuel deneme için LOCAL_ANON_KEY ortam değişkenine yerel Supabase yayınlanabilir anahtarını vererek build.py çalıştırın. Yerel adres 127.0.0.1:54321. Test sunucusunda /api yollarını aynı origin altında V18 test servisine yönlendirin. Yerel Supabase kopyası Studio tablolarını, RLS kurallarını ve giriş fonksiyonlarını içermelidir. permissions.sql yalnızca böyle bir kopya içindir. db.mjs gerçek onay fonksiyonlarını asgari bir şemada sınar. Bütün RLS kurallarını kurmaz.

Gift Card yerel test baskısı üretir. Kod benzersizliği tek baskı grubunda kontrol edilir. Harici Gift Card, kasa ve fatura servisleri bağlı değildir. Canlı mağazalara dağıtım yapılmaz.
