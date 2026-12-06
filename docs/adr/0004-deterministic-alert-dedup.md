# 0004. Deterministik uyarı tekilleştirme anahtarı

- Durum: Kabul edildi
- Tarih: 2026-12-06

## Bağlam

Bir olay grubu yeniden işlenirse (ör. çökme sonrası) aynı uyarı ikinci kez oluşmamalı.

## Karar

`dedup_key = sha256(rule_version_id | asset_id | group_key | floor(event_time / bucket))`, `alerts.dedup_key` UNIQUE.

## Değerlendirilen alternatif

Durum tabanlı bastırma (açık uyarı varsa ona ekle): yeniden işlemede tutarlılık uygulama mantığına bağlı kalır.

## Sonuçlar

Çift uyarıyı veritabanı garanti eder. Pencere sınırını aşan bir patlama en fazla iki uyarı üretebilir; bu dokümante edilir.
