# 0007. Kanıt tabloları append-only

- Durum: Kabul edildi
- Tarih: 2026-12-06

## Bağlam

Kural sürümleri ve doğrulama kanıtı geriye dönük değiştirilemez olmalı (SRS §6.1).

## Karar

`rule_versions`, `validation_results`, `audit_logs` üzerinde UPDATE/DELETE'i reddeden PostgreSQL trigger'ları.

## Değerlendirilen alternatif

Yalnızca uygulama seviyesinde kontrol: bir hata veya elle yapılan sorgu kanıtı bozabilir.

## Sonuçlar

Kanıt bütünlüğü uygulama hatalarından bağımsız. Düzeltmeler yeni kayıt olarak yapılır.
