# ToYouGen — итоговый отчёт Quality Build

Версия приложения: `1.0.0-rc.1`

Дата отчёта: 8 августа 2026 года

Рабочая ветка: `Development-step-20-production-quality`

Проверенная исходная ревизия релизного пакета: `8b503325744ce69e6639e799637c4ce71cf53f71`

Предполагаемый тег: `v1.0.0-rc.1` — не создан
Владелец решения: ToYouGen release engineering

> **Итог:** GO для контролируемого локального пилота. NO-GO для заявления о production-ready, unattended production и публичной дистрибуции. Причина — отдельная чистая Windows VM не была доступна, реальные провайдеры не квалифицированы, а первый видеопроект не проходит актуальный редакционный gate.

## Содержание

1. Резюме для принятия решения
2. Исходная база
3. Финальная ветка и проверенная ревизия
4. Матрица закрытия IMP-001…IMP-025
5. Архитектура: до и после
6. Канонический производственный pipeline
7. Многоязычная фактологическая безопасность
8. Fail-closed gate качества экспорта
9. Windows path hardening
10. Хранилище и retention
11. Потоковая загрузка
12. Планировщик и resource budgets
13. Обнаружение FFmpeg/ffprobe
14. Перепроектирование UI workflow
15. Доступность и responsive-результаты
16. Безопасность провайдеров и секретов
17. Статус live-квалификации
18. Story-quality model
19. Visual-quality model
20. Результаты производительности и масштаба
21. Результаты тестирования
22. Релизная упаковка
23. English-only compliance
24. Миграция, резервное копирование и откат
25. Первый видеопроект: технический и редакционный статусы
26. Оставшиеся ограничения и Go/No-Go
27. Приложение с доказательствами
28. Точные рекомендации по продолжению

## 1. Резюме для принятия решения

Работа выполнена поверх аудированной ревизии без reset, stash, удаления пользовательских runtime-данных, push, merge, tag или публикации релиза. Все 25 зарегистрированных проблем закрыты кодом, тестами, документацией и фазовыми gates. Финальная локальная suite на проверенной релизной ревизии дала `732 passed, 3 skipped`; три пропуска относятся только к явно opt-in провайдерским smoke-тестам. Реальные медиа-тесты выполнились без пропусков: `21 passed` с FFmpeg/ffprobe 8.1.2.

Детерминированный ZIP Windows source bootstrap собран дважды из чистой ревизии. Оба архива имеют один SHA-256: `951de9e40d9becf0b6d9d23fbab80ace76fe1e3404f4f1dc495ccbe80e9f5c95`. Manifest-проверка, свежая установка зависимостей в изолированный root, Doctor, первый запуск, backup/restore, golden export и полная suite из распакованного пакета прошли.

Существенное ограничение: квалификация выполнена как `SameHostIsolatedRoot`, а не как `CleanVM`. По условиям аудита это не считается закрытием clean-machine production gate. Поэтому итоговая рекомендация ограничена контролируемым локальным пилотом. Реальные OpenAI, ElevenLabs, remote HTTP, Ollama и visual provider не вызывались и не объявляются квалифицированными.

Сохранённый первый MP4 технически корректен, но его старый фактологический отчёт несовместим с текущим gate. Новая read-only переоценка даёт пять недостаточно подтверждённых утверждений, подозрительно низкое покрытие извлечения и `BLOCKED` по 14-мерной редакционной модели. Публикация видео остаётся NO-GO до новой редакции, привязки источников, визуального плана, рендера и полного человеческого просмотра/прослушивания.

## 2. Исходная база

| Поле | Зафиксированное значение |
|---|---|
| Ожидаемая исходная ветка | `Development-step-19-release` |
| Аудированный starting HEAD | `0a17345152a993a4042013fe0c637e9f62ce961a` |
| Целевая ветка | `Development-step-20-production-quality` |
| Входной аудит | `audit_input\ToYouGen_Improvement_Audit_2026-08-01.pdf` |
| Начальная короткая suite | `563 passed, 5 skipped` |
| Начальная long-root suite | `3 failed, 560 passed, 5 skipped` |
| Начальный real-FFmpeg gate | `12 passed` при явных путях |
| Исходный объём `output` | около 1,46 GB, 3 266 файлов |
| Исходный UI defect | ложные GENERATED/APPROVED состояния пустого проекта |
| Исходный mobile defect | overflow и 21 из 23 workspace controls меньше 44×44 |

