# One-day roadmap (TR) — common foundation then parallel

Hedef: 10 saatlik sprint + teslim tamponu. Başlangıç kodu mevcut; sıfırdan yazmayın. Resmi kapanış 15 Aralık 2026 22:00 TSİ. Takım içi hedef: en geç 15 Aralık 19:00 TSİ; mümkünse bir gün önce bitirin. Süreler tahmindir.

## Phase 0.2 — revize ortak temel (bölünme yok)

`feat/foundation-v2` branch'i üzerinde revize sahiplik, benchmark girdi/çıktı sözleşmesi ve QNX hedef erişim protokolü dondurulur. `python scripts/verify_host.py` ve GitHub Actions (`ubuntu-latest`, `windows-latest`) geçmeli; PR review sonrası `main`'e merge edilmelidir. Kullanıcının açık onayı olmadan Phase 1 branch'leri açılmaz.

### Güncel durum, engeller ve Phase 1 giriş koşulları
- **Tamamlananlar**: `main` (`9bdbc92`) üzerinde host CI (`ubuntu-latest`, `windows-latest`) ve yerel WSL `scripts/verify_host.py` geçti; C++ risk testleri ve derleme uyarıları giderildi.
- **Kalan Phase 0.2 görevleri**: `feat/foundation-v2` -> `main` PR açılması, CI doğrulaması ve merge.
- **Phase 1 giriş koşulları**:
  1. `feat/foundation-v2` PR'ı `main`'e merge edilmiş olmalı ve kullanıcı açık onay vermeli.
  2. Person 2, `data/sample_ticks.csv` ve host CSV çıktılarıyla hemen başlayabilir (QNX veya MT5 beklemez).
  3. Person 1, QNX SDP 8.0 (myQNX / QNX Everywhere manuel lisans aktivasyonu + QSC + x86_64 QEMU) ve izinli MT5 tick verisi kurulumunu P0 olarak yürütür ve Person 2'ye hedef benchmark erişimi sağlar.

## Phase 1 — paralel geliştirme (kısa sprint, 1–8 saat)

| Süre | Kişi 1 — Motor, QNX & Veri (`feat/core-data-qnx`) | Kişi 2 — Benchmark & Dashboard (`feat/benchmark-dashboard`) | Ortak kapı |
|---|---|---|---|
| 1–3 | QNX SDP 8.0 + QEMU kurulumu, native cross-build, `engine_test`, MT5 tick verisi & provenance | Tekrarlanabilir benchmark runner, stres/performans testleri, bağımsız doğrulama (`verify_run.py`) | İlk QNX native run & host benchmark |
| 3–5 | QNX hedef benchmark çalıştırma / Person 2'ye erişim, `QNX_EVIDENCE.md` | Latency/throughput analizi, direct vs native karşılaştırma, offline HTML dashboard | Gerçek QNX `direct.csv` + `native.csv` |
| 5–6 | İngilizce sunum, `SUBMISSION.md`, demo video taslağı | QNX CSV'lerinden nihai rapor ve görsel doğrulama | İki PR, karşılıklı review |
| 6–8 | Temiz clone + target doğrulama, video kaydı | Final benchmark & rapor kontrolleri | Feature freeze, P0 checklist |

## Phase 2 — teslim (8–10 saat)

Kişi 1: QNX terminal kanıtı, video, Devpost metni ve teslim. Kişi 2: final benchmark doğrulaması, dashboard ve CI kontrolü. Ortak: final QA. Kapanış saatini resmi sayfadan tekrar doğrulayın.

İlk 2 saat sonunda QNX erişimi yoksa takım birlikte SDK/target engelini çözer; ekstra görsel özellikler iptal. Host demosu QNX kanıtı değildir. Yeni strateji, order book, AI, cloud, live chart eklemeyin.

## Branch ve dosya sahipliği (yalnız Phase 1)
- `feat/core-data-qnx` (Person 1): `src/`, `include/`, `CMakeLists.txt`, `scripts/build_qnx.sh`, `tests/engine_test.cpp`, `tools/import_mt5.py`, `data/`, `docs/QNX_EVIDENCE.md`, `docs/SUBMISSION.md`.
- `feat/benchmark-dashboard` (Person 2): `tools/report.py`, `tools/verify_run.py`, `tools/benchmark.py` (yeni), `tests/test_tools.py`, `examples/`, dashboard varlıkları.
- Ortak (ortak onay + tek PR): `AGENTS.md`, `README.md`, `docs/API_CONTRACT.md`, `docs/ARCHITECTURE.md`, `docs/FR_LIST.md`, `docs/ROADMAP.md`, `docs/GITHUB_WORKFLOW.md`, `scripts/verify_host.py`, `.github/workflows/ci.yml`.
