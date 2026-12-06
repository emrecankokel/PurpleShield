# 0009. Senkron SQLAlchemy 2 + psycopg 3

- Durum: Kabul edildi
- Tarih: 2026-12-06

## Bağlam

API ve worker veritabanına yoğun erişiyor; hedef yük düşük (yerel lab).

## Karar

Senkron SQLAlchemy 2.0 oturumları; FastAPI senkron endpoint'leri thread pool'da çalıştırır. LISTEN/NOTIFY için psycopg 3.

## Değerlendirilen alternatif

Async SQLAlchemy: daha karmaşık hata ayıklama ve test, bu yükte ölçülebilir kazanç yok.

## Sonuçlar

Daha basit kod ve testler. Gerekirse ileride async'e geçiş modül bazında yapılabilir.
