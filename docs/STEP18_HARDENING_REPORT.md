# Этап 18: комплексный hardening и отладка

Дата проверки: 1 августа 2026 года

Ветка: `Development-step-18-hardening`

Режим: локальный Windows, без платных API-вызовов

## Итог

Полный release-gate пройден: **556 тестов прошли, 3 пропущены** за 31,94 с. Два теста с реальным FFmpeg прошли. Полный браузерный сценарий от создания проекта до готового export-пакета прошёл за 3,62 с. Известных Critical/High-дефектов, дефектов потери данных, path traversal или экспорта невалидного видео не осталось.

Рекомендация: **допустить текущий commit к этапу 19 (release candidate)**. Ограничения по live-провайдерам и глобальной TTS-конфигурации перечислены ниже и не блокируют локальный релиз.

## Окружение

- ОС и shell: Windows, PowerShell.
- Python: 3.14.0 в `.venv`.
- pytest: 9.1.1.
- Node.js: v24.12.0.
- Git: 2.49.0.windows.1.
- FFmpeg/FFprobe: 8.1.2 essentials build.
- UI слушает только loopback; launcher проверен на `127.0.0.1`.
- Doctor: `READY_WITH_WARNINGS`; единственное предупреждение — глобальный TTS-провайдер не настроен. Это ожидаемо: первый ролик использует одобренный локальный voiceover.

## Выполненные проверки

Основные команды:

```powershell
.\.venv\Scripts\python.exe -m compileall -q core ui tests
node --check ui\frontend\app.js
node --check ui\frontend\api.js
node --check ui\frontend\state.js
node --check ui\frontend\views.js
.\.venv\Scripts\python.exe -m pytest -q --durations=15 --basetemp .s18g
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start_toyougen.ps1 -Port 8878 -NoBrowser
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\stop_toyougen.ps1
```

Матрица результатов:

| Проверка | Результат |
|---|---:|
| Python compileall, 266 файлов | PASS |
| JavaScript syntax, 4 файла | PASS |
| ASCII/docs/CLI/UI contracts | 45 passed |
| Исходный полный набор | 544 passed, 3 skipped, 45,31 с |
| Security/data-safety набор | 201 passed, 2 skipped, 27,28 с |
| E2E в обычном порядке | 39 passed, 18,41 с |
| E2E в обратном порядке | 39 passed, 18,42 с |
| Финальный полный набор | 556 passed, 3 skipped, 31,94 с |
| Реальный H264/AAC render и crossfade sync | 2 passed |
| Launcher start/health/stop | PASS |
| Backup/create/inspect/restore | PASS |
| Desktop UI, 1280 px | PASS, overflow отсутствует |
| Mobile UI, 390×844 | PASS, overflow отсутствует |
| XSS/HTML probe | PASS, payload остался текстом |

Три skip относятся к opt-in live/платным провайдерам. Платные запросы не выполнялись.

## Исправленные дефекты

### H-01: cross-origin доступ к локальному административному API

- Важность: High.
- Причина: legacy endpoints принимали JSON как `text/plain`, а bind host можно было задать вне loopback. Это позволяло сайту в браузере отправить простой cross-origin POST к локальному API.
- Исправление: только loopback hosts; строгий `application/json`; проверка `Origin`, `Sec-Fetch-Site` и `Host`; state-changing cross-site запросы запрещены; API-ответы не кешируются; добавлены CSP, `nosniff`, frame deny, referrer и resource policies.
- Регрессия: `test_browser_api_rejects_cross_origin_legacy_commands`, `test_browser_api_rejects_non_loopback_host_and_sets_security_headers`, `test_browser_server_cli_accepts_loopback_hosts_only`.

### H-02: обход project root через symlink/junction/reparse point