До изменений существовали два расходящихся медиа-пути: legacy `core.pipeline` с mock-only поведением и production-capable browser application services. HTTP upload мог читать до 500 MB целиком в память. Background work не имел общего лимита. Глубокие семантические пути ломали atomic publication. Provider secrets сохранялись как plaintext JSON. Source-bootstrap archive мог восприниматься как offline bundle.

## 3. Финальная ветка и проверенная ревизия

| Поле | Значение |
|---|---|
| Ветка | `Development-step-20-production-quality` |
| Проверенная ревизия исходников | `8b503325744ce69e6639e799637c4ce71cf53f71` |
| Версия | `1.0.0-rc.1` |
| Data schema | `1` |
| Release model | `windows-source-bootstrap` |
| Intended tag | `v1.0.0-rc.1` |
| Dirty state при сборке | `false` |
| Push / merge / tag / release | не выполнялись |

Ревизия `8b503325…` является точной source revision внутри release manifest и машинных протоколов квалификации. Коммит, добавляющий этот пользовательский отчёт, намеренно не входит в уже квалифицированный архив и не меняет его provenance.

## 4. Матрица закрытия IMP-001…IMP-025

| ID | Приоритет | Статус | Ключевое доказательство закрытия |
|---|---:|---|---|
| IMP-001 | P0 | CLOSED | Unicode/locale-aware fact matcher; 32 multilingual regressions; ложное русское утверждение больше не проходит |
| IMP-002 | P0 | CLOSED | Export требует свежие revision/hash/schema-bound fact, validation и content reports; blockers машинно читаемы |
| IMP-003 | P1 | CLOSED | Один application command graph; CLI и HTTP дают эквивалентные snapshots/manifests |
| IMP-004 | P1 | CLOSED | `PathBudget`, короткие ID, compact `.q`, atomic short siblings; roots 240/260/280/320 прошли |
| IMP-005 | P1 | CLOSED | Семистадийное backend-derived workflow; frontend не изобретает положительные статусы |
| IMP-006 | P1 | CLOSED | Classified inventory, protected classes, 24-hour dry-run plan, pin/audit/free-space и backup rehearsal |
| IMP-007 | P1 | CLOSED | Upload staging по 64 KiB, rolling SHA-256, 512-byte sniff, exact length, reserve и cleanup |
| IMP-008 | P1 | CLOSED | Общий scheduler: 4 running, 32 queued, provider/I/O/CPU по 2, render 1 |
| IMP-009 | P1 | CLOSED | `local_http` только loopback; `remote_http` только public HTTPS с hostname-bound consent |
| IMP-010 | P1 | CLOSED | На 390×844 и desktop нет document overflow; все видимые controls не меньше 44×44 |
| IMP-011 | P1 | CLOSED | Честная lifecycle-модель NOT_CONFIGURED/NOT_TESTED/STALE/EXPIRED/FAILED/QUALIFIED; live auto-run запрещён |
| IMP-012 | P2 | CLOSED | Windows DPAPI current-user store; atomic plaintext migration без plaintext backup; API выдаёт metadata only |
| IMP-013 | P2 | CLOSED | `video.max_duration_sec` проверяется при render-plan и export-readiness |
| IMP-014 | P2 | CLOSED | Один resolver для Doctor/audio/visual/render; real-media gate проходит без скрытых skip |
| IMP-015 | P2 | CLOSED | 100 projects ≈131 ms p95 при бюджете <150 ms; workspace ≈201 ms p95 при бюджете <250 ms |
| IMP-016 | P2 | CLOSED | Polling 1,5 s active / 15 s idle / 60 s hidden; hidden tabs не опрашивают; cross-tab lease |
| IMP-017 | P2 | CLOSED | 12-beat/64-event proposal: 7,5 s average и 8,25 s max вместо 25,5294/32,6529 s |
| IMP-018 | P2 | CLOSED | RU/UK/EN hooks/transitions/conclusion rules; locale-aware quality suite |
| IMP-019 | P2 | CLOSED | Единственная явно названная модель `windows-source-bootstrap`; offline=false и честные prerequisites |
| IMP-020 | P2 | CLOSED | Unicode script checker: 490 permanent text files checked, 8 reasoned audit artifacts skipped |
| IMP-021 | P2 | CLOSED | Guided first run проверяет schema, делает all-project backup и требует точное `MIGRATE` |
| IMP-022 | P2 | CLOSED | Versioned pricing catalog `2026-08-01.1`, dates/sources; UNKNOWN/EXPIRED не показывают сумму |
| IMP-023 | P2 | CLOSED | 15 technical screens раскрываются прогрессивно внутри 7 production stages |
| IMP-024 | P3 | CLOSED | Browser command layer каноничен; legacy media/Tk объявлены deprecated с bounded notices |
| IMP-025 | P3 | CLOSED | Три доказанно неиспользуемых кандидата удалены; dynamic/registry candidates защищены тестами |

