# 0002. İş kuyruğu PostgreSQL'de (SKIP LOCKED + lease)

- Durum: Kabul edildi
- Tarih: 2026-12-06

## Bağlam

Değerlendirme, senaryo ve doğrulama işleri arka planda çalışmalı; worker çökerse iş kaybolmamalı, çift sonuç oluşmamalı (T07).

## Karar

`core.jobs` tablosu; `FOR UPDATE SKIP LOCKED` ile sahiplenme, `locked_until` ile süreli kilit (lease), heartbeat, üstel geri çekilmeli retry, `dead` durumu. Sonuç tablolarında `UNIQUE(job_id)`. `NOTIFY` ile uyandırma.

## Değerlendirilen alternatif

Redis + Celery: ek altyapı; iş durumu ile sonucun aynı transaction'da yazılamaması.

## Sonuçlar

Ek servis yok, tam transaction tutarlılığı. Yüksek iş hacminde Celery'e geçiş P1'de ölçümle değerlendirilir.
