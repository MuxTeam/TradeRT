# One-day roadmap (TR) — common foundation then parallel

Hedef: 10 saatlik sprint + teslim tamponu. Başlangıç kodu mevcut; sıfırdan yazmayın. Resmi kapanış 15 Aralık 2026 22:00 TSİ. Takım içi hedef: en geç 15 Aralık 19:00 TSİ; mümkünse bir gün önce bitirin. Süreler tahmindir.

## Phase 0 — ortak temel (0–1 saat, bölünme yok)

Tek kişi `feat/common-foundation` branch'ini yönetir, diğeri review/pair yapar. Mevcut uçtan uca akış çalıştırılır; mimari, CSV v1 ve risk limitleri incelenir. `python scripts/verify_host.py` geçmeli; QNX SDK/target erişimi ve veri izinleri kontrol edilmeli. GitHub repo, CI ve PR akışı hazırlanır. Kullanıcının açık onayı olmadan Phase 1'e geçilmez. Onay sonrası ortak PR main'e merge edilir, aynı commit üzerinden iki kişi ayrılır.

### Güncel durum, engeller ve Phase 1 giriş koşulları
- **Tamamlananlar**: `main` ve `feat/common-foundation` GitHub'a push edildi; `host (ubuntu-latest)` ve `host (windows-latest)` GitHub Actions CI kontrolleri geçti; C++ risk testleri ve derleme uyarıları giderildi.
- **Kalan Phase 0 görevleri**:
  1. `feat/common-foundation` -> `main` PR açılması, review ve CI sonrası merge.
  2. QNX SDP 8.0 + x86_64 QEMU kurulumu (manuel **myQNX** hesabı, QNX Everywhere ticari olmayan lisans aktivasyonu ve QNX Software Center / `qlicense` gerektirir).
- **Phase 1 giriş koşulları**:
  1. `feat/common-foundation` PR'ı `main`'e merge edilmiş olmalı ve kullanıcı açık onay vermeli.
  2. QNX SDP 8.0 kurulumu ve x86_64 QEMU hedefi erişilebilir olmalı (veya Person 1'in ilk görevi olarak blokaj kaldırılmalı).
  3. Gerçek MT5 tick verisi kullanılacaksa kaynak/lisans izni ve `--scale` değeri netleştirilmeli; aksi halde sentetik veri açıkça etiketlenmeli.

## Phase 1 — paralel geliştirme (1–8 saat)

| Süre | Kişi 1 — Motor & QNX | Kişi 2 — Veri & demo | Ortak kapı |
|---|---|---|---|
| 1–3 | Native IPC cross-build, target smoke, risk suite | MT5 converter doğrulama, veri ölçeği, offline rapor kontrolü | İlk QNX native run hedefi |
| 3–5 | Hedef benchmark, risk testleri, logları dışarı al | Rapor görsel polish, risk ve latency metrikleri, provenance | Gerçek native CSV teslim |
| 5–6 | QNX direct/native aynı workload, test çıktıları | QNX CSV'den rapor ve karşılaştırma | İki PR, karşılıklı review |
| 6–8 | Entegrasyon, temiz clone + target çalıştırma | İngilizce README/Devpost metni, video taslağı | Feature freeze, P0 checklist |

## Phase 2 — teslim (8–10 saat)

Kişi 1: QNX terminal kanıtı, son build ve risk testleri. Kişi 2: video, form ve repo kontrolü. Ortak: CI, final QA, teslim. Kapanış saatini resmi sayfadan tekrar doğrulayın.

İlk 2 saat sonunda QNX erişimi yoksa takım birlikte SDK/target engelini çözer; ekstra görsel özellikler iptal. Host demosu QNX kanıtı değildir. Yeni strateji, order book, AI, cloud, live chart eklemeyin.

## Branch ve dosya sahipliği (yalnız Phase 1)
- `feat/core-qnx`: `src/`, `include/`, `CMakeLists.txt`, `scripts/build_qnx.sh`, `tests/engine_test.cpp`, `docs/QNX_EVIDENCE.md`.
- `feat/data-dashboard`: `tools/import_mt5.py`, `tools/report.py`, `data/`, `tests/test_tools.py`, `docs/SUBMISSION.md`, dashboard.
- Ortak: CI, `tools/verify_run.py`, `scripts/verify_host.py`, API sözleşmesi, README. Değişiklikler ortak review ile tek PR'da.