Закрытие означает наличие реализации, regression tests, документации, migration/rollback поведения и прохождение соответствующего фазового gate. Остаточные внешние ограничения отражены отдельно и не переименованы в «закрытые» доказательства.

## 5. Архитектура: до и после

| Область | До quality build | После quality build |
|---|---|---|
| Product graph | Legacy mock media pipeline и отдельный browser production path | Один versioned application command graph; CLI/HTTP — thin adapters |
| Состояние UI | Frontend status defaults по вкладкам | Backend `WorkflowSnapshot` schema 1 из persisted evidence |
| Quality | Англоцентричные regex и слабое совпадение по именам/годам | Unicode segmentation, locale rules, exact source spans, contradiction и suspicious coverage |
| Export | Неполная freshness-проверка | Fail-closed readiness contract с structured blockers и auditable overrides |
| Storage | Глубокие пути и несвязанные lifecycle rules | Path budget, compact physical IDs, classified inventory и controlled cleanup |
| Upload | Потенциальный whole-body read до 500 MB | Bounded streaming stage, digest, signature и atomic publication |
| Jobs | Несвязанные threads/executors | Один persisted resource scheduler с backpressure |
| Media tools | Разные discovery paths | Центральный coherent FFmpeg/ffprobe resolver |
| Providers | Неявная local/remote граница и plaintext secrets | Loopback/public boundary, consent, DPAPI, qualification lifecycle |
| Creative model | Пять длинных сцен без beat contract | StoryPlan, 14-dimension rubric, VisualEventPlan, promise-aligned hypotheses |
| Release | Неоднозначный source archive | Детерминированный Windows source bootstrap с manifest и checksum |

Архитектурные границы защищены тестами импортов: canonical application path не зависит от legacy `core.pipeline` и Tk. Compatibility wrappers остаются только в заявленном deprecation window; stored artifacts и прежние публичные идентификаторы читаются.

## 6. Канонический производственный pipeline

Каноническая последовательность теперь одинакова для CLI и HTTP:

1. `Project` — schema/context/settings и immutable effective project spec.
2. `Research` — managed sources и source anchors.
3. `Write` — outline, StoryPlan, scenes, scripts и approved final revision.
4. `Review` — validation, multilingual fact report, content quality и human editorial review.
5. `Produce` — audio revisions, visual prompts/assets и coverage.
6. `Render` — immutable render spec/plan, FFmpeg execution и media validation.
7. `Deliver` — revision-bound export readiness, manifest и immutable export.

Каждая production command имеет schema version. Generation jobs сохраняют effective project spec, render plan/manifest — project/render spec hashes, а UI snapshot показывает те же значения. Mock — это provider injection для deterministic tests, а не отдельный пользовательский продукт.

## 7. Многоязычная фактологическая безопасность

Фактологический слой использует Unicode normalization, корректное разбиение RU/UK/EN текста, locale stopwords и meaningful-token coverage. Поддержка утверждения требует точной трассировки к source span; совпадение только имени и года больше не считается доказательством. Обрабатываются отрицания, изменённые числа, противоречия, слишком низкая плотность claims и подозрительное извлечение.

