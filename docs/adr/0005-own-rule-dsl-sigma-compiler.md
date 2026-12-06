# 0005. Kendi kural DSL'i; Sigma bu DSL'e derlenir

- Durum: Kabul edildi
- Tarih: 2026-12-06

## Bağlam

MVP'de 3 kural tipi (tek olay, pencere, bütünlük) gerekli. Sigma desteği P1'de isteniyor ama tam uyumluluk iddiası yapılmamalı.

## Karar

Pydantic ile doğrulanan YAML DSL (`rules/*.yaml`). P1'de desteklenen Sigma alt kümesi bu DSL'e derlenir; desteklenmeyen operatör açık hata verir.

## Değerlendirilen alternatif

Doğrudan Sigma motoru: kapsamı geniş, açıklanabilirliği düşük.

## Sonuçlar

Motor küçük ve test edilebilir kalır; Sigma desteği dürüst biçimde sınırlanır.
