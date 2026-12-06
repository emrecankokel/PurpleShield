# 0003. Tespit: kuyruk tablosu ve SQL pencere sorguları

- Durum: Kabul edildi
- Tarih: 2026-12-06

## Bağlam

Olay alımından uyarıya p95 ≤ 5 sn hedefi var. `id > checkpoint` okuması, geç commit eden transaction'ları atlayabilir.

## Karar

Olay alımı aynı transaction'da `telemetry.detection_queue`'ya yazar. Tespit döngüsü kuyruğu `SKIP LOCKED` ile alır, uyarıları yazar ve kuyruk satırlarını aynı transaction'da siler. Pencere kuralları `events(asset_id, event_type, event_time)` indeksine SQL sorgusu yapar.

## Değerlendirilen alternatif

Kafka/Flink gibi akış işleme: MVP hacmi (binlerce olay) için aşırı karmaşık.

## Sonuçlar

Boşluksuz ve tam-bir-kez işleme etkisi. Pencere sorgularının maliyeti Faz 2'de ölçülür.
