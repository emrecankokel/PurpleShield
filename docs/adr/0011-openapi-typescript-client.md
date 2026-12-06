# 0011. OpenAPI'den üretilen TypeScript istemcisi

- Durum: Kabul edildi
- Tarih: 2026-12-06

## Bağlam

Backend ve frontend arasındaki sözleşme tek geliştirici tarafından iki dilde tutuluyor; kayma riski yüksek.

## Karar

FastAPI OpenAPI şeması `docs/openapi.json`'a aktarılır; `openapi-typescript` ile tipler, `openapi-fetch` ile istemci üretilir. CI şema ile üretilmiş tiplerin güncel olduğunu kontrol eder.

## Değerlendirilen alternatif

Elle yazılmış tipler: sessizce eskir.

## Sonuçlar

Sözleşme kayması derleme hatası olarak yakalanır.