- Важность: High.
- Причина: отдельные duplicate/backup/recovery/delete пути различали обычный каталог и symlink, но не все Windows junction/reparse points.
- Исправление: единая `is_link_like()`; отказ от link-like объектов перед чтением, копированием, backup и рекурсивным удалением; fallback по `FILE_ATTRIBUTE_REPARSE_POINT` для Python 3.10, где `Path.is_junction()` отсутствует.
- Регрессия: параметризованные symlink/junction тесты и `test_link_like_detects_windows_reparse_points_without_is_junction`.

### H-03: backup загружал большие media-файлы целиком и не ограничивал архив

- Важность: High.
- Причина: backup/hash/inspect/restore использовали whole-file reads; архив не имел полного набора лимитов для zip bomb/resource exhaustion.
- Исправление: потоковая запись, чтение и SHA-256 блоками по 1 MiB; лимиты количества файлов, manifest, member, общего распакованного объёма и compression ratio; сверка central directory с manifest; невалидный опубликованный backup удаляется.
- Регрессия: `test_backup_streams_media_and_rejects_unsafe_archive_limits` и полный backup/restore E2E.

### M-01: неограниченное чтение HTTP error-body локального text-провайдера

- Важность: Medium.
- Причина: диагностическое тело ошибки читалось до EOF.
- Исправление: чтение ограничено `MAX_RESPONSE_BYTES + 1`, диагностическое сообщение безопасно обрезается.
- Регрессия: `test_local_http_provider_bounds_oversized_http_error_body`.

### M-02: 128-MiB audio checksum создавал 128-MiB Python-буфер

- Важность: Medium.
- Причина: `AudioStore.load_revision()` применял `Path.read_bytes()`.
- Исправление: потоковый SHA-256; тот же подход применён к visual assets и thumbnails.
- Регрессия: `test_audio_revision_checksum_streams_file`, `test_visual_workspace_uses_indexed_paths_and_streaming_hashes`.

### M-03: квадратичная загрузка workspace с большим числом сцен

- Важность: Medium, практически блокировал большой workspace.
- Причина: загрузка каждого scene script заново строила полный список сцен; state resolution повторно читала уже загруженные revisions; identity migration читала полную revision для проверки существования.
- Исправление: scene DTO повторно используется как доказательство активной сцены; state использует уже проверенную revision; добавлен лёгкий `has_revisions()`; listing revision читает известный путь без повторного root resolution.
- Регрессия: `test_workspace_does_not_relist_scenes_for_each_script`, revision/integrity suites.

### M-04: 500 visual assets выполняли glob для каждого revision

- Важность: Medium.
- Причина: индекс содержал scene/slot/revision, но loader игнорировал их и повторно сканировал дерево.
- Исправление: канонический путь строится из проверенного индекса; identity, slot, stored path и checksum по-прежнему проверяются.
- Регрессия: `test_visual_workspace_uses_indexed_paths_and_streaming_hashes`.

### M-05: вложенные временные пути достигали Win32 MAX_PATH

- Важность: Medium.
- Причина: staging directory повторял длинный export ID, а quality report ID использовал 128 случайных бит. В глубоком workspace итоговый путь достигал 260 символов и атомарная публикация завершалась `WinError 3`.
- Исправление: короткие независимые `.publish-*`/`.backup-*` staging names, 64-битные временные file IDs и 80-битные новые quality report IDs. Формат и чтение существующих report IDs не изменены.
- Регрессия: полный browser E2E в длинном basetemp, `test_atomic_directory_staging_name_stays_short`, atomic rollback suite.

### M-06: mobile overflow и недостаточная доступность icon buttons

- Важность: Medium.
- Причина: более специфичное desktop-правило `.workspace-shell.project-mode` побеждало mobile breakpoint; grid minimum и action row расширяли документ. Часть icon-only buttons не имела accessible name; focus outline был скрыт.
- Исправление: mobile grid `minmax(0, 1fr)`, адаптивная project grid, wrapping actions, видимый `:focus-visible`, `aria-label` для статических и динамических icon buttons. Status CSS-класс и short hash дополнительно нормализованы.
- Регрессия: DOM/CSS contract плюс фактическая проверка 390×844 и 1280 px.