Fact report schema обновлена до версии 2. Старые schema-1 отчёты остаются читаемыми для provenance, но не могут разрешить новый экспорт. Набор из 32 multilingual regressions и adversarial cases прошёл. Детерминированная модель является безопасным lexical gate, но не заменяет редактора или будущий semantic/NLI layer.

## 8. Fail-closed gate качества экспорта

`ExportReadinessContract` требует текущие reports, совпадающие с approved revision, content hash и поддерживаемой schema. Состояния: `NOT_READY`, `READY_WITH_WARNINGS`, `READY`. Missing, stale, mismatched, legacy, suspicious, contradicted, insufficient и content-blocked evidence дают structured blockers и HTTP conflict до экспорта.

Human override имеет собственную schema, scope, reason, revision и audit trail. Он может принять только предусмотренное предупреждение и остаётся видимым в export manifest; override не превращает отсутствующее или несовместимое доказательство в валидное.

## 9. Windows path hardening

Центральный `PathBudget` показывает абсолютную длину, самый длинный component, бюджеты и native long-path capability. Для внешних инструментов консервативные предупреждения равны 240 characters per path и 96 per component. Внутренние atomic operations используют короткие sibling temp names и Windows extended-path APIs. Quality reports хранятся в компактной `.q` структуре с hashed revision/report IDs.

Purpose-built qualification проверила точные корни 240, 260, 280 и 320 characters. На каждом прошли atomic publication файла и каталога. Старые quality paths остаются readable; реальные project directories не переименовываются молча.

## 10. Хранилище и retention

Inventory классифицирует project data, history/current output, exports, backups, cache, logs и intermediates. Project data, exports, backups, pinned items, active jobs/renders и symlinks защищены. По умолчанию cleanup-eligible только:

| Класс | Retention |
|---|---:|
| staged upload | 1 день |
| cache | 7 дней |
| render intermediate | 7 дней |
| job log | 30 дней |
| failure diagnostic | 30 дней |
| application log | 30 дней |

Cleanup — двухшаговый: preview сохраняет immutable plan на 24 часа, cleanup требует совпадающие `plan_id` и `confirmation`. Перед каждым удалением данные инвентаризируются повторно; изменённые или ставшие protected файлы пропускаются. Удаляются только конкретные contained files, без broad recursive delete. Результат добавляется в `runtime/storage/cleanup_audit.jsonl`.

## 11. Потоковая загрузка

Binary body записывается под `output/.ingest` блоками по 64 KiB. Сервис требует положительный точный `Content-Length`, проверяет asset limit, резерв 16 MiB, containment и rolling SHA-256. В памяти удерживаются только 512 bytes для signature sniffing. Перед публикацией staged file перечитывается bounded chunks, повторно проверяется и atomically replaces destination.

Disconnect, length mismatch, invalid signature, low disk, duplicate и handler failure имеют regression coverage; `.part` очищается. Прежний whole-body 500 MB read из HTTP handler устранён.

## 12. Планировщик и resource budgets

Общий `ResourceScheduler` обслуживает generation и render. Defaults: 4 running tasks, 32 queued; provider, I/O и CPU pools — по 2; render pool — 1. Global semaphore действует вместе с per-resource limits. Submission не блокируется, duplicate active ID и queue overflow отклоняются с actionable error, queued cancellation освобождает capacity.

Состояние scheduler публикуется через Jobs API. Persisted job records и checksummed artifacts позволяют безопасно восстановиться на границе стадии; внезапно прерванный FFmpeg/provider call не объявляется завершённым и не продолжается внутри вызова.

## 13. Обнаружение FFmpeg/ffprobe

Один `MediaToolResolver` используется Doctor, audio, visual, render и direct runner. Порядок: explicit application setting; парные environment paths; application-local `tools`/`bin`; затем OS `PATH`. Explicit/environment candidate строгий: неполная или невалидная пара возвращает `INVALID`, без silent fallback. Application-local и PATH перебираются до первой валидной coherent pair.

Финальная квалификация использовала FFmpeg и ffprobe `8.1.2-essentials_build-www.gyan.dev`, source `explicit_external_pair` внутри extracted-package gate. `21 passed`, `0 skipped`; оба настоящих H.264/AAC render-теста выполнены.

