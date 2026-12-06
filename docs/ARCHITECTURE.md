# PurpleShield — Teknik Mimari

> Sürüm 0.1 (taslak) · 6 Aralık 2026
> Kaynak: `PurpleShield_Proje_Dokumantasyonu.docx` (SRS v0.1). Bu doküman SRS'i tekrar etmez; SRS'in **nasıl** uygulanacağını tanımlar ve SRS'te açık kalan noktaları karara bağlar. Bölüm numaralarına SRS'teki karşılıkları `[SRS §x]` ile verilmiştir.

---

## 1. Mimari ilkeler

1. **Modüler monolit, iki process.** Tek Python kod tabanı; `api` (FastAPI) ve `worker` aynı paketten iki farklı entrypoint ile çalışır. Servis ayrıştırması yalnızca ölçülmüş bir ihtiyaç olursa yapılır. `[SRS §5]`
2. **Saf motorlar.** Tespit, doğrulama ve değerlendirme (check) motorları FastAPI ve SQLAlchemy'den bağımsız saf Python'dur. Girdi alır, karar döndürür; I/O'yu çağıran katman yapar. Bu sayede fixture'larla birim testi kolaydır.
3. **Ground truth izolasyonu zorunlu, rica değil.** Tespit motoru senaryo bilgisini *göremez*: kod seviyesinde (import kuralları), veri seviyesinde (ayrı şema), ve sertleştirme aşamasında veritabanı rolü seviyesinde engellenir. `[SRS §4.1]`
4. **Her yazma idempotent.** Olay alımı (UNIQUE dış kimlik), işler (idempotency_key + lease), uyarılar (deterministik `dedup_key`), doğrulama sonuçları (`UNIQUE(run_id)`). Bir işin iki kez çalışması asla çift sonuç üretmez. `[SRS T07]`
5. **Kanıt değiştirilemez.** `rule_versions`, `validation_results`, `audit_logs` append-only'dir; UPDATE/DELETE veritabanı trigger'ı ile reddedilir. `[SRS §6.1]`
6. **Güvenli varsayılanlar.** Lab ağı ve worker internete çıkamaz; her endpoint açıkça bir izin bildirir (bildirmeyen route CI'da test hatası verir); tüm zamanlar UTC.

---

## 2. Bileşen görünümü

```mermaid
flowchart LR
    subgraph edge["edge ağı (host: 127.0.0.1:8080)"]
        WEB["web<br/>nginx: React build + /api proxy"]
    end
    subgraph core["core ağı (internal)"]
        API["api<br/>FastAPI /api/v1"]
        WRK["worker<br/>job runner + detection loop"]
        DB[("PostgreSQL<br/>core · telemetry · assessment<br/>detection · validation")]
    end
    subgraph lab["lab ağı (internal, internete kapalı)"]
        GOOD["lab-web-good<br/>doğru başlıklar, geçerli TLS"]
        WEAK["lab-web-weak<br/>eksik başlık, süresi dolmuş TLS"]
        FIM["lab-fim-agent<br/>dosya hash izleyici"]
    end

    Browser((Tarayıcı)) --> WEB --> API
    API <--> DB
    WRK <--> DB
    FIM -- "POST /events/batch (agent token)" --> API
    WRK -- "senaryo olayları (simülatör ajanı)" --> API
    WRK -- "salt okunur HTTP/TLS kontrolleri" --> GOOD & WEAK
    WRK -- "kontrollü dosya değişikliği (paylaşımlı volume)" --> FIM
```

### 2.1 Container'lar (Docker Compose)

| Servis | Ağlar | Sorumluluk |
|---|---|---|
| `web` | edge, core | React build'i sunar, `/api` isteklerini `api`'ye proxy'ler, CSP ve güvenlik başlıklarını ekler. Host'a yalnızca `127.0.0.1:8080` açılır. Dış dünyaya bakan tek container budur. |
| `api` | core, lab | REST API, auth, RBAC, olay alımı. Lab ajanlarının olay gönderebilmesi için lab ağında da bulunur. Yalnızca iç ağlarda olduğu için **internet erişimi yoktur**. |
| `worker` | core, lab | İş kuyruğu (değerlendirme, senaryo, doğrulama, rapor) ve sürekli çalışan tespit döngüsü. **İnternet erişimi yok.** |
| `db` | core | PostgreSQL 17. Host'a açılmaz (dev profilinde isteğe bağlı `127.0.0.1:5432`). |
| `lab-ca` | — | Tek seferlik: lab kök CA'sı ve geçerli/süresi dolmuş/yanlış host sertifikalarını üretir (volume'a yazar). |
| `lab-web-good` / `lab-web-weak` | lab | Red Team kontrollerinin hedefleri. |
| `lab-fim-agent` | lab | İzlenen dizini periyodik hash'ler, `file.hash_observed` olayı ve heartbeat gönderir. |
| `juice-shop` (profil: `juice`) | lab | İsteğe bağlı eğitim hedefi `[SRS §8.1]`. |

`core` ve `lab` ağları `internal: true` tanımlanır: bu ağlardaki container'ların dış ağa çıkışı yoktur. `edge` ağında yalnızca `web` bulunur; `api`, `worker` ve `db` dışarıya çıkamaz. Böylece SSRF koruması uygulama seviyesinde atlatılsa bile ağ seviyesinde ikinci bir bariyer kalır. P1'de NVD gibi dış API'ler gerektiğinde yalnızca bu işe ayrılmış bir `enricher` servisi kontrollü egress alır.

---

## 3. Kod organizasyonu