Critical-дефекты не обнаружены. Все найденные High и материальные Medium исправлены.

## Безопасность и сохранность данных

- Path traversal, arbitrary read/delete, malformed/oversized JSON и binary, unsafe archive extraction и backup traversal покрыты отрицательными тестами.
- Project duplicate, backup, recovery и delete отказываются следовать symlink/junction/reparse points.
- Provider secrets не возвращаются API и не попадают в диагностические ответы.
- Локальный API не публикуется вне loopback и отклоняет cross-site state changes.
- XSS payload в title/context отображается как текст; injected `<script>` и event handlers не исполняются.
- Atomic writes, rollback, draft conflict, approval/hash integrity, corrupt revision, stale report, interrupted render и export atomicity прошли.
- Production-проект `memory_false_rehearsal` не изменялся нагрузочными тестами; все synthetic проекты создавались во временных каталогах и удалены.

## Производительность

Все замеры выполнены локально на изолированных synthetic данных.

| Сценарий | Результат |
|---|---:|
| Список 100 проектов | 105,508 мс |
| Workspace, 100 сцен, до исправления | 146 346,813 мс |
| Workspace, 100 сцен, после исправления | 2 304,704 мс (≈63× быстрее) |
| Final script 5 373 952 bytes: save/load | 53,514 / 34,594 мс |
| История 1001 revision: до/после | 7 384,396 / 5 358,480 мс |
| 500 visual assets с profiler: до/после | 8 091,061 / 3 378,373 мс |
| Audio 128 MiB: время до/после | 98,723 / 99,091 мс |
| Audio 128 MiB: peak memory до/после | 128,011 / 2,136 MiB |
| One-hour render plan, 100 сцен: build/serialize | 0,109 / 4,517 мс |
| SHA-256 export-файла 128 MiB | 93,111 мс |
| Backup проекта 128 MiB | 410,684 мс |
| Browser: открыть production workspace | 304 мс |

Cold browser shell занял 6,966 с вместе с запуском Browser Control bridge и холодным сервером; повторное открытие workspace — 304 мс. Материальных ежедневных bottleneck после исправлений не выявлено.

## UX-регрессия

- Desktop и mobile layout проверены в реальном браузере.
- Горизонтального overflow нет.
- После навигации focus переводится на `main#main-view`; focus ring видим.
- Навигация, loading/progress, empty states, error messages и destructive confirmations проверены E2E и contract-тестами.
- Все практические icon-only controls получили screen-reader labels.
- Synthetic XSS-проект безопасно удалён точным подтверждением; production-проект сохранён.

## Неразрешённые риски

- Live OpenAI/ElevenLabs проверки не запускались: они opt-in, требуют ключей и могут быть платными. Mock и loopback local HTTP пути пройдены полностью.
- Глобальный TTS provider остаётся `not_configured`; это отображается Doctor как warning. Ручной/локальный audio workflow и export готовы.
- История из 1001 revision занимает около 5,36 с, а 500 assets — около 3,38 с под profiler. Это экстремальные наборы; для обычной работы задержка приемлема. При дальнейшем росте нужен отдельный metadata index/pagination.
- API намеренно не имеет удалённой аутентификации: безопасность основана на обязательном loopback bind, Host/Origin checks и desktop-only модели. Публиковать этот сервер через proxy нельзя.
- CSP оставляет `style-src 'unsafe-inline'` из-за существующих inline style attributes; выполнение inline scripts запрещено.

## Release recommendation

**GO для этапа 19.** Код, storage, UI, launcher, backup/restore, render, export и browser E2E прошли. Перед публичным релизом этап 19 должен упаковать pinned runtime/FFmpeg, а этап 20 — выполнить независимый read-only аудит итогового release candidate.
