# PurpleShield — Geliştirme Planı

> Sürüm 0.1 · 6 Aralık 2026 · Tek geliştirici
> Teknik ayrıntılar: [ARCHITECTURE.md](ARCHITECTURE.md). Gereksinim ve test kimlikleri (FR-xx, Txx) SRS'e aittir.

---

## 1. Yaklaşım

**Dikey dilim (walking skeleton).** Projenin özgün katkısı ve en büyük teknik riski `olay alımı → tespit → doğrulama` zincirinde. Bu zincir erkenden uçtan uca çalışır hale getirilir, diğer modüller etrafına eklenir.

**SRS §9'daki sıradan fark:** SRS'te 2. hafta "Red + ingestion". Bu planda Red Team kontrolleri 4. haftaya alındı, 2. ve 3. haftalar tamamen çekirdek zincire ayrıldı. Red modülü diğerlerinden bağımsız olduğu için kaydırmanın bir maliyeti yok. Buna karşılık zincirdeki bir tasarım hatası 2. haftada, düzeltmesi hâlâ ucuzken ortaya çıkar.

**Her faz şunlarla biter:**
- çalışan ve demo edilebilen bir sürüm (`v0.1.0-alpha.N` etiketi),
- o fazın kabul testleri yeşil,
- backend, test ve en az bir ekranlık UI birlikte (UI son haftaya bırakılmaz).

**Takvim:** SRS'teki 5 haftalık MVP korunur, üzerine **1 hafta tampon** eklenir. Frontend dahil bu kapsam tek kişi için iddialı; tampon bilinçli bir plan kalemidir.

---

## 2. Ön koşullar

| Araç | Durum (bu makinede) | Not |
|---|---|---|
| Git | 2.51 ✓ | |
| Docker Desktop + Compose | 29.6 / v5.3 ✓ | |
| Node.js | 22.19 ✓ | LTS |
| Python | 3.11 yerelde | Konteynerler 3.12 kullanır; yerel geliştirme için `uv` 3.12'yi kendisi kurar |
| uv | **kurulu değil** | `winget install astral-sh.uv` |

> ⚠️ **Repo konumu:** Proje şu an OneDrive altında ve yolunda Türkçe karakter var (`Masaüstü`). OneDrive'ın `node_modules`, `.venv` ve Postgres volume'larını senkronize etmeye çalışması dosya kilitlenmelerine ve ciddi yavaşlığa yol açar; ASCII dışı yollar da bazı araçlarda sorun çıkarır. Kodun `C:\dev\purpleshield` gibi OneDrive dışı bir klasörde tutulması önerilir (yedek GitHub olur).

---

## 3. Fazlar

### Faz 0 — Kurulum (1–2 gün)

- [x] Git repo + GitHub; `main` korumalı (ruleset: PR + 4 zorunlu kontrol), özellik dalları ve PR akışı; Conventional Commits
- [x] Dizin iskeleti (ARCHITECTURE §3), `LICENSE`, `.gitignore`, `.env.example`
- [x] Backend: `uv` projesi, FastAPI app factory, `/api/v1/health/live` ve `/ready`, ruff, mypy, pytest, import-linter
- [x] Frontend: Vite + React + TS (strict), Tailwind, oxlint, Vitest
- [x] `compose.yaml`: `db`, `api`, `worker`, `web` + `edge`/`core`/`lab` ağları
- [x] CI (GitHub Actions): lint → typecheck → test (Postgres servisiyle) → build; gitleaks
- [x] `docs/adr/` altında ilk ADR'ler (ARCHITECTURE §15)

**Kabul:** `docker compose up` sonrası `http://127.0.0.1:8080` açılıyor, health 200 dönüyor; CI yeşil.

### Faz 1 — Temel altyapı (Hafta 1) · FR-01, FR-02