```
purpleshield/
├─ backend/
│  ├─ pyproject.toml              # uv ile yönetilir, uv.lock commit edilir
│  ├─ migrations/                 # Alembic
│  └─ src/purpleshield/
│     ├─ main.py                  # FastAPI app factory
│     ├─ worker_main.py           # worker entrypoint (job runner + detection loop)
│     ├─ cli.py                   # create-admin, rules sync, scenarios sync, seed
│     ├─ core/                    # config, db, security, rbac, audit, errors, logging, clock
│     ├─ engines/                 # SAF PYTHON — fastapi/sqlalchemy import etmez
│     │  ├─ normalization/        # Event schema v1 + kaynak eşleyicileri
│     │  ├─ detection/            # kural şeması, değerlendiriciler, dedup
│     │  ├─ validation/           # eşleştirme, sonuç kararı, metrikler
│     │  └─ checks/               # safe_http (SSRF koruması), headers, tls, inventory
│     ├─ modules/                 # özellik modülleri: models · schemas · repository · service · router
│     │  ├─ auth/ users/ assets/ agents/ jobs/ audit/
│     │  ├─ assessments/ findings/
│     │  ├─ events/ rules/ alerts/ incidents/
│     │  ├─ scenarios/ runs/ validation/ gaps/
│     │  └─ reports/
│     └─ worker/
│        ├─ runner.py             # iş sahiplenme döngüsü
│        ├─ detection_loop.py
│        ├─ handlers/             # assessment, scenario_run, validate_run, report
│        └─ drivers/              # synthetic_replay, lab_file_mutation
│  └─ tests/                      # unit/ integration/ (Postgres'e karşı)
├─ frontend/                      # Vite + React + TS
├─ lab/                           # ca/, web-good/, web-weak/, fim-agent/, scenarios/, fixtures/, generator/
├─ rules/                         # sürümlü tespit kuralları (YAML) — DB'ye `rules sync` ile yüklenir
├─ tests/e2e/                     # Playwright uçtan uca senaryolar + perf/ ölçüm scriptleri
├─ docs/                          # mimari, API, test kanıtı, tehdit modeli, ADR'ler
├─ .github/workflows/
├─ compose.yaml · .env.example · README.md · LICENSE
```

**SRS §9.1'den sapma:** SRS'te `worker/` ayrı bir üst klasör. Worker; modelleri, servisleri ve motorları API ile paylaştığı için aynı paketin ikinci entrypoint'i yapıldı (aynı Docker imajı, farklı komut). Ayrı klasör, paylaşılan kodun kopyalanmasına ya da paketler arası bağımlılık karmaşasına yol açardı. Birim/entegrasyon testleri `backend/tests` altında kodla birlikte durur; üst düzey `tests/` yalnızca uçtan uca ve performans testleri içindir.

### 3.1 Modül sınırları (CI'da `import-linter` ile zorlanır)

| Sözleşme | Kural |
|---|---|
| Saf motorlar | `purpleshield.engines` → `fastapi`, `sqlalchemy`, `purpleshield.modules` import edemez. |
| Ground truth izolasyonu | `engines.detection`, `modules.events`, `modules.rules`, `modules.alerts`, `worker.detection_loop` → `engines.validation`, `modules.scenarios`, `modules.runs`, `modules.validation`, `modules.gaps` import edemez. |
| Katmanlar | `router` → `service` → `repository` → `models` (ters yön yasak). |

---

## 4. Kritik akışlar

### 4.1 Olay alımı ve tespit

```mermaid
sequenceDiagram
    autonumber
    participant A as Ajan (FIM / simülatör)
    participant API as api: POST /events/batch
    participant DB as PostgreSQL
    participant D as worker: detection loop

    A->>API: Bearer psa_… + en fazla 500 olay
    API->>API: token → agent, asset yetkisi, boyut/şema doğrulama
    API->>DB: TX: raw_events + events (ON CONFLICT DO NOTHING)<br/>+ detection_queue + ingest_errors
    API->>DB: pg_notify('events_ingested') — commit ile teslim edilir
    API-->>A: 200 {accepted, duplicates, rejected[{index, error_code}]}
    DB-->>D: NOTIFY (yedek: 1 sn polling)
    D->>DB: TX başla: detection_queue'dan 500 satır<br/>FOR UPDATE SKIP LOCKED
    D->>D: aktif kural sürümleri × olaylar → eşleşmeler
    D->>DB: pencere sorguları (events, asset_id+event_time indeksi)
    D->>DB: alerts ON CONFLICT(dedup_key) + alert_events<br/>+ kuyruk satırlarını sil → COMMIT
```

- **Tam-bir-kez etkisi:** kuyruktan silme ile uyarı yazımı aynı transaction'dadır. Worker commit'ten önce çökerse transaction geri alınır, satırlar kuyrukta kalır ve tekrar işlenir; deterministik `dedup_key` çift uyarıyı DB seviyesinde engeller.
- **Neden ayrı kuyruk tablosu?** `events.id > son_checkpoint` tarzı bir okuma, sıra numarası alıp geç commit eden transaction'ları atlayabilir. Kuyruk tablosu + `SKIP LOCKED` bu boşluk problemini tamamen ortadan kaldırır.
- **Zaman kabulü:** `event_time`, `received_at − 7 gün` ile `received_at + 5 dk` dışındaysa olay reddedilir (`EVENT_TIME_OUT_OF_RANGE`).
- **Sızıntı koruması:** normalizasyon, `attributes` içindeki `scenario*`, `test*`, `label*`, `expected*`, `ground_truth*` anahtarlarını kaldırır ve olayı `ingest_errors`'a uyarı olarak kaydeder.

