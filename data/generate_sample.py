"""Generate realistic 180-day sample sales & inventory data for 50 SKUs."""

from __future__ import annotations

from pathlib import Path
import numpy as np
import pandas as pd


CATEGORIES: dict[str, list[tuple[str, float, float]]] = {
    "Elektronik": [
        ("Kablosuz Bluetooth Kulaklık", 420.0, 899.0),
        ("USB-C Hızlı Şarj Adaptörü 65W", 240.0, 549.0),
        ("Mekanik Oyuncu Klavyesi RGB", 680.0, 1490.0),
        ("Ergonomik Kablosuz Mouse", 210.0, 479.0),
        ("10000mAh Taşınabilir Powerbank", 290.0, 649.0),
        ("Akıllı Saat Silikon Kordon Seti", 95.0, 249.0),
        ("4K HDMI Örgülü Kablo 2m", 85.0, 199.0),
        ("Laptop Soğutucu Stand Alüminyum", 350.0, 749.0),
        ("Masaüstü Ring Light LED 10 inç", 260.0, 589.0),
        ("Wi-Fi 6 Menzil Genişletici", 510.0, 1099.0),
        ("Akıllı Priz Enerji Ölçerli", 180.0, 399.0),
        ("Araç İçi Mıknatıslı Telefon Tutucu", 110.0, 259.0),
        ("Bluetooth Hoparlör Suya Dayanıklı", 490.0, 1050.0),
    ],
    "Ev & Yaşam": [
        ("Çift Cidarlı Borosilikat Kahve Bardağı", 120.0, 289.0),
        ("Paslanmaz Çelik Termos 750ml", 230.0, 529.0),
        ("Bambu Çok Amaçlı Mutfak Düzenleyici", 145.0, 329.0),
        ("Mikrofiber Temizlik Bezi 6'lı Set", 65.0, 159.0),
        ("Aromaterapi Ultrasonik Hava Nemlendirici", 310.0, 699.0),
        ("Pamuklu Çift Kişilik Nevresim Takımı", 460.0, 999.0),
        ("Silikon Airfryer Pişirme Kalıbı", 75.0, 179.0),
        ("Vakumlu Erzak Saklama Kabı Seti", 280.0, 619.0),
        ("Dekoratif Soyalı Mum Lavanta", 90.0, 219.0),
        ("Katlanabilir Çamaşır Sepeti", 165.0, 369.0),
        ("Seramik French Press 600ml", 215.0, 489.0),
        ("Kaymaz Tabanlı Banyo Paspas Seti", 190.0, 429.0),
        ("Otomatik Sıvı Sabunluk Sensörlü", 245.0, 549.0),
    ],
    "Tekstil": [
        ("Oversize %100 Pamuk Basic Tişört", 130.0, 319.0),
        ("Slim Fit Esnek Chino Pantolon", 340.0, 749.0),
        ("Kapüşonlu Kalın Şardonlu Sweatshirt", 290.0, 649.0),
        ("Bambu Erkek Çorap 5'li Kutu", 85.0, 199.0),
        ("Su İtici Rüzgarlık Mevsimlik Mont", 540.0, 1190.0),
        ("Modal Kumaş Kadın Pijama Takımı", 310.0, 689.0),
        ("Polar Boyunluk & Bere Kışlık Set", 95.0, 229.0),
        ("Keten Karışımlı Kısa Kollu Gömlek", 260.0, 579.0),
        ("Spor Tayt Yüksek Bel Toparlayıcı", 220.0, 499.0),
        ("Unisex Kanvas Sırt Çantası", 275.0, 619.0),
        ("Penye Bebek Body 3'lü Paket", 140.0, 329.0),
        ("Kaşmir Dokulu Şal Atkı", 175.0, 399.0),
    ],
    "Kozmetik": [
        ("Hyaluronik Asit Nemlendirici Serum 30ml", 160.0, 389.0),
        ("SPF 50+ Güneş Koruyucu Yüz Kremi", 195.0, 459.0),
        ("C Vitamini Aydınlatıcı Tonik 200ml", 140.0, 329.0),
        ("Sülfatsız Argan Yağlı Şampuan 400ml", 125.0, 289.0),
        ("Niacinamide Gözenek Sıkılaştırıcı Serum", 155.0, 369.0),
        ("Suya Dayanıklı Hacim Veren Maskara", 135.0, 319.0),
        ("Doğal Peeling Kahve & Hindistan Cevizi", 110.0, 259.0),
        ("Onarıcı Gece Dudak Maskesi", 85.0, 199.0),
        ("Micellar Makyaj Temizleme Suyu 400ml", 95.0, 229.0),
        ("Biberiye Özlü Saç Bakım Yağı 100ml", 145.0, 339.0),
        ("Aloe Vera Yatıştırıcı Vücut Jeli", 90.0, 219.0),
        ("Mat Likit Ruj Doğal Nude Ton", 115.0, 269.0),
    ],
}


