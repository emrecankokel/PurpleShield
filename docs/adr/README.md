# Mimari karar kayıtları (ADR)

Biçim: Bağlam, Karar, Değerlendirilen alternatif, Sonuçlar. Yeni karar için `0000-template.md` kopyalanır.

| # | Karar | Durum |
|---|---|---|
| [0001](0001-modular-monolith.md) | Modüler monolit: api ve worker aynı kod tabanı | Kabul edildi |
| [0002](0002-postgres-job-queue.md) | İş kuyruğu PostgreSQL'de (SKIP LOCKED + lease) | Kabul edildi |
| [0003](0003-detection-queue-and-sql-windows.md) | Tespit: kuyruk tablosu ve SQL pencere sorguları | Kabul edildi |
| [0004](0004-deterministic-alert-dedup.md) | Deterministik uyarı tekilleştirme anahtarı | Kabul edildi |
| [0005](0005-own-rule-dsl-sigma-compiler.md) | Kendi kural DSL'i; Sigma bu DSL'e derlenir | Kabul edildi |
| [0006](0006-ground-truth-isolation.md) | Ground truth izolasyonu üç katmanda | Kabul edildi |
| [0007](0007-append-only-evidence.md) | Kanıt tabloları append-only | Kabul edildi |
| [0008](0008-server-side-sessions.md) | Sunucu taraflı oturum ve HttpOnly cookie | Kabul edildi |
| [0009](0009-sync-sqlalchemy.md) | Senkron SQLAlchemy 2 + psycopg 3 | Kabul edildi |
| [0010](0010-scenarios-use-real-ingestion.md) | Senaryo olayları gerçek ingestion API'sinden geçer | Kabul edildi |
| [0011](0011-openapi-typescript-client.md) | OpenAPI'den üretilen TypeScript istemcisi | Kabul edildi |
| [0012](0012-injectable-clock.md) | Enjekte edilebilir saat (Clock) | Kabul edildi |