## 14. Перепроектирование UI workflow

Пятнадцать совместимых technical screens организованы в семь стадий: Project, Research, Write, Review, Produce, Render, Deliver. Secondary navigation показывает только относящиеся к выбранной стадии экраны. Routes и artifact IDs совместимы.

Backend states: `NOT_STARTED`, `IN_PROGRESS`, `BLOCKED`, `READY`, `STALE`, `FAILED`. Они вычисляются из artifacts, approvals, staleness, jobs, media validation, export readiness и exports. Missing/malformed snapshot fail-closed. Empty project больше не выглядит сгенерированным.

Polling: 1 500 ms для active visible job, 15 000 ms visible idle, 60 000 ms hidden и exponential failure backoff до 60 000 ms. Hidden tabs не выполняют polling; видимые tabs используют content-free local lease и immediate refresh после relevant action.

## 15. Доступность и responsive-результаты

Phase 4 проверила 390×844, 768×1024, 1280×720 и 1920×1080. Финальная Phase 7 browser QA повторно проверила 1280×720 и 390×844 на synthetic isolated runtime.

| Viewport | Document overflow | Минимум видимого control | Console warnings/errors | Результат |
|---|---|---:|---:|---|
| 1280×720 | нет | 44×44 CSS px | 0 | PASS |
| 390×844 | нет | 44×44 CSS px | 0 | PASS |

На mobile internal stage rail прокручивается горизонтально внутри собственного контейнера; document-level overflow отсутствует. Доступные имена стадий включают status, есть live region и видимый 3-pixel keyboard focus. Проверены Doctor, Projects и Context. Пять human usability sessions не проводились и не подменяются автоматикой.

## 16. Безопасность провайдеров и секретов

Text provider modes разделены: deterministic offline `mock`; loopback-only `local_http`; public HTTPS `remote_http` с canonical-host consent; фиксированный OpenAI endpoint с consent. DNS results, redirects и final URL повторно проверяются; environment proxies отключены; URL credentials/fragments запрещены; response size/content type bounded.

На Windows `PlatformSecretStore` использует DPAPI current-user и application entropy. Legacy plaintext JSON мигрируется atomically в versioned ciphertext без plaintext backup. Browser/API показывают только configured/not-configured metadata; errors, jobs, support data и raw responses проходят secret redaction. Non-Windows fallback остаётся явно названным plaintext mode с consent и mode 0600, где возможно.

## 17. Статус live-квалификации

Live canary никогда не запускается автоматически. Он требует точную фразу `AUTHORIZE LIVE PROVIDER TEST`, credential, положительный `max_cost_usd` не более USD 10 и отсутствие pre-request cancellation. Этот audit не получал такого разрешения.

| Provider class | Статус в этом отчёте | Live call | Основание |
|---|---|---:|---|
| mock text | QUALIFIED offline | нет | deterministic fixture |
| manual TTS | NOT_APPLICABLE | нет | provider call отсутствует |
| OpenAI | NOT_CONFIGURED / NOT_TESTED | нет | canary не авторизован |
| ElevenLabs | NOT_CONFIGURED / NOT_TESTED | нет | paid smoke opt-in выключен |
| remote HTTP / Ollama | NOT_CONFIGURED / NOT_TESTED | нет | реальный endpoint не квалифицирован |
| optional local visual | NOT_TESTED | нет | opt-in smoke пропущен |

Offline fault matrix охватывает 401/403/404/429/5xx, timeout, truncation, invalid schema, wrong content type и cancellation. Ни одного платного или live provider request не отправлено.

## 18. Story-quality model

`StoryPlan` фиксирует audience, core promise, primary question, causal spine, uncertainty boundary, evidence progression, re-hooks, mini-payoffs, final payoff и callback. Для 8–10 минут детерминированный fixture создаёт 12–18 meaningful beats. Каждый beat связан со script range, function, visual intent, duration, evidence requirement и source IDs.

Editorial rubric содержит ровно 14 dimensions с measured evidence, status, explanation и remediation. Human-judgment dimensions не могут автоматически стать PASS; review связан с revision/hash. Source anchors остаются редактору и provenance, но удаляются из narration, subtitles и viewer-facing prompts.