def generate_sample_sales(
    output_path: Path | None = None,
    days: int = 180,
    seed: int = 42,
) -> pd.DataFrame:
    """Generate 180 days of daily sales data across 50 SKUs and save to CSV."""
    rng = np.random.default_rng(seed)

    if output_path is None:
        output_path = Path(__file__).resolve().parent / "sample_sales.csv"
    output_path.parent.mkdir(parents=True, exist_ok=True)

    end_date = pd.Timestamp.today().normalize()
    date_index = pd.date_range(end=end_date, periods=days, freq="D")

    # Build 50-SKU catalog
    catalog: list[dict[str, object]] = []
    sku_counter = 1
    for category, items in CATEGORIES.items():
        for product_name, unit_cost, selling_price in items:
            catalog.append(
                {
                    "sku": f"SKU-{sku_counter:03d}",
                    "product_name": product_name,
                    "category": category,
                    "unit_cost": round(float(unit_cost), 2),
                    "selling_price": round(float(selling_price), 2),
                }
            )
            sku_counter += 1

    assert len(catalog) == 50, f"Expected 50 SKUs, got {len(catalog)}"

    # Assign intentional inventory scenarios:
    # 0..7   (8 SKUs): Dead stock -> 0 sales in last 45 days, significant stock remaining
    # 8..19  (12 SKUs): Critical stock -> stock <= ~2-4 days of demand (will run out in < 5 days)
    # 20..27 (8 SKUs): Overstock -> DOI > 90 days
    # 28..49 (22 SKUs): Healthy -> balanced stock above ROP and <= 90 days DOI
    indices = np.arange(len(catalog))
    rng.shuffle(indices)

    dead_stock_idx = set(indices[:8])
    critical_stock_idx = set(indices[8:20])
    overstock_idx = set(indices[20:28])

    rows: list[dict[str, object]] = []

    for idx, item in enumerate(catalog):
        lead_time = int(rng.integers(3, 22))  # 3 to 21 days inclusive

        if idx in dead_stock_idx:
            # Sold sporadically in the earlier window (days 0..134), zero in last 45 days
            base_rate = float(rng.uniform(0.8, 3.0))
            daily_sales = np.zeros(days, dtype=int)
            active_days = days - 45
            # Taper off before day active_days
            decay = np.linspace(1.2, 0.2, active_days)
            daily_sales[:active_days] = rng.poisson(base_rate * decay)
            current_stock = int(rng.integers(35, 160))

        elif idx in critical_stock_idx:
            # Healthy/growing demand, with low remaining stock (< 5 days of cover)
            base_rate = float(rng.uniform(4.0, 14.0))
            # Slight upward trend in recent 7 days to trigger urgent reorder
            trend = np.linspace(0.85, 1.25, days)
            weekday_boost = np.array(
                [1.15 if d.weekday() >= 4 else 0.95 for d in date_index]
            )
            lam = base_rate * trend * weekday_boost
            daily_sales = rng.poisson(lam)
            # Estimate recent daily avg so stock runs out within 1 to 4.5 days
            recent_avg = max(float(np.mean(daily_sales[-30:])), 1.0)
            target_days_cover = float(rng.uniform(1.0, 4.2))
            current_stock = max(1, int(round(recent_avg * target_days_cover)))

        elif idx in overstock_idx:
            # Moderate/low demand with excessive stock (DOI between 110 and 220 days)
            base_rate = float(rng.uniform(1.5, 5.0))
            weekday_boost = np.array(
                [1.1 if d.weekday() >= 4 else 0.96 for d in date_index]
            )
            daily_sales = rng.poisson(base_rate * weekday_boost)
            recent_avg = max(float(np.mean(daily_sales[-30:])), 1.0)
            target_doi = float(rng.uniform(110.0, 210.0))
            current_stock = int(round(recent_avg * target_doi))

        else:
            # Healthy: sufficient buffer above ROP, below 90 DOI (roughly 25-65 days cover)
            base_rate = float(rng.uniform(2.5, 11.0))
            seasonality = 1.0 + 0.15 * np.sin(np.linspace(0, 3 * np.pi, days))
            weekday_boost = np.array(
                [1.15 if d.weekday() >= 4 else 0.95 for d in date_index]
            )
            daily_sales = rng.poisson(base_rate * seasonality * weekday_boost)
            recent_avg = max(float(np.mean(daily_sales[-30:])), 1.0)
            recent_std = float(np.std(daily_sales[-180:]))
            approx_rop = recent_avg * lead_time + 1.65 * recent_std * np.sqrt(lead_time)
            target_days = float(rng.uniform(28.0, 62.0))
            current_stock = max(
                int(np.ceil(approx_rop * 1.25)),
                int(round(recent_avg * target_days)),
            )
            # Keep healthy items strictly <= 85 days cover so they don't cross 90 DOI
            max_healthy_stock = int(recent_avg * 82.0)
            if max_healthy_stock > int(np.ceil(approx_rop * 1.1)):
                current_stock = min(current_stock, max_healthy_stock)

        for d, units in zip(date_index, daily_sales):
            rows.append(
                {
                    "date": d.strftime("%Y-%m-%d"),
                    "sku": item["sku"],
                    "product_name": item["product_name"],
                    "category": item["category"],
                    "units_sold": int(units),
                    "current_stock": int(current_stock),
                    "unit_cost": item["unit_cost"],
                    "selling_price": item["selling_price"],
                    "lead_time_days": lead_time,
                }
            )

    df = pd.DataFrame(rows)
    df.to_csv(output_path, index=False, encoding="utf-8-sig")
    print(
        f"Generated {len(df):,} rows for {df['sku'].nunique()} SKUs "
        f"({df['date'].min()} -> {df['date'].max()}) at: {output_path}"
    )
    return df


if __name__ == "__main__":
    generate_sample_sales()
