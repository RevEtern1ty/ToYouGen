# Step 10: независимая интеграционная проверка Browser MVP

## Итог

Step 9 независимо проверен и принят как рабочая база для следующего этапа.
Полный автоматизированный suite, Python compilation, JavaScript syntax, реальный
localhost HTTP smoke и responsive UI smoke проходят. Два воспроизводимых
дефекта HTTP-границы исправлены и покрыты регрессионным тестом.

Платные provider-запросы не выполнялись. Реальные пользовательские проекты не
изменялись. Одноразовый проект `step10_visual_check`, его job-records и временные
каталоги были удалены после проверки.

## Git baseline

| Параметр | Проверенное значение |
| --- | --- |
| Step 8 base | `33073c9` (`Development-step-8-selective-regeneration`) |
| Step 9 source | `29784f2` (`Development-step-9-mvp-ui-export`) |
| Step 9 commit count | 14 |
| Step 10 policy commit | `a16517b` (`chore(repo): align runtime registry policy`) |
| Проверенный implementation HEAD | `120c1e2` |
| Рабочая ветка | `codex/step10-integration-verification` |
| Рекомендованная следующая ветка | `Development-step-11-production-rehearsal` |

Исходная ветка `Development-step-10-integration-verification` уже была открыта
в другом worktree `2b2a`. Чтобы не подключать одну ветку одновременно к двум
worktree и не портить чужой index/worktree state, проверка продолжена в текущем
worktree `9a21` на безопасной ветке `codex/step10-integration-verification` от
того же `a16517b`.

Проверки истории:

- `git merge-base Development-step-8-selective-regeneration Development-step-9-mvp-ui-export`
  вернул `33073c9611d433529f4ccbcbdd218a79d6b8c787`;
- `git rev-list --count 33073c9..29784f2` вернул `14`;
- все 14 заявленных Step 9 commits присутствуют в правильном порядке;
- `git diff 33073c9..29784f2 --name-status` соответствует Browser MVP scope;
- `git diff --check` не выявил ошибок;
- unmerged paths отсутствуют;
- `git fsck --no-reflogs` не выявил повреждения достижимой истории; показаны
  только старые dangling objects.

## Runtime-state policy

`topics.yaml`, `data/`, `output/`, `exports/` и
`core/config/app.local.yaml` являются локальным runtime state и не должны
отслеживаться Git.

Проверка:

```powershell
git ls-files data output exports topics.yaml
```

не выводит файлов. `topics.example.yaml` является единственным отслеживаемым
примером registry schema. Свежий clone корректно работает без `topics.yaml`:
отсутствующий registry читается как пустой и атомарно создаётся при создании
первого проекта. Тест `test_missing_registry_bootstraps_on_first_registration`
подтверждает это поведение.

Stale registry entries не открываются автоматически, помечаются как incomplete
и могут быть удалены только штатной exact-confirm операцией. Политика `.gitignore`,
`README.md`, `docs/PROJECT_MAP.md` и `docs/RUNTIME_STATE.md` согласована.

## Окружение и команды