## 19. Visual-quality model

`VisualEventPlan` привязывает визуальные события к beats, целится в cadence 5–10 seconds, измеряет planned beat coverage, branded-card rate и disclosed structural diversity. Метрика diversity не выдаётся за художественное качество. До появления конкретных media остаются неизмеренными perceptual duplicate rate, subtitle safe area и crop compatibility.

Три title/thumbnail hypotheses содержат promise basis, evidence boundary и misleading risk. Для выбора требуется полный manual promise review; автоматический score не заменяет editorial decision.

## 20. Результаты производительности и масштаба

| Сценарий | Измерение | Gate | Результат |
|---|---:|---:|---|
| Список 100 проектов | ≈131 ms p95 | <150 ms | PASS |
| Workspace 100 scenes и ≥1 000 revisions | ≈201 ms p95 | <250 ms | PASS |
| Assets | 500 records с bounded pagination | page ≤100 | PASS |
| Render plan | 100 scenes, около 1 часа | bounded construction | PASS |
| Export/backup stream | 128 MiB | bounded memory/path | PASS |
| Long roots | 240/260/280/320 chars | atomic file/dir publication | PASS |

Project summaries и workspace revisions используют caches, history/assets/prompt/outline routes — cursor pagination с maximum page size 100. Scale fixtures также проверяют cancellation acknowledgement, disk reserve, cleanup и recovery boundaries.

## 21. Результаты тестирования

| Gate | Результат | Время | Пропуски |
|---|---:|---:|---:|
| Финальная suite в рабочем root | 732 passed / 3 skipped | 47,538 s | 3 opt-in |
| Suite из распакованного release package | 732 passed / 3 skipped | 46,350 s | 3 opt-in |
| Real media | 21 passed | 1,227 s | 0 |
| Golden export | 12 passed | 10,136 s | 0 |
| Repository language | 490 checked / 8 allowlisted | — | 0 failures |
| Python compileall | PASS | — | — |
| JavaScript syntax | PASS | — | — |

Точные skip reasons:

1. `test_paid_elevenlabs_smoke_is_opt_in` — paid ElevenLabs smoke test is explicitly opt-in.
2. `test_openai_paid_smoke_opt_in_only` — paid OpenAI smoke is explicitly opt-in.
3. `test_optional_local_visual_provider_smoke` — opt-in local visual provider smoke test.

В CI определены ровно десять logical jobs: fast-gates, windows-short-path, windows-long-path, real-media, browser-states, security, localization, package-smoke, golden-export, nightly-scale.

## 22. Релизная упаковка

Единственная модель: `windows-source-bootstrap`. Пакет не содержит Python, wheelhouse, FFmpeg или ffprobe; fresh install требует 64-bit Python ≥3.10 и доступ к configured Python package index. Offline install этим артефактом не поддерживается.

| Поле | Значение |
|---|---|
| Архив | `ToYouGen-1.0.0-rc.1-windows-source-bootstrap.zip` |
| SHA-256 | `951de9e40d9becf0b6d9d23fbab80ace76fe1e3404f4f1dc495ccbe80e9f5c95` |
| Размер архива | 2 527 564 bytes |
| Распакованный размер | 5 304 375 bytes |
| Manifest members | 502 tracked files; builder учитывает manifest отдельно |
| Manifest verification | PASS |
| Reproducible build | PASS, два независимых ZIP byte-identical |
| Source revision | `8b503325744ce69e6639e799637c4ce71cf53f71` |
| Intended tag | `v1.0.0-rc.1`, не создан |

Build отказывается работать при dirty tracked revision. `requirements-lock.sha256` проверяется до pip. Package verifier проверяет checksum, единственный безопасный root, exact members, hashes/sizes и ограничения zip-bomb/symlink/encryption.

## 23. English-only compliance

`scripts/check_repository_language.py` проверяет tracked permanent text, UTF-8, filenames, non-Latin Unicode letters и mixed-script positions с line/column/code point. Для extracted release archive используется manifest fallback. Каждая allowlist entry обязана иметь reason.

