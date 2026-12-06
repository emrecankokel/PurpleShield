# 0008. Sunucu taraflı oturum ve HttpOnly cookie

- Durum: Kabul edildi
- Tarih: 2026-12-06

## Bağlam

SPA aynı origin'den sunuluyor; oturumların iptal edilebilir olması ve token'ların XSS ile çalınamaması gerekiyor.

## Karar

Rastgele token `HttpOnly; Secure; SameSite=Strict` cookie'de, DB'de yalnızca SHA-256 hash'i. Double-submit CSRF token. Parolalar Argon2id.

## Değerlendirilen alternatif

localStorage'da JWT: iptal zor, XSS'e açık.

## Sonuçlar

Logout ve zorla oturum kapatma mümkün. Her istekte bir DB okuması (önemsiz maliyet).