В текущем worktree изначально отсутствовала `.venv`. Общая venv основного
checkout содержала legacy `fpdf`, поэтому для достоверной проверки была создана
локальная изолированная `.venv` с `requirements.txt`.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m cli.main doctor
```

`doctor` подтвердил Python 3.14.0, PyYAML 6.0.3, pytest 9.1.1, fpdf2 2.8.7,
Pillow 12.3.0 и отсутствие legacy PyFPDF namespace.

Точный запуск приложения:

```powershell
.\.venv\Scripts\python.exe -m ui.app --host 127.0.0.1 --port 8765
```

## Test results

Фикстуры до запуска проверены: Browser E2E инъецирует отдельные `data`,
`output`, `exports`, `topics.yaml`, services, job store и localhost server через
`tmp_path`. Общие topic/registry fixtures также перенаправляют записи в
`tmp_path`.

Из-за sandbox-ограничения стандартного `%TEMP%` использован короткий basetemp
внутри worktree; он удалён после прогона:

```powershell
$env:PYTHONDONTWRITEBYTECODE = "1"
.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider --basetemp=.t
```

Результат:

```text
collected: 464
passed:    464
failed:    0
skipped:   0
warnings:  0
duration:  22.00s
```

Статические проверки:

```powershell
.\.venv\Scripts\python.exe -m compileall -q core cli ui
node --check ui\frontend\app.js
node --check ui\frontend\views.js
node --check ui\frontend\api.js
node --check ui\frontend\state.js
```

Все команды завершились с exit code 0.

## HTTP API verification

Приложение запускалось на `127.0.0.1:8876`. На реальном localhost server
подтверждены:

- `GET /`;
- projects, workspace, context и provider settings;
- prompts и outline;
- scenes и final script;
- jobs и persisted job detail;
- assets;
- export readiness и export list;
- malformed JSON: `400 MALFORMED_JSON`;
- wrong content type: `415 UNSUPPORTED_MEDIA_TYPE`;
- oversized JSON: `413 PAYLOAD_TOO_LARGE` с читаемым structured body;
- unsupported method: `405 METHOD_NOT_ALLOWED` с `allowed_methods`;
- неизвестный API path: `404 NOT_FOUND` в общем error envelope.

Frontend-контракт и source inspection подтверждают, что editorial операции
вызывают application services через `WorkspaceApi`; CLI subprocesses не
используются.

## MVP workflow verification

`tests/test_browser_mvp_export.py::test_complete_browser_backend_first_video_workflow`
в изолированном runtime проходит полный workflow:

1. создание проекта и сохранение context;
2. prompt workspace, edit и preview;
3. mock outline generation, draft и approval;
4. scene generation, edit, reorder и approval;
5. selective scene-script generation, draft, regeneration и approval;
6. final assembly, сохранение draft при reassembly и явный выбор revision;
7. validation и fact-check exact approved revision;
8. import mock audio, visual, thumbnail и subtitles;
9. readiness и atomic first-video export;
10. reload/restart-equivalent service reconstruction и persistence checks.

Дополнительный реальный Browser UI smoke выполнил:

- empty project state;
- project creation;
- context editor и dirty-guard contract;
- mock outline job;
- generated outline editor;
- persisted job progress/status/log controls;
- revision history;
- `NOT_READY` export state;
- server restart и повторное открытие сохранённого state;
- exact-confirm project deletion и cleanup.

## Data-safety coverage

Полный suite подтверждает:

- stale draft conflicts и optimistic concurrency;
- draft survival после regeneration/reassembly;
- approval preservation и revision restore;
- invalid topic/scene identifiers и path traversal rejection;
- asset extension, signature, size и active-scene validation;
- exact-confirm project deletion и active-job guard;
- atomic structured writes и export publication;
- interrupted write rollback;
- missing data folder и stale registry handling;
- malformed registry/queue/lock/job/report documents fail closed.

## Responsive UI verification

Проверены viewport:

| Viewport | Horizontal overflow | Primary action | Console |
| --- | --- | --- | --- |
| 1280×720 | отсутствует | `Save` видна | чисто |
| 1920×1080 | отсутствует | `Save` видна | чисто |
| 390×844 | отсутствует | `Save` видна | чисто |

На mobile projects rail скрывается, workspace navigation остаётся доступной
через горизонтальный scroll. Текст и editor остаются читаемыми. Проверены empty,
generated, job, history и export-readiness states. Dirty navigation и
`beforeunload` guard дополнительно закреплены frontend contract-тестом.

## Подтверждённые дефекты и исправления

### P2: unsupported API methods возвращали HTML 501

До исправления `PATCH /api/projects` обрабатывался стандартным
`BaseHTTPRequestHandler` и возвращал HTML `501`, хотя API обещает structured
`405`. `UIHandler` теперь направляет любой неизвестный HTTP method в существующий
`WorkspaceApi` method matcher. Поддерживаемые paths возвращают
`METHOD_NOT_ALLOWED` и список разрешённых методов.

### P2: неизвестный API path имел legacy error shape

`/api/does-not-exist` возвращал legacy flat error document. Все неизвестные
`/api/*` paths теперь возвращают единый `NOT_FOUND` envelope. Legacy non-API
responses не изменены.

### P2: structured 413 мог теряться при Windows TCP reset

При небольшом превышении JSON limit сервер отклонял запрос до чтения body, а
Windows мог сбросить соединение до получения клиентом JSON error body. Сервер
теперь ограниченно дренирует только немедленно доступные bytes для малого
overage с таймаутом 100 ms. Header-only oversized request по-прежнему получает
быстрый 413 и не заставляет сервер ожидать объявленное тело.

Регрессия проверяет все три случая на реальном `ThreadingHTTPServer`.

## Известные ограничения

- Step 10 проверяет mock/local Browser MVP; платные и production providers не
  вызывались.
- Production text quality, TTS, visual generation и FFmpeg rendering остаются
  задачами Steps 13–16.
- Полный operator rehearsal через каждый экран браузера относится к Step 11;
  Step 10 использовал полный HTTP E2E и отдельный реальный UI smoke.
- Local server предназначен для single-user localhost и не предоставляет
  remote authentication/authorization.
- Удаление проекта не очищает global terminal job history автоматически;
  одноразовые Step 10 job-records были удалены вручную после проверки. Политика
  долгосрочного retention должна быть оценена на usability/hardening этапах.

## Рекомендация

Продолжить с `Development-step-11-production-rehearsal` от финального HEAD этой
ветки. Step 11 должен выполнить полный реалистичный operator workflow в браузере
с mock/local providers, зафиксировать UX friction и не добавлять TTS/visual/video
архитектуру раньше предусмотренных этапов.
