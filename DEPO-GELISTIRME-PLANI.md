# AVANTAGE Depo — geliştirme planı (30.12.2026)

## Mevcut durum ve V5.1
Kaynak kod ve mevcut Supabase tabloları incelendi. Üretim veritabanına bu sürümde şema veya veri değişikliği yapılmaz. Beş önceki modülün isimleri ayrıca teyit edilecek; mevcut modüller korunur. Tekrarlanan menüler kaldırılmıştır; fonksiyonlar ilgili ana ekranın filtrelerinde bulunur.

| Özellik | Mevcut / V5.1 | Sonraki kabul kriteri |
|---|---|---|
| Batch Picking | Tekil sipariş kilidi vardı. V5.1 birden fazla siparişin ürün bazında toplam adet listesini hazırlıyor; ayrıştırma ve stok işlemi mevcut tekil sipariş onayından geçiyor. | Çoklu siparişleri atomik sahiplenme, ürün okutma, raf sırası, marketlere dağıtma, miktar doğrulama ve işlem tekrarı koruması. |
| Palet QR | Raf QR mevcut; palet kimliği ayrı değil. | Benzersiz seri, QR basımı/okutma, ürün/parti/SKT/miktar, konum, durum ve hareket geçmişi. |
| Araç yükleme | Sipariş sevk ve market teslim onayı mevcut. | Araç/sefer kaydı, beklenen paletler, QR ile kontrol, yanlış/çift palet engeli, eksik yükün yetkili onayı. |
| Personel görevleri | Sipariş sahiplenme vardı; V5.1 Görevlerim ve Atanmamış filtreleri. | Yönetici atama, vardiya, öncelik, durum, yeniden atama, değişiklik kaydı ve rol kontrolü. |
| Sesli barkod | Kamera, manuel giriş, eski bip vardı. V5.1 farklı başarı/uyarı/hata sesleri, Türkçe konuşma, HID okuyucu odak düğmesi. | USB/Bluetooth, Android el terminali, kamera ve Türkçe ses kurulumu gerçek cihazlarda test; Enter soneki; hızlı ardışık okuma ve aynı barkod tekrar kontrolü. |
| İnternetsiz | PWA ve yerel sayım taslağı vardı. V5.1 bağlantı durumu açıkça gösterilir. | Kullanıcı/cihaza bağlı IndexedDB işlem kuyruğu, işlem UUID, sunucuda idempotent onay, çakışma ekranı, bağlantı sonrası eşitleme; onaysız işlemi stoktan düşme olarak göstermeme. |
| Hata merkezi | Audit log vardı. V5.1 yüklenen ürün ve görünür siparişlerin kontrolü (barkod, stok, dönüşüm, teslimat farkı). | Sunucu tarafında düzenli kontrol, öncelik, çözüm sorumlusu, audit ve geçmiş; yanlış pozitif kontrolü. |
| Verimlilik | Personel ve süre raporu vardı. V5.1 tamamlama oranı ve CSV. | Saat başına doğrulanmış ürün, hatalı tarama, ortanca süre, vardiya ve tarih aralığı; gerçek siparişlerle doğrulama. |
| Market talep analizi | Market bazlı istenen/gönderilen adet vardı. V5.1 karşılaştırma oranı ve CSV. | SKU/market bazlı zaman serisi, stok yokluğu etkisi, mevsimsel eğilim, yeterli gerçek veri oluşunca talep tahmini ve güven aralığı. |

## Aşama 2 — ayrı test veritabanı
Önce yedek, şema ve RLS incelemesi, üretimden ayrılmış test verisi. Paletler/palet satırları/hareketleri, sefer ve yükleme satırları, görevler, toplama grupları ve işlem talebi UUID kayıtları tasarlanacak. İşlemler sunucu RPC ile tek transaction; negatif stok, yetkisiz görev değişimi, çift palet ve çift gönderim engellenecek. Marketler yalnız kendi sipariş ve teslimatlarını görmeli. Görev ve palet modülleri mevcut Siparişler/Sayım/Sevkiyat altında gruplanacak; kopya ana menü yapılmayacak. 

## Aşama 3 — offline ve analitik
Sunucu doğrulaması olmayan yerel işlem taslak olarak gösterilir. Eşitleme ve yetki iptali test edilir. Ürün/market tarihçesi ve performans raporları anonimleştirilmiş deneme verisiyle doğrulanır; gerçek veriler oluşmadan tahmin yapılmış gibi gösterilmez.

## Coolify değerlendirmesi
InvenTree ve ERPNext ayrı test servisleri/alan adları, ayrı veritabanları, üretimden bağımsız örnek veri ile kurulacak. Kurulum öncesinde güncel sürüm, lisans ve bağımlılık şartları resmî kaynaklardan doğrulanmalı. Mevcut Avantage uygulaması değiştirilmez/taşınmaz. Her iki sistem için aynı 1.000 örnek ürün, koli-adet dönüşümü, ürün/raf/palet barkodları, 5 eşzamanlı personel senaryosu ile okutma-gecikme, hata oranı, çift kayıt, API entegrasyonu, erişim yetkisi ve yedek geri yükleme karşılaştırılacak. Test sunucusu erişimi henüz doğrulanmadı.

## Yayın kontrolü
V5.1: JS sözdizimi, benzersiz DOM kimlikleri, toplama hesabı, görev filtreleri, hata kuralları ve 10 dosyalık Vercel statik build testi. Fiziksel barkod terminali ve gerçek eşzamanlı sipariş testi ayrıca gerekli. 