Финальный gate: 490 permanent text files checked, 8 локализованных audit artifacts пропущены по явным reasoned prefixes. Пользовательские русские quality-build отчёты также находятся в разрешённой audit-report зоне. Multilingual functionality и i18n fixtures сохранены.

## 24. Миграция, резервное копирование и откат

Миграция не является скрытым side effect. Guided first run проверяет schema, при существующих проектах сначала создаёт и верифицирует all-project backup, затем требует точное подтверждение `MIGRATE`. Unsupported newer schema остаётся fail-closed. Старые artifacts и legacy quality paths читаются; новые compact paths и дополнительные schema fields могут быть неизвестны старой версии.

Same-host isolated rehearsal успешно выполнила fresh install, Doctor, migration path, first launch, verified backup/restore, golden export и полную suite. Backup/restore result — PASS. Перед rollback необходимо остановить active jobs, создать и прорепетировать backup; retention plans следует пересоздать для текущего build.

## 25. Первый видеопроект: технический и редакционный статусы

Сохранённый export `export_20260731T210925Z_ac88e023` технически валиден: MP4 H.264 1920×1080, 24 fps; AAC; 509,208333 s; 65 173 333 bytes; SHA-256 `61359d8e03ae5101b7717713fb5d609a12dd57b309b360668ae14efc1c1409ca`; 17 из 17 media checks; subtitles embedded и external. Этот checksum и container status не изменялись.

Текущий read-only analysis approved script revision `rev_20260731T135112014872Z_fef08283`: 1 030 words, 91 sentences, 5 claims, 0 supported, 5 insufficient, suspicious extraction. Content quality и 14-dimension editorial rubric — `BLOCKED`. Старый schema-1 PASSED report не принимается новым release gate.

Visual proposal содержит 12 beats и 64 events: average cadence 7,5 s, maximum 8,25 s против 25,5294 s и 32,6529 s в сохранённом render. Это проект плана, не созданные media и не доказательство улучшенного видео. Публикация остаётся NO-GO.

## 26. Оставшиеся ограничения и Go/No-Go

### Оставшиеся ограничения

1. Отдельная чистая Windows VM была недоступна; clean-machine gate — `UNVERIFIED`.
2. Fresh source-bootstrap install требует сеть/package index; offline bundle отсутствует.
3. Python, wheelhouse, FFmpeg/ffprobe не встроены; publisher signing отсутствует.
4. Реальные text/TTS/visual providers не квалифицированы и не вызывались.
5. Пять human usability sessions не выполнены.
6. Perceptual visual duplicates, subtitle safe area и crop compatibility требуют concrete media.
7. Первый видеопроект не проходит текущие factual/editorial publication gates.
8. Hard termination восстанавливается только на persisted stage boundaries.
9. DPAPI не защищает от кода под тем же Windows user или скомпрометированной сессии.

### Решение по уровням эксплуатации

| Уровень | Решение | Обоснование |
|---|---|---|
| Контролируемый локальный пилот | **GO** | Offline/mock flow, real local FFmpeg, backup/restore и package smoke объективно прошли |
| Production candidate | **HOLD / NO-GO** | Clean Windows VM gate не выполнен; live providers не квалифицированы |
| Unattended production | **NO-GO** | Нет clean-machine evidence, human publication review обязателен, recovery stage-boundary only |
| Публичная дистрибуция | **NO-GO** | Нет отдельного разрешения, signing/offline story; tag/release не создавались |
| Публикация первого видео | **NO-GO** | Текущий factual/editorial gate BLOCKED |

Принятый ограниченный риск: same-host isolated-root результат допускается только для контролируемого локального пилота. Owner — ToYouGen release engineering; decision date — 2026-08-08; review/expiry — 2026-08-22 или раньше при появлении clean Windows VM evidence. Это не production risk acceptance.

## 27. Приложение с доказательствами

### Среда

| Компонент | Версия |
|---|---|
| OS | Microsoft Windows 10.0.26200, x64; registry 25H2, build 26200.8875 |
| Qualification Python | 3.14.0 |
| Node.js | 24.12.0 |
| Git | 2.49.0.windows.1 |
| FFmpeg | 8.1.2-essentials_build-www.gyan.dev |
| ffprobe | 8.1.2-essentials_build-www.gyan.dev |
| Report runtime | bundled Python 3.12.13 |