- [x] Alembic + PostgreSQL şemaları (`core`, `telemetry`, `assessment`, `detection`, `validation`); ortak model tabanı (UUID, UTC zaman damgaları)
- [x] `users`, `roles`, `user_roles`, `sessions`; Argon2id; `login` / `logout` / `me`; CSRF; giriş hız sınırı ve kilit
- [x] İzin sabitleri + rol→izin eşlemesi + `require()` bağımlılığı; **tüm route'ları dolaşan izin kapsama testi**
- [x] Audit servisi; 401/403 dahil kayıt; append-only trigger
- [x] Varlıklar: kayıt, kapsam onayı (admin), `expires_at`, 409 kuralları
- [x] İş kuyruğu: tablo, sahiplenme/lease/heartbeat/retry/`dead`, `NOTIFY`; worker iskeleti ve `noop` işi
- [x] Hata gövdesi, `request_id` middleware'i, structlog + maskeleme, `Clock` soyutlaması
- [x] CLI: `migrate`, `create-admin`, `create-user`, `openapi` *(`seed`, demo verisi oluştuğunda eklenecek)*
- [ ] UI: giriş, rol bazlı yerleşim, varlık listesi ve onay ekranı, üretilmiş API istemcisi

**Kabul:** T01 (yetkisiz rol ve kapsam dışı hedef reddedilir, audit kaydı oluşur). İş kuyruğu için T07'nin temel hali: lease süresi dolan iş başka worker tarafından alınır.
*Backend kabulü karşılandı:* `tests/test_assets.py` (`test_t01_*`) ve `tests/test_worker.py` (`test_t07_*`).

### Faz 2 — Telemetri ve tespit (Hafta 2) · FR-05, FR-06, FR-07 (uyarı)

- [ ] `agents` + token üretimi/döndürme (CLI + admin UI), `agent_assets`
- [ ] Olay şeması v1 (Pydantic) + normalizasyon (kaynak eşleyicileri, attributes temizleme)
- [ ] `POST /events/batch`: boyut sınırları, olay bazında sonuç, `ON CONFLICT`, `raw_events`/`events` ayrımı, `ingest_errors`, `detection_queue`
- [ ] Kural DSL'i (Pydantic) + `rules sync` + `rule_versions` append-only
- [ ] Değerlendiriciler: `single_event`, `window_count`, `window_distinct`, `integrity`
- [ ] Tespit döngüsü: kuyruk sahiplenme, kural önbelleği, `alerts` + `alert_events`, `dedup_key`
- [ ] Üç kural: PS-R-001, PS-R-002, PS-R-003. Her biri için pozitif ve negatif fixture, tablo güdümlü testler
- [ ] `lab/generator` CLI (fixture → ingestion)
- [ ] `GET /events`, `GET /alerts` (cursor + filtre), `GET /rules`, sürüm geçmişi
- [ ] UI: Blue Team; olay akışı (polling), uyarı listesi, kanıt olaylarıyla uyarı ayrıntısı, kural görüntüleme
- [ ] **Erken performans ölçümü:** 1.000 olay, pipeline gecikmesi; pencere sorgularının maliyeti görülür

**Kabul:** T02 (1.000 geçerli olay kayıpsız saklanır, duplicate ve bozuk kayıtlar doğru işlenir), T03 (pozitif fixture uyarı üretir, negatif üretmez).
**Demo:** generator PS-01 olaylarını gönderir, uyarı birkaç saniye içinde arayüzde görünür.

### Faz 3 — Doğrulama ve retest (Hafta 3) · FR-04, FR-08, FR-09

