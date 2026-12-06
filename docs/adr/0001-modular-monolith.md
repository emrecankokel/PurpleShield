# 0001. Modüler monolit: api ve worker aynı kod tabanı

- Durum: Kabul edildi
- Tarih: 2026-12-06

## Bağlam

Tek geliştirici, sınırlı süre. Değerlendirme, tespit ve doğrulama verileri aynı varlık kimliği üzerinden sıkı ilişkili ve çoğu işlem tek transaction gerektiriyor.

## Karar

Tek Python paketi (`purpleshield`), iki entrypoint: `api` (FastAPI) ve `worker`. Aynı Docker imajı, farklı komut. Modül sınırları import-linter ile korunur.

## Değerlendirilen alternatif

Mikroservisler: ağ üzerinden tutarlılık, dağıtık transaction ve operasyon yükü MVP için gereksiz.

## Sonuçlar

Basit dağıtım ve test. Servis ayrıştırması ancak ölçülmüş bir ihtiyaçla yapılır; modül sınırları bunu mümkün kılacak şekilde tutulur.
