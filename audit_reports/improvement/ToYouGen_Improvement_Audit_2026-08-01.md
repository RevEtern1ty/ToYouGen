# ToYouGen — аудит улучшений, скрытых дефектов и производственной готовности

**Дата:** 1 августа 2026 года
**Проверенная ревизия:** `0a17345152a993a4042013fe0c637e9f62ce961a`
**Ветка:** `Development-step-19-release`
**Версия кандидата:** `1.0.0-rc.1`
**Режим аудита:** read-only; исходный код, конфигурация и зависимости не изменялись
**Цель:** дать инженерно проверяемый план улучшения приложения, устранения известных и скрытых дефектов и подготовки качественного производственного выпуска.

> Краткий вердикт: ToYouGen пригоден для **контролируемого локального пилота под наблюдением оператора**, но пока не готов к автономной производственной эксплуатации. Технический экспорт первого видео качественный, однако контентный допуск способен принять ложное утверждение за подтверждённое, Windows-пути воспроизводимо ломают операции при длине около 263–264 символов, два медиапайплайна расходятся по возможностям, UI сообщает недостоверные состояния, а хранилище и конкурентность не имеют достаточных эксплуатационных ограничений.

## Содержание

1. [Резюме и решение о выпуске](#1-резюме-и-решение-о-выпуске)
2. [Объём, методика и ограничения](#2-объём-методика-и-ограничения)
3. [Подтверждённый baseline](#3-подтверждённый-baseline)
4. [Карта архитектуры и потоков](#4-карта-архитектуры-и-потоков)
5. [Матрица дефектов и скрытых рисков](#5-матрица-дефектов-и-скрытых-рисков)
6. [Контент, сценарий и фактчекинг](#6-контент-сценарий-и-фактчекинг)
7. [Видео, аудио, визуалы и первый ролик](#7-видео-аудио-визуалы-и-первый-ролик)
8. [Провайдеры и live-квалификация](#8-провайдеры-и-live-квалификация)
9. [UI/UX и браузерная проверка](#9-uiux-и-браузерная-проверка)
10. [Безопасность и приватность](#10-безопасность-и-приватность)
11. [Данные, восстановление и дисковый рост](#11-данные-восстановление-и-дисковый-рост)
12. [Производительность и масштабирование](#12-производительность-и-масштабирование)
13. [Тесты и инженерное качество](#13-тесты-и-инженерное-качество)
14. [Git, упаковка и выпуск](#14-git-упаковка-и-выпуск)
15. [English-only аудит репозитория](#15-english-only-аудит-репозитория)
16. [Что улучшить, заменить и убрать](#16-что-улучшить-заменить-и-убрать)
17. [Семифазный roadmap](#17-семифазный-roadmap)
18. [Целевая стратегия тестирования](#18-целевая-стратегия-тестирования)
19. [Итоговая оценка и критерии Go/No-Go](#19-итоговая-оценка-и-критерии-gono-go)
20. [Приложение: воспроизводимость](#20-приложение-воспроизводимость)

## 1. Резюме и решение о выпуске

### Итог

**Решение: условный GO только для локального контролируемого пилота; NO-GO для автономного производства, публичного сервиса и выпуска без ручной редакторской проверки.**

Продукт уже умеет провести реальный браузерный workflow от проекта до MP4, сохранить версии, собрать пакет экспорта, валидировать медиа и подготовить резервную копию. Экспорт первого видео цел, воспроизводим и технически хорошо собран. Но качество продукта определяется не только тем, что MP4 открывается. Сейчас автоматические ворота качества могут ошибочно признать русскоязычное утверждение подтверждённым; `FirstVideoExportService` не требует отчёт content quality; legacy CLI обещает только mock-медиа, а реальная производственная ветка живёт отдельно; некоторые UI-статусы конструируются, а не вычисляются из артефактов.

### Пять самых больших проблем

1. **P0 — ложноположительный фактчекинг локализованного текста.** ASCII-токенизация удаляет значимую русскую лексику. Совпадение года и латинской фамилии оказалось достаточным, чтобы заведомо ложное русское утверждение получить статус `supported` с confidence `0.875`. Экспорт первого видео опирается на этот gate.
2. **P1 — два расходящихся производственных пути.** Legacy `core/pipeline` регистрирует TTS/images/video/shorts, но real-mode явно отклоняется как не реализованный. Реальный путь Audio → Visuals → Render находится в browser workspace. Это удваивает контракты, документацию и тестовую поверхность.
3. **P1 — операции ломаются на длинных Windows-путях.** При стандартном длинном pytest temp path получено 4 failures и 5 errors на путях длиной 263–264 символа; с коротким temp root та же полная suite проходит.
4. **P1 — UI сообщает несуществующую готовность.** У нового пустого проекта Sources, Audio, Visuals, Render, History и Export показываются как `GENERATED`, хотя артефактов нет; Render одновременно показывает `BLOCKED` внутри страницы. На мобильном viewport есть горизонтальный overflow и обрезанные элементы.
5. **P1 — нет целостного resource lifecycle.** В рабочем дереве накоплено около 1.46 GB output; work directories остаются даже после успеха и ошибки; upload до 500 MB целиком читается в RAM; часть jobs создаёт потоки без общего лимита.

### Пять изменений с максимальным ROI

1. Сделать Unicode-aware фактчекинг и fail-closed export gate; добавить локализованные adversarial-тесты.
2. Выбрать browser workspace единственным production pipeline, а legacy media path и старый Tk UI объявить deprecated с датой удаления.
3. Ввести короткие внутренние ID/пути, бюджет длины пути и Windows long-path test matrix.
4. Вычислять UI-state только из server-side readiness/artifact contract; переработать навигацию в 5–7 пользовательских стадий.
5. Ввести storage policy, cleanup/retention, потоковые загрузки, глобальный job budget и видимую оценку диска до render/export.

### Производственная оценка

| Область | Балл | Комментарий |
|---|---:|---|
| Функциональный browser workflow | 78/100 | Реальный export работает, но состояния и обязательные quality gates неполны. |
| Архитектура и сопровождаемость | 55/100 | Хорошее предметное разбиение частично нейтрализовано монолитами и дублирующими путями. |
| Качество и фактологическая надёжность | 43/100 | Самый опасный разрыв — локализованный evidence matching и необязательный content-quality gate. |
| Медиа и первый ролик | 82/100 | Технически сильный MP4; креативная визуальная динамика ограничена. |
| UI/UX desktop | 66/100 | Работоспособно, но перегружено и содержит недостоверные статусы. |
| UI/UX mobile | 35/100 | Overflow, clipping, двойная горизонтальная навигация, малые touch targets. |
| Безопасность локального приложения | 73/100 | Сильная path/origin защита; остаются plaintext secrets, локальный trust и риск data egress. |
| Надёжность данных | 72/100 | Хорошие atomic writes и backup validation, нет retention и path-length защиты. |
| Производительность/масштаб | 57/100 | Приемлемо для одного оператора, но есть поллинг, RAM-spike и неограниченная конкурентность. |
| Тестирование | 77/100 | 563 passed на коротком пути; среда по умолчанию скрывает FFmpeg и Windows path defect. |
| Релиз/доставка | 58/100 | ZIP целостный, но source-bootstrap требует сеть/инструменты и не является offline installer. |
| **Итого** | **64/100** | **Зрелый RC для supervised pilot; не production-ready без закрытия P0/P1.** |

## 2. Объём, методика и ограничения

Проверка выполнена на локальном рабочем дереве без изменения исходного кода. Аудит включал:

- фиксацию Git/release baseline, проверку рабочего дерева, индекса, ZIP-manifest и хэшей;
- статический обзор Python, PowerShell, JavaScript, конфигурации, README и release docs;
- полный pytest-прогон в двух вариантах длины temp path;
- отдельный прогон реальных FFmpeg/ffprobe media-тестов с явными путями;
- browser QA на `1280×720`, `1920×1080` и `390×844` в изолированном runtime root;
- localhost-бенчмарки API и прямой workspace service;
- технический и визуальный разбор фактически экспортированного первого видео;
- проверку manifest/hash экспортного пакета;
- поиск Unicode-скриптов во всех tracked text files;
- анализ хранения секретов, upload, subprocess, HTTP boundary, backups, jobs и дискового роста;
- изучение real/mock provider adapters и проектирование live qualification без платных вызовов.

Ограничения аудита:

- платные OpenAI/ElevenLabs запросы не выполнялись;
- локальный Ollama endpoint не отвечал, поэтому live text generation не квалифицирован;
- публичный multi-user deployment не поднимался: продукт проверялся в заявленной localhost-модели;
- выводы о визуальном качестве основаны на contact sheets и метаданных фактически собранного видео, а не на зрительском A/B-тесте;
- найденные проблемы не исправлялись: этот документ является планом улучшений и базой для последующих задач.

## 3. Подтверждённый baseline

| Параметр | Подтверждённое значение |
|---|---|
| Branch | `Development-step-19-release` |
| HEAD | `0a17345152a993a4042013fe0c637e9f62ce961a` |
| Последний commit | `0a17345 docs(audit): add final release readiness report` |
| Worktree/index | Чистые до и после проверок |
| Tracked/untracked | 419 / 0 на baseline |
| Git tags | Нет |
| Remote | `https://github.com/RevEtern1ty/ToYouGen.git` |
| Release version | `1.0.0-rc.1`, schema `1` |
| Release type | `source-checkout-bootstrap` |
| Целевая ОС | Windows 10/11, Python ≥ 3.10 |
| Release ZIP | `dist/ToYouGen-1.0.0-rc.1-windows-source.zip`, 1,528,822 bytes |
| ZIP integrity | 414 entries; 413/413 manifest hashes совпали |
| Manifest revision | `67effec4b5871eb030fe05ff3a0d3a90a2fb8fdb` |
| Полная suite | 563 passed, 5 skipped на коротком temp root |
| FFmpeg targeted | 12 passed при явных `TOYOUGEN_FFMPEG_PATH`/`TOYOUGEN_FFPROBE_PATH` |

Важно: release archive целостен, но это не автономный installer. `install.ps1` создаёт venv и вызывает `pip install -r requirements.txt`; ZIP не содержит Python runtime, wheelhouse или FFmpeg. Следовательно, обозначение source-bootstrap корректно, но ожидание «установится без сети и внешних инструментов» не должно возникать ни в UI, ни в релизной коммуникации.

## 4. Карта архитектуры и потоков

### 4.1 Наблюдаемая структура

```mermaid
flowchart TD
    U["Operator / Browser UI"] --> H["ThreadingHTTPServer + WorkspaceApi"]
    H --> A["Application services"]
    A --> D["Artifacts, revisions, approvals, jobs"]
    A --> P["Production adapters"]
    P --> T["Text / TTS / Visual providers"]
    P --> F["FFmpeg / ffprobe"]
    D --> S["Filesystem storage"]
    H --> E["Export / backup / support bundle"]
    C["Legacy CLI core/pipeline"] --> M["Mock-only media product path"]
    C -. "separate semantics" .-> S
```

Сильные стороны: предметные сервисы, revisions/approvals, изолированные provider adapters, структурированные артефакты, loopback HTTP boundary, atomic writes, manifest-based export и backup validation.

Главная архитектурная проблема: изображение продукта единым только внешне. На практике существуют как минимум два пути:

- legacy CLI `core/pipeline`, где video/all регистрируют `tts_generate`, `generate_images`, `generate_video`, `generate_shorts`, но real-mode отвергается как не реализованный;
- production-capable browser workspace, где реальные Audio, Visuals и Render реализованы отдельными application/production services.

Это создаёт четыре вида дрейфа: разные readiness rules, разные настройки, разные документы и разные тесты. Пользователь может проверить mock CLI и ошибочно считать, что проверил реальный render. Разработчик вынужден изменять два набора command builders и два UI-слоя.

### 4.2 Монолиты и зависимости

Крупнейшие точки сложности:

- `ui/backend/workspace_api.py::_execute` — около 1,106 строк и 129 ветвлений;
- `ui/static/js/views.js` — около 104,897 bytes;
- `ui/static/js/app.js` — около 91,571 bytes;
- `content_quality_analyzer.analyze_content_quality` — около 275 строк и 60 ветвлений;
- `core/pipeline/artifacts/validation.py::_validate_script_fact_report` — около 188 строк и 51 ветвление;
- `core/pipeline/pipeline.py::run` — около 160 строк.

Есть инверсии слоёв: infrastructure импортирует application validation/production IO, а production content generation импортирует application artifact/topic services. Это не немедленный runtime-дефект, но оно затрудняет изолированные тесты и будущую замену хранения или providers.

### 4.3 Целевая форма

Рекомендуется оставить один канонический use-case graph:

```mermaid
flowchart LR
    I["Ingest sources"] --> O["Outline"]
    O --> SC["Scene scripts"]
    SC --> FS["Final script"]
    FS --> Q["Quality + evidence gates"]
    Q --> AU["Audio"]
    AU --> VI["Visual plan/assets"]
    VI --> R["Render"]
    R --> V["Technical + editorial validation"]
    V --> X["Export"]
```

CLI и browser UI должны вызывать одни и те же application commands. Никакая оболочка не должна иметь собственную бизнес-семантику статусов. Legacy mock mode можно сохранить как test fixture, но не как отдельный пользовательский production product.

## 5. Матрица дефектов и скрытых рисков

Шкала: **P0** — release blocker/риск неверного продукта; **P1** — высокий риск отказа или потери доверия; **P2** — существенный долг; **P3** — улучшение качества и сопровождаемости.

| ID | Приоритет | Проблема | Вероятность | Воздействие | Критерий закрытия |
|---|---|---|---|---|---|
| IMP-001 | P0 | Русский фактчекинг теряет слова при ASCII-токенизации и даёт false support | Высокая | Публикация ложной информации | Multilingual adversarial suite; ложное утверждение не может быть `supported` |
| IMP-002 | P0 | Export не требует content-quality report и доверяет слабому fact report | Высокая | Невалидный ролик проходит gate | Export fail-closed; обязательны свежие fact и content reports |
| IMP-003 | P1 | Legacy media pipeline mock-only расходится с реальным browser pipeline | Высокая | Неверная квалификация, двойная разработка | Один application graph; legacy deprecated/удалён |
| IMP-004 | P1 | Windows path length вызывает 4 failures + 5 errors | Средняя/высокая | Потеря операций revisions/jobs | Тесты проходят при 240–320-char root; внутренний path budget |
| IMP-005 | P1 | UI hardcodes `GENERATED`/`APPROVED` для пустых стадий | Высокая | Пользователь пропускает обязательные шаги | Статус вычисляется backend readiness contract |
| IMP-006 | P1 | Нет retention/cleanup для render work dirs и артефактов | Высокая | Заполнение диска | Политика хранения, dry-run, quota, cleanup audit log |
| IMP-007 | P1 | Upload до 500 MB полностью буферизуется в RAM | Средняя | OOM/зависание процесса | Потоковая загрузка, rolling hash, memory benchmark |
| IMP-008 | P1 | Нет глобального лимита job concurrency | Средняя | CPU/RAM/disk exhaustion | Единый scheduler и backpressure |
| IMP-009 | P1 | Text `local_http` принимает удалённый HTTPS endpoint | Средняя | Непреднамеренный data egress | Loopback-only по умолчанию; явный opt-in с предупреждением |
| IMP-010 | P1 | Mobile layout шире viewport, controls ниже 44 px | Высокая | Непригодность на мобильном | No overflow на 390×844; touch targets ≥44×44 |
| IMP-011 | P1 | Provider stack не прошёл live qualification | Высокая для релиза | Неизвестны quota/errors/cost/retries | Capped-cost canary matrix с сохранёнными доказательствами |
| IMP-012 | P2 | Secrets хранятся plaintext JSON | Средняя | Компрометация ключей локальным процессом/backup | DPAPI/credential manager; migration и redaction tests |
| IMP-013 | P2 | `video.max_duration_sec` не применяется | Высокая | Ложная конфигурационная гарантия | Enforcement test или удаление параметра |
| IMP-014 | P2 | FFmpeg есть в repo output, но не обнаруживается тестами по умолчанию | Высокая | Реальные media tests silently skipped | Единый tool resolver и CI job без skip |
| IMP-015 | P2 | GET `/api/projects` медленный и нестабильный для localhost | Средняя | Латентность UI растёт с данными | p95 budget и профилирование/кэширование |
| IMP-016 | P2 | Jobs polling каждую секунду даже в idle/hidden tab | Высокая | 3,600 запросов/час на вкладку | Visibility-aware backoff или события |
| IMP-017 | P2 | Первый ролик визуально однообразен и медленно меняется | Высокая | Низкое удержание зрителя | Beat-level plan, 5–10 sec visual event cadence |
| IMP-018 | P2 | English-only regex оценивают hook/CTA/transitions русского текста | Высокая | Ложные quality warnings/success | Locale-aware rule packs и language routing |
| IMP-019 | P2 | Release ZIP требует сеть/Python и не содержит FFmpeg | Высокая | Ошибка установки/ожиданий | Чёткая маркировка или offline bundle |
| IMP-020 | P2 | В репозитории остаются русскоязычные docs/changelog | Факт | Нарушение English-only политики | CI Unicode allowlist; перевод tracked docs |
| IMP-021 | P2 | First-run direct UI показывает `MIGRATION_REQUIRED` | Средняя | Плохой developer onboarding | Bootstrap/migrate prompt или обновлённый documented flow |
| IMP-022 | P2 | Hard-coded provider pricing table может устареть | Высокая со временем | Неверные cost estimates | Versioned pricing metadata + effective date |
| IMP-023 | P2 | 15 плоских вкладок workspace перегружают пользователя | Высокая | Ошибки последовательности | 5–7 стадий + progressive disclosure |
| IMP-024 | P3 | Старый Tk UI и browser UI дублируют builders/runners | Высокая | Стоимость сопровождения | Дата deprecation и removal plan |
| IMP-025 | P3 | Кандидаты с нулевыми статическими импортами/заглушки | Средняя | Мёртвый код и путаница | Dynamic-use audit; удалить или документировать |

### Детали по критическим находкам

**IMP-001/002.** `evidence_matcher.py` использует `[A-Za-z0-9]+` и английские stopwords. В русском утверждении остаются в основном годы и латинские имена. Доказательный эксперимент показал `supported`/`0.875` для заведомо ложной фразы, разделявшей с источником только `1974` и `Loftus`. Экспортированный отчёт первого ролика проверил всего 4 claims при 1,041 слове; три получили support около `0.758`, хотя значимая русская лексика не участвовала. Это не просто слабая метрика — это ошибочная положительная гарантия.

**IMP-004.** На длинном temp root suite завершилась как `4 failed, 554 passed, 5 skipped, 5 errors`. Stack traces указывали на atomic sibling/replace в revision/content-quality директориях длиной 263–264 символа. На коротком root — `563 passed, 5 skipped`. Проблема средовая, но производственная: пользовательские project/topic names и глубоко вложенные revisions создают тот же класс пути.

**IMP-005.** Для нового проекта UI показывал Sources, Audio, Visuals, Render, History и Export как `GENERATED`, а Prompts/Settings как `APPROVED`. Фактически Sources сообщал `No managed sources yet`, а Render — `BLOCKED`, «FFmpeg unavailable» и требование final script. Источник — hard-coded state derivation в frontend, а не server truth.

**IMP-006/007/008.** Локальный output уже содержит примерно 1.46 GB. Пять render work directories занимают около 667 MB суммарно, включая failed job. Одновременно бинарный upload допускает 500 MB и читает весь body одним `read(length)`, а ThreadingHTTPServer/часть generation jobs не имеют общего budget. Эти проблемы усиливают друг друга.

## 6. Контент, сценарий и фактчекинг

### 6.1 Текущие сильные стороны

Prompt templates требуют структурированный JSON, фиксируют schema, напоминают о factual boundaries и не позволяют провайдеру свободно менять формат артефакта. Revisions и approvals создают полезную историю редакторских решений. Первый сценарий вручную показывает, что система способна поддержать содержательную работу: есть ясный конфликт в семейном эпизоде, обещание объяснить три механизма памяти, аккуратные caveats, связки между DRM, Loftus и reconsolidation, практическая четырёхшаговая развязка и возврат к начальной сцене.

### 6.2 Почему текущий quality gate недостаточен

`content_quality_analyzer` сводит часть «смотрительности» к регулярным выражениям и повторам:

- hook обнаруживается по английским словам, любому вопросительному знаку или числу в первых 400 символах;
- conclusion, CTA и transitions распознаются английскими шаблонами;
- семантика обещания, напряжения и payoff не сопоставляется;
- локализованный сценарий может получить как ложное предупреждение, так и ложный успех;
- анализ не является обязательной предпосылкой export первого видео.

`claim_extractor` также англоцентричен: триггеры, месяцы, entity regex и часть sentence splitting основаны на `[A-Z]`/English vocabulary. Поэтому 1,041-словный русский сценарий дал лишь 4 claims. Далее `evidence_matcher` удалил русские токены и сравнил остатки.

Опасная последовательность выглядит так:

```mermaid
flowchart LR
    R["Russian final script"] --> C["English-centric claim extraction"]
    C --> F["Only 4 claims"]
    F --> T["ASCII token matching"]
    T --> S["Year/name overlap ⇒ supported"]
    S --> G["Fact report: passed"]
    G --> X["Export allowed"]
```

### 6.3 Требуемая модель качества

Gate должен быть **многоступенчатым и fail-closed**:

1. определить язык документа и языка каждого claim;
2. извлечь claims с Unicode-aware sentence segmentation;
3. нормализовать текст с поддержкой кириллицы, диакритики и морфологических вариантов;
4. разделить lexical retrieval и semantic entailment;
5. требовать source span, source ID и явный verdict `supported / contradicted / insufficient / not_checkable`;
6. запрещать `supported`, когда content-token coverage ниже порога, даже если совпали год/имя;
7. проверять противоречие отдельно, а не считать любое сходство поддержкой;
8. сохранять версию matcher/model/prompt и freshness всех отчётов;
9. блокировать export при отсутствии свежих fact и content-quality отчётов;
10. оставлять human override только с причиной, автором, timestamp и audit trail.

Для MVP не обязательно сразу использовать дорогую модель. Достаточно Unicode tokenization + language-aware stopwords + минимального coverage + exact source spans + отрицательных тестов. Семантический reranker/NLI можно подключить после того, как deterministic safety floor закрыт.

### 6.4 Улучшение story quality

Текущие prompts хорошо защищают формат, но слабо управляют драматургией. Необходимо сделать явными:

- **promise contract:** что зритель получит и где это будет выплачено;
- **hook ladder:** opening hook, re-hook каждые 30–60 секунд, mini-payoff и финальный payoff;
- **causal spine:** почему каждый следующий блок неизбежно следует из предыдущего;
- **curiosity gaps:** вопросы должны закрываться, а не просто накапливаться;
- **scene function:** claim, evidence, emotion, visual action и transition для каждой сцены;
- **cognitive load:** лимит новых терминов, повторная опора и паузы;
- **visualizable writing:** конкретные образы, действия, сравнения, данные и source callouts;
- **retention checks:** отсутствие 45–60-секундных участков без нового смысла/визуального события;
- **ending:** практический вывод, callback, next action/CTA согласно формату канала.

Для первого ролика рекомендуется сохранить opening, caveats и практическое окончание, но разбить пять крупных сцен на 12–18 beat units. Каждому beat назначить visual intent и re-hook. Добавить inline source anchors вида `[source:<id>]` в редакторский артефакт; в зрительском тексте они могут быть скрыты.

### 6.5 Критерии приёмки контентного gate

- минимум 30 adversarial RU/UA/EN claims, включая одинаковые годы, омонимичные имена и прямые отрицания;
- fabricated Russian claim не получает `supported` при совпадении только года/фамилии;
- claim coverage измеряется и имеет порог, а не замалчивается;
- каждый supported claim имеет source ID и точный source span;
- изменение final script инвалидирует старые quality reports;
- export API возвращает машинно читаемый список blockers;
- override невозможен без причины и сохраняется в manifest;
- content-quality анализ проверяет promise/payoff, transitions и локализованные правила;
- regression fixture первого ролика даёт осмысленное число claims, а не четыре.

## 7. Видео, аудио, визуалы и первый ролик

### 7.1 Техническая проверка фактического экспорта

Проверен пакет `exports/memory_false_rehearsal/export_20260731T210925Z_ac88e023`:

| Проверка | Результат |
|---|---|
| Files | 117, общий размер 96,604,687 bytes |
| Manifest content hashes | 116/116 совпали |
| Missing/mismatch/unmanifested | 0 / 0 / 0 |
| Final MP4 | 65,173,333 bytes |
| Duration | 509.208333 sec |
| Video | 1920×1080, 16:9, 24 fps, H.264 High, yuv420p |
| Video bitrate | 844,187 bps |
| Audio | AAC LC stereo, 48 kHz, 509.187 sec |
| Audio bitrate | 173,927 bps |
| Subtitles | mov_text, language `rus`, 87 frames |
| Integrated loudness | -15.9 LUFS |
| Peak | около -4.0 dBFS |
| Media validation | Passed, без errors/warnings |
| Long silence | Не обнаружена при ≥1 sec / -40 dB |

Технически файл пригоден к публикации: длительности потоков согласованы, стандартный pixel format совместим, subtitle stream встроен, звук не клиппует. При 1,041 слове темп примерно 122.7 WPM — комфортный для серьёзного нарративного материала. Суммарный render pipeline занял примерно 101.8 секунды, из них final assembly около 48.66 секунды.

### 7.2 Скрытые расхождения конфигурации

- `ScriptConfig.target_duration_sec` по умолчанию равен 1,800, operator default — 480, UI допускает до 360 минут;
- `VideoConfig.max_duration_sec` по умолчанию 600, но параметр фактически не ограничивает render;
- images defaults — 1280×720, video defaults — 30 fps;
- первый export реально использовал render profile 1920×1080/24 fps;
- local visual adapter формирует request 1280×720 независимо от настроек width/height.

Рекомендация: один immutable `EffectiveRenderSpec` должен формироваться перед генерацией и сохраняться в job, manifest и report. Все providers обязаны либо принять его, либо вернуть явную incompatibility. После запуска job UI не должен показывать смесь defaults и effective overrides.

### 7.3 Креативное качество первого видео

Визуальная система аккуратная и последовательная: тёмная Umbra Scientia эстетика, высокий контраст, единая типографика, цветовое кодирование и отсутствие пустых/чёрных кадров. 20 visual assets распределены по пяти сценам, переходы и slow zoom работают без технических дефектов.

Основной недостаток — низкая частота визуальных событий. Каждый asset остаётся примерно 19.678–32.653 секунды; 15- и 60-секундные contact sheets показывают повторяющиеся соседние кадры. В течение 8.5 минут преобладают однотипные text/diagram cards. Это создаёт ощущение качественной презентации, но не динамичного видеоэссе.

Целевая визуальная стратегия:

- менять meaningful visual beat в среднем каждые 5–10 секунд;
- сохранять branded cards как anchors, а не как единственный тип кадра;
- смешивать схемы, source excerpts, macro details, archival/photo texture, карты, timeline, kinetic emphasis и scene-specific motifs;
- для каждого абзаца хранить intent: `explain`, `prove`, `orient`, `emotion`, `reset attention`;
- проверять text safe areas, subtitles и crop на 16:9/9:16;
- использовать perceptual duplicate detection и minimum-motion/event metrics;
- генерировать 2–3 thumbnail/title hypotheses и проверять promise alignment.

### 7.4 Медиа-рекомендации

1. Сделать FFmpeg/ffprobe resolver единым для UI, jobs, CLI и тестов.
2. Не считать наличие binary достаточным: startup doctor должен выполнить bounded smoke probe.
3. Хранить промежуточные артефакты по policy: success TTL, failure TTL, pinned jobs, max total bytes.
4. Перед render показывать оценку disk/RAM/time и доступное место.
5. Проверять A/V sync, duration tolerance, loudness, peak, blank frames, subtitle bounds и codec compatibility как обязательный post-render gate.
6. Добавить render cancellation и cleanup idempotency tests.
7. Для shorts использовать тот же effective spec и безопасный crop plan, а не отдельный mock-only path.

## 8. Провайдеры и live-квалификация

### 8.1 Фактическое состояние

| Компонент | Состояние аудита |
|---|---|
| Text provider | Настроен `mock`; model label `llama3.1:8b`; local endpoint localhost |
| Local Ollama | Endpoint во время проверки недоступен/timeout |
| OpenAI | Adapter прочитан; ключ отсутствует; платный вызов не выполнялся |
| TTS | `not_configured`; model label `eleven_multilingual_v2`; ключ отсутствует |
| Первый ролик | Manual-import TTS, Microsoft Irina Desktop |
| Visuals | 20 manual/local assets в первом ролике |
| FFmpeg | 8.1.2 найден по repository-local explicit path |

OpenAI adapter имеет bounded retries, ограничение response size, redaction и usage collection. ElevenLabs adapter различает классы ошибок и ограничивает ответ/audio. Это хороший фундамент. Но успешный unit test adapter не подтверждает совместимость с текущим API, quotas, billing, model availability, voice, latency и реальным форматом ошибок.

### 8.2 Риски

- hard-coded таблица стоимости устаревает независимо от кода provider;
- local text adapter допускает remote `https://...`, хотя название и документация создают ожидание loopback;
- local visual adapter loopback-only, но игнорирует configured resolution;
- отсутствие live evidence может превратить release day в первый настоящий integration test;
- retry на неидемпотентной операции способен создать двойную стоимость/артефакт, если request ID не идемпотентен;
- не показан единый budget на токены, деньги, duration, parallel requests и retry spend.

### 8.3 Безопасный план live qualification

Live-квалификация должна выполняться отдельно, с явным разрешением владельца ключей и малым budget.

| Этап | Вызов | Ограничение | Доказательство |
|---|---|---|---|
| 1 | Auth/model list или минимальный health call, если поддерживается | $0 или минимальная стоимость | status, request ID, redacted log |
| 2 | Одна короткая text generation | ≤300 output tokens | schema validity, latency, usage/cost |
| 3 | Ошибка schema/timeout через fake proxy | Без платного retry storm | classification и bounded retries |
| 4 | Один TTS фрагмент 10–20 sec | Один голос, жёсткий char cap | format, duration, LUFS, voice ID |
| 5 | Один visual asset | Одна картинка малого размера | dimensions, mime, cost, provenance |
| 6 | Cancel/retry/idempotency | Не более одной billable result | idempotency evidence |
| 7 | Mini E2E 30–45 sec | Общий cost cap | export manifest + provider usage |

Обязательные acceptance checks: секреты не попадают в logs/support bundle; 401/403/429/5xx/timeout классифицируются; retry уважает `Retry-After`; cost estimate сравнивается с provider usage; limits видны до запуска; provider response сохраняется только в redacted/необходимом объёме; пользователь может прекратить workflow; частичный job восстанавливается без двойного списания.

Статус настоящего аудита: **live providers не квалифицированы**. Это сознательное ограничение, а не успешный результат.

## 9. UI/UX и браузерная проверка

### 9.1 Результаты по viewport

| Viewport | Результат |
|---|---|
| 1280×720 | Нет horizontal overflow; плотная трёхколоночная expert UI; 10/11 initial и 22/25 workspace controls меньше 44×44 |
| 1920×1080 | Нет overflow; больше воздуха; 10/11 initial controls меньше 44×44 |
| 390×844 | Document/body width около 424 при viewport 390; clipping; две горизонтальные полосы; 21/23 controls меньше 44×44 |

Console errors/warnings во время сценария не обнаружены. Forms имеют хорошие labels; на Sources не было unnamed fields/buttons, heading hierarchy H1/H2 приемлема. Это важные плюсы доступности.

### 9.2 Проблемы модели взаимодействия

Workspace показывает 15 плоских разделов: Context, Sources, Prompts, Outline, Scenes, Scene Scripts, Final Script, Quality, Audio, Visuals, Render, History, Jobs, Export, Settings. Пользователю нужно понимать внутреннюю предметную модель, чтобы просто создать видео. На маленьком экране эта модель превращается в горизонтальный список без ясной прогрессии.

Более серьёзный дефект — ложные состояния. Status label должен отвечать на вопрос «что реально существует и можно ли продолжать», но сейчас frontend присваивает часть значений независимо от readiness. Это нарушает доверие к продукту.

### 9.3 Предлагаемая IA

Сгруппировать интерфейс в семь верхнеуровневых стадий:

1. **Project** — context, settings, targets;
2. **Research** — sources, evidence, gaps;
3. **Write** — outline, scenes, final script;
4. **Review** — quality, facts, approvals;
5. **Produce** — audio, visuals;
6. **Render** — job, validation, preview;
7. **Deliver** — export, history, backup.

Внутренние сущности остаются доступны через progressive disclosure. Верхняя полоса должна показывать один server-derived status на стадию: `not_started`, `in_progress`, `blocked`, `ready`, `stale`, `failed`. `GENERATED` нельзя показывать без существующего валидного artifact revision.

### 9.4 First-run и доступность

Прямой запуск `.venv -m ui.app` на пустом runtime показал Doctor `MIGRATION_REQUIRED` и предложение `Run update.ps1`. Установочный путь миграцию выполняет, но developer README документирует прямой запуск. Нужно либо автоматически предложить безопасный bootstrap, либо документировать единственный корректный первый запуск.

Критерии UI acceptance:

- no horizontal overflow на 390×844, 768×1024, 1280×720 и 1920×1080;
- основные clickable targets ≥44×44 px;
- keyboard-only полный happy path;
- focus visible и logical focus order;
- status label совпадает с API truth после reload и при stale artifact;
- ошибки дают remediation и не стирают введённые данные;
- destructive actions имеют scope preview и recovery;
- polling замедляется в idle и останавливается в hidden tab;
- screen-reader labels и live regions для jobs/progress;
- screenshot regression для пустого, частичного, blocked, failed и completed проекта.

## 10. Безопасность и приватность

### 10.1 Сильные механизмы

- Host проверяется на loopback, Origin и `Sec-Fetch-Site` ограничивают browser cross-site requests;
- установлены security headers и CSP;
- JSON/body types и `Content-Length` валидируются;
- subprocess запускается списком аргументов с `shell=False`;
- storage защищает root containment и проверяет symlink/junction;
- writes атомарны, revisions используют optimistic concurrency;
- support bundle редактирует секреты;
- backup проверяет traversal, symlinks, duplicates, checksum и decompression bounds;
- backup streaming использует chunks, а лимиты составляют 100k files, 16 GB/member и 32 GB uncompressed.

Это выше среднего для локального single-user инструмента.

### 10.2 Оставшиеся риски

**Локальная авторизация.** API не имеет auth token. Loopback/same-origin хорошо защищают от обычного browser CSRF, но любой локальный процесс пользователя может обращаться к API. Для desktop-local модели это допустимый trade-off только при документированном threat model. Усиление: случайный session token, передаваемый app shell, и binding к loopback-only socket.

**Secrets.** Provider secrets находятся в plaintext JSON под app-data. Support bundle redaction не защищает файл от локального malware, других процессов пользователя или неосторожного backup. На Windows предпочтителен Credential Manager/DPAPI; в portable режиме — явное предупреждение и минимальные ACL.

**Data egress.** Text provider mode `local_http` принимает любой HTTP/HTTPS endpoint, включая внешний. Если пользователь ожидает локальную обработку чувствительных sources, это неожиданная утечка. По умолчанию разрешать только loopback; remote endpoint — отдельный provider type с consent, hostname preview и privacy notice.

**Upload.** 500 MB body буферизуется целиком. Это не только performance, но и denial-of-service для локального процесса. Нужны streaming temp file, preflight quota, rolling hash, content sniffing, cancellation и atomic publish.

**Pricing/config provenance.** Таблица цены и model aliases должны иметь дату актуальности и источник. Иначе UI создаёт финансовую гарантию, которой код не может дать.

### 10.3 Security acceptance

- secrets отсутствуют в project exports, backups, logs, crashes и support bundles;
- remote endpoint невозможно выбрать случайно под label `local`;
- upload memory остаётся ограниченной при 500 MB request;
- локальный session token требуется для state-changing routes;
- path traversal тестируется также через Unicode normalization, junction race и archive edge cases;
- dependency/installer hashes проверяются, а source-bootstrap явно сообщает сетевые операции;
- threat model описывает локальный процесс, malicious project data, provider compromise и corrupted backup.

## 11. Данные, восстановление и дисковый рост

### 11.1 Фактический профиль хранилища

| Область | Files | Размер |
|---|---:|---:|
| `data` | 5 | 4,380 bytes |
| `output` | 3,266 | 1,465,568,652 bytes |
| `exports` | 289 | 165,528,362 bytes |
| `backups` | 408 | 14,452,084 bytes |
| render subtree | 247 | 846,657,205 bytes |
| audio subtree | 53 | 113,850,397 bytes |
| visuals subtree | 111 | 2,305,194 bytes |

Пять наблюдаемых render job work directories занимали примерно 54.6 MB, 52.3 MB, 254.0 MB, 254.0 MB и 52.3 MB. Последний соответствовал failed job и остался на диске. Это полезно для debugging, но без TTL превращается в неограниченный рост.

### 11.2 Что уже надёжно

Atomic writes, checksum manifest и безопасный backup reader существенно уменьшают риск частично записанного JSON и опасного archive restore. Экспорт первого видео прошёл независимую проверку 116/116 content hashes. Эти механизмы следует сохранить как фундамент.

### 11.3 Что добавить

- storage inventory API с `live`, `revisions`, `cache`, `work`, `export`, `backup`;
- policy по каждому классу: TTL, max count, max bytes, pin/retain;
- dry-run cleanup и точный список кандидатов;
- cleanup только после проверки root containment и active-job locks;
- минимальный free-space preflight перед audio/render/export/backup;
- low-space warning, hard stop и recovery instructions;
- failed job bundle: сохранить небольшой diagnostic manifest/log, удалить тяжёлые intermediates по TTL;
- restore drill, который разворачивает backup в отдельный root и сравнивает semantic manifest;
- migration journal и rollback для schema change;
- path budget: короткие internal IDs вместо повторения длинных project/topic names.

### 11.4 Критерии восстановления

RPO/RTO следует формализовать хотя бы для single-user режима: например, RPO — последняя atomic revision, RTO — один guided restore. Ежемесячный автоматический тест backup без restore недостаточен; нужен restore rehearsal. При сбое посередине render повтор должен быть идемпотентен и не повреждать последний валидный export.

## 12. Производительность и масштабирование

### 12.1 Измерения localhost

30 последовательных GET на изолированном проекте:

| Endpoint | Median | p95 | Max | Response |
|---|---:|---:|---:|---:|
| `/api/operator/diagnostics` | 41.14 ms | 61.98 ms | 101.45 ms | 3,404 bytes |
| `/api/projects` | 215.63 ms | 518.85 ms | 604.47 ms | 509 bytes |
| `/api/topics/audit_demo/workspace` | 173.30 ms | 216.76 ms | 223.79 ms | 7,796 bytes |

Прямой workspace service для реального первого проекта: median 199.23 ms, p95 213.75 ms, max 231.41 ms при пяти сценах. Idle jobs endpoint на 100 вызовах: median 0.93 ms, p95 16.92 ms, max 46.88 ms.

Для одного оператора показатели приемлемы, но `/api/projects` непропорционально дорог для ответа 509 bytes и имеет большой p95 spread. Нужен profiling: filesystem scans, repeated config loads, revision enumeration, antivirus interaction или lock contention.

### 12.2 Масштабные риски

- UI делает jobs polling каждую секунду постоянно: 3,600 requests/hour на одну idle вкладку;
- ThreadingHTTPServer создаёт thread per request;
- generation jobs не объединены общим concurrency/resource budget;
- upload может занять 500 MB RAM плюс копии;
- workspace aggregation может расти с revisions/scenes/assets;
- frontend JS/backend dispatcher монолиты увеличивают стоимость любого изменения и payload parsing;
- дисковый рост не ограничен, а заполненный диск резко ухудшит atomic writes и render.

### 12.3 Рекомендуемые budgets

Для заявленного single-user desktop режима:

- idle polling: 5–15 sec, остановка в hidden tab; active job 1 sec с jitter;
- `/api/projects` p95 <150 ms при 100 проектах;
- workspace p95 <250 ms при 100 scenes/1,000 revisions, с pagination/summary;
- upload peak memory <64 MB независимо от допустимого размера файла;
- общий max active CPU-heavy jobs: 1 render + configurable provider workers;
- preflight reserve: минимум 2× оценённого render work size + safety margin;
- cancellation acknowledgement <2 sec, cleanup idempotent;
- endpoint payload/version budget и telemetry без content/secrets.

Кэширование допустимо только после профилирования. Более важны bounded enumeration, server summaries и инвалидация по revision ID.

## 13. Тесты и инженерное качество

### 13.1 Результаты

| Проверка | Результат | Интерпретация |
|---|---|---|
| Python compileall | PASS | Синтаксис Python валиден |
| PowerShell parse | PASS | Release/install/update scripts парсятся |
| Node syntax | PASS | Frontend JS валиден на Node v24.14.0 |
| `git diff --check` | PASS | Whitespace errors не найдено |
| Full pytest, длинный temp root | 4 failed, 554 passed, 5 skipped, 5 errors; 51.86s | Воспроизводимый Windows path-length defect |
| Full pytest, короткий temp root | 563 passed, 5 skipped; 57.39s | Базовая suite функционально зелёная |
| Real FFmpeg targeted | 12 passed; 2.23s | Media stack работает при явном tool path |
| Browser console | 0 errors/warnings | Проверенный workflow не вызвал console faults |

Пять skips в полной suite нельзя трактовать как безусловный успех media layer. Без явных environment variables реальные FFmpeg checks пропускаются, хотя binary существует в repository-local output и путь записан в settings. Это test-discovery gap.

### 13.2 Что покрыто хорошо

Есть тесты artifact validation, revisions, backup security, media validation, subtitle rendering, support bundle redaction и обоих UI/command слоя. Количество тестов и успешный полный прогон показывают зрелую инженерную базу.

### 13.3 Где coverage создаёт ложное спокойствие

- большая suite проходит только при коротком temp root и потому может скрывать реальную проблему пути;
- реальные provider integrations не квалифицированы;
- локализованные adversarial claims отсутствуют;
- frontend state contract допускает hard-coded status, несмотря на backend tests;
- browser responsive/accessibility проверки не являются автоматическим release gate;
- storage lifecycle/500 MB streaming/concurrency exhaustion не тестируются как ресурсные свойства;
- legacy и browser pipeline тестируются отдельно, но не доказывается их семантическая эквивалентность;
- наличие конфигурации `max_duration_sec` проверяется, а реальное enforcement — нет.

### 13.4 Обязательные CI jobs

1. **Fast:** lint/compile/unit на каждом commit.
2. **Windows short path:** обычная полная suite.
3. **Windows long path:** workspace roots 240/260/280/320 chars, Unicode names и junction cases.
4. **Real media:** repository tool resolver, без skip, 2–5 sec fixtures.
5. **Browser:** empty/partial/blocked/complete states на четырёх viewports.
6. **Security:** traversal, remote endpoint consent, secret leakage, upload streaming.
7. **Localization:** RU/UA/EN fact and content quality adversarial suite.
8. **Package smoke:** clean Windows VM/source-bootstrap install, offline-failure messaging, uninstall/reinstall/update/restore.
9. **Golden export:** deterministic tiny project с manifest/media validation.
10. **Nightly scale:** projects/scenes/revisions/assets, cleanup and disk-full simulation.

## 14. Git, упаковка и выпуск

### 14.1 Хорошее состояние

Рабочее дерево и index оставались чистыми до и после проверки. Последние commit messages англоязычные. ZIP имеет manifest и все 413 content hashes совпали. Никаких неучтённых entries или повреждений не обнаружено.

### 14.2 Release gaps

- отсутствует Git tag для `1.0.0-rc.1`;
- ZIP manifest revision `67effec...` отличается от текущего HEAD `0a17345...`; это допустимо только при ясно документированной provenance;
- source-bootstrap зависит от сети/package index и локального Python;
- FFmpeg не входит в release archive;
- real provider qualification не приложена;
- release docs содержат русский текст при заявленной English-only политике;
- прямой developer UI flow и installed flow расходятся по миграции;
- нет одной machine-readable release qualification summary с test/tool/provider status.

### 14.3 Рекомендация по модели доставки

Нужно выбрать и честно назвать один из двух продуктов:

- **Source bootstrap:** маленький ZIP, нужны Python/сеть/FFmpeg; добавить preflight, pinned hashes/lock, ясные ошибки и проверку system prerequisites.
- **Offline Windows bundle:** embedded Python, wheelhouse, лицензированно корректный FFmpeg, checksums, подпись и больший размер.

Промежуточная формулировка «Windows release» без указания bootstrap/offline опасна. Для публичного RC следует создать annotated tag, зафиксировать exact source revision и сформировать package только из tagged clean tree. Release evidence должно ссылаться на package hash, tool versions, test matrix и provider qualification state.

## 15. English-only аудит репозитория

Политика: весь repository content должен быть на английском, кроме явно обозначенных и изолированных i18n fixtures/samples и пользовательских аудиторских deliverables. Эта рекомендация распространяется на код, comments, identifiers, logs, CLI help, UI strings, prompts, tests, docs, commit messages и filenames.

### 15.1 Найденные tracked files с кириллицей

Сканирование tracked text files обнаружило 12 файлов и 30,503 кириллических символа:

| File | Cyrillic chars | Классификация |
|---|---:|---|
| `CHANGELOG.md` | 743 | Нарушение; перевести |
| `README.md` | 1 | Опечатка: кириллическая `С` в `Сan succeed...` |
| `audit_reports/final/ToYouGen_Final_Audit_2026-08-01.md` | 6,821 | Допустимый пользовательский report |
| `docs/FIRST_VIDEO_PRODUCTION_REHEARSAL.md` | 79 | Проверить: вероятно intentional localized sample |
| `docs/FIRST_VIDEO_RELEASE_REPORT.md` | 6,259 | Нарушение; английская версия обязательна |
| `docs/RELEASE_BACKUP.md` | 1,173 | Нарушение; перевести |
| `docs/RELEASE_INSTALLATION.md` | 2,424 | Нарушение; перевести |
| `docs/RELEASE_TROUBLESHOOTING.md` | 1,516 | Нарушение; перевести |
| `docs/RELEASE_UPDATE.md` | 1,540 | Нарушение; перевести |
| `docs/STEP10_INTEGRATION_VERIFICATION.md` | 2,928 | Нарушение; перевести |
| `docs/STEP18_HARDENING_REPORT.md` | 4,152 | Нарушение; перевести |
| `docs/STEP19_RELEASE_REPORT.md` | 2,867 | Нарушение; перевести |

Кириллица не обнаружена в Python/JavaScript/PowerShell коде, frontend strings, log strings, CLI help, prompt templates и tests. Не найдено non-ASCII filenames. Последние 30 commit messages — английские. Greek/CJK/Hebrew/Arabic content не обнаружен.

### 15.2 Правило CI

Добавить Unicode-script checker:

- по умолчанию запрещать кириллицу и другие non-Latin scripts во всех tracked text files;
- allowlist должен указывать **конкретный файл и причину**, например `tests/fixtures/i18n/ru_claims.json`;
- пользовательские reports разрешать только в `audit_reports/**`;
- проверять filenames отдельно;
- запрещать mixed-script confusables в identifiers/URLs/commands;
- показывать line/column/code point и suggest replacement;
- review для новой allowlist entry обязателен.

Сам этот русскоязычный аудит является намеренным пользовательским deliverable. Он не отменяет требования: изменения продукта и постоянная документация репозитория должны быть English-only, если файл не объявлен i18n fixture.

## 16. Что улучшить, заменить и убрать

### 16.1 Improve — в порядке ROI

| Rank | Что улучшить | Почему сейчас | Измеримый результат |
|---:|---|---|---|
| 1 | Export quality gate | Блокирует самый опасный false positive | Нельзя экспортировать stale/insufficient fact report |
| 2 | Unicode/localized content QA | Русский — реальный язык первого ролика | Adversarial RU/UA/EN suite зелёная |
| 3 | Server-derived workflow state | UI сейчас вводит в заблуждение | Empty project нигде не `GENERATED` |
| 4 | Path strategy | Воспроизводимый Windows failure | Suite зелёная на 320-char root |
| 5 | Storage/resource lifecycle | Уже 1.46 GB и 500 MB buffer | Quota/TTL/streaming/concurrency budgets |
| 6 | Canonical pipeline | Двойная семантика и mock confusion | CLI/UI используют одинаковые commands/readiness |
| 7 | FFmpeg discovery | Binary есть, tests skip | Real media CI без skips |
| 8 | First-video visual rhythm | Технически хорошо, креативно однообразно | 5–10 sec event cadence и visual intent |
| 9 | Mobile/accessibility | 390 px сломан | No overflow; 44 px targets; keyboard E2E |
| 10 | Release provenance | ZIP цел, но нет tag/offline clarity | Tagged clean build + machine-readable evidence |

### 16.2 Replace — конкретные замены

1. **ASCII overlap matcher → multilingual evidence pipeline.** Unicode segmentation, lexical retrieval, minimum coverage, source spans, contradiction check; позднее — локальный/mодельный reranker.
2. **Hard-coded frontend states → backend workflow state machine.** Один versioned contract, derived from artifacts, approvals, freshness and blockers.
3. **500 MB in-memory upload → streaming ingest.** Validated temp file, rolling hash, quota, atomic publish.
4. **Разрозненные job threads → единый bounded scheduler.** Очереди по типу ресурса, backpressure, cancellation, budgets.
5. **1-second perpetual polling → visibility-aware backoff/events.** Active job быстро, idle медленно, hidden paused; SSE/WebSocket необязателен.
6. **Plaintext provider secrets → Windows Credential Manager/DPAPI abstraction.** Portable fallback только с явным consent.
7. **Hard-coded prices → versioned pricing metadata.** Effective date, provider/model key, unknown-price state.
8. **Frontend/backend mega-dispatchers → feature slices.** Route registry + handler modules; views per workflow stage; contract tests.
9. **Длинные semantic directories → короткие stable IDs.** Display names хранятся в metadata, не повторяются в path.
10. **Разрозненные defaults → `EffectiveProjectSpec`/`EffectiveRenderSpec`.** Один snapshot в job, manifest и UI.

### 16.3 Remove/deprecate — после проверки использования

| Объект | Действие | Условие |
|---|---|---|
| Legacy mock-only video/all product path | Deprecate, затем удалить или превратить в thin wrapper | Browser application graph покрыт CLI contract tests |
| Старый Tk UI (`ui/views`, `ui/widgets`, duplicate builders/runners) | Deprecate с датой | Browser UI достиг feature parity и есть migration note |
| Hard-coded `GENERATED`/`APPROVED` derivation | Удалить немедленно в фазе UI state | Backend contract готов |
| `video.max_duration_sec` | Либо реализовать, либо удалить | Не оставлять inert safety setting |
| `core.infrastructure.external.openai_client` no-op stub | Проверить dynamic imports, затем удалить/переименовать fixture | Registry audit подтверждает отсутствие runtime use |
| Неиспользуемые `common.progress` / `topic_reader` candidates | Static+dynamic usage audit | Нулевое использование подтверждено |
| Stale UI README о CLI backend contract | Заменить фактической схемой | Canonical pipeline decision принят |
| Тяжёлые work dirs без policy | Автоматически удалять по TTL | Diagnostic summary сохранён, job не active/pinned |

Удаление должно быть отдельным изменением с deprecation notice и migration path. Нулевой статический импорт сам по себе не доказывает мёртвый код из-за registries/dynamic loading.

## 17. Семифазный roadmap

### Фаза 1 — Accuracy gate и stop-the-line (0–2 недели)

**Цель:** исключить публикацию контента с ложной автоматической гарантией.

Deliverables:

- Unicode-aware tokenizer/sentence splitter;
- coverage floor и contradiction-aware verdict;
- обязательные свежие fact + content-quality reports для export;
- RU/UA/EN adversarial fixtures;
- audit trail для human override;
- отключение положительного `passed`, если claims extraction подозрительно мала.

Acceptance: IMP-001/002 закрыты; fabricated claims не проходят; первый ролик переанализирован; export blocker машинно читаем.

### Фаза 2 — Windows/data/resource hardening (2–4 недели)

**Цель:** убрать отказ на реальных путях и неконтролируемый расход ресурсов.

Deliverables:

- internal short IDs и path-length budget;
- long-path CI matrix;
- streaming uploads;
- global job scheduler/backpressure;
- disk preflight, inventory, TTL/quota/dry-run cleanup;
- failed-job diagnostic retention.

Acceptance: suite проходит на 320-char root; upload peak RAM bounded; disk-full test сохраняет последний валидный проект; cleanup idempotent.

### Фаза 3 — Один production pipeline (4–8 недель)

**Цель:** устранить дублирование бизнес-семантики.

Deliverables:

- архитектурное решение: browser application graph — canonical;
- общие application commands для CLI/UI;
- единый readiness/export contract;
- `EffectiveProjectSpec`/`EffectiveRenderSpec`;
- deprecation plan legacy media/Tk UI;
- разбиение `WorkspaceApi._execute` на handlers.

Acceptance: одинаковый fixture даёт одинаковые states/artifacts из CLI и UI; real-mode не скрыт за mock product names; architecture dependency rules автоматизированы.

### Фаза 4 — UX truth и progressive workflow (6–10 недель)

**Цель:** обычный пользователь понимает, что готово, что заблокировано и что делать дальше.

Deliverables:

- server-derived state machine;
- семь стадий вместо 15 плоских вкладок;
- responsive mobile layout;
- 44×44 targets, keyboard flow, focus/live regions;
- migration/bootstrap first-run;
- screenshot regression states.

Acceptance: empty project не показывает generated; 390×844 без overflow; пять usability-сессий проходят happy path без подсказки оператора.

### Фаза 5 — Providers, secrets и controlled live qualification (8–12 недель)

**Цель:** подтвердить реальный text/TTS/visual workflow с ограниченным риском и стоимостью.

Deliverables:

- DPAPI/credential store abstraction;
- remote/local endpoint separation;
- current pricing metadata;
- request idempotency/budget ledger;
- fake-provider fault matrix;
- разрешённые capped-cost live canaries;
- saved redacted qualification evidence.

Acceptance: auth/quota/timeout/5xx/retry/cancel проверены; секреты нигде не утекли; mini E2E уложился в budget; unknown price показывается как unknown.

### Фаза 6 — Quality, performance и creative production (10–14 недель)

**Цель:** повысить удержание зрителя и предсказуемость работы на больших проектах.

Deliverables:

- story quality rubric/promise-payoff/beat plan;
- visual event cadence и diversity metrics;
- source callouts и provenance;
- profiling `/api/projects`/workspace;
- bounded pagination/summaries;
- idle polling backoff;
- scale fixtures и performance budgets.

Acceptance: первый ролик имеет 12–18 beats и 5–10 sec visual cadence; endpoints соблюдают p95 budgets; hidden tab не poll-ит каждую секунду.

### Фаза 7 — Release qualification и выпуск (14–16 недель)

**Цель:** создать воспроизводимый, честно описанный и поддерживаемый release.

Deliverables:

- выбор source-bootstrap или offline bundle;
- annotated Git tag и clean tagged build;
- install/update/backup/restore rehearsal на чистой Windows VM;
- English-only docs + CI allowlist;
- real FFmpeg CI без skips;
- release qualification manifest;
- operator runbook, rollback и support boundaries.

Acceptance: все P0/P1 закрыты; package hash/revision/tag совпадают; clean-machine smoke проходит; restore drill подтверждён; live providers явно `qualified` или явно `not configured`, но не неопределённы.

### Зависимости roadmap

```mermaid
flowchart LR
    F1["1 Accuracy"] --> F3["3 Canonical pipeline"]
    F2["2 Reliability"] --> F3
    F3 --> F4["4 UX truth"]
    F3 --> F5["5 Providers"]
    F4 --> F6["6 Quality/scale"]
    F5 --> F6
    F6 --> F7["7 Release"]
```

Фазы 1 и 2 можно вести параллельно. Фаза 4 не должна придумывать новый client state до готовности server contract. Live qualification не следует смешивать с архитектурной миграцией: иначе provider failures и refactor defects станут неразличимы.

## 18. Целевая стратегия тестирования

### 18.1 Пирамида

- **Unit:** tokenization, validation, state transitions, path allocator, quota calculation, price lookup.
- **Contract:** providers, CLI/UI commands, API schemas, artifact freshness, export blockers.
- **Integration:** filesystem revisions, FFmpeg, backup/restore, streaming upload, scheduler.
- **Browser:** responsive workflow, accessibility, stale/error/retry/cancel states.
- **E2E:** tiny deterministic project и controlled live canary.
- **Operational:** long path, low disk, interrupted write, corrupt archive, provider quota, restart recovery.
- **Creative regression:** human rubric + objective media metrics, без попытки заменить редактора одним числом.

### 18.2 Defect-to-test traceability

| Дефект | Минимальный regression test |
|---|---|
| IMP-001 | Русская ложь с тем же годом/именем не `supported` |
| IMP-002 | Export без свежего content report возвращает blocker |
| IMP-003 | CLI/UI одинаково вычисляют readiness для одного fixture |
| IMP-004 | Create/revise/export под 320-char root |
| IMP-005 | Empty project statuses только `not_started/blocked` |
| IMP-006 | TTL dry-run и cleanup не трогают pinned/active/latest export |
| IMP-007 | 500 MB synthetic upload с peak memory <64 MB |
| IMP-008 | Scheduler не превышает configured workers |
| IMP-009 | Remote endpoint требует explicit provider/consent |
| IMP-010 | Playwright screenshot + no overflow + touch target audit |
| IMP-011 | Provider 401/429/timeout/5xx + capped live canary |
| IMP-012 | Secret storage migration и leak scan |
| IMP-013 | Render > max_duration блокируется или setting отсутствует |
| IMP-014 | Real media test обнаруживает repository FFmpeg без env вручную |
| IMP-016 | Hidden tab request count не растёт каждую секунду |
| IMP-017 | Beat/visual plan имеет cadence и diversity thresholds |
| IMP-020 | Unicode-script CI падает вне allowlist |

### 18.3 Release evidence contract

Каждый release должен создавать machine-readable JSON/TXT summary:

- source revision, tag, dirty state;
- package SHA-256 и manifest verification;
- OS/Python/Node/FFmpeg versions;
- counts pass/fail/skip и причины skips;
- browser viewports и screenshot hashes;
- provider modes/qualification timestamps без секретов;
- backup/restore rehearsal result;
- known limitations и accepted risks;
- подписавший/дата decision.

## 19. Итоговая оценка и критерии Go/No-Go

### 19.1 Что уже можно считать рабочим

- browser workspace способен собрать реальный 8.5-минутный MP4;
- export manifest и media validation подтверждены независимо;
- FFmpeg stack работоспособен при правильном discovery;
- revisions, atomic storage, backup hardening и loopback boundary дают сильную базу;
- полная suite проходит при коротком Windows path;
- первый сценарий содержательно качественнее, чем показывает автоматическая метрика;
- desktop UI работоспособен без console errors на проверенном сценарии.

### 19.2 Что запрещает безусловный production release

- ложноположительный multilingual fact gate;
- необязательный content-quality gate в export;
- реальный Windows path-length failure;
- недостоверные workflow states;
- неограниченный resource/storage lifecycle;
- отсутствие live provider qualification;
- расходящиеся production/mock paths;
- отсутствие подтверждённого clean-machine delivery/restore и ясной offline модели.

### 19.3 Go criteria

Для **контролируемого local pilot** допустимо продолжать при условиях:

- каждый сценарий вручную проверяет редактор по первичным sources;
- provider keys/стоимость контролирует оператор;
- FFmpeg path проверен Doctor перед job;
- свободное место контролируется вручную;
- export manifest/media report проверяются;
- ограничения mobile UI и mock legacy pipeline известны пользователю.

Для **production release** обязательны:

1. IMP-001 и IMP-002 закрыты и подтверждены adversarial suite;
2. все P1 либо закрыты, либо имеют формально принятый ограниченный risk owner/expiry;
3. real media job не skipped в release CI;
4. provider live status честно квалифицирован;
5. clean-machine install/update/restore проходит;
6. UI truth соответствует backend state;
7. storage/resource budgets включены по умолчанию;
8. package собран из tagged clean revision;
9. repository content English-only вне явной allowlist;
10. release evidence подписывает воспроизводимый результат.

### Финальный вердикт

ToYouGen уже не прототип: ядро revisions/export/media и фактический первый ролик демонстрируют реальную ценность. Однако главная скрытая опасность находится в зоне, которую пользователь воспринимает как гарантию — quality/fact status. Поэтому следующий цикл следует начинать не с новых генеративных функций, а с **точности допуска, единого пайплайна, truth-based UI и resource safety**. После закрытия фаз 1–3 продукт сможет перейти от supervised RC к честному production candidate; фазы 4–7 превратят его в поддерживаемое пользовательское приложение.

## 20. Приложение: воспроизводимость

Подробные команды, размеры, timings и результаты сохранены в companion evidence-файле:

`audit_reports/improvement/ToYouGen_Improvement_Audit_Evidence_2026-08-01.txt`

Ключевые контрольные точки:

- HEAD `0a17345152a993a4042013fe0c637e9f62ce961a`;
- clean worktree/index до и после аудита;
- full suite: `563 passed, 5 skipped in 57.39s` на коротком temp root;
- long-path reproduction: `4 failed, 554 passed, 5 skipped, 5 errors in 51.86s`;
- real FFmpeg targeted: `12 passed in 2.23s`;
- release ZIP: 413/413 manifest hashes valid;
- export: 116/116 content hashes valid;
- browser: 1280×720, 1920×1080 и 390×844;
- live OpenAI/ElevenLabs calls: не выполнялись;
- local Ollama: недоступен во время проверки;
- исходный код и зависимости: не изменялись.

---

**Требование к последующей реализации:** весь новый и изменяемый repository content — code, comments, identifiers, logs, CLI help, UI strings, prompts, tests, docs, commit messages и filenames — должен быть на английском языке, кроме намеренно изолированных i18n fixtures и пользовательских deliverables с явной allowlist.
