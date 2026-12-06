# 0012. Enjekte edilebilir saat (Clock)

- Durum: Kabul edildi
- Tarih: 2026-12-06

## Bağlam

Pencere kuralları, gözlem süreleri ve gecikme ölçümleri zamana bağlı; testler kararsız olmamalı.

## Karar

Motorlar ve servisler zamanı bir `Clock` arayüzünden alır; testlerde sabit saat kullanılır.

## Değerlendirilen alternatif

Doğrudan `datetime.now()`: zamana bağlı testler kararsız ve yavaş olur.

## Sonuçlar

Deterministik testler; küçük bir ek soyutlama.