### 4.2 Senaryo çalıştırma, doğrulama ve retest

```mermaid
sequenceDiagram
    autonumber
    participant U as Red/Purple Analyst
    participant API as api
    participant W as worker
    participant DB as PostgreSQL

    U->>API: POST /runs {scenario_id, asset_id}
    API->>DB: kapsam onaylı + süresi geçmemiş mi? varlıkta aktif run var mı? (409)
    API->>DB: simulation_run(pending) + job(scenario_run)
    API-->>U: 202 {run_id, job_id}
    W->>DB: job sahiplen (lease)
    W->>W: driver.execute(): olayları üret / dosyayı değiştir
    W->>API: olaylar simülatör ajanı olarak gerçek ingestion yolundan
    W->>DB: run_ground_truth kayıtları, run → observing<br/>+ job(validate_run, run_after = ended_at + gözlem penceresi)
    Note over W,DB: Bu sırada tespit döngüsü olayları<br/>senaryodan habersiz değerlendirir
    W->>DB: validate_run: telemetri kontrolü → uyarı eşleştirme → karar
    W->>DB: validation_result + validation_alerts (+ gerekirse security_gap)
    U->>API: POST /runs/{id}/retest → parent_run_id = id ile yeni run
    U->>API: GET /runs/{id}/comparison → önce/sonra sonuç, gecikme, kural sürümü
```

**Run durumları:** `pending → running → observing → evaluating → completed` · yan çıkışlar `failed`, `cancelled`. Bir varlıkta aynı anda tek aktif run olabilir (kısmi UNIQUE indeks); bu, iki senaryonun telemetrisinin birbirine karışmasını engeller.

---

## 5. İş altyapısı (PostgreSQL kuyruğu)

```sql
-- Sahiplenme: kuyruktaki ya da lease'i dolmuş (çökmüş worker) ilk iş
UPDATE core.jobs
SET status = 'running', locked_by = :worker_id,
    locked_until = now() + interval '60 seconds',
    attempts = attempts + 1, started_at = coalesce(started_at, now())
WHERE id = (
  SELECT id FROM core.jobs
  WHERE (status = 'queued'  AND run_after <= now())
     OR (status = 'running' AND locked_until < now())
  ORDER BY run_after
  FOR UPDATE SKIP LOCKED
  LIMIT 1)
RETURNING *;
```

