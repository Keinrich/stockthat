# StockThat — Akıllı Stok & Nakit Optimizasyonu

**StockThat**, küçük ve orta ölçekli e-ticaret işletmeleri için geliştirilmiş; kirli satış verilerini otomatik temizleyen, talep tahmini yapan ve **stoksuz kalma riski ile ölü stok kaynaklı bağlı sermayeyi** tek bir nakit kaydırma planına dönüştüren Python/Streamlit tabanlı bir karar destek aracıdır.

> Klasik dashboard'lar "mevcut durumu" gösterir; StockThat doğrudan **"hangi ürüne kaç adet sipariş verilmeli?"** ve **"hangi ölü stok hangi indirim oranıyla nakde çevrilmeli?"** aksiyon listelerini üretir.

---

## Temel Özellikler

* **Akıllı Sütun Eşleştirme (Auto-Mapper):** Trendyol, ikas veya özel Excel/CSV export'larındaki farklı Türkçe/İngilizce sütun başlıklarını (`Barkod / Ürün Kodu`, `Depo Kalan Stok`, `Alış Maliyeti (TL)` vb.) otomatik algılar. Eşleştirme şablonları JSON olarak dışa/içe aktarılabilir.
* **Kirli Veri Temizleme Motoru:** Negatif iade/iptal kayıtlarını, eksik maliyet (`NaN`) hücrelerini, fazladan boşluklu kategori adlarını ve mükerrer `(tarih, SKU)` satırlarını otomatik temizler ve raporlar.
* **Aksiyon Odaklı Karar Paneli:**
  * **Hemen Sipariş Ver:** Emniyet stoğu (Safety Stock) ve sipariş noktası (ROP) hesabına göre kritik ürünleri önceliklendirir, önerilen sipariş adedi ve maliyetini listeler.
  * **İndirimle Erit:** 45+ gün hareketsiz (ölü stok) ve 120+ gün stok ömrüne sahip fazla stoklu ürünleri ayırır; dinamik indirim simülasyonu ile kurtarılabilir nakit havuzunu hesaplar.
* **Sermaye Kaydırma Optimizasyonu:** Ölü stok tasfiyesinden elde edilen nakdi en yüksek kârlılık ve aciliyet skoruna sahip kritik siparişlere yönlendirerek 30 günlük tahmini ek brüt kârı (ROI) modeller.
* **Yönetici Çıktıları:** Tüm detayların yer aldığı sipariş listesini **CSV**, sermaye kaydırma özetini ise **Excel (.xlsx)** olarak tek tıkla dışa aktarır.

---

## Mimari

```text
stockthat/
├── app.py                  # Streamlit arayüzü, karar kartları ve etkileşimli tablolar
├── engine/
│   ├── mapper.py           # Otomatik sütun algılama ve JSON şablon yönetimi
│   ├── processor.py        # Veri doğrulama, temizleme ve şema standardizasyonu
│   ├── forecaster.py       # Günlük satış hızı, emniyet stoğu, ROP ve 30G tahmin
│   └── optimizer.py        # Nakit havuzu, tasfiye senaryosu ve Excel rapor üretimi
├── data/
│   └── sample_sales.csv    # Demo veri seti
└── tests/                  # Mapper, processor ve optimizer birim testleri
