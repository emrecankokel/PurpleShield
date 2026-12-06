# 0006. Ground truth izolasyonu üç katmanda

- Durum: Kabul edildi
- Tarih: 2026-12-06

## Bağlam

Doğrulamanın geçerliliği, tespit motorunun senaryo bilgisini (scenario_id, beklenen kural, test etiketi) görmemesine bağlı. Bu projenin ana iddiası.

## Karar

(1) Senaryo verisi ayrı `validation` şemasında. (2) import-linter: tespit tarafı doğrulama modüllerini import edemez. (3) Sertleştirmede tespit döngüsü `validation` şemasına yetkisi olmayan ayrı DB rolüyle çalışır. Ek olarak normalizasyon şüpheli `attributes` anahtarlarını temizler.

## Değerlendirilen alternatif

Yalnızca kod disiplini: sessizce bozulabilir ve kanıtlanamaz.

## Sonuçlar

İzolasyon test ve CI ile kanıtlanabilir. Birden fazla DB rolü biraz yapılandırma ekler.