| Konu | Karar |
|---|---|
| Heartbeat | Handler çalışırken ayrı bir thread lease'i süresinin üçte birinde bir uzatır (60 sn lease → 20 sn). Lease dolarsa iş başka worker'a geçer. Worker'ın kendisi 10 sn'de bir `worker_heartbeats`'e yazar. |
| Lease kaybı | Handler'ın yazdıkları ve işin tamamlanması **aynı transaction**'dadır; tamamlama `locked_by = bu worker` koşuluyla yapılır. Lease'i kaybetmiş (donmuş, ağdan kopmuş) worker geç bitirse bile transaction geri alınır: ikinci sonuç oluşmaz `[T07]`. |
| Worker çökerten iş | Lease'i her seferinde dolan iş, `attempts > max_attempts` olduğunda sahiplenme anında `dead` olur. |
| Retry | Geçici hata → `attempts < max_attempts` ise `queued`, `run_after = now() + 5s × 2^(attempts−1)` (5, 10, 20 sn…); değilse `dead` (hata kuyruğu, UI'da görünür). `PermanentJobError` ve bilinmeyen iş tipi doğrudan `dead`. |
| Idempotency | `jobs.idempotency_key` UNIQUE (aynı istek iki kez gelirse aynı iş döner). API'den gelen anahtarlar kullanıcı kimliğiyle öneklenir: başka kullanıcının işi anahtar çakışmasıyla alınamaz. Sonuç tabloları `UNIQUE(job_id)` taşır: tekrar çalışan iş çift sonuç yazamaz. |
| İptal | `cancel_requested` bayrağı; handler'lar adımlar arasında kontrol eder, driver'ın `cleanup()` adımı her durumda çalışır. |
| Uyandırma | `NOTIFY jobs_new` (iş, kuyruğa ekleyen transaction ile birlikte commit olunca bildirilir) + 2 sn yedek polling. Bekleme 0,5 sn'lik dilimlerle yapılır; SIGTERM en geç bu kadar gecikir. |
| İş tipleri | `assessment`, `scenario_run`, `validate_run`, `report_export`, `retention_cleanup` |

MVP'de worker tek process'tir: bir iş döngüsü ve bir tespit döngüsü. Tasarım birden fazla worker'a izin verir (SKIP LOCKED); tespit döngüsünün paralelleştirilmesi P1 konusudur (varlık bazlı advisory lock).

---

## 6. Tespit motoru `[SRS §4.2]`

### 6.1 Ortak olay şeması v1

| Alan | Tip | Not |
|---|---|---|
| `event_id` | UUID | Sunucu üretir. |
| `external_event_id` | str | Kaynağın kimliği; `UNIQUE(source, asset_id, external_event_id)`. |
| `asset_id` | UUID | Ajanın yetkili olduğu varlıklardan biri olmalı. |
| `source` | str | Ajan/kaynak adı (`lab-fim`, `lab-simulator`, `generic-json`). |
| `event_type` | enum | MVP: `auth.login`, `network.connection`, `file.hash_observed`. |
| `event_time_utc` / `received_at_utc` | timestamptz | Kaynak saati / sunucu saati. |
| `actor` | str? | Kullanıcı adı veya kaynak IP. |
| `outcome` | enum | `success`, `failure`, `unknown`. |
| `attributes` | JSONB | Türe özgü alanlar (`src_ip`, `dst_port`, `path`, `sha256`…), boyut sınırlı. |
| `schema_version` | str | `"1.0"` |

### 6.2 Kural DSL'i

Kurallar `rules/*.yaml` içinde yazılır, Pydantic modeliyle doğrulanır, `purpleshield rules sync` ile veritabanına **yeni sürüm** olarak yüklenir (içerik hash'i değişmediyse sürüm oluşmaz). Çalışma zamanındaki tek doğruluk kaynağı veritabanıdır; arayüzden yapılan düzenleme de yeni sürüm üretir.

```yaml
# rules/PS-R-001.yaml — PS-01'i yakalar
key: PS-R-001
name: Aynı aktörden tekrarlanan başarısız oturum
severity: medium
technique_id: T1110
type: window_count
filter:
  event_type: auth.login
  where:
    - { field: outcome, op: eq, value: failure }
group_by: [asset_id, actor]
window: 5m
threshold: { count_gte: 5 }
```

```yaml
# rules/PS-R-002.yaml — PS-02'yi yakalar
key: PS-R-002
type: window_distinct
filter: { event_type: network.connection }
group_by: [asset_id, attributes.src_ip]
distinct_field: attributes.dst_port
window: 60s
threshold: { distinct_gte: 10 }
technique_id: T1046
severity: medium
name: Tek kaynaktan çok sayıda farklı servis erişimi
```

```yaml
# rules/PS-R-003.yaml — PS-03'ü yakalar
key: PS-R-003
type: integrity
filter:
  event_type: file.hash_observed
  where: [ { field: attributes.path, op: startswith, value: /lab/fim/watched/ } ]
expected:                    # lab-ca/lab seed betiği deterministik içerik üretir
  /lab/fim/watched/app.conf: "sha256:…"
severity: high
name: İzlenen test dosyasında beklenmeyen hash
```

- **Operatörler:** `eq, neq, in, not_in, contains, startswith, endswith, gt, gte, lt, lte, exists, regex` (regex uzunluk ve zaman sınırlı, `re2` uyumlu alt küme).
- **Alan yolları:** yalnızca şemadaki alanlar ve `attributes.*`. Doğrulama alanlarını hedefleyen yollar şema seviyesinde reddedilir.
- **Değerlendirici arayüzü:** `evaluate(rule, events, window_query) -> list[Match]`. Pencere kuralları sayımı `window_query` ile (repository'nin enjekte ettiği fonksiyon) yapar; böylece motor saf kalır ve testte sahte sorgu fonksiyonu kullanılır.
- **Dedup anahtarı:** `sha256(rule_version_id | asset_id | group_key | floor(event_time / bucket))`, `bucket` = pencere süresi (tek olay kuralları için varsayılan 5 dk). Pencere sınırını aşan bir patlama en fazla iki uyarı üretebilir; bu bilinçli bir sadelik ödünüdür ve dokümante edilir.
- **Kural etkinleştirme:** `detection_rules.active_version_id` değişince `NOTIFY rules_changed`; tespit döngüsü önbelleğini yeniler. Her uyarı ürettiği kural sürümüne referans verir.
- **Kanıt:** `alert_events.role` = `trigger` (uyarıyı tamamlayan olay) veya `context` (pencere içindeki diğer olaylar, en fazla 50).

**Sigma (P1):** Sigma desteği motorun kendisine değil, desteklenen Sigma alt kümesini bu DSL'e çeviren bir **derleyiciye** eklenir. Desteklenmeyen operatörler açık hata verir; "tam uyumluluk" iddiası yapılmaz. `[SRS §4.2]`

---

## 7. Doğrulama motoru `[SRS §4.3, §4.4]`

### 7.1 Senaryo tanımı

```yaml
# lab/scenarios/PS-01.yaml
key: PS-01
version: 1
name: Başarısız oturum dizisi
kind: positive                  # positive | negative
technique_id: T1110
driver: synthetic_replay        # synthetic_replay | lab_file_mutation
fixture: fixtures/ps01_failed_logins.jsonl.j2
expected_telemetry:
  - { event_type: auth.login, where: { outcome: failure }, min_count: 8 }
expected_detection:             # yalnızca doğrulama motoru okur
  technique_id: T1110
  rule_keys: [PS-R-001]         # opsiyonel, daha sıkı eşleştirme
observation_window: 60s
```

Her pozitif senaryonun bir negatif ikizi vardır (`PS-01N`: 3 başarısız + 1 başarılı giriş, uyarı beklenmez). False positive oranı bu negatif run'lardan hesaplanır.

### 7.2 Karar algoritması

1. **Telemetri kontrolü.** Run penceresinde (`started_at` → `ended_at + observation_window`) ve run varlığında, `expected_telemetry`'ye uyan olayları bul. Sentetik sürücüde ayrıca `external_event_id ∈ run_ground_truth`. Toplam < `min_count` ise → **Inconclusive** (`TELEMETRY_MISSING`). Senaryonun kaynağı bir ajansa ve ajanın heartbeat'inde pencere içinde > 30 sn boşluk varsa → **Inconclusive** (`SENSOR_UNHEALTHY`).
2. **Uyarı adayları.** Aynı varlıkta, aynı pencerede tespit edilmiş ve kanıt olayları 1. adımdaki telemetri kümesiyle kesişen uyarılar.
3. **İlgililik.** Adayın kural sürümü `technique_id` ya da `rule_keys` ile eşleşmeli.
4. **Sonuç ve sınıflandırma.**

| Senaryo türü | İlgili uyarı var | Yok |
|---|---|---|
| positive | **Detected** → TP | **Not detected** → FN, `security_gap` açılır |
| negative | **Detected** → FP, `security_gap` açılır | **Not detected** → TN |

Driver hatası veya iptal → **Failed / Cancelled** (metriklere girmez, ayrıca raporlanır).

### 7.3 Ölçümler

| Metrik | Tanım | Not |
|---|---|---|
| Detection rate | TP / (TP + FN) × 100 | Inconclusive/Failed ayrıca raporlanır. |
| Tespit gecikmesi | ilk ilgili uyarının `detected_at` − ilk ilgili olayın `event_time` | SRS §4.4 tanımı. |
| Pipeline gecikmesi | `detected_at` − trigger olayının `received_at` | SRS §1.3'teki **p95 ≤ 5 sn** hedefi bu metrikle ölçülür. |
| False positive rate | FP / (FP + TN) | Negatif senaryolardan. |
| ATT&CK kapsamı | tespit edilen benzersiz teknik / test edilen benzersiz teknik | Tüm ATT&CK kapsamı değildir. |

Her `validation_result`, değerlendirme anındaki aktif kural sürümlerinin anlık görüntüsünü (`rule_snapshot`) taşır; önce/sonra karşılaştırması bu sayede kesindir.

---

## 8. Red Team değerlendirme kontrolleri `[SRS §3.1, FR-03]`

### 8.1 `safe_http` — SSRF korumalı istemci

1. Hedef yalnızca `scope_status = approved` ve `expires_at > now()` olan varlıktan türetilir; kullanıcı serbest URL veremez.
2. Host adı çözümlenir; **tüm** IP'ler `LAB_ALLOWED_CIDRS` içinde olmalı (compose'da sabit lab alt ağı, ör. `172.30.0.0/24`). Loopback, link-local ve metadata adresleri her zaman reddedilir.
3. Bağlantı çözümlenen IP'ye yapılır; `Host` başlığı ve SNI orijinal ad olur (DNS rebinding'e karşı IP sabitleme).
4. Yönlendirme takip edilmez; 3xx bir gözlem olarak kaydedilir.
5. Yalnızca `GET`/`HEAD`; bağlantı 3 sn, okuma 5 sn zaman aşımı; gövde en fazla 1 MB okunur; varlık başına eşzamanlılık 1.

### 8.2 Kontrol kataloğu (MVP)

| ID | Kontrol |
|---|---|
| HDR-001…005 | HSTS, CSP, X-Content-Type-Options, clickjacking koruması (`frame-ancestors`/X-Frame-Options), Referrer-Policy eksikliği |
| HDR-006 | Cookie bayrakları (`Secure`, `HttpOnly`, `SameSite`) |
| HDR-007 | `Server`/`X-Powered-By` ile sürüm ifşası |
| TLS-001…004 | Süresi dolmuş, henüz geçerli olmayan / 30 gün içinde dolacak, host adı uyuşmazlığı, lab CA'ya göre güvenilmeyen zincir |
| TLS-005 | Eski protokol kabulü (TLS 1.0/1.1). Konteynerdeki OpenSSL ayarlarına bağlı olduğu için *best-effort*; olmazsa P1. |
| INV | Envanter anlık görüntüsü (bulgu değil): HTTP durumu, sunucu başlığı, TLS sürümü/şifre, sertifika konu/veren/bitiş |

Bulgu kanıtı istek/yanıt başlıklarının maskelenmiş kopyasıdır (`Set-Cookie` değerleri, token'lar maskelenir). `lab-web-weak` için beklenen bulgu listesi ve `lab-web-good` için "yüksek önemde bulgu yok" altın testler (golden test) olarak tutulur.

---

## 9. Veri modeli `[SRS §6]`

### 9.1 PostgreSQL şemaları

| Şema | Tablolar |
|---|---|
| `core` | users, roles, user_roles, **sessions**, audit_logs, assets, jobs, **worker_heartbeats** |
| `telemetry` | **agents**, **agent_assets**, events, **raw_events**, **detection_queue**, **ingest_errors** |
| `assessment` | assessments, findings |
| `detection` | detection_rules, rule_versions, alerts, alert_events, incidents, incident_alerts |
| `validation` | scenarios, simulation_runs, **run_ground_truth**, validation_results, validation_alerts, security_gaps |

Kalın tablolar SRS'e eklenenlerdir. Şema ayrımı, sertleştirme aşamasında tespit döngüsünün `validation` şemasına **hiç yetkisi olmayan** ayrı bir DB rolüyle çalışmasını mümkün kılar.

### 9.2 SRS'e göre değişiklikler

| Tablo | Değişiklik | Neden |
|---|---|---|
| `sessions` *(yeni)* | `id, user_id, token_hash, csrf_hash, created_at, expires_at, revoked_at, ip, user_agent` | Sunucu taraflı, iptal edilebilir oturum. |
| `agents`, `agent_assets` *(yeni)* | `id, name, kind, token_hash, last_seen_at, active`; ajan–varlık N:M | `POST /events/batch` ajan kimlik doğrulaması ve sensör sağlığı. |
| `events` | `payload` yerine normalleştirilmiş alanlar + `attributes JSONB`, `agent_id` | Kural motoru yalnızca normalleştirilmiş alanları görür. |
| `raw_events` *(yeni)* | `event_id (PK/FK), payload JSONB` | Ham olay ayrı ve erişimi sınırlı `[SRS §4.1]`. |
| `detection_queue` *(yeni)* | `event_id PK, enqueued_at` | Boşluksuz, tam-bir-kez tespit işleme (§4.1). |
| `ingest_errors` *(yeni)* | `id, agent_id, received_at, error_code, detail, excerpt` | Reddedilen olayların hata kuyruğu `[SRS §8.1]`. |
| `jobs` | + `payload, run_after, locked_by, locked_until, max_attempts, last_error, result_ref, cancel_requested, created_by` | Lease, retry ve iptal (§5). |
| `detection_rules` | + `key` (UNIQUE), `active_version_id`, `origin` (`repo`/`ui`) | Etkin sürüm takibi. |
| `rule_versions` | + `definition_hash, created_by, change_note`; `UNIQUE(rule_id, version)`; append-only | Değiştirilemez geçmiş. |
| `alerts` | + `dedup_key` (UNIQUE), `group_key, title, first_event_time, last_event_time` | Tekilleştirme ve gecikme ölçümü. |
| `alert_events` | + `role` (`trigger`/`context`) | Pipeline gecikmesi ölçümü. |
| `assets` | + `kind` (`web`/`host`), `address`, `approved_at` | Değerlendirme hedefi ve onay izi. |
| `assessments` | + `inventory JSONB`, `UNIQUE(job_id)` | Envanter anlık görüntüsü; idempotency. |
| `scenarios` | + `key, kind, driver, expected_telemetry, expected_detection, observation_window_s`; `UNIQUE(key, version)` | §7.1. |
| `simulation_runs` | + `scenario_version, status, created_by, rule_snapshot`; aktif run için kısmi UNIQUE(asset_id); `UNIQUE(job_id)` | Çakışma (409) ve tekrar çalıştırma güvenliği. |
| `run_ground_truth` *(yeni)* | `run_id, source, external_event_id, recorded_at` veya eylem kaydı | Ground truth'un ayrı tutulması `[SRS §4.1]`. |
| `validation_results` | + `expectation, classification, reason_code, telemetry_count, rule_snapshot`; `UNIQUE(run_id)`; append-only | §7.2. |
| `security_gaps` | + `title, severity, closed_at`; durum: `open → in_progress → retest_pending → verified_fixed / risk_accepted` | Gap yaşam döngüsü. |

**İndeksler (başlangıç):** SRS §6.1'dekilere ek olarak `events(asset_id, event_type, event_time)`, `alerts(asset_id, detected_at)`, `alert_events(event_id)`, `jobs(run_after) WHERE status = 'queued'`. `attributes` üzerinde GIN indeksi ancak ölçüm gerektirirse eklenir.

**Saklama:** `raw_events` 7 gün, `events` 30 gün (ayarlanabilir, `retention_cleanup` işi). Doğrulama kanıtına bağlı olaylar silinmez. Aylık partitioning P1.

---

## 10. API `[SRS §7]`

### 10.1 Kimlik doğrulama

| Konu | Karar |
|---|---|
| Kullanıcı oturumu | Rastgele 32 bayt token → `ps_session` cookie (`HttpOnly`, `Secure`, `SameSite=Strict`); DB'de yalnızca SHA-256 hash'i. 8 saat boşta / 24 saat mutlak süre. |
| CSRF | Oturuma bağlı token: girişte `ps_csrf` cookie'siyle (JS okuyabilir) verilir, durum değiştiren isteklerde `X-CSRF-Token` başlığıyla geri gelir; sunucu oturumda sakladığı hash ile karşılaştırır. Klasik double-submit'ten güçlü: saldırganın cookie yazabilmesi yetmez. |
| Parola | Argon2id (en az 12 karakter). Hız sınırı: kullanıcı başına dakikada 5 başarısız deneme, IP başına dakikada 20 deneme (429 + `Retry-After`). 10 başarısız denemede 15 dk kilit. Bilinmeyen kullanıcı, yanlış parola ve kilitli hesap aynı yanıtı alır (zamanlama dahil). Tümü audit'e. |
| Ajan | `Authorization: Bearer psa_<token>`; DB'de SHA-256; ajan yalnızca bağlı olduğu varlıklar için olay gönderebilir. |
| RBAC | İzinler kodda sabit (`rules:write` gibi), rol→izin eşlemesi kodda, kullanıcı→rol DB'de. Her route `require(Permission.X)`, `CurrentPrincipal` (giriş yapmış herkes) ya da `PUBLIC` işaretinden **tam olarak birini** taşır. `tests/test_route_access.py` tüm route'ları dolaşır ve erişim kurallarını gözden geçirilmiş bir tabloyla karşılaştırır: yeni route ya da erişim değişikliği testi bilinçli güncellemeden geçemez. |

### 10.2 İzin matrisi (özet)

| İzin | Admin | Red | Blue | Purple | Viewer |
|---|:-:|:-:|:-:|:-:|:-:|
| Kullanıcı/rol, ajan, ayarlar, audit okuma | ✓ | | | | |
| Varlık kapsam onayı / iptali | ✓ | | | | |
| Varlık kaydı | ✓ | ✓ | | | |
| Değerlendirme başlatma, bulgu yönetimi | | ✓ | | | |
| Olay, kural, uyarı, incident yönetimi | | | ✓ | | |
| Senaryo çalıştırma | | ✓ | | ✓ | |
| Retest, gap yönetimi, karşılaştırma | | | | ✓ | |
| Bulgu/uyarı/doğrulama okuma | | ✓ | ✓ | ✓ | |
| Dashboard ve raporlar | ✓ | ✓ | ✓ | ✓ | ✓ |

Bir kullanıcıya birden fazla rol atanabilir `[SRS §2.1]`; demo kullanıcısı tüm analist rollerine sahip olabilir.

### 10.3 SRS'teki endpoint listesine eklemeler

`POST /auth/logout` · `GET /auth/me` · `GET|POST /users`, `PUT /users/{id}/roles`, `PATCH /users/{id}` (aktif/pasif) · `POST /jobs` (yalnızca tanı amaçlı `noop`; gerçek işler kendi endpoint'lerinden kuyruğa girer), `GET /jobs/{id}` · `GET /assets/{id}`, `POST /assets/{id}/scope-approval` · `GET|POST /agents`, `POST /agents/{id}/rotate-token`, `POST /agents/heartbeat` · `GET /assessments/{id}`, `GET /findings`, `PATCH /findings/{id}` · `GET /rules`, `GET /rules/{id}/versions`, `POST /rules/dry-run` (kuralı fixture'a karşı dener) · `GET /incidents`, `GET /incidents/{id}` · `GET /runs`, `POST /runs/{id}/cancel`, `GET /runs/{id}/comparison` · `GET|PATCH /gaps` · `GET /reports/summary?format=csv` · `GET /audit-logs` · `GET /health/live`, `GET /health/ready`

### 10.4 Sözleşme kuralları

- Hata gövdesi: `{"error_code": "SCOPE_CONFLICT", "message": "…", "request_id": "…", "details": {…}}`; `X-Request-ID` başlığı da döner. 401/403/409/422 eşlemesi SRS §7'deki gibidir.
- Sayfalama: `?limit=` (≤ 200) ve opak `cursor` (sıralama anahtarı + id, base64). Zaman filtreleri ISO 8601 UTC.
- Uzun işler `202 Accepted {job_id}` döner; durum `GET /jobs/{id}` ile okunur.
- OpenAPI şeması `docs/openapi.json` olarak dışa aktarılır; frontend tipleri ondan üretilir ve CI'da "şema değişti ama tipler güncellenmedi" kontrolü yapılır.

---

## 11. Frontend

| Konu | Seçim |
|---|---|
| Araç zinciri | Vite, React, TypeScript (`strict`), oxlint, Vitest + Testing Library |
| Yönlendirme ve veri | React Router; TanStack Query (iş durumu `refetchInterval` ile polling; WebSocket P1) |
| API istemcisi | `openapi-typescript` ile üretilen tipler + `openapi-fetch` |
| Arayüz | Tailwind CSS, Recharts; formlar için react-hook-form + zod |
| Güvenlik | `dangerouslySetInnerHTML` yasak (oxlint `react/no-danger`); olay yükleri kaçışlı JSON görüntüleyicide; CSP nginx'ten |

```
frontend/src/
├─ api/          # üretilmiş schema.d.ts, client, query hook'ları
├─ app/          # router, provider'lar, auth guard, yerleşim, rol bazlı navigasyon
├─ features/     # overview/ red/ blue/ purple/ reports/ settings/
├─ components/   # Table, Badge, StatCard, EvidenceViewer, chart sarmalayıcıları
└─ lib/          # zaman biçimleme (UTC → yerel gösterim), izin yardımcıları
```

Arayüzdeki rol kontrolleri yalnızca görünürlük içindir; yetki kararı her zaman backend'dedir.

---

## 12. Güvenlik mimarisi `[SRS §8.1]`

| Risk | Uygulamadaki karşılığı |
|---|---|
| Kapsam dışı erişim / SSRF | `safe_http` (§8.1) + `internal` Docker ağları + kapsam onayı ve süre sonu |
| Yetkisiz iş başlatma | Route kapsama testi, RBAC, varlık başına tek aktif run, iptal, audit |
| Gizli veri sızıntısı | Argon2id, yalnızca hash'lenmiş token'lar, `.env` (commit edilmez) + `.env.example`, structlog maskeleme işlemcisi (`password`, `token`, `authorization`, `cookie`) |
| Kötü niyetli olay içeriği | Pydantic şeması, istek ≤ 1 MB, olay ≤ 16 KB, batch ≤ 500; ORM/parametreli sorgu; güvenli render |
| Kaynak tükenmesi / kayıp | Ajan başına hız sınırı, iş zaman aşımı, sınırlı retry, `dead` kuyruğu, `pg_dump` yedeği + geri yükleme testi |
| Ground truth sızıntısı (doğrulama geçerliliği) | Ayrı şema, import-linter, attributes temizleme, (sertleştirme) ayrı DB rolü |
| Kanıtın sonradan değiştirilmesi | Append-only trigger'lar (`core.audit_logs`: UPDATE/DELETE satır, TRUNCATE ifade seviyesinde reddedilir) |
| Audit'te sahte istemci adresi | nginx `X-Forwarded-For`'u istemcinin gönderdiğiyle birleştirmez, `$remote_addr` ile ezer. `web` `core` ağında sabit adrestedir (172.31.0.10) ve uvicorn yalnızca bu adresten gelen başlığa güvenir (`FORWARDED_ALLOW_IPS`); `lab` ağındaki ajanlar adres taklit edemez. |
| Hata yanıtında bilgi sızıntısı | Beklenmeyen hatalar genel bir 500 gövdesiyle (yalnızca `request_id`) döner; doğrulama hataları girilen değeri geri yansıtmaz (parola, token). |

Ayrıntılı STRIDE tehdit modeli `docs/threat-model.md` olarak Faz 5'te yazılır.

---

## 13. Laboratuvar

```
lab/
├─ ca/generate.py         # lab kök CA'sı; geçerli, süresi dolmuş ve yanlış host sertifikaları (cryptography)
├─ web-good/nginx.conf    # tüm güvenlik başlıkları, geçerli sertifika
├─ web-weak/nginx.conf    # eksik başlıklar, sürüm ifşası, süresi dolmuş sertifika
├─ fim-agent/agent.py     # /lab/fim/watched dizinini 5 sn'de bir hash'ler; olay + heartbeat gönderir
├─ scenarios/             # PS-01, PS-01N, PS-02, PS-02N, PS-03, PS-03N (YAML)
├─ fixtures/              # sentetik olay şablonları (*.jsonl.j2)
└─ generator/             # CLI: fixture → ingestion (manuel deneme ve performans ölçümü)
```

- **Senaryo sürücüleri:** `synthetic_replay` şablonu güncel zaman damgaları ve rastgele dış kimliklerle oluşturur, `lab-simulator` ajanı olarak gerçek ingestion API'sine gönderir ve dış kimlikleri `run_ground_truth`'a yazar. `lab_file_mutation`, worker ile FIM ajanının paylaştığı volume'daki test dosyasını değiştirir, `cleanup()` ile geri alır.
- **Etiketleme:** sentetik olaylar `source = lab-simulator` ile açıkça ayrışır; raporlar veri kaynağını ve test koşullarını gösterir `[SRS §3.4]`.
- **İkinci aşama (P1):** ayrı Linux/Windows VM'ler, Sysmon ve auditd/journald bağlayıcıları.

---

## 14. Gözlemlenebilirlik

- **Loglar:** structlog ile JSON; her satırda `request_id` / `job_id`, gizli alan maskeleme.
- **Sağlık:** `/health/live` (process ayakta), `/health/ready` (DB erişimi). Migration'lar compose'da tek seferlik `migrate` servisiyle uygulanır; `api` ve `worker` o başarıyla bitmeden başlamaz. Worker 10 sn'de bir `worker_heartbeats`'e yazar; Ayarlar sayfası worker durumu, kuyruk derinliği ve `dead` işleri gösterir.
- **Metrikler:** MVP'de gecikme ve oranlar doğrudan veritabanından hesaplanır (`/reports/summary`). Prometheus/Grafana P1.

---

## 15. Mimari kararlar (ADR özeti)

Her biri Faz 0'da `docs/adr/NNNN-*.md` dosyasına dönüştürülür.

| # | Karar | Değerlendirilen alternatif | Gerekçe |
|---|---|---|---|
| 1 | Modüler monolit, `api` + `worker` aynı imaj | Mikroservis | Tek geliştirici, transaction tutarlılığı, düşük operasyon yükü |
| 2 | PostgreSQL iş kuyruğu (`SKIP LOCKED` + lease) | Redis + Celery | Ek altyapı yok; iş durumu ve sonuç aynı transaction'da. Celery P1'de ölçüm gerektirirse |
| 3 | Tespit: kuyruk tablosu + SQL pencere sorguları | Kafka/Flink akış işleme | MVP hacmi (binlerce olay) için yeterli, açıklanabilir, test edilebilir |
| 4 | Deterministik `dedup_key` + UNIQUE | Durum tabanlı bastırma | Yeniden işlemede çift uyarıyı DB garanti eder |
| 5 | Kendi YAML DSL'i; Sigma bu DSL'e derlenir | Doğrudan Sigma motoru | Kontrol ve açıklanabilirlik; dürüst kısmi Sigma desteği |
| 6 | Ground truth: ayrı şema + import-linter + (sertleştirme) ayrı DB rolü | Yalnızca kod disiplini | Doğrulamanın bilimsel geçerliliği projenin ana iddiası |
| 7 | Append-only trigger'ları | Uygulama seviyesinde kontrol | Kanıt bütünlüğü uygulama hatasına bağlı kalmaz |
| 8 | Sunucu taraflı oturum + HttpOnly cookie | JWT (localStorage) | İptal edilebilirlik, XSS ile token çalınmasına karşı |
| 9 | Senkron SQLAlchemy 2 + psycopg 3 | Async SQLAlchemy | Basitlik; hedef yükte performans farkı yok; LISTEN/NOTIFY senkron destekleniyor |
| 10 | Senaryo olayları gerçek ingestion API'sinden geçer | Doğrudan DB'ye yazma | Uçtan uca yol gerçekten test edilir, kısayol yok |
| 11 | OpenAPI → TypeScript tip üretimi | Elle yazılmış tipler | Sözleşme kayması CI'da yakalanır |
| 12 | Enjekte edilebilir `Clock` | Doğrudan `datetime.now()` | Zamana bağlı pencere/gözlem testleri deterministik olur |

---

## 16. Açık konular (ölçümden sonra kesinleşecek)

- Pencere sorgularının 1.000+ olayda gecikmesi → Faz 2 sonunda ilk ölçüm; gerekirse bellek içi kayan pencere önbelleği.
- `attributes` için GIN indeksi gerekip gerekmediği.
- Saklama süreleri ve partitioning eşiği.
- TLS-005 (eski protokol) kontrolünün konteyner OpenSSL'iyle uygulanabilirliği.
- Tespit döngüsünü paralelleştirme ihtiyacı (P1).
