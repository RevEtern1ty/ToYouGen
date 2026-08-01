# ToYouGen — полный финальный аудит release candidate

**Дата:** 2026-08-01
**Версия:** 1.0.0-rc.1
**Ветка / audited application HEAD:** `Development-step-19-release` / `67effec4b5871eb030fe05ff3a0d3a90a2fb8fdb`
**Режим:** независимый read-only audit; Windows localhost; no paid API calls

## 2. Содержание

- [1. Титульный лист](#1-титульный-лист)
- [2. Содержание](#2-содержание)
- [3. Методология](#3-методология)
- [4. Резюме для руководства](#4-резюме-для-руководства)
- [5. Git и состояние релиза](#5-git-и-состояние-релиза)
- [6. Сравнение с предыдущим аудитом](#6-сравнение-с-предыдущим-аудитом)
- [7. Определение продукта](#7-определение-продукта)
- [8. Архитектура](#8-архитектура)
- [9. Установка](#9-установка)
- [10. Точки входа](#10-точки-входа)
- [11. Полный справочник CLI](#11-полный-справочник-cli)
- [12. Полный справочник HTTP API](#12-полный-справочник-http-api)
- [13. Конфигурация](#13-конфигурация)
- [14. Жизненный цикл проекта](#14-жизненный-цикл-проекта)
- [15. Система prompts](#15-система-prompts)
- [16. Источники и evidence management](#16-источники-и-evidence-management)
- [17. Качество контента](#17-качество-контента)
- [18. Модель revisions, drafts и approvals](#18-модель-revisions-drafts-и-approvals)
- [19. Selective regeneration](#19-selective-regeneration)
- [20. Задания](#20-задания)
- [21. TTS](#21-tts)
- [22. Аудио](#22-аудио)
- [23. Визуальные материалы](#23-визуальные-материалы)
- [24. Видеорендеринг](#24-видеорендеринг)
- [25. Субтитры](#25-субтитры)
- [26. Export package](#26-export-package)
- [27. Browser UI](#27-browser-ui)
- [28. Безопасность](#28-безопасность)
- [29. Надёжность](#29-над-жность)
- [30. Производительность](#30-производительность)
- [31. Тесты](#31-тесты)
- [32. Документация](#32-документация)
- [33. Упаковка](#33-упаковка)
- [34. Проверенный E2E workflow](#34-проверенный-e2e-workflow)
- [35. Результат первого видео](#35-результат-первого-видео)
- [36. Оставшиеся gaps](#36-оставшиеся-gaps)
- [37. Риски](#37-риски)
- [38. Проценты готовности](#38-проценты-готовности)
- [39. Рекомендация по релизу](#39-рекомендация-по-релизу)
- [40. Приложение доказательств](#40-приложение-доказательств)

## 3. Методология

Независимый read-only аудит выполнен по исходникам, тестам, runtime-артефактам и фактическим командам. Предыдущие отчёты использованы только как указатели; широкие выводы подтверждены текущим состоянием или помечены UNCERTAIN.

| Контур | Метод | Авторитетное доказательство | Статус |
| --- | --- | --- | --- |
| Репозиторий | Git/encoding/large-file/secret scan | git status/log/diff; 413 UTF-8 tracked text files | VERIFIED |
| Код | Статическое чтение архитектуры и границ | core/, ui/, cli/; 52 409 Python LOC | VERIFIED |
| Поведение | Изолированный pytest + loopback + real FFmpeg | 563/5; 5 E2E; 2 FFmpeg; 10 release tests | VERIFIED |
| Инсталляция | Lifecycle на внешнем data root; fresh ZIP bootstrap | Step19 lifecycle PASS; PyPI fetch WinError 10013 | FUNCTIONAL BUT INCOMPLETE |
| Медиа | Checksum + ffprobe реального первого видео | 116/116 hashes; H.264/AAC/mov_text; 509.208 s | VERIFIED |
| Человек/платные API | Запрещены планом | Live OpenAI/ElevenLabs и полное слуховое QA не запускались | UNCERTAIN |

- Severity: blocker — препятствует заявленной аудитории/поставке; high — существенный риск данных/безопасности; medium — эксплуатационное ограничение; low — качество процесса/UX.
- Status vocabulary используется строго: VERIFIED, FUNCTIONAL BUT INCOMPLETE, PARTIALLY IMPLEMENTED, PLACEHOLDER, BROKEN, MISSING, LEGACY, UNUSED, UNCERTAIN, RECOMMENDATION.
- Ни один paid provider не вызван; реальные проекты не изменялись; приложение и зависимости не модифицировались.

## 4. Резюме для руководства

ToYouGen — сильный локальный single-user MVP и обоснованный release candidate для контролируемого пилота. Сквозной путь project → approved script → audio/visuals → validated MP4 → checksum export доказан. Безусловный публичный Windows-релиз пока преждевременен.

| Вывод | Оценка | Доказательство | Влияние |
| --- | --- | --- | --- |
| Функциональное ядро | VERIFIED | 563 tests; browser workflow; first-video package | Можно вести реальный локальный проект |
| Windows-поставка | FUNCTIONAL BUT INCOMPLETE | source bootstrap; online locked deps; FFmpeg external | Нужна техническая подготовка окружения |
| Данные и revisions | VERIFIED | atomic/revision/backup/restore/conflict tests | Риск потери приемлем для локального RC |
| Live providers | UNCERTAIN | Adapters tested with mocks; paid calls prohibited | Нельзя обещать production SLA/качество |
| Security boundary | VERIFIED | loopback + Host/Origin + headers + traversal tests | Приемлемо только на доверенном ПК |
| Release verdict | RECOMMENDATION | условия в §39 | CONDITIONAL GO для pilot; NO-GO для broad production |

- Главный blocker: нет offline wheelhouse/встроенного runtime, fresh install зависит от PyPI; FFmpeg не поставляется.
- Входной audit state содержал staged docs/STEP19_RELEASE_REPORT.md с trailing whitespace; замечание исправлено и отчёт зафиксирован отдельным commit c3b082a до финального handoff.
- Реальный экспорт первого ролика целостен: 117 файлов, 96 604 687 bytes, 116 checksum entries без расхождений.
- Remote/multi-user deployment не входит в модель безопасности и запрещён архитектурно.

## 5. Git и состояние релиза

| Проверка | Факт | Статус | Evidence |
| --- | --- | --- | --- |
| Branch | Development-step-19-release | VERIFIED | git status -sb |
| HEAD | 67effec4b5871eb030fe05ff3a0d3a90a2fb8fdb | VERIFIED | git rev-parse HEAD; release manifest |
| Worktree/index | Вход: staged Step19 report; после c3b082a tracked state clean | VERIFIED | git status --short; commit c3b082a |
| Diff hygiene | trailing whitespace исправлен до commit | VERIFIED | git diff --check; git diff --cached --check |
| Remote | origin → github.com/RevEtern1ty/ToYouGen | VERIFIED | git remote -v |
| Tags | нет | MISSING | git tag --list |
| Version/schema | 1.0.0-rc.1 / schema 1 | VERIFIED | release.json; core/version.py |
| Release package | 1 528 822 bytes; 414 files; SHA-256 64a69eae96f808cdfabc03e529ce81eacbebb249434981f7815f7ee6db1b295a | VERIFIED | dist/…zip; release-manifest.json |
| Large tracked files | нет файлов ≥1 MiB | VERIFIED | git ls-files + stat scan |
| Secrets | tracked secret-like/runtime paths не найдены | VERIFIED | .gitignore; git ls-files scan |
| Encoding | 413 text files decode as UTF-8; 0 errors | VERIFIED | tracked-file decode scan |
| Author metadata | bsv.ttu@gmailcom в HEAD | FUNCTIONAL BUT INCOMPLETE | git log -1 --format=full |

Release package создан из чистого application commit до документационного commit c3b082a. build_release.ps1:15-33 проверяет tracked worktree/index. Найденное при входе формальное загрязнение исправлено отдельным разрешённым commit; package source revision остаётся 67effec4b5871eb030fe05ff3a0d3a90a2fb8fdb.

## 6. Сравнение с предыдущим аудитом

Файл ToYouGen_Audit_Report_2026-07-01.pdf не найден ни в worktree, ни в доступных исходных путях. Поэтому построчное сравнение именно с ним — UNCERTAIN. Ниже — проверяемая эволюция известных gaps из Step 9/10/18.

| Ранее заявленный gap | Текущее состояние | Классификация | Evidence |
| --- | --- | --- | --- |
| Нет final audio/video container | Audio workflow, FFmpeg render и media validation реализованы | resolved | core/application/audio; core/production/video; real FFmpeg tests |
| Нет ElevenLabs/image provider | ElevenLabs и local_http visual adapters есть; live не квалифицированы | partially resolved | elevenlabs_provider.py; local_http_provider.py |
| Нет auth/TLS/remote authorization | Осталось намеренной localhost-only границей | still present | ui/app.py:11-35; ui/backend/routes.py:241-284 |
| Polling вместо WebSocket | Сохранилось | still present | ui/frontend/app.js:240 |
| Cooperative cancellation не прерывает внешний call | Render checkpoints есть; provider call остаётся cooperative | partially resolved | render_engine.py:578; generation jobs |
| Uploads целиком в памяти | HTTP binary ceiling 500 MiB; body читается до service validation | still present | workspace_api.py:48-49,2172-2209 |
| Слабая media validation | FFprobe, loudness, streams, hashes и profile checks добавлены | resolved | media_validator.py:22-354 |
| Export только production inputs | Готовый MP4/audio/subtitles/manifests входят в export | resolved | first_video_export_service.py:238-972 |
| Нет YouTube/DaVinci automation | YouTube package есть; upload остаётся ручным | partially resolved | FIRST_VIDEO_RELEASE_REPORT.md:181-196 |
| Export delete/scene undelete UI | Специализированных controls не обнаружено | still present | state.js NAV_ITEMS; workspace API routes |
| Только три prompt stages | Outline/scene plan/scene script остаются тремя управляемыми stages | still present | core/config/prompts/defaults |
| Path/archive/data safety gaps | Traversal, reparse, streaming backup и limits закрыты | resolved | paths.py:37-64; backup_service.py:29-33,462-560 |
| Исходный PDF 2026-07-01 | Недоступен | cannot verify | filesystem search: no match |

## 7. Определение продукта

ToYouGen — локальная Windows-система подготовки длинного YouTube-видео: источники и evidence, генерация/редактура/утверждение текста, narration, visuals, FFmpeg render, субтитры и воспроизводимый export. Это не SaaS, не multi-user редактор и не автопубликатор.

| Capability | Граница продукта | Статус |
| --- | --- | --- |
| Text factory | Source-grounded outline/scenes/scripts, revisions, quality | VERIFIED |
| Audio | Mock/manual/ElevenLabs adapter, per-scene revisions, normalization | FUNCTIONAL BUT INCOMPLETE |
| Visuals | Prompts, mock/local HTTP/import, slots, license metadata, thumbnail | FUNCTIONAL BUT INCOMPLETE |
| Video | Deterministic local FFmpeg, resume markers, validation | VERIFIED |
| Export | Immutable package with manifests and hashes | VERIFIED |
| Release | Source-checkout bootstrap for Windows 10/11 | FUNCTIONAL BUT INCOMPLETE |
| Remote collaboration | Вне scope; auth/TLS/merge отсутствуют | MISSING |
| YouTube publication | Ручной операторский шаг | PARTIALLY IMPLEMENTED |

## 8. Архитектура

### Диаграмма 1 — слои

```text
Browser UI (HTML/CSS/ES modules)
        │ same-origin JSON/binary, loopback only
        ▼
WorkspaceApi / HTTP routing ──► Application services
        │                          │ projects/prompts/revisions/jobs
        │                          │ audio/visual/render/export/operator
        ▼                          ▼
Domain contracts ◄────────── Infrastructure stores (atomic files)
        │                          │ managed runtime outside source
        ▼                          ▼
Providers (mock/local/OpenAI/ElevenLabs) + FFmpeg/ffprobe
```

### Диаграмма 2 — производственный поток

```text
Sources → Prompt revisions → Outline approval → Scene plan approval
   → Per-scene script approvals → Final script approval + quality gates
   → Audio approvals + Visual slot approvals → Render plan → FFmpeg
   → Media validation → Immutable export + SHA-256 manifest → Manual publish
```

| Модуль | Ответственность | Ключевые классы/файлы | Статус |
| --- | --- | --- | --- |
| ui/frontend | 15 project views + 4 global views; dirty guard; polling | state.js; app.js; views.js | VERIFIED |
| ui/backend | 120 routes, body/security validation, structured errors | workspace_api.py; routes.py; response.py | VERIFIED |
| core/application | Use cases и transaction boundaries | workspace, audio, visuals, rendering, export, operator | VERIFIED |
| core/domain | Typed artifacts/config/audio/render contracts | artifacts/, prompts/, audio.py, rendering.py | VERIFIED |
| core/infrastructure | Atomic JSON/text/binary, revisions, logs, paths | storage/*; logging/logger.py | VERIFIED |
| core/pipeline | Legacy/batch CLI pipeline и product registry | pipeline.py; registry/step_registry.py | LEGACY |
| core/production | Provider adapters and media engines | content/, audio/, visuals/, video/ | VERIFIED |
| release layer | managed runtime, scripts, migration, diagnostics/package | *.ps1; operator/*; release.json | FUNCTIONAL BUT INCOMPLETE |

| Storage root | Managed layout | Policy/evidence |
| --- | --- | --- |
| projects | topic metadata, sources, config, prompt overrides | paths.py:21; settings_service.py |
| outputs | revisions, jobs, audio, visuals, renders | paths.py:22; service stores |
| exports | immutable export packages | paths.py:23; FirstVideoExportService |
| backups | checksum .tygbackup | BackupService |
| config / secrets | separate settings.json / secrets.json | settings_service.py:48-166 |
| logs / cache / runtime | rotating logs, support bundles, PID/schema | paths.py:26-30; log_service.py |

## 9. Установка

Выбран source-checkout-bootstrap. Lifecycle scripts безопасно поддерживают пути с пробелами, внешние data roots и сохранение данных, но полностью автономной поставки нет.

| Операция | Фактическое поведение | Audit result | Evidence |
| --- | --- | --- | --- |
| install | Создаёт .venv, ставит exact lock, legacy Ask/Copy/Skip, migrate, Doctor | FUNCTIONAL BUT INCOMPLETE | install.ps1; fresh fetch blocked WinError 10013 |
| venv/dependencies | Python >=3.10; requirements-lock 10 exact pins | VERIFIED | release.json; requirements-lock.txt |
| launcher | 127.0.0.1, PID + health, optional browser/shortcut | VERIFIED | start.ps1; stop.ps1 |
| doctor | schema/deps/storage/provider/FFmpeg/port checks | VERIFIED | diagnostics_service.py:22-151 |
| update | pre-backup, ff-only pull, deps, migrate, doctor, restart, commit rollback | FUNCTIONAL BUT INCOMPLETE | update.ps1; detached rollback operator caveat |
| backup/restore | streaming hashes, archive limits, no overwrite, duplicate restore | VERIFIED | 10 release tests; backup_service.py |
| uninstall | preserves data/source by default; exact data-root confirmation | VERIFIED | uninstall.ps1 |
| FFmpeg | External executable/configuration required | MISSING | source ZIP excludes tools; RELEASE_INSTALLATION.md |
| Offline install | Wheelhouse/embedded runtime absent | MISSING | package contents and fresh bootstrap |

Прямой ответ: обычный пользователь сможет установить систему только при заранее установленном Python, Git, PowerShell policy и доступном FFmpeg, а также рабочем PyPI/mirror. Это ближе к power-user installation, чем к consumer installer.

## 10. Точки входа

| Entry point | Назначение | Bind/data | Readiness |
| --- | --- | --- | --- |
| install/start/stop/update.ps1 | Operator lifecycle | managed data root; loopback | VERIFIED |
| python -m ui.app | Browser HTTP server | --host loopback only; --port 8765 | VERIFIED |
| python -m ui.operator_cli | doctor/version/migrate/backup/restore/logs | managed runtime | VERIFIED |
| python -m cli.main | Legacy/batch pipeline and artifact CLI | dev or configured runtime | VERIFIED |
| build_release.ps1 | Deterministic tracked source ZIP | requires clean index/worktree | FUNCTIONAL BUT INCOMPLETE |
| ui/views (Tk) | Older desktop command wrapper | subprocess CLI | LEGACY |

## 11. Полный справочник CLI

Таблица сформирована из текущего argparse tree. Общий dispatcher находится в cli/dispatcher.py:27-103. Все команды используют локальные файлы; live provider behavior зависит от effective config.

| Синтаксис | Параметры/defaults | Handler | Reads/Writes | Exit codes / risks | Статус |
| --- | --- | --- | --- | --- | --- |
| python -m cli.main lock | <topic> (required); --step (default=None); --artifact (default=None) | cli/commands/lock_commands.py:handle_lock | reads project/config; writes runtime artifacts/state | 0 success; 2 controlled error; unhandled exception propagates. Низкий; валидация topic/arguments. | VERIFIED |
| python -m cli.main unlock | <topic> (required); --step (default=None); --artifact (default=None) | cli/commands/lock_commands.py:handle_unlock | reads project/config; writes runtime artifacts/state | 0 success; 2 controlled error; unhandled exception propagates. Низкий; валидация topic/arguments. | VERIFIED |
| python -m cli.main locks | <topic> (required) | cli/commands/lock_commands.py:handle_locks | read-only | 0 success; 2 controlled error; unhandled exception propagates. Низкий; валидация topic/arguments. | VERIFIED |
| python -m cli.main update | <topic> (required); --step (required); --mock (default=False); --fail-fast/--no-fail-fast (default=None); --product (default='text') | cli/commands/update_commands.py:handle_update | reads project/config; writes runtime artifacts/state | 0 success; 2 controlled error; unhandled exception propagates. Перезаписывает downstream artifacts выбранного шага. | FUNCTIONAL BUT INCOMPLETE |
| python -m cli.main update-file | <topic> (required); --file (required); --mock (default=False); --product (default='text') | cli/commands/update_commands.py:handle_update_file | reads project/config; writes runtime artifacts/state | 0 success; 2 controlled error; unhandled exception propagates. Перезаписывает producer output по файлу. | VERIFIED |
| python -m cli.main clean | <topic> (required); --step (default=None); --all (default=False) | cli/commands/clean_commands.py:handle_clean | reads project/config; writes runtime artifacts/state | 0 success; 2 controlled error; unhandled exception propagates. Удаляет generated artifacts; проверить scope. | VERIFIED |
| python -m cli.main inspect | <topic> (required); --product (default='text') | cli/commands/inspect_commands.py:handle_inspect | read-only | 0 success; 2 controlled error; unhandled exception propagates. Низкий; валидация topic/arguments. | VERIFIED |
| python -m cli.main queue add | <topic> (required) | cli/commands/queue_commands.py:handle_queue | reads project/config; writes runtime artifacts/state | 0 success; 2 controlled error; unhandled exception propagates. Низкий; валидация topic/arguments. | VERIFIED |
| python -m cli.main queue list | нет | cli/commands/queue_commands.py:handle_queue | reads project/config; writes runtime artifacts/state | 0 success; 2 controlled error; unhandled exception propagates. Низкий; валидация topic/arguments. | VERIFIED |
| python -m cli.main queue run | --mock (default=False); --product (default='text') | cli/commands/queue_commands.py:handle_queue | reads project/config; writes runtime artifacts/state | 0 success; 2 controlled error; unhandled exception propagates. Низкий; валидация topic/arguments. | VERIFIED |
| python -m cli.main queue clear | нет | cli/commands/queue_commands.py:handle_queue | reads project/config; writes runtime artifacts/state | 0 success; 2 controlled error; unhandled exception propagates. Очищает очередь. | VERIFIED |
| python -m cli.main health | <topic> (required); --product (default=None) | cli/commands/health_commands.py:handle_health | read-only | 0 success; 2 controlled error; unhandled exception propagates. Низкий; валидация topic/arguments. | VERIFIED |
| python -m cli.main delete | <delete_args> (default=None) | cli/commands/delete_commands.py:handle_delete | reads project/config; writes runtime artifacts/state | 0 success; 2 controlled error; unhandled exception propagates. Деструктивно; подтверждение/--dry-run обязательны. | VERIFIED |
| python -m cli.main status | <topic> (required) | cli/dispatcher.py:33-35 | read-only | 0 success; 2 controlled error; unhandled exception propagates. Низкий; валидация topic/arguments. | VERIFIED |
| python -m cli.main set-status | <topic> (required); <status> (required) | cli/commands/topic_commands.py:handle_set_status | reads project/config; writes runtime artifacts/state | 0 success; 2 controlled error; unhandled exception propagates. Низкий; валидация topic/arguments. | VERIFIED |
| python -m cli.main config | <topic> (required) | cli/dispatcher.py:37-39 | read-only | 0 success; 2 controlled error; unhandled exception propagates. Низкий; валидация topic/arguments. | VERIFIED |
| python -m cli.main list | нет | cli/dispatcher.py:29-31 | read-only | 0 success; 2 controlled error; unhandled exception propagates. Низкий; валидация topic/arguments. | VERIFIED |
| python -m cli.main doctor | нет | cli/commands/doctor_commands.py:handle_doctor | read-only | 0 success; 2 controlled error; unhandled exception propagates. Низкий; валидация topic/arguments. | VERIFIED |
| python -m cli.main prompt list-stages | нет | cli/commands/prompt_commands.py:handle_prompt | reads project/config; writes runtime artifacts/state | 0 success; 2 controlled error; unhandled exception propagates. Низкий; валидация topic/arguments. | VERIFIED |
| python -m cli.main prompt get | <topic> (required); --stage (required) | cli/commands/prompt_commands.py:handle_prompt | reads project/config; writes runtime artifacts/state | 0 success; 2 controlled error; unhandled exception propagates. Низкий; валидация topic/arguments. | VERIFIED |
| python -m cli.main prompt render | <topic> (required); --stage (required); --variables (required); --provider (default=None); --model (default=None) | cli/commands/prompt_commands.py:handle_prompt | reads project/config; writes runtime artifacts/state | 0 success; 2 controlled error; unhandled exception propagates. Низкий; валидация topic/arguments. | VERIFIED |
| python -m cli.main prompt save | <topic> (default=None); --stage (required); --scope (default='topic'); --file (required); --select/--no-select (default=True) | cli/commands/prompt_commands.py:handle_prompt | reads project/config; writes runtime artifacts/state | 0 success; 2 controlled error; unhandled exception propagates. Низкий; валидация topic/arguments. | VERIFIED |
| python -m cli.main prompt history | <topic> (default=None); --stage (required); --scope (default='topic') | cli/commands/prompt_commands.py:handle_prompt | reads project/config; writes runtime artifacts/state | 0 success; 2 controlled error; unhandled exception propagates. Низкий; валидация topic/arguments. | VERIFIED |
| python -m cli.main prompt compare | <topic> (default=None); --stage (required); --left (required); --right (required) | cli/commands/prompt_commands.py:handle_prompt | reads project/config; writes runtime artifacts/state | 0 success; 2 controlled error; unhandled exception propagates. Низкий; валидация topic/arguments. | VERIFIED |
| python -m cli.main prompt restore | <topic> (default=None); --stage (required); --scope (default='topic'); --revision (required) | cli/commands/prompt_commands.py:handle_prompt | reads project/config; writes runtime artifacts/state | 0 success; 2 controlled error; unhandled exception propagates. Низкий; валидация topic/arguments. | VERIFIED |
| python -m cli.main prompt select | <topic> (default=None); --stage (required); --scope (default='topic'); --revision (required) | cli/commands/prompt_commands.py:handle_prompt | reads project/config; writes runtime artifacts/state | 0 success; 2 controlled error; unhandled exception propagates. Низкий; валидация topic/arguments. | VERIFIED |
| python -m cli.main prompt reset | <topic> (required); --stage (required) | cli/commands/prompt_commands.py:handle_prompt | reads project/config; writes runtime artifacts/state | 0 success; 2 controlled error; unhandled exception propagates. Сбрасывает topic override. | VERIFIED |
| python -m cli.main regenerate outline | <topic> (required); --prompt-revision (default=None); --mock (default=False); --max-attempts (default=1) | cli/commands/regenerate_commands.py:handle_regenerate | reads project/config; writes runtime artifacts/state | 0 success; 2 controlled error; unhandled exception propagates. Низкий; валидация topic/arguments. | VERIFIED |
| python -m cli.main regenerate scene | <topic> (required); --scene (required); --prompt-revision (default=None); --mock (default=False); --max-attempts (default=1) | cli/commands/regenerate_commands.py:handle_regenerate | reads project/config; writes runtime artifacts/state | 0 success; 2 controlled error; unhandled exception propagates. Низкий; валидация topic/arguments. | VERIFIED |
| python -m cli.main regenerate scene-script | <topic> (required); --scene (required); --prompt-revision (default=None); --mock (default=False); --max-attempts (default=1) | cli/commands/regenerate_commands.py:handle_regenerate | reads project/config; writes runtime artifacts/state | 0 success; 2 controlled error; unhandled exception propagates. Низкий; валидация topic/arguments. | VERIFIED |
| python -m cli.main assemble | <topic> (required); --max-attempts (default=1) | cli/commands/regenerate_commands.py:handle_assemble | reads project/config; writes runtime artifacts/state | 0 success; 2 controlled error; unhandled exception propagates. Низкий; валидация topic/arguments. | VERIFIED |
| python -m cli.main validate-artifact | <topic> (required); --artifact-kind (required); --artifact-id (required); --revision (required) | cli/commands/quality_commands.py:handle_validate_artifact | read-only | 0 success; 2 controlled error; unhandled exception propagates. Низкий; валидация topic/arguments. | VERIFIED |
| python -m cli.main fact-check-artifact | <topic> (required); --artifact-kind (required); --artifact-id (required); --revision (required) | cli/commands/quality_commands.py:handle_fact_check_artifact | read-only | 0 success; 2 controlled error; unhandled exception propagates. Низкий; валидация topic/arguments. | VERIFIED |
| python -m cli.main jobs list | --topic (default=None) | cli/commands/job_commands.py:handle_jobs | reads project/config; writes runtime artifacts/state | 0 success; 2 controlled error; unhandled exception propagates. Низкий; валидация topic/arguments. | VERIFIED |
| python -m cli.main jobs status | <job_id> (required) | cli/commands/job_commands.py:handle_jobs | reads project/config; writes runtime artifacts/state | 0 success; 2 controlled error; unhandled exception propagates. Низкий; валидация topic/arguments. | VERIFIED |
| python -m cli.main jobs cancel | <job_id> (required) | cli/commands/job_commands.py:handle_jobs | reads project/config; writes runtime artifacts/state | 0 success; 2 controlled error; unhandled exception propagates. Низкий; валидация topic/arguments. | VERIFIED |
| python -m cli.main init | <topic> (required); --title (default=None); --status (default='draft'); --niche (default=None); --cluster (default=None); --episode (default=None); --overwrite (default=False) | cli/commands/topic_commands.py:handle_init | reads project/config; writes runtime artifacts/state | 0 success; 2 controlled error; unhandled exception propagates. Создаёт проект; --overwrite рискован. | VERIFIED |
| python -m cli.main run | <topic> (default=None); --resume-from (default=None); --cluster (default=None); --dry-run (default=False); --mock (default=False); --fail-fast/--no-fail-fast (default=None); --product (default='text') | cli/commands/run_commands.py:handle_run | reads project/config; writes runtime artifacts/state | 0 success; 2 controlled error; unhandled exception propagates. Создаёт/обновляет pipeline artifacts. | FUNCTIONAL BUT INCOMPLETE |

### Operator CLI

| Команда | Параметры | Handler/эффект | Статус |
| --- | --- | --- | --- |
| python -m ui.operator_cli doctor | нет | DiagnosticsService.run; exit 1 only BLOCKED | VERIFIED |
| … port / version / release-info | нет | read-only configuration/version | VERIFIED |
| … migrate | нет | ReleaseService.migrate; idempotent schema marker | VERIFIED |
| … backup | --topic; --include-exports | BackupService project/all | VERIFIED |
| … restore | backup_id; --source-topic; --target-topic | verified non-overwrite restore | VERIFIED |
| … logs / support-bundle | нет | bounded redacted tail / ZIP | VERIFIED |

## 12. Полный справочник HTTP API

Ниже перечислены все 120 route records из ui/backend/workspace_api.py:76-627. Authentication assumption едина: удалённой аутентификации нет; безопасность основана на mandatory loopback bind, Host/Origin/Sec-Fetch checks и same-origin browser. Публиковать порт через proxy нельзя.

| Method | Path | Action/service | Request → response | Validation/errors/auth | Tests | Статус |
| --- | --- | --- | --- | --- | --- | --- |
| GET | /api/operator/health | operator_health | path/query; body отсутствует → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=operator | tests/test_browser_mvp_export.py; tests/test_operator_usability.py | VERIFIED |
| GET | /api/operator/diagnostics | operator_diagnostics | path/query; body отсутствует → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=operator | tests/test_browser_mvp_export.py; tests/test_operator_usability.py | VERIFIED |
| GET | /api/operator/logs | operator_logs | path/query; body отсутствует → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=operator | tests/test_browser_mvp_export.py; tests/test_operator_usability.py | VERIFIED |
| POST | /api/operator/support-bundle | operator_support_bundle | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=operator | tests/test_browser_mvp_export.py; tests/test_operator_usability.py | VERIFIED |
| GET | /api/operator/settings | operator_settings | path/query; body отсутствует → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=operator | tests/test_browser_mvp_export.py; tests/test_operator_usability.py | VERIFIED |
| PUT | /api/operator/settings | operator_settings_save | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=operator | tests/test_browser_mvp_export.py; tests/test_operator_usability.py | VERIFIED |
| GET | /api/operator/recovery | operator_recovery | path/query; body отсутствует → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=operator | tests/test_browser_mvp_export.py; tests/test_operator_usability.py | VERIFIED |
| POST | /api/operator/recovery/action | operator_recovery_action | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=operator | tests/test_browser_mvp_export.py; tests/test_operator_usability.py | VERIFIED |
| POST | /api/operator/recovery/moves/{move_id}/restore | operator_recovery_restore | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=operator | tests/test_browser_mvp_export.py; tests/test_operator_usability.py | VERIFIED |
| GET | /api/operator/backups | operator_backups | path/query; body отсутствует → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=operator | tests/test_browser_mvp_export.py; tests/test_operator_usability.py | VERIFIED |
| POST | /api/operator/backups | operator_backup_create | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=operator | tests/test_browser_mvp_export.py; tests/test_operator_usability.py | VERIFIED |
| GET | /api/operator/backups/{backup_id} | operator_backup | path/query; body отсутствует → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=operator | tests/test_browser_mvp_export.py; tests/test_operator_usability.py | VERIFIED |
| POST | /api/operator/backups/{backup_id}/restore | operator_backup_restore | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=operator | tests/test_browser_mvp_export.py; tests/test_operator_usability.py | VERIFIED |
| POST | /api/operator/shutdown | operator_shutdown | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=operator | tests/test_browser_mvp_export.py; tests/test_operator_usability.py | VERIFIED |
| GET | /api/projects | projects | path/query; body отсутствует → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| POST | /api/projects | project_create | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| PUT | /api/projects/{topic_id}/title | project_rename | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| POST | /api/projects/{topic_id}/duplicate | project_duplicate | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| POST | /api/projects/{topic_id}/archive | project_archive | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| POST | /api/projects/{topic_id}/unarchive | project_unarchive | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| DELETE | /api/projects/{topic_id} | project_delete | path/query; body отсутствует → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| GET | /api/jobs | jobs | path/query; body отсутствует → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=jobs/regeneration | tests/test_selective_regeneration_jobs.py | VERIFIED |
| GET | /api/jobs/{job_id} | job | path/query; body отсутствует → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=jobs/regeneration | tests/test_selective_regeneration_jobs.py | VERIFIED |
| POST | /api/jobs/{job_id}/cancel | job_cancel | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=jobs/regeneration | tests/test_selective_regeneration_jobs.py | VERIFIED |
| GET | /api/jobs/{job_id}/log | job_log | path/query; body отсутствует → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=jobs/regeneration | tests/test_selective_regeneration_jobs.py | VERIFIED |
| GET | /api/topics/{topic_id}/workspace | workspace | path/query; body отсутствует → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| GET | /api/topics/{topic_id}/context | context | path/query; body отсутствует → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| PUT | /api/topics/{topic_id}/context | context_save | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| GET | /api/topics/{topic_id}/provider-settings | provider_settings | path/query; body отсутствует → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| PUT | /api/topics/{topic_id}/provider-settings | provider_settings_save | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| GET | /api/topics/{topic_id}/audio | audio | path/query; body отсутствует → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=audio | tests/test_audio_processing_workflow.py; tests/test_audio_domain_provider.py | VERIFIED |
| PUT | /api/topics/{topic_id}/audio/profile | audio_profile_save | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=audio | tests/test_audio_processing_workflow.py; tests/test_audio_domain_provider.py | VERIFIED |
| POST | /api/topics/{topic_id}/audio/generate | audio_generate | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=audio | tests/test_audio_processing_workflow.py; tests/test_audio_domain_provider.py | VERIFIED |
| PUT | /api/topics/{topic_id}/audio/pronunciation | audio_pronunciation_save | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=audio | tests/test_audio_processing_workflow.py; tests/test_audio_domain_provider.py | VERIFIED |
| POST | /api/topics/{topic_id}/audio/pronunciation/preview | audio_pronunciation_preview | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=audio | tests/test_audio_processing_workflow.py; tests/test_audio_domain_provider.py | VERIFIED |
| POST | /api/topics/{topic_id}/audio/scenes/{scene_id}/replace | audio_replace | application/octet-stream + validated query metadata → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=audio | tests/test_audio_processing_workflow.py; tests/test_audio_domain_provider.py | VERIFIED |
| POST | /api/topics/{topic_id}/audio/scenes/{scene_id}/approve | audio_approve | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=audio | tests/test_audio_processing_workflow.py; tests/test_audio_domain_provider.py | VERIFIED |
| GET | /api/topics/{topic_id}/audio/revisions/{revision_id}/content | audio_revision_content | path/query; body отсутствует → binary media + Content-Type | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=audio | tests/test_audio_processing_workflow.py; tests/test_audio_domain_provider.py | VERIFIED |
| POST | /api/topics/{topic_id}/audio/manifest | audio_manifest | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=audio | tests/test_audio_processing_workflow.py; tests/test_audio_domain_provider.py | VERIFIED |
| GET | /api/topics/{topic_id}/audio/final/content | audio_final_content | path/query; body отсутствует → binary media + Content-Type | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=audio | tests/test_audio_processing_workflow.py; tests/test_audio_domain_provider.py | VERIFIED |
| GET | /api/topics/{topic_id}/visuals | visuals | path/query; body отсутствует → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=visuals | tests/test_visual_workflow.py | VERIFIED |
| POST | /api/topics/{topic_id}/visuals/prompts/generate | visual_prompts_generate | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=visuals | tests/test_visual_workflow.py | VERIFIED |
| PUT | /api/topics/{topic_id}/visuals/scenes/{scene_id}/prompt | visual_prompt_save | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=visuals | tests/test_visual_workflow.py | VERIFIED |
| POST | /api/topics/{topic_id}/visuals/scenes/{scene_id}/prompt/preview | visual_prompt_preview | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=visuals | tests/test_visual_workflow.py | VERIFIED |
| POST | /api/topics/{topic_id}/visuals/generate | visual_generate | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=visuals | tests/test_visual_workflow.py | VERIFIED |
| POST | /api/topics/{topic_id}/visuals/scenes/{scene_id}/slots/{slot_kind}/import | visual_import | application/octet-stream + validated query metadata → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=visuals | tests/test_visual_workflow.py | VERIFIED |
| POST | /api/topics/{topic_id}/visuals/scenes/{scene_id}/slots/{slot_kind}/approve | visual_approve | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=visuals | tests/test_visual_workflow.py | VERIFIED |
| POST | /api/topics/{topic_id}/visuals/scenes/{scene_id}/slots/{slot_kind}/detach | visual_detach | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=visuals | tests/test_visual_workflow.py | VERIFIED |
| GET | /api/topics/{topic_id}/visuals/revisions/{revision_id}/content | visual_content | path/query; body отсутствует → binary media + Content-Type | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=visuals | tests/test_visual_workflow.py | VERIFIED |
| GET | /api/topics/{topic_id}/visuals/revisions/{revision_id}/preview | visual_preview | path/query; body отсутствует → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=visuals | tests/test_visual_workflow.py | VERIFIED |
| POST | /api/topics/{topic_id}/visuals/manifest | visual_manifest | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=visuals | tests/test_visual_workflow.py | VERIFIED |
| POST | /api/topics/{topic_id}/visuals/thumbnail/import | thumbnail_import | application/octet-stream + validated query metadata → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=visuals | tests/test_visual_workflow.py | VERIFIED |
| POST | /api/topics/{topic_id}/visuals/thumbnail/generate | thumbnail_generate | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=visuals | tests/test_visual_workflow.py | VERIFIED |
| POST | /api/topics/{topic_id}/visuals/thumbnail/approve | thumbnail_approve | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=visuals | tests/test_visual_workflow.py | VERIFIED |
| GET | /api/topics/{topic_id}/visuals/thumbnail/{revision_id}/content | thumbnail_content | path/query; body отсутствует → binary media + Content-Type | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=visuals | tests/test_visual_workflow.py | VERIFIED |
| GET | /api/topics/{topic_id}/visuals/thumbnail/{revision_id}/preview | thumbnail_preview | path/query; body отсутствует → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=visuals | tests/test_visual_workflow.py | VERIFIED |
| GET | /api/topics/{topic_id}/render | render | path/query; body отсутствует → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=render | tests/test_render_workflow.py; tests/test_real_ffmpeg_rendering.py | VERIFIED |
| POST | /api/topics/{topic_id}/render/plan | render_plan | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=render | tests/test_render_workflow.py; tests/test_real_ffmpeg_rendering.py | VERIFIED |
| POST | /api/topics/{topic_id}/render/jobs | render_start | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=render | tests/test_render_workflow.py; tests/test_real_ffmpeg_rendering.py | VERIFIED |
| POST | /api/topics/{topic_id}/render/jobs/{job_id}/cancel | render_cancel | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=render | tests/test_render_workflow.py; tests/test_real_ffmpeg_rendering.py | VERIFIED |
| GET | /api/topics/{topic_id}/render/jobs/{job_id}/log | render_job_log | path/query; body отсутствует → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=render | tests/test_render_workflow.py; tests/test_real_ffmpeg_rendering.py | VERIFIED |
| GET | /api/topics/{topic_id}/render/video/content | render_video_current | path/query; body отсутствует → binary media + Content-Type | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=render | tests/test_render_workflow.py; tests/test_real_ffmpeg_rendering.py | VERIFIED |
| GET | /api/topics/{topic_id}/render/video/{revision_id}/content | render_video_revision | path/query; body отсутствует → binary media + Content-Type | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=render | tests/test_render_workflow.py; tests/test_real_ffmpeg_rendering.py | VERIFIED |
| GET | /api/topics/{topic_id}/render/subtitles/content | render_subtitle_current | path/query; body отсутствует → binary media + Content-Type | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=render | tests/test_render_workflow.py; tests/test_real_ffmpeg_rendering.py | VERIFIED |
| GET | /api/topics/{topic_id}/render/subtitles/{revision_id}/content | render_subtitle_revision | path/query; body отсутствует → binary media + Content-Type | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=render | tests/test_render_workflow.py; tests/test_real_ffmpeg_rendering.py | VERIFIED |
| GET | /api/topics/{topic_id}/sources | sources | path/query; body отсутствует → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| POST | /api/topics/{topic_id}/sources/paste | source_paste | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| POST | /api/topics/{topic_id}/sources/import | source_import | application/octet-stream + validated query metadata → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| GET | /api/topics/{topic_id}/sources/{source_id} | source | path/query; body отсутствует → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| PUT | /api/topics/{topic_id}/sources/{source_id} | source_update | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| GET | /api/topics/{topic_id}/prompts | prompts | path/query; body отсутствует → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| GET | /api/topics/{topic_id}/prompts/{stage} | prompt | path/query; body отсутствует → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| PUT | /api/topics/{topic_id}/prompts/{stage} | prompt_save | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| POST | /api/topics/{topic_id}/prompts/{stage}/preview | prompt_preview | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| GET | /api/topics/{topic_id}/prompts/{stage}/revisions | prompt_revisions | path/query; body отсутствует → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| GET | /api/topics/{topic_id}/prompts/{stage}/compare | prompt_compare | path/query; body отсутствует → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| POST | /api/topics/{topic_id}/prompts/{stage}/restore | prompt_restore | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| POST | /api/topics/{topic_id}/prompts/{stage}/reset | prompt_reset | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| GET | /api/topics/{topic_id}/outline | outline | path/query; body отсутствует → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| PUT | /api/topics/{topic_id}/outline/draft | outline_draft | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| POST | /api/topics/{topic_id}/outline/approve | outline_approve | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| GET | /api/topics/{topic_id}/outline/revisions | outline_revisions | path/query; body отсутствует → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| POST | /api/topics/{topic_id}/outline/restore | outline_restore | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| GET | /api/topics/{topic_id}/scenes | scenes | path/query; body отсутствует → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| POST | /api/topics/{topic_id}/scenes | scene_add | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| POST | /api/topics/{topic_id}/scenes/reorder | scenes_reorder | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| POST | /api/topics/{topic_id}/scenes/approve-all | scenes_approve_all | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| GET | /api/topics/{topic_id}/scenes/{scene_id} | scene | path/query; body отсутствует → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| PUT | /api/topics/{topic_id}/scenes/{scene_id}/draft | scene_draft | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| DELETE | /api/topics/{topic_id}/scenes/{scene_id} | scene_delete | path/query; body отсутствует → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| POST | /api/topics/{topic_id}/scenes/{scene_id}/approve | scene_approve | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| GET | /api/topics/{topic_id}/scene-scripts/{scene_id} | scene_script | path/query; body отсутствует → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| PUT | /api/topics/{topic_id}/scene-scripts/{scene_id}/draft | scene_script_draft | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| POST | /api/topics/{topic_id}/scene-scripts/{scene_id}/approve | scene_script_approve | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| GET | /api/topics/{topic_id}/final-script | final_script | path/query; body отсутствует → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| PUT | /api/topics/{topic_id}/final-script/draft | final_script_draft | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| POST | /api/topics/{topic_id}/final-script/approve | final_script_approve | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| POST | /api/topics/{topic_id}/final-script/assemble | final_script_assemble | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| GET | /api/topics/{topic_id}/artifacts/{kind}/{artifact_id}/revisions | artifact_revisions | path/query; body отсутствует → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| GET | /api/topics/{topic_id}/artifacts/{kind}/{artifact_id}/revisions/{revision_id} | artifact_revision | path/query; body отсутствует → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| POST | /api/topics/{topic_id}/artifacts/{kind}/{artifact_id}/restore | artifact_restore | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| GET | /api/topics/{topic_id}/artifacts/{kind}/{artifact_id}/compare | artifact_compare | path/query; body отсутствует → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| POST | /api/topics/{topic_id}/regenerate/outline | regenerate_outline | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=jobs/regeneration | tests/test_selective_regeneration_jobs.py | VERIFIED |
| POST | /api/topics/{topic_id}/generate/scenes | generate_scenes | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=jobs/regeneration | tests/test_selective_regeneration_jobs.py | VERIFIED |
| POST | /api/topics/{topic_id}/regenerate/scenes/{scene_id} | regenerate_scene | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=jobs/regeneration | tests/test_selective_regeneration_jobs.py | VERIFIED |
| POST | /api/topics/{topic_id}/regenerate/scene-scripts/{scene_id} | regenerate_scene_script | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=jobs/regeneration | tests/test_selective_regeneration_jobs.py | VERIFIED |
| POST | /api/topics/{topic_id}/assemble | assemble_job | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| POST | /api/topics/{topic_id}/validate | validate_job | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| POST | /api/topics/{topic_id}/fact-check | fact_check_job | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| POST | /api/topics/{topic_id}/content-quality | content_quality_job | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=workspace | tests/test_text_workspace_services.py | VERIFIED |
| GET | /api/topics/{topic_id}/assets | assets | path/query; body отсутствует → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=export/assets | tests/test_browser_mvp_export.py | VERIFIED |
| POST | /api/topics/{topic_id}/assets/import | asset_import | application/octet-stream + validated query metadata → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=export/assets | tests/test_browser_mvp_export.py | VERIFIED |
| GET | /api/topics/{topic_id}/assets/{asset_id}/content | asset_content | path/query; body отсутствует → binary media + Content-Type | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=export/assets | tests/test_browser_mvp_export.py | VERIFIED |
| DELETE | /api/topics/{topic_id}/assets/{asset_id} | asset_delete | path/query; body отсутствует → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=export/assets | tests/test_browser_mvp_export.py | VERIFIED |
| PUT | /api/topics/{topic_id}/assets/background-music | background_music | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=export/assets | tests/test_browser_mvp_export.py | VERIFIED |
| PUT | /api/topics/{topic_id}/export/metadata | youtube_metadata | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=export/assets | tests/test_browser_mvp_export.py | VERIFIED |
| GET | /api/topics/{topic_id}/export/readiness | export_readiness | path/query; body отсутствует → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=export/assets | tests/test_browser_mvp_export.py | VERIFIED |
| GET | /api/topics/{topic_id}/exports | exports | path/query; body отсутствует → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=export/assets | tests/test_browser_mvp_export.py | VERIFIED |
| POST | /api/topics/{topic_id}/exports | export_create | application/json; unknown fields rejected → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=export/assets | tests/test_browser_mvp_export.py | VERIFIED |
| GET | /api/topics/{topic_id}/exports/{export_id} | export | path/query; body отсутствует → structured JSON | Host/Origin/Sec-Fetch loopback gate; route IDs; service invariants; 400/404/409/413/415/422; 500 sanitized; family=export/assets | tests/test_browser_mvp_export.py | VERIFIED |

Общие body contracts: JSON ≤1 MiB и exact application/json; binary ≤500 MiB и validated Content-Type/query. Unknown JSON/query fields rejected. ApiError формирует структурированные ответы; unexpected errors не раскрывают secret values. Evidence: workspace_api.py:48-49,769-907,2074-2424; response.py:60-77; routes.py:241-284.

## 13. Конфигурация

| Key/section | Default | Validation / storage | Статус |
| --- | --- | --- | --- |
| data_dir/output_dir/export_dir/backup_dir | managed: projects/outputs/exports/backups | relative paths resolved inside runtime root | VERIFIED |
| text_provider/model/endpoint | mock / llama3.1:8b / localhost:11434 | mock\|local_http\|openai; endpoint validation | VERIFIED |
| text_timeout_sec/retry_count | 30 / 3 | bounded numeric | VERIFIED |
| default_language/style/duration | Russian / documentary / 480 | project initialization override | VERIFIED |
| ffmpeg_path | ffmpeg | Doctor resolves executable | FUNCTIONAL BUT INCOMPLETE |
| tts_provider/model/voice | not_configured / eleven_multilingual_v2 / default | secret separated; warning until configured | FUNCTIONAL BUT INCOMPLETE |
| max_asset_size_mb | 500 | operator/API ceilings | VERIFIED |
| application_port | 8765 | 1..65535; loopback only | VERIFIED |
| text_api_key/tts_api_key | unset | secrets/secrets.json; API returns presence only | VERIFIED |
| GenerationConfig.script | language en, duration 1800 base defaults | project/operator layer normally overrides; source default differs | FUNCTIONAL BUT INCOMPLETE |
| TTSConfig | mock, WAV 44.1k mono, -16 LUFS, AAC 192k | typed field/range validation | VERIFIED |
| Images/Video/Pipeline | 2 images, 1280×720; 30fps MP4; retry=3 | typed validation | VERIFIED |
| TOYOUGEN_RUNTIME_ROOT | unset=dev source root | must be absolute; child process only | VERIFIED |
| OPENAI_API_KEY/ELEVENLABS_API_KEY | unset | fallback only; redacted logs | FUNCTIONAL BUT INCOMPLETE |
| TOYOUGEN_VISUAL_ENDPOINT | unset | required for local_http visuals | FUNCTIONAL BUT INCOMPLETE |

## 14. Жизненный цикл проекта

| Этап | Инвариант/операция | Evidence | Статус |
| --- | --- | --- | --- |
| Create/open | safe topic ID, registry/data consistency, typed profile | ProjectService; browser E2E | VERIFIED |
| Context/sources | stale-save conflict; paste/import/update with trust/evidence | ContextService/SourceService tests | VERIFIED |
| Prompts | default/global/topic revisions, preview, select/reset | PromptWorkspaceService; prompt tests | VERIFIED |
| Outline | draft, optimistic concurrency, approve, history/restore | WorkspaceService; history tests | VERIFIED |
| Scenes/scripts | stable IDs, reorder, soft delete, per-scene approval | text workspace/selective tests | VERIFIED |
| Final script | assemble only approved scene scripts; independent draft | artifact pipeline integration | VERIFIED |
| Quality | revision-bound validation/fact-check/content report | content quality tests | VERIFIED |
| Audio/visual/render | approved revisions required by downstream plans | audio/visual/render integration | VERIFIED |
| Backup/recovery | checksum verify; restore copy; no overwrite | operator tests | VERIFIED |
| Delete | exact project target, link-like refusal; history implications | project security tests | VERIFIED |
| Undelete scene/export deletion | No dedicated UI | state.js/API inventory | MISSING |

| Pipeline step | Consumes | Produces | Gate |
| --- | --- | --- | --- |
| validate_topic/fact_check | topic/context/sources | facts/evidence | source validation |
| generate_outline | prompt + context/facts | outline candidates/selected | schema + source grounding |
| generate_scenes | approved outline | scene plan/scenes | IDs/count/durations |
| generate_scene_scripts | approved scenes | per-scene scripts | schema/word count |
| assemble/validate/fact-check script | approved scripts | final + reports | revision-bound PASS |
| tts/images/video | approved text/media | audio/visual/render revisions | approval + media validation |
| shorts/metadata/markdown/pdf | script/video | secondary outputs | legacy product pipeline |

## 15. Система prompts

| Stage | Default assets | Scopes/revisions | Inputs | Статус |
| --- | --- | --- | --- | --- |
| outline | outline.json + outline.user.txt | default/global/topic; history/select/restore | context, sources, language/style/duration | VERIFIED |
| scene_plan | scene_plan.json + scene_plan.user.txt | same | approved outline, scene count/durations | VERIFIED |
| scene_script | scene_script.json + scene_script.user.txt | same | scene, facts, channel profile | VERIFIED |
| audio/visual/render | domain config, not editable prompt stages | specialized settings/workflows | approved artifacts | PARTIALLY IMPLEMENTED |

Rendered prompt records persist system/user/combined text and metadata, enabling provenance in exports. Unknown variables and scope mismatches are rejected. Audit limitation: live-provider prompt quality and cost behavior не проверялись.

## 16. Источники и evidence management

| Контроль | Реализация | Статус | Evidence |
| --- | --- | --- | --- |
| Paste/import/update | SourceService with size/type/path validation | VERIFIED | core/application/sources; API routes |
| Trust metadata | source ID/title/trust/content; project-local storage | VERIFIED | source_store.py |
| Prompt grounding | context/facts/source content included in generation inputs | VERIFIED | text generation tests |
| Fact-check | claims tied to local evidence and exact revision | VERIFIED | quality reports; first video |
| External source freshness | No autonomous web verification | MISSING | product scope |
| Licensing | Visual license metadata/credits exported; operator supplied | FUNCTIONAL BUT INCOMPLETE | visual workflow/export service |

## 17. Качество контента

| Критерий | Автоматический/ручной контроль | First-video evidence | Статус |
| --- | --- | --- | --- |
| Source grounding/factuality | revision-bound fact check, supported/uncertain/contradicted | 4 claims; 3 supported; 0 uncertain/contradicted | VERIFIED |
| Hook | content analyzer + editorial review | distinction confidence vs accuracy in first 30 s | VERIFIED |
| Pacing/duration | scene targets, word counts, render plan | 5 scenes; 509.208 s | VERIFIED |
| Repetition/transitions/conclusion | heuristics + human approval | documented editorial review | FUNCTIONAL BUT INCOMPLETE |
| Style/grammar/language | project profile + quality report | Russian Umbra Scientia script | VERIFIED |
| Medical/legal overclaim | source boundaries + human review | explicit evidence limits | VERIFIED |
| Semantic truth at scale | No independent external fact service | local evidence only | FUNCTIONAL BUT INCOMPLETE |
| Approval gate | downstream consumes approved revision IDs | 13 approved IDs in export manifest | VERIFIED |

## 18. Модель revisions, drafts и approvals

Draft, immutable revision and approval pointer разделены. Saves use optimistic concurrency/content hashes; restore создаёт новый draft/revision вместо переписывания истории. Downstream manifests bind exact approved IDs and hashes.

| Invariant | Mechanism | Failure behavior | Статус |
| --- | --- | --- | --- |
| Immutable history | RevisionStore per artifact/scene | corrupt/missing revision rejected | VERIFIED |
| Independent draft | DraftStore + base revision/hash | 409 stale conflict | VERIFIED |
| Approval pointer | ApprovalStore exact revision/hash | stale approval surfaced | VERIFIED |
| Restore | history service rebases as new draft | original history preserved | VERIFIED |
| Compare | left/right revision diff | unknown IDs rejected | VERIFIED |
| Soft scene removal | history retained | no dedicated undelete UI | FUNCTIONAL BUT INCOMPLETE |

## 19. Selective regeneration

| Operation | Isolation guarantee | Job/API/CLI | Статус |
| --- | --- | --- | --- |
| Outline | new revision; existing selected state preserved until approval | POST /regenerate/outline; CLI regenerate outline | VERIFIED |
| Scene plan | generate scenes from selected outline | POST /generate/scenes | VERIFIED |
| One scene | stable scene ID; siblings unchanged | POST /regenerate/scenes/{id}; CLI regenerate scene | VERIFIED |
| One scene script | only target script revision changes | POST /regenerate/scene-scripts/{id} | VERIFIED |
| Assembly/quality | jobs bind current approved inputs | /assemble,/validate,/fact-check,/content-quality | VERIFIED |
| Live provider interruption | cooperative after provider returns | job cancellation flag | FUNCTIONAL BUT INCOMPLETE |

## 20. Задания

| Capability | Behavior | Evidence | Статус |
| --- | --- | --- | --- |
| Persisted lifecycle | queued/running/succeeded/failed/cancelled + reload | GenerationJobStore; lifecycle tests | VERIFIED |
| Polling | UI refresh each second | app.js:240 | VERIFIED |
| Logs | per-job redacted append; bounded API read | generation_job_store.py:78; operator logs | VERIFIED |
| Retry | bounded max attempts/provider retry metadata | provider/job tests | VERIFIED |
| Cancellation | queued/running cooperative; render stage checkpoints | render_engine.py:578 | FUNCTIONAL BUT INCOMPLETE |
| Retention | No explicit long-term pruning policy located | job store/API | MISSING |
| Concurrency | single local process/threads; no distributed lock | single-user product boundary | PARTIALLY IMPLEMENTED |

## 21. TTS

| Provider | Request/retry/cache | Qualification | Статус |
| --- | --- | --- | --- |
| mock | deterministic WAV + alignment | full tests | VERIFIED |
| manual | validated import as revision | first video uses Windows SAPI WAVs through manual path | VERIFIED |
| ElevenLabs | multilingual request, key resolution, bounded errors/retry metadata | adapter tests only; no paid call | FUNCTIONAL BUT INCOMPLETE |
| Global setting | not_configured by default; Doctor warning | operator settings | FUNCTIONAL BUT INCOMPLETE |

- Pronunciation dictionary and preview exist; replacement happens before synthesis.
- Per-scene text hash/profile enables cache reuse; approvals remain explicit.
- Real narration can be produced through manual import today; one-click real provider narration is not independently qualified.

## 22. Аудио

| Проверка | Реализация/результат | Статус | Evidence |
| --- | --- | --- | --- |
| Scene mapping | one approved revision per active scene | VERIFIED | AudioManifest/AudioWorkflowService |
| Formats | WAV/MP3/M4A/AAC/FLAC imports; probe via WAV/ffprobe | VERIFIED | audio_processor.py:58-364 |
| Normalization | loudness target, true peak, silence trim, channels/rate | VERIFIED | audio_processor.py:90-318 |
| Duration | tolerance vs scene target; final concatenate/encode | VERIFIED | audio workflow tests |
| Caching | text/profile hash match | VERIFIED | AudioStore.cached_revision |
| Manual replacement | validated revision then approve | VERIFIED | audio_replace/audio_approve routes |
| First video | AAC + 5 approved WAV; -15.9 LUFS, -4 dBFS | VERIFIED | export hashes + release report |
| Human listening | не выполнено аудитором | UNCERTAIN | manual pre-publish gate |

## 23. Визуальные материалы

| Capability | Реализация | Статус | Evidence |
| --- | --- | --- | --- |
| Prompt model | subject/action/composition/environment/style/negative | VERIFIED | VisualWorkflowService |
| Providers | mock, local_http, manual import | FUNCTIONAL BUT INCOMPLETE | providers/factory.py; live endpoint unset |
| Coverage | required slots per active scene + manifest | VERIFIED | coverage/consistency checks |
| Dimensions/type/size | signature + Pillow/ffprobe metadata; limits | VERIFIED | visual workflow tests |
| Duplicates | content hashes and consistency checks | VERIFIED | VisualStore.all_content_hashes |
| Licenses | source/license/author/URL metadata and credits | FUNCTIONAL BUT INCOMPLETE | operator-provided truth |
| Thumbnail | import/generate/approve/versioned content | VERIFIED | thumbnail routes/tests |
| First video | 20 active slots + approved thumbnail | VERIFIED | export manifest; media QA |
| Production image quality | local generated cards; no live provider qualification | UNCERTAIN | paid/external calls prohibited |

## 24. Видеорендеринг

| Контроль | Реализация | Статус | Evidence |
| --- | --- | --- | --- |
| Render plan | bind approved script/scenes/audio/visuals + profile hashes | VERIFIED | RenderPlanService:46-277 |
| Command safety | argument arrays, no shell interpolation | VERIFIED | FFmpegRunner:68-100 |
| Timing/sync | scene durations, concat/crossfade, pad/trim final streams | VERIFIED | real FFmpeg two-scene regression |
| Subtitles | external SRT + optional track/burn-in stages | VERIFIED | SubtitleService; RenderEngine |
| Background music | validated asset and mix settings | VERIFIED | asset/export/render tests |
| Cancel/resume | stage checkpoints + completed scene markers | VERIFIED | RenderEngine:56-184,621-633 |
| Failure history | command/log/error retained; current pointer unchanged | VERIFIED | render workflow failure tests |
| Media validation | codec/resolution/fps/duration/streams/loudness/checksums | VERIFIED | MediaValidator:34-278 |
| Real output | H.264 1920×1080 24fps + AAC + mov_text | VERIFIED | ffprobe actual final_video.mp4 |
| One-hour production soak | plan measured; full 1h encoding not executed | UNCERTAIN | Step18 synthetic plan only |

## 25. Субтитры

| Invariant | Result | Статус | Evidence |
| --- | --- | --- | --- |
| Generation | timings from render plan/scenes | VERIFIED | SubtitleService.generate |
| Readability | chunks preferred 72, max 92 chars | VERIFIED | subtitle_service.py:162-181 |
| Validation | order, bounds, text hash/content | VERIFIED | SubtitleService.validate |
| Packaging | external final.srt + embedded mov_text | VERIFIED | export + ffprobe |
| First video | 86 cues; normalized 7296/7296 characters | VERIFIED | FIRST_VIDEO_RELEASE_REPORT.md |
| YouTube preview | not uploaded/previewed | UNCERTAIN | manual publish checklist |

## 26. Export package

| Содержимое | Фактический пакет | Статус |
| --- | --- | --- |
| Script + per-scene scripts | final and five approved scene scripts | VERIFIED |
| Prompts | active revisions + rendered system/user/combined records | VERIFIED |
| Quality/sources | validation, fact-check, source JSON, credits | VERIFIED |
| Audio | manifest, final AAC, five approved WAV | VERIFIED |
| Visuals | manifest, 20 approved slots, thumbnail, licenses | VERIFIED |
| Video/subtitles | final MP4, render/media manifests, final SRT | VERIFIED |
| Metadata | YouTube title/description/tags | VERIFIED |
| Project manifest | topic/effective config/approved revision IDs | VERIFIED |
| Checksums | 116 entries; 0 missing/mismatch | VERIFIED |
| Actual totals | 117 files; 96 604 687 bytes | VERIFIED |

Проверен фактический пакет exports/memory_false_rehearsal/export_20260731T210925Z_ac88e023, а не только отчёт. manifest.json содержит 13 approved revision IDs. Дополнительный 117-й файл — сам manifest; его content_hashes покрывают 116 payload files.

## 27. Browser UI

| Экран | Основные действия | Риски/контроли | Статус |
| --- | --- | --- | --- |
| Projects | create/search/filter/open/rename/duplicate/archive/delete | confirm destructive; registry errors | VERIFIED |
| Context/Sources | edit context; paste/import/update evidence | dirty guard; size/type validation | VERIFIED |
| Prompts | stage edit/preview/history/select/reset | scope/revision visibility | VERIFIED |
| Outline/Scenes/Scripts/Final | structured editing, approvals, restore | optimistic conflicts; unsaved guard | VERIFIED |
| Quality/History/Jobs | reports, compare/restore, status/log/cancel | polling; stale binding shown | VERIFIED |
| Audio/Visuals/Render | generate/import/approve/plan/start/cancel | provider diagnostics; media validation | VERIFIED |
| Export | metadata/readiness/create/inspect | no delete control | FUNCTIONAL BUT INCOMPLETE |
| Settings | project provider/generation profile | secret values not echoed | VERIFIED |
| Doctor/App Settings/Backups | global diagnostics/recovery/settings | localhost operator controls | VERIFIED |
| Mobile/accessibility | 390×844 checked; focus-visible/aria labels | not full WCAG audit | FUNCTIONAL BUT INCOMPLETE |

## 28. Безопасность

| Finding/control | Severity | Assessment | Evidence | Статус |
| --- | --- | --- | --- | --- |
| Path traversal/reparse | High | root containment + link-like refusal | paths.py; negative tests | VERIFIED |
| Command injection | High | FFmpeg subprocess argument arrays; no shell | ffmpeg_runner.py:68-100 | VERIFIED |
| XSS | High | frontend escapes dynamic values; CSP blocks inline scripts | UI tests; response.py:65-74 | VERIFIED |
| CSRF/cross-origin | High | Host/Origin/Sec-Fetch and JSON type gate | routes.py:241-284; E2E | VERIFIED |
| Authentication | High if remote | none; acceptable only loopback single-user | architecture boundary | FUNCTIONAL BUT INCOMPLETE |
| Secrets | High | separate file, presence-only API, log redaction | settings/logger tests | VERIFIED |
| Uploads | Medium | type/length/path limits, but up to 500 MiB buffered | workspace_api.py:2172-2209 | FUNCTIONAL BUT INCOMPLETE |
| Archives | High | file/member/total/ratio/traversal limits + checksums | backup_service.py:29-33,462-560 | VERIFIED |
| Delete safety | High | exact roots, confirmation, no link-like recursion | ProjectService/uninstall tests | VERIFIED |
| Provider data | Medium | external provider receives prompt/audio text by configuration | provider adapters/docs | FUNCTIONAL BUT INCOMPLETE |
| Logs/support | Medium | 5 MiB×5 rotation; redacted bounded bundles | logger.py:57-84 | VERIFIED |
| Backups | Medium | not encrypted at rest | BackupService | FUNCTIONAL BUT INCOMPLETE |
| Dependency integrity | Medium | exact versions, no artifact hashes | requirements-lock.txt | FUNCTIONAL BUT INCOMPLETE |
| Package authenticity | Medium | SHA-256 present; no signature/tag | dist + no git tags | MISSING |

## 29. Надёжность

| Failure mode | Expected behavior | Evidence | Статус |
| --- | --- | --- | --- |
| Interrupted file write | temp + replace; rollback backups for groups/dirs | atomic.py:9-139; rollback tests | VERIFIED |
| Stale browser save | 409 conflict, no overwrite | workspace conflict tests | VERIFIED |
| Corrupt revision | controlled validation error; current approval retained | revision/integrity tests | VERIFIED |
| Provider timeout/429/500 | bounded retry metadata; raw diagnostic persisted/redacted | provider tests | VERIFIED |
| Interrupted render | job/error/log retained; completed scene resume markers | render tests | VERIFIED |
| Disk full | atomic target normally preserved; end-to-end disk exhaustion not injected | atomic design | FUNCTIONAL BUT INCOMPLETE |
| Restart | runtime/jobs/projects reloaded; abandoned job recovery | restart/recovery tests | VERIFIED |
| Migration | idempotent schema 1; newer schema blocked | release runtime tests | VERIFIED |
| Update rollback | source commit rollback when possible; data pre-backup | update.ps1 | FUNCTIONAL BUT INCOMPLETE |
| Backup corruption | checksum/ZIP/limits reject; no overwrite | operator tests | VERIFIED |
| Long Windows paths | application staging shortened; literal pytest temp still fails in deep worktree | audit command WinError 206 | FUNCTIONAL BUT INCOMPLETE |

## 30. Производительность

| Сценарий | Измерение/оценка | Интерпретация | Статус |
| --- | --- | --- | --- |
| 100 projects | 105.508 ms (Step18 synthetic) | comfortable list latency | VERIFIED |
| 100 scenes workspace | 2 304.704 ms after optimization | acceptable but visible | VERIFIED |
| 1001 revisions | 5 358.480 ms | needs pagination/index beyond extreme set | FUNCTIONAL BUT INCOMPLETE |
| 500 visual assets | 3 378.373 ms under profiler | acceptable extreme; indexed paths | FUNCTIONAL BUT INCOMPLETE |
| 5.37 MiB script | save 53.514 / load 34.594 ms | stream/atomic overhead low | VERIFIED |
| 128 MiB audio hash | 99.091 ms; peak 2.136 MiB | streaming memory fixed | VERIFIED |
| 1-hour/100-scene render plan | build 0.109 / serialize 4.517 ms | planning scales; encode soak absent | FUNCTIONAL BUT INCOMPLETE |
| 128 MiB export hash | 93.111 ms | streaming checksum adequate | VERIFIED |
| 128 MiB backup | 410.684 ms | streaming archive adequate | VERIFIED |
| Browser production workspace | 304 ms warm | daily use acceptable | VERIFIED |

Числа производительности взяты из воспроизводимых synthetic сценариев Step18 и сопоставлены с текущим кодом/регрессионными тестами; независимый аудитор не перезапускал тяжёлые 128 MiB/1001-revision профили, поэтому они не используются как SLA. Полный одночасовой encode/soak остаётся UNCERTAIN.

## 31. Тесты

| Gate | Exact result | Scope | Статус |
| --- | --- | --- | --- |
| Полный pytest | 563 passed, 5 skipped in 54.55s | 72 test files; isolated short basetemp | VERIFIED |
| Literal required command | 40 failed, 506 passed, 5 skipped, 17 errors | WinError 206 in deep default temp path | BROKEN |
| compileall | PASS | core, ui, cli, tests | VERIFIED |
| JavaScript syntax | 4/4 PASS | api.js, app.js, state.js, views.js | VERIFIED |
| Browser E2E/security | 5 passed in 8.43s | full workflow + cross-origin + operator | VERIFIED |
| Real FFmpeg | 2 passed in 2.65s | single scene H264/AAC + crossfade | VERIFIED |
| Release/backup/restore | 10 passed in 1.55s | runtime/scripts/package/archive | VERIFIED |
| PowerShell AST | PASS | 8 lifecycle scripts + helper/builder | VERIFIED |
| Skipped | 5 | opt-in/live providers and default unavailable FFmpeg; FFmpeg rerun explicitly | FUNCTIONAL BUT INCOMPLETE |
| Isolation | tmp_path/basetemp; no production project mutation | test fixtures and audit observation | VERIFIED |

Root cause literal command: default pytest temp nested under a long worktree/cache path pushes revision artifact names beyond classic Win32 MAX_PATH. Equivalent command with --basetemp=.pytest-tmp-step19-full is green. This is an environment/test portability defect, not evidence of 40 product regressions, but the requested literal gate is formally not green.

## 32. Документация

| Document/workflow | Accuracy | Finding | Статус |
| --- | --- | --- | --- |
| RELEASE_INSTALLATION.md | scripts/params match | Python 3.10+, Git, FFmpeg, data root and legacy modes documented | VERIFIED |
| RELEASE_UPDATE.md | matches update.ps1 | backup/ff-only/rollback caveat documented | VERIFIED |
| RELEASE_BACKUP.md | matches backup/restore | copy restore/no overwrite/recovery documented | VERIFIED |
| RELEASE_TROUBLESHOOTING.md | Doctor/log/support/force stop | actionable | VERIFIED |
| BROWSER_MVP_FIRST_VIDEO.md | normal-user production workflow | broad but technical | FUNCTIONAL BUT INCOMPLETE |
| FIRST_VIDEO_RELEASE_REPORT.md | actual package/media values rechecked | matches ffprobe/checksums | VERIFIED |
| README.md | mixed legacy/current | Python 3.11+ conflicts with release contract >=3.10 | FUNCTIONAL BUT INCOMPLETE |
| docs/STEP19_RELEASE_REPORT.md | committed as c3b082a | whitespace исправлен; документация новее package source commit | VERIFIED |
| Developer install | possible from docs | requires Python/Git/FFmpeg knowledge | VERIFIED |
| Normal-user video | possible with operator guide | provider/media setup still technical | FUNCTIONAL BUT INCOMPLETE |

## 33. Упаковка

| Property | Result | Статус | Evidence |
| --- | --- | --- | --- |
| Model | source-checkout-bootstrap | VERIFIED | release.json |
| Determinism | two builds byte-identical | VERIFIED | Step19 package gate |
| Manifest | source revision + per-file SHA-256 | VERIFIED | release-manifest.json |
| Exclusions | no data/output/exports/secrets/.venv/.git | VERIFIED | archive content check |
| Dependency pins | 10 exact versions | VERIFIED | requirements-lock.txt |
| Dependency hashes | not supplied | MISSING | requirements-lock.txt |
| Runtime/FFmpeg | not bundled | MISSING | package inventory |
| Signing/tag | no signature and no git tag | MISSING | git tag/package |
| Current tracked rebuild gate | clean after Step19 documentation commit | VERIFIED | git diff checks; build_release.ps1 clean gate |

## 34. Проверенный E2E workflow

| Шаг | Доказанный результат | Статус |
| --- | --- | --- |
| 1. Install/migrate/Doctor | non-dev external root with spaces PASS | VERIFIED |
| 2. Start/health/settings | loopback versioned health PASS | VERIFIED |
| 3. Create project | API/browser profile persisted | VERIFIED |
| 4. Context/sources/prompts | safe save/import/preview | VERIFIED |
| 5. Outline/scenes/scripts | generate/edit/approve/revisions | VERIFIED |
| 6. Selective regeneration | single-scene isolation | VERIFIED |
| 7. Quality | validation/fact-check/content jobs | VERIFIED |
| 8. Audio/visuals | mock/manual revisions and approvals | VERIFIED |
| 9. Render/subtitles | real FFmpeg valid H264/AAC | VERIFIED |
| 10. Export | checksum package READY behavior | VERIFIED |
| 11. Backup/restore | 44-file backup/checksum/copy restore | VERIFIED |
| 12. Update/uninstall | prebackup/Doctor; data preserved | VERIFIED |
| Fresh internet bootstrap | dependency fetch blocked | UNCERTAIN |

## 35. Результат первого видео

| Metric | Actual | Статус |
| --- | --- | --- |
| Project/title | memory_false_rehearsal / Ложные воспоминания… | VERIFIED |
| Video | MP4 H.264, 1920×1080, 24 fps | VERIFIED |
| Audio/subtitle | AAC + mov_text + external SRT | VERIFIED |
| Duration/size | 509.208333 s / 65 173 333 bytes | VERIFIED |
| Video SHA-256 | 61359d8e03ae5101b7717713fb5d609a12dd57b309b360668ae14efc1c1409ca | VERIFIED |
| Export | 117 files / 96 604 687 bytes | VERIFIED |
| Checksums | 116/116 payload entries match | VERIFIED |
| Approved IDs | 13 | VERIFIED |
| Quality | media validation passed; no black/freeze/long silence reported | VERIFIED |
| Human listening | required before publish; auditor did not perform semantic listening | UNCERTAIN |
| YouTube upload | not performed | MISSING |

## 36. Оставшиеся gaps

| ID | Gap/backlog | Priority | Acceptance criterion | Статус |
| --- | --- | --- | --- | --- |
| G-01 | Offline wheelhouse or bundled Python/runtime | Blocker | fresh disconnected Windows install passes | RECOMMENDATION |
| G-02 | FFmpeg distribution/license/auto-detection | Blocker | documented bundled or verified installer path | RECOMMENDATION |
| G-03 | Live OpenAI/ElevenLabs qualification | High | opt-in smoke, cost/error/redaction evidence | RECOMMENDATION |
| G-04 | Production visual provider qualification | High | real images, rate limits, licenses, quality review | RECOMMENDATION |
| G-05 | Release hygiene/signing/tag | High | clean index, signed checksum, annotated tag | RECOMMENDATION |
| G-06 | One-hour render/cancel/restart soak | High | successful 1h output and interrupted recovery | RECOMMENDATION |
| G-07 | Streaming upload/body handling | Medium | 500 MiB upload without 500 MiB memory buffer | RECOMMENDATION |
| G-08 | Job/export retention controls | Medium | policy + UI safe cleanup | RECOMMENDATION |
| G-09 | Revision/asset pagination | Medium | bounded p95 at 1000+ revisions/500+ assets | RECOMMENDATION |
| G-10 | Docs version convergence | Low | README and release contract agree | RECOMMENDATION |
| G-11 | Consumer installer | Later | only after runtime/provider qualification | RECOMMENDATION |
| G-12 | Remote multi-user/SaaS | Do not build yet | requires separate threat/product architecture | RECOMMENDATION |

## 37. Риски

| Risk | Likelihood | Impact | Mitigation | Residual |
| --- | --- | --- | --- | --- |
| Fresh install fails without network/mirror | Medium | High | offline wheelhouse + retry docs | High |
| FFmpeg missing/wrong build | Medium | High | bundle or verified bootstrap | High |
| Provider API drift/cost/quality | Medium | High | opt-in certification matrix | High |
| Local malicious webpage targets API | Low | High | existing Host/Origin/JSON gates | Low |
| Port exposed by proxy | Low | Critical | explicit prohibition; no remote support | Medium |
| Large upload memory pressure | Medium | Medium | stream to bounded staging | Medium |
| Backup readable by local account | Medium | Medium | document ACL/encryption option | Medium |
| Long paths in tools/tests | Medium | Medium | short runtime/temp root | Medium |
| Detached rollback operator confusion | Low | Medium | scripted recovery status/instructions | Low |
| Unheard pronunciation defect | Medium | High | mandatory full headphone listen | Medium |

## 38. Проценты готовности

| Area | % | Justification | Assessment |
| --- | --- | --- | --- |
| Repository foundation | 97 | clean architecture/tests; entry-state report issue resolved | VERIFIED |
| Installation | 78 | lifecycle proven; no offline runtime/FFmpeg | FUNCTIONAL BUT INCOMPLETE |
| Configuration | 90 | typed/separated secrets; layered defaults differ | VERIFIED |
| Project lifecycle | 94 | complete; a few retention/undelete gaps | VERIFIED |
| Prompt management | 92 | 3 production text stages complete | VERIFIED |
| Editing | 92 | draft/conflict/approval browser workflow | VERIFIED |
| Revisions | 95 | immutable/restore/compare; scale pagination later | VERIFIED |
| Selective regeneration | 92 | outline/scene/script isolation proven | VERIFIED |
| Source grounding | 86 | local evidence strong; no external freshness | FUNCTIONAL BUT INCOMPLETE |
| Text quality | 85 | quality gates + real editorial result; human-dependent | FUNCTIONAL BUT INCOMPLETE |
| TTS | 72 | manual/mock proven; live ElevenLabs unqualified | FUNCTIONAL BUT INCOMPLETE |
| Audio | 84 | processing/approval/export proven; listening outstanding | FUNCTIONAL BUT INCOMPLETE |
| Visuals | 75 | workflow complete; production provider/quality uncertain | FUNCTIONAL BUT INCOMPLETE |
| Rendering | 90 | real FFmpeg and first video; 1h soak absent | VERIFIED |
| Subtitles | 92 | generation/validation/embed/export proven | VERIFIED |
| Export | 94 | actual package hashes verified | VERIFIED |
| UI | 87 | complete local workflow; limited a11y/retention UX | FUNCTIONAL BUT INCOMPLETE |
| Jobs | 85 | persist/retry/cancel/recovery; polling/retention limits | FUNCTIONAL BUT INCOMPLETE |
| Security | 84 | strong local controls; no remote auth/encrypted backups | FUNCTIONAL BUT INCOMPLETE |
| Tests | 94 | 563 green; live skips and literal MAX_PATH issue | VERIFIED |
| Documentation | 88 | release docs strong; README/version and user complexity | FUNCTIONAL BUT INCOMPLETE |
| Packaging | 80 | deterministic ZIP; no signing/runtime/wheelhouse | FUNCTIONAL BUT INCOMPLETE |
| First-video readiness | 94 | actual 1080p package; manual listening/upload | VERIFIED |
| Usable MVP | 90 | daily localhost workflow proven | VERIFIED |
| Production readiness | 72 | distribution/provider/soak/signing blockers | FUNCTIONAL BUT INCOMPLETE |

Проценты — инженерная оценка покрытия требуемой capability, а не статистическая вероятность. Среднее не заменяет blockers: production readiness ограничена наиболее слабой цепью distribution/providers/operational soak.

## 39. Рекомендация по релизу

Вердикт: CONDITIONAL GO для ограниченного localhost pilot у технически подготовленного оператора; NO-GO для широкой production-дистрибуции и обещания one-click установки.

| № | Прямой вопрос | Ответ | Статус/условие |
| --- | --- | --- | --- |
| 1 | Может ли не-разработчик установить? | Не гарантированно | FUNCTIONAL BUT INCOMPLETE: нужен Python/Git/FFmpeg/network |
| 2 | Создать проект? | Да | VERIFIED |
| 3 | Генерировать и безопасно редактировать script? | Да | VERIFIED |
| 4 | Восстановить revisions? | Да | VERIFIED |
| 5 | Перегенерировать одну сцену? | Да | VERIFIED |
| 6 | Получить real narration? | Да через manual import; live adapter не квалифицирован | FUNCTIONAL BUT INCOMPLETE |
| 7 | Подготовить complete visuals? | Да вручную/local; production provider не доказан | FUNCTIONAL BUT INCOMPLETE |
| 8 | Срендерить valid MP4? | Да | VERIFIED |
| 9 | Экспортировать YouTube package? | Да | VERIFIED |
| 10 | Приемлем ли риск потери данных? | Да для single-user RC при backups | VERIFIED |
| 11 | Приемлема ли security для localhost? | Да при непроброшенном порте и доверенном ПК | VERIFIED |
| 12 | Готов ли release candidate? | Для controlled pilot — да; broad release — нет | RECOMMENDATION |
| 13 | Что блокирует production? | offline install/runtime/FFmpeg, provider qualification, signing/tag, 1h soak | RECOMMENDATION |
| 14 | Что строить следующим? | reproducible offline bootstrap + provider/soak certification | RECOMMENDATION |
| 15 | Что пока не строить? | remote multi-user/cloud/YouTube automation/PyInstaller cosmetics | RECOMMENDATION |

### Release blockers

| Blocker | Exit criterion | Owner type | Decision impact |
| --- | --- | --- | --- |
| No verified fresh dependency acquisition/offline path | clean machine install green | Release engineering | broad NO-GO |
| FFmpeg external | qualified distribution and license notice | Release/media | broad NO-GO |
| Live paid providers unqualified | opt-in live matrix passes | Provider QA | production claims blocked |
| No signed/tagged release | clean tag + signed checksum/artifact | Release | supply-chain trust |
| No full-duration operational soak | 1h render/cancel/restart evidence | Media QA | scale reliability uncertain |

## 40. Приложение доказательств

| Evidence ID | Path/function/line/route/test/command | Conclusion supported |
| --- | --- | --- |
| E-001 | release.json; core/version.py | version/schema/release model |
| E-002 | core/infrastructure/storage/paths.py:7-64 | managed roots/traversal/reparse |
| E-003 | core/application/operator/settings_service.py:24-335 | typed config and secret separation |
| E-004 | core/application/operator/release_service.py:22-180 | idempotent schema compatibility |
| E-005 | core/application/operator/backup_service.py:29-560 | streaming safe backup/restore |
| E-006 | core/infrastructure/logging/logger.py:42-91 | redaction and rotation |
| E-007 | ui/app.py:11-35; ui/backend/routes.py:241-284 | loopback/cross-origin boundary |
| E-008 | ui/backend/workspace_api.py:48-49,76-627,769-2424 | 120 routes/body validation |
| E-009 | cli/parser.py:42-335; cli/dispatcher.py:27-103 | complete CLI surface |
| E-010 | core/infrastructure/storage/atomic.py:9-139 | atomic data safety |
| E-011 | core/application/workspace; artifact stores | draft/revision/approval |
| E-012 | core/application/audio/audio_workflow_service.py:49-861 | audio workflow |
| E-013 | core/production/audio/providers/elevenlabs_provider.py:41-410 | TTS adapter |
| E-014 | core/application/visuals/visual_workflow_service.py:65-1165 | visual workflow |
| E-015 | core/application/rendering/render_plan_service.py:26-365 | render plan integrity |
| E-016 | core/production/video/render_engine.py:52-671 | FFmpeg stages/cancel/resume |
| E-017 | core/production/video/media_validator.py:22-354 | media validation |
| E-018 | core/application/export/first_video_export_service.py:40-1292 | readiness/export/checksums |
| E-019 | tests/: 72 files, 16 658 LOC | automated coverage |
| E-020 | pytest --basetemp=.pytest-tmp-step20-final | 563 passed, 5 skipped |
| E-021 | pytest literal default temp | WinError 206; formal gate not green |
| E-022 | node --check ui/frontend/*.js | 4/4 syntax PASS |
| E-023 | real_ffmpeg tests + ffprobe actual export | valid H264/AAC/mov_text |
| E-024 | actual export manifest hash scan | 116/116 match |
| E-025 | dist/ToYouGen-1.0.0-rc.1-windows-source.zip | deterministic package SHA |
| E-026 | git status/diff checks/tag; commit c3b082a | entry issue resolved; no tags remains |
| E-027 | docs/RELEASE_*.md; README.md | operator documentation and mismatch |
| E-028 | ToYouGen_Audit_Report_2026-07-01.pdf search | previous PDF unavailable |

### Команды и точные результаты

```text
audit entry: staged docs/STEP19_RELEASE_REPORT.md; trailing whitespace lines 3-5
resolved: c3b082a docs(release): record release candidate verification
post-fix git diff --check / --cached --check: clean

$env:PYTHONDONTWRITEBYTECODE='1'; .\.venv\Scripts\python.exe -m pytest -p no:cacheprovider --basetemp=.pytest-tmp-step20-final -q
563 passed, 5 skipped in 54.55s

compileall: PASS
JavaScript: 4/4 PASS
Browser E2E: 5 passed in 8.43s
Real FFmpeg: 2 passed in 2.65s
Release/backup/restore: 10 passed in 1.55s
```

Отдельный файл ToYouGen_Final_Audit_Evidence_2026-08-01.txt содержит полный краткий audit trail, hash/size/page/render checks финальных документов и ограничения проверки.