- [ ] Senaryo YAML şeması + `scenarios sync`; PS-01/02/03 ve negatif ikizleri PS-01N/02N/03N
- [ ] `lab-simulator` ajanı + `synthetic_replay` sürücüsü (gerçek ingestion API'si üzerinden) + `run_ground_truth`
- [ ] `lab-fim-agent` container'ı + paylaşımlı volume + heartbeat; `lab_file_mutation` sürücüsü (`cleanup` ile)
- [ ] Run'lar: `POST /runs`, iptal, durum makinesi, varlık başına tek aktif run
- [ ] `validate_run` işi: telemetri kontrolü → uyarı eşleştirme → sonuç/sınıflandırma → gecikme → gap
- [ ] Retest + `GET /runs/{id}/comparison`; gap yaşam döngüsü
- [ ] Kural düzenleme: `PATCH /rules/{id}` yeni sürüm oluşturur; `POST /rules/dry-run`; UI'da YAML düzenleyici + sunucu doğrulaması
- [ ] UI: Purple Team; senaryo kataloğu, run zaman çizelgesi (olaylar, uyarılar, sonuç), gap listesi, önce/sonra karşılaştırma

**Kabul:** T04 (Detected / Not detected / Inconclusive doğru ayrışır; Inconclusive, FIM ajanı durdurularak test edilir), T05 (kural sürümü değişince önce/sonra sonuçları izlenebilir).
**Demo — SRS §3.4 kullanıcı yolculuğu:** PS-R-001 v1 bilinçli olarak zayıf eşikle gelir (ör. 5 dk'da 20 başarısız deneme). PS-01 çalışır → *Not detected* → gap açılır → Blue Analyst eşiği 5'e çeker (v2) → retest → *Detected*. Önce/sonra gecikme ve kural sürümü karşılaştırması gösterilir.

### Faz 4 — Red Team ve incident (Hafta 4) · FR-03, FR-07 (incident)

- [ ] `lab-ca`, `lab-web-good`, `lab-web-weak`
- [ ] `safe_http` + testler: özel IP / metadata adresi, DNS rebinding, yönlendirme, zaman aşımı, gövde sınırı
- [ ] Kontroller: HDR-001…007, TLS-001…004 (TLS-005 best-effort), envanter
- [ ] `assessment` işi, `POST /assessments`, bulgular + maskelenmiş kanıt, bulgu durumu
- [ ] Incident'lar: uyarılardan oluşturma, `open → investigating → contained → closed`, sahip atama
- [ ] UI: Red Team (varlıklar, değerlendirme başlatma, iş durumu, bulgular, geçmiş) ve incident ekranları

**Kabul:** `lab-web-weak` için beklenen bulgu seti ve `lab-web-good` için "yüksek önemde bulgu yok" altın testleri; kapsam dışı ve onaysız hedef reddi (T01 genişletmesi).

### Faz 5 — Dashboard, sertleştirme ve MVP sürümü (Hafta 5) · FR-10

- [ ] `GET /reports/summary` + CSV; Overview: tespit oranı, gecikme p50/p95, açık incident'lar, önem derecesine göre bulgular, trend
- [ ] **T06:** 1.000 olaylık ölçüm scripti; p95 pipeline gecikmesi ve hata oranı, donanım bilgisiyle `docs/test-evidence/`
- [ ] **T07:** iş ortasında worker öldürülür; iş kaybolmaz, çift sonuç oluşmaz (otomatik entegrasyon testi)
- [ ] Ground truth için ayrı DB rolü (tespit döngüsünün `validation` şemasına yetkisi yok)
- [ ] CI'a güvenlik: `pip-audit`, `npm audit`, bandit/semgrep; bağımlılıklar kilitli
- [ ] Yedekleme ve geri yükleme denemesi (`pg_dump` / `pg_restore`)
- [ ] Dokümantasyon: README (kurulum + 5 dakikalık demo akışı), `docs/openapi.json`, STRIDE tehdit modeli, test kanıtı, ekran görüntüleri, demo videosu
- [ ] `v0.1.0` etiketi + GitHub Release

**Kabul:** T01–T07 yeşil ve kanıtları `docs/test-evidence/` altında.

### Hafta 6 — Tampon

Aşan işler, hata düzeltmeleri, demo provası. Erken biterse P1'e geçilir.

### Faz 6 — P1 (Hafta 7+)

Portföy değeri / emek oranına göre önerilen sıra:

1. **ATT&CK kapsam matrisi** (FR-13): ucuz, görsel etkisi yüksek
2. **Sigma alt kümesi → DSL derleyicisi** (FR-12)
3. **Linux (auditd/journald) ve Sysmon bağlayıcıları** (FR-12): ayrı VM'lerle
4. **PDF raporu ve bildirimler** (FR-13)
5. **NVD/CVE zenginleştirme** (FR-11): kontrollü egress'i olan ayrı `enricher` servisi
6. **WebSocket ile canlı uyarılar**
7. **AI asistanı** (FR-14): salt okunur, maskelenmiş kanıt; loglar güvensiz girdi kabul edilir (prompt injection), araç çalıştırma ve kural etkinleştirme yetkisi yok

---

## 4. İzlenebilirlik

| Gereksinim | Faz | Test |
|---|---|---|
| FR-01 oturum, RBAC, audit | 1 | T01, izin kapsama testi |
| FR-02 varlık ve kapsam | 1 | T01 |
| FR-03 HTTP/TLS kontrolleri | 4 | altın testler, safe_http testleri |
| FR-04 senaryo kataloğu, run, iptal | 3 | T04 |
| FR-05 olay alımı | 2 | T02 |
| FR-06 sürümlü kurallar | 2 | T03 |
| FR-07 uyarı ve incident | 2, 4 | T03, incident testleri |
| FR-08 eşleştirme ve gecikme | 3 | T04, T06 |
| FR-09 gap ve retest | 3 | T05 |
| FR-10 dashboard ve CSV | 5 | rapor testleri |
| — iş güvenilirliği | 1, 5 | T07 |

---

## 5. Riskler

| Risk | Etki | Önlem |
|---|---|---|
| Kapsam tek kişi için büyük | Gecikme | Dikey dilim, tampon hafta, aşağıdaki kesme listesi |
| Pencere sorguları yavaş | p95 hedefi kaçar | Faz 2'de erken ölçüm, indeksler, gerekirse bellek içi pencere önbelleği |
| Ground truth sızıntısı | Doğrulama sonuçları geçersiz | Ayrı şema, import-linter, attributes temizleme, ayrı DB rolü |
| Zamana bağlı testlerin kararsızlığı | Güvenilmez CI | Enjekte edilebilir `Clock`, sabit zamanlı fixture'lar |
| OneDrive ve Windows yol sorunları | Yavaş build, kilitli dosyalar | Repo OneDrive dışında; Docker volume'ları adlandırılmış |
| Portföyde abartılı iddia | Güvenilirlik kaybı | Ölçümler koşullarıyla raporlanır; sentetik verinin sınırları README'de açıkça yazar |

**Takvim kayarsa kesme sırası** (üstteki önce kesilir):
1. Incident yönetimi yalnızca durum alanına iner
2. Envanter kontrolü sadeleşir
3. Overview'daki trend grafiği çıkar
4. PS-03 gerçek FIM ajanı yerine sentetik olaylarla çalışır
5. Kural düzenleme arayüzü yalnızca YAML yüklemeye iner

**Kesilmeyecekler:** T01–T05, ground truth izolasyonu, retest karşılaştırması. Bunlar projenin ana iddiasıdır.

---

## 6. "Bitti" tanımı

Bir iş ancak şunların hepsi sağlanınca biter:
- kod + birim/entegrasyon testi + gerekiyorsa migration,
- OpenAPI ve üretilmiş frontend tipleri güncel,
- durum değiştiren her işlem audit'e yazılıyor ve bir izin kontrolünden geçiyor,
- gerekiyorsa UI,
- CI yeşil.

---

## 7. Hemen sonraki adımlar

1. Repo konumuna karar ver (öneri: `C:\dev\purpleshield`), `uv`'yi kur.
2. Lisansı ve kod/UI dilini seç (öneri: MIT; kod, commit ve UI İngilizce, README İngilizce + Türkçe).
3. Faz 0 iskeletini kur; ilk commit'te `docs/` (bu plan, mimari ve SRS) yer alsın.