### Browser screenshots

| Снимок | Bytes | SHA-256 |
|---|---:|---|
| `browser-desktop-1280x720-reloaded.jpg` | 80 626 | `3bbf24373fa380afff5f669ec9dbadb98b542d3fecfd0d61463413b9e70dd55b` |
| `browser-project-desktop-1280x720.jpg` | 55 082 | `f2ef682c513921df51b14bf729ef0db50ec20d8b49c74ba09e8b5a056c563b30` |
| `browser-project-mobile-390x844.jpg` | 29 141 | `990caad95000e2746e239198109d2fa908db574519a576153312551530c5e886` |

### Фазы и ключевые commits

| Фаза | Gate | Основные commits |
|---|---|---|
| 1 — accuracy/export | 618 passed, 5 skipped | `e69afa1`, `4af594a`, `b782aae` |
| 2 — reliability | 627 passed, 3 skipped; long path green | `f11bbb7`, `e87ab17`, `c80b5c6`, `401e56a` |
| 3 — canonical pipeline | 635 passed, 3 skipped | `7ad79c3`, `d1dd756`, `99c0407`, `1a2f9f2` |
| 4 — workflow/UI | 647 passed, 3 skipped | `5694002`, `4f47eef`, `0f8b56f` |
| 5 — providers/security | 687 passed, 3 skipped | `eb1e172`, `b1293d5`, `ca86001` |
| 6 — creative/scale | 718 passed, 3 skipped | `1dc59ee`…`73b394a` |
| 7 — release | 732 passed, 3 skipped | `d353a8d`…`8b50332` |

Полная хронология из 41 commits и точные команды находятся в `ToYouGen_Quality_Build_Evidence_2026-08-08.txt`. Машинный qualification record — `ToYouGen_Release_Qualification_2026-08-08.json`.

## 28. Точные рекомендации по продолжению

1. На отдельной чистой Windows 10/11 VM разместить ZIP, checksum и внешнюю FFmpeg/ffprobe pair по фиксированным путям, затем выполнить:

   `powershell -NoProfile -ExecutionPolicy Bypass -File C:\ToYouGenQualification\qualify_windows_source_bootstrap.ps1 -ArchivePath C:\ToYouGenQualification\ToYouGen-1.0.0-rc.1-windows-source-bootstrap.zip -ChecksumPath C:\ToYouGenQualification\ToYouGen-1.0.0-rc.1-windows-source-bootstrap.zip.sha256 -WorkingRoot C:\ToYouGenQualification\run -QualificationContext CleanVM -FFmpegPath C:\Tools\ffmpeg\bin\ffmpeg.exe -FFprobePath C:\Tools\ffmpeg\bin\ffprobe.exe -Port 8879`

2. Сохранить полученный `clean-machine-qualification.json`, JUnit XML и package verification; требовать `clean_machine_verified=true`, zero failures и real media без skips.
3. Если production использует реальный provider, получить отдельное разрешение, credential и cost cap; выполнить минимальный canary и сохранить fingerprint/timestamps/request ID/cost. Не использовать результаты одного provider для другого.
4. Провести пять записанных usability sessions на поддерживаемых viewport/keyboard сценариях; исправить наблюдаемые блокеры и повторить browser gate.
5. Для первого видео создать новую revision: managed sources с anchors, current fact check, 14-item manual review, approved 12–18-beat StoryPlan, конкретные visual events/assets, новый render/export и полный человеческий watch/listen.
6. Рассматривать offline bundle/signing только отдельным ADR: embedded Python, hash-pinned wheelhouse, FFmpeg licensing, Authenticode, update/rollback и clean-machine matrix.
7. После объективного закрытия clean-machine и необходимых provider/user gates запросить отдельное разрешение на тег. Подготовленная, но не выполненная команда:

   `git tag -a v1.0.0-rc.1 -m "ToYouGen 1.0.0-rc.1 Windows source bootstrap"`

8. Не выполнять push, merge, tag или public release без явного разрешения владельца релиза.
