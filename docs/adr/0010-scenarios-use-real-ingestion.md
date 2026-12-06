# 0010. Senaryo olayları gerçek ingestion API'sinden geçer

- Durum: Kabul edildi
- Tarih: 2026-12-06

## Bağlam

Sentetik senaryo olayları doğrudan veritabanına yazılırsa uçtan uca yol test edilmemiş olur.

## Karar

Senaryo sürücüleri `lab-simulator` ajanı olarak `POST /api/v1/events/batch` çağırır; ground truth ayrı tabloya yazılır.

## Değerlendirilen alternatif

Doğrudan DB yazımı: daha hızlı ama ingestion doğrulamasını atlar.

## Sonuçlar

Doğrulama sonuçları gerçek veri yolunu kapsar. Simülatör ajanı için bir token yönetimi gerekir.
