# Аналитика игроков

Стенд показывает депозиты, выводы, ставки, воронку регистрации и удержание на седьмой день. Все восемь исходных файлов включены.

[Скачать ZIP](https://github.com/ilden888/ig-analytics/archive/refs/heads/main.zip) · [Открыть проект на GitHub](https://github.com/ilden888/ig-analytics) · [Посмотреть дашборд без установки](#просмотр-без-docker)

| Что открыть после запуска | Адрес на вашем компьютере | Вход |
|---|---|---|
| Дашборд | [localhost:8501](http://localhost:8501) | Без пароля |
| Airflow, по желанию | [localhost:8080](http://localhost:8080) | Логин `airflow` · пароль `airflow` |

## Быстрый запуск

1. **Установите и откройте [Docker Desktop](https://www.docker.com/products/docker-desktop/).** Дождитесь сообщения Engine running. Если Docker с Compose уже работает, переходите к следующему шагу. Для первой сборки нужен интернет; отдельно устанавливать Python, Airflow, ClickHouse или dbt не требуется.

2. **Скачайте [ZIP](https://github.com/ilden888/ig-analytics/archive/refs/heads/main.zip)** или выберите **Code → Download ZIP** на [GitHub](https://github.com/ilden888/ig-analytics). Если репозиторий закрыт, сначала войдите в аккаунт, которому предоставили доступ, и примите приглашение; при ошибке 404 проверьте аккаунт и доступ. Полностью распакуйте архив. Файл `.env` создавать не нужно. Windows иногда создаёт две вложенные папки `ig-analytics-main`: откройте ту, внутри которой непосредственно лежит `docker-compose.yml`.

3. Откройте папку, где лежит `docker-compose.yml` (как правило, она называется `ig-analytics-main`), откройте терминал по инструкции ниже и выполните одну команду.

   ```bash
   docker compose up --build -d
   ```

Дождитесь завершения команды. Первая сборка требует интернета, а загрузка образов, старт сервисов и публикация занимают разное время; возврат команды ещё не означает, что показатели готовы. **Первоначальная загрузка данных, выполнение dbt, проверки качества и публикация витрин происходят автоматически:** ждать полуночи, вручную запускать DAG или dbt не нужно.

Откройте [дашборд](http://localhost:8501) и оставьте вкладку открытой. Сначала может быть «Готовим первую загрузку» или «Обновляем показатели» — после публикации страница сама переключится на «Данные опубликованы». Признаки готовности: в Airflow последний запуск `analytics_daily` имеет статус `success`, а в `meta.mart_status` стоят `state=ready` и `is_readable=1`. На исходных данных в карточке D7 должно быть 18,15 % — 181 игрок из 997. Для просмотра дашборда входить в Airflow не требуется. При первом успешном запуске `confirm_reuse` и `record_failure` штатно пропущены (`skipped`). Если публикация не удалась, дашборд покажет «Проверка данных не пройдена», а не частичные показатели; порядок диагностики описан в разделе [«Диагностика»](#диагностика).

<details>
<summary><b>Как открыть терминал в папке проекта</b></summary>

- **Windows.** Откройте в Проводнике папку, внутри которой непосредственно лежит `docker-compose.yml`. Если Windows создала две папки `ig-analytics-main`, внешняя не подойдёт, когда файл Compose находится во внутренней. Щёлкните по адресной строке, введите `powershell` и нажмите Enter. Менять политику выполнения PowerShell не нужно.
- **macOS.** Через Spotlight откройте «Терминал». Напечатайте `cd`, поставьте пробел, перетащите папку проекта из Finder в терминал и нажмите Enter.
- **Linux.** Откройте терминал в папке проекта. Подойдёт установленный Docker Engine с Compose.

</details>

<details>
<summary><b>Как проверить обработку в Airflow</b></summary>

Первый запуск происходит автоматически. Откройте [Airflow](http://localhost:8080), введите `airflow` в оба поля и нажмите **Sign In**. Эти данные предназначены для первой локальной установки со стандартными настройками.

Откройте **Dag-и / Dags → analytics_daily** и выберите последний запуск. Статус `success` означает, что обработка завершена. При первом запуске `confirm_reuse` и `record_failure` обычно отмечены `skipped`: новый расчёт уже выполнен успешно, поэтому обе задачи пропущены. Нажмите на задачу и откройте **Логи / Logs**, чтобы посмотреть детали.

</details>

<details>
<summary><b>Как скачать через Git вместо ZIP</b></summary>

Если Git установлен и у вас есть доступ к репозиторию, откройте терминал в папке для скачивания и выполните команды. Достаточно одного способа скачивания; для запуска из ZIP содержимое `.git` не требуется.

```bash
git clone https://github.com/ilden888/ig-analytics.git
cd ig-analytics
docker compose up --build -d
```

</details>

**Остановка и повторный запуск.** Для остановки выполните `docker compose stop` в папке проекта. Чтобы вернуться к работе, откройте Docker и выполните `docker compose up -d` из той же папки. Данные сохранятся.

## Просмотр без Docker

![Обзор опубликованных показателей](docs/images/01_overview.png)

[Платежи](docs/images/02_payments.png) · [Ставки](docs/images/03_bets.png) ·
[Воронка](docs/images/04_funnel.png) · [Удержание D7](docs/images/05_retention_d7.png)

## Как понять, что всё работает

Выполните в папке проекта:

```bash
docker compose ps -a
```

Шесть постоянных сервисов после старта переходят в `healthy`: `postgres`, `clickhouse`, `airflow-apiserver`, `airflow-scheduler`, `airflow-dag-processor` и `dashboard`. Для двух одноразовых сервисов `airflow-init` и `clickhouse-dashboard-init` нормально состояние `Exited (0)`. Сервис `triggerer` в этой конфигурации не запускается: используется `LocalExecutor` без отложенных задач. Его отсутствие в `docker compose ps -a` ожидаемо, а в ответе `/api/v2/monitor/health` компонент `triggerer` может быть `unhealthy`; на обработку и проверки остальных компонентов это не влияет. Сервис `dashboard` может стать доступен раньше публикации и сам обновит экран после неё.

Первый плановый запуск `analytics_daily` scheduler создаёт автоматически. В Airflow откройте **Dag-и / Dags → analytics_daily** и выберите последний запуск. Статусы задач зависят от сценария:

| Сценарий | Что выполняется | Что штатно пропускается | Итог |
|---|---|---|---|
| Первая загрузка пустого стенда | `begin_calculation`, модели и проверки dbt, `validate_and_publish` | `confirm_reuse`, `record_failure` | DAG `success`, публикация `ready` |
| Те же файлы и параметры при пригодной готовой публикации | `confirm_reuse` | `begin_calculation`, группа `dbt`, `validate_and_publish`, `record_failure` | DAG `success`, событие `confirmed`, прежний `publication_id` |
| Сбой обязательной проверки dbt после начала расчёта | Обработчик `record_failure` фиксирует ошибку и намеренно завершается с ошибкой | Успешной публикации нет | DAG `failed`, метрики скрыты |

- `decide_publication` в [DAG](airflow/dags/analytics_daily.py) выбирает ровно одну ветвь: `begin_calculation` или `confirm_reuse`. Вторая ветвь остаётся `skipped` — это штатный пропуск, а не ошибка.
- `record_failure` в [DAG](airflow/dags/analytics_daily.py) имеет правило `TriggerRule.ONE_FAILED`. При успешном расчёте оно не срабатывает, поэтому в первом запуске задача `skipped`. При сбое обработчик записывает `failed` через [модуль публикации](airflow/dags/analytics_mart/publication.py) и сам намеренно завершается ошибкой, чтобы DAG не выглядел успешным.
- Повтор без новых CSV и изменённых параметров проходит через `confirm_reuse`: новые строки RAW не вставляются, dbt не запускается, событие `confirmed` подтверждает прежний `publication_id`, а `meta.mart_status` остаётся `ready`.
- `skipped` означает, что задача не выполнялась по ветвлению или правилу запуска. `failed` — задача выполнялась и завершилась ошибкой. `upstream_failed` — задача не запускалась, потому что упала одна из предыдущих. Найдите первую красную задачу со статусом `failed`, откройте её и вкладку **Логи / Logs**: это и есть причина; задачи `upstream_failed` ниже по графу лишь её следствие. Если DAG не появился или показал ошибку импорта, смотрите `docker compose logs --tail=100 airflow-dag-processor`.

## Если не получилось

<details>
<summary><b>Таблица проблем и решений</b></summary>

| Что произошло | Вероятная причина | Что сделать |
|---|---|---|
| Сообщение `Cannot connect to the Docker daemon` | Docker Desktop не запущен | Откройте Docker Desktop, дождитесь Engine running и повторите команду |
| Команда `docker` не найдена | Docker не установлен или терминал открыт до установки | Установите Docker Desktop и откройте новый терминал; проверьте `docker --version` |
| `no configuration file provided` или не находится `docker-compose.yml` | Терминал открыт не в папке проекта | Вернитесь к шагу 3 и проверьте, что в папке есть `docker-compose.yml`, `README.md` и `data` |
| Ошибка `port is already allocated` для 8080, 8123 или 8501 | Порт уже занят другим приложением | Закройте приложение, которое запускали сами и которое использует этот порт, либо обратитесь к владельцу стенда. Не завершайте незнакомые процессы и не удаляйте тома |
| Данных нет долго | Идёт первая сборка или расчёт | Проверьте `docker compose ps -a`; посмотрите `docker compose logs --tail=100 airflow-scheduler` и `docker compose logs --tail=100 dashboard`. Не удаляйте тома и не сбрасывайте базу |
| Не получается войти в Airflow | Неверные данные или изменённые настройки администратора | По умолчанию используйте `airflow` / `airflow`. Переменные `_AIRFLOW_WWW_USER_USERNAME` и `_AIRFLOW_WWW_USER_PASSWORD` применяются при первом создании администратора; их изменение после создания не гарантирует смену пароля в сохранённой базе. Не удаляйте тома и базу |

</details>

## Назначение

Репозиторий содержит аналитический стенд для обработки восьми исходных CSV-файлов о регистрациях, платежах, ставках и справочниках. Целевой контур: загрузка полных снимков в ClickHouse, хранение истории версий в `raw`, расчёт фактов и измерений в `core` через dbt, формирование шести витрин в `mart` и визуализация в Streamlit. Правила обработки данных, состав витрин и условия приёмки описаны в [ARCHITECTURE.md](ARCHITECTURE.md).

## Текущая готовность

Работает ежедневная загрузка восьми CSV через DAG `analytics_daily`. В ClickHouse есть восемь таблиц истории `raw.<источник>`, представления актуальных строк `raw.current_<источник>` и журнал `meta.load_log`. На исходном снимке проверены первичная загрузка 12 563 строк и повтор без вставок.

Airflow с `LocalExecutor` использует PostgreSQL для своих метаданных. Задачи запускаются в процессах scheduler и обращаются к Execution API. Только scheduler видит исходные CSV, каталог смонтирован для чтения. Установлены Cosmos и отдельное окружение dbt.

Слои STAGING, CORE и `mart` реализованы в dbt и проверены на основном ClickHouse: в базе `core` созданы десять представлений STAGING (восемь базовых `stg_*`, `stg_fx_rates_daily`, `stg_quality_issues`), девять таблиц CORE (пять измерений `dim_*`, три инкрементальных факта `fct_*` и `fct_player_activity`), а в базе `mart` — шесть витрин MergeTree. Полная ручная сборка `dbt build` проходит с результатом `PASS=188 WARN=0 ERROR=0`: это 25 моделей (10 view, 3 incremental, 12 table) и 163 проверки dbt (129 STAGING/CORE и 34 `mart`), а не 188 тестов. Astronomer Cosmos подключён к единственному DAG `analytics_daily`: scheduler сам создаёт первый плановый запуск, выполняет модели и проверки через `DbtTaskGroup`, сверяет публикацию и фиксирует её в `meta.mart_run_log` и представлении `meta.mart_status`. Повтор без изменений пропускает dbt и подтверждает прежнюю публикацию. Проверки: 66 Python-тестов — 58 базовых (12 RAW, 6 STAGING, 6 CORE, 8 `mart`, 7 оркестрации и 19 дашборда) и 8 новых тестов лёгкого healthcheck в `tests/test_healthcheck.py`. Streamlit-дашборд реализован отдельным сервисом `dashboard` (Streamlit 1.69.0, Plotly 7.2.0, clickhouse-connect 1.14.0) и читает шесть витрин и `meta.mart_status` под read-only пользователем. Интерфейс содержит разделы «Обзор», «Платежи», «Ставки», «Воронка» и «Удержание D7», сам переходит от ожидания первой публикации к данным и защищён от показа смеси публикаций.

### Проверка первого запуска на Docker

Замеры выполнены на macOS 26.7.3, Apple Silicon `arm64`, Docker Desktop 29.10.2, Docker Compose v5.8.1. Движок предоставил 10 CPU и 8 319 438 848 байт памяти (около 7,75 ГиБ). Целевой ориентир 4 виртуальных CPU и 4 ГиБ, а также Windows и Linux на этой машине не проверялись. Ресурсы снимались приблизительно: `docker stats --no-stream` для контейнеров проекта примерно каждые 1,5–2,5 с, память — сумма `MemUsage`, CPU — сумма процентов; это не лимиты cgroup.

Сравнивались исходная версия `ba8dcd3` и итоговая версия: по три чистых запуска подряд на одном движке, с уникальным именем проекта и пустыми томами, без `.env` и локальных переопределений. Все шесть прогонов завершились успешной первой публикацией без ручного вмешательства, повторов задач, рестартов контейнеров и OOM. Сборка использовала кэш слоёв образов (глобальный кэш не очищался), установка Docker в замеры не входила.

| Версия | Чистых запусков | Возврат `up`, с | API/health, с | Первая задача, с | Публикация, с | DAG, с | Пик суммы памяти | Пик суммы CPU |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| исходная `ba8dcd3` | 3/3 | 19,23–19,68 | 19,23–19,68 | 23,25–23,71 | 56,32–56,81 | 34,22–34,24 | 3112–3155 МиБ | 413–446 % |
| итоговая | 3/3 | 19,30–19,39 | 19,30–19,39 | 23,28–23,38 | 139,40–143,82 | 117,43–121,46 | 2733–2966 МиБ | 233–279 % |

Время указано от начала `docker compose up --build -d`. API/health — первый успешный ответ `/api/v2/monitor/health`, первая задача — фактический старт `prepare_schema` в PostgreSQL Airflow, публикация — первое состояние `meta.mart_status` с `ready` и `is_readable=1`. На этом 10-ядерном стенде последовательный режим новой версии ожидаемо медленнее исходного параллельного, но снижает одновременную нагрузку CPU и пиковую сумму памяти. В обоих режимах импорт DAG занял 3,11–3,24 с, `prepare_schema` — 1,45–1,46 с, ошибок `ReadTimeout`, HTTP 400, `UP_FOR_RESCHEDULE` и `BrokenPipeError` в логах не было. На каждом прогоне получены 33 успешные задачи и 2 пропущенные, 25 моделей и 163 успешные проверки dbt, 12 563 строки RAW, 1 009 строк витрин и контрольные метрики ниже. Наличие достаточной памяти движка на конкретном компьютере следует проверять командой `docker info`; при примерно 1,87 ГиБ на Windows стабильность не гарантируется.

На изолированном стенде итоговой версии дополнительно проверены: 66 Python-тестов (58 базовых и 8 healthcheck); повтор без изменений (`confirm_reuse`, 0 вставок RAW, прежний `publication_id`, событие `confirmed`); `docker compose stop` и `up -d` с сохранением томов и истории; отказ обязательного dbt-теста с принудительным пересчётом (DAG `failed`, `meta.mart_status` закрыт, дашборд не показывает частичные данные) и восстановление (0 новых строк RAW, новая публикация `ready`); демонстрация инкрементальной загрузки со вставками 12 321, 15, 14, 0 и 213. В браузере проверены автоматический переход экрана ожидания к данным, пять разделов, фильтр и сброс; через Streamlit AppTest — состояния `ready`, `failed` и восстановления без исключений. Проверка недоступности API на отдельном стенде показала переход scheduler и DAG processor в `unhealthy` после 15 неудачных проверок и восстановление после возврата API.

## Требования к окружению

- Docker Desktop с Docker Compose (на локальном стенде проверено: macOS, Apple Silicon `arm64`, Docker 29.10.2, Docker Compose v5.8.1). Docker Desktop должен быть запущен, а CLI `docker` доступен в `PATH` текущей оболочки; профиль оболочки проект не изменяет.
- Целевой ориентир для независимой проверки — 4 виртуальных CPU и 4 ГиБ памяти, доступных всему движку Docker, а не отдельному контейнеру. Доступные движку ресурсы можно посмотреть командой `docker info --format '{{.NCPU}} CPU, {{.MemTotal}} bytes'` (она работает в PowerShell и терминале macOS/Linux).
- На Windows Docker Desktop может использовать backend WSL 2 или Hyper-V; проверьте выделенную движку память в настройках Docker Desktop и доступный объём через `docker info`. Не меняйте `.wslconfig` автоматически. Если движку доступно около 1,87 ГиБ, стабильная работа не гарантируется; это само по себе не доказывает OOM. Фактические ресурсы и времена локальной проверки приведены в разделе «Текущая готовность».
- Образы имеют манифесты для `linux/arm64` и `linux/amd64`; эмуляция `amd64` на Apple Silicon не требуется.
- Свободные локальные порты `127.0.0.1:8080`, `127.0.0.1:8123` и `127.0.0.1:8501`.
- Ручное создание `.env` или подключение внешних баз не требуется. При необходимости локальные параметры можно переопределить через `.env` на основе `.env.example`; значения надёжности запуска заданы в `docker-compose.yml` и работают без `.env`.

## Технологический стек и версии

| Компонент | Зафиксированная версия | Назначение |
|---|---|---|
| PostgreSQL | `postgres:17.12-bookworm` | Метаданные Airflow, именованный том `/var/lib/postgresql/data` |
| ClickHouse | `clickhouse/clickhouse-server:26.8.72.6` | Слои `raw`, `core`, `mart`, `meta`, именованный том `/var/lib/clickhouse` |
| Airflow | `apache/airflow:3.4.1-python3.12` (образ `player-analytics/airflow:3.4.1-cosmos-1.16.1`) | Оркестрация: init, API server/UI, scheduler, DAG processor; Python 3.12.16 |
| Astronomer Cosmos | `1.16.1` | Интеграция dbt с Airflow, импорт `DbtTaskGroup` |
| dbt-core | `1.12.8` | SQL-трансформации, отдельное окружение `/opt/dbt-venv` |
| dbt-clickhouse | `1.10.4` | Адаптер ClickHouse для dbt |
| dbt-adapters | `1.24.6` | Совместимая зависимость dbt-core и dbt-clickhouse |
| clickhouse-connect | `1.14.0` | Клиент ClickHouse в основном Python Airflow, окружении dbt и дашборде |
| Streamlit | `1.69.0` | Веб-интерфейс дашборда, отдельный образ `player-analytics/dashboard:1.0.0` |
| Plotly | `7.2.0` | Интерактивные графики дашборда |

Cosmos установлен с официальным constraints-файлом Airflow 3.4.1 для Python 3.12; версия Airflow проверяется при сборке образа и не изменяется при установке зависимостей. `dbt` доступен как `/opt/dbt-venv/bin/dbt` и через ссылку `/usr/local/bin/dbt` в контейнерах scheduler и DAG processor. Образ дашборда строится на `python:3.12.16-slim-bookworm`, работает не от root (uid 10001) и содержит только Streamlit, Plotly и clickhouse-connect с закреплёнными версиями.

## Параметры Airflow и проверки состояния

В `docker-compose.yml` значения заданы строками в общем YAML-якоре `x-airflow-common-env`, поэтому доходят до всех сервисов Airflow, включая `airflow-scheduler` и `airflow-dag-processor`. Файл `.env` для этого не нужен.

| Переменная Airflow | Значение по умолчанию | Назначение |
|---|---:|---|
| `AIRFLOW__CORE__PARALLELISM` | `1` | Одна задача Airflow одновременно |
| `AIRFLOW__CORE__MAX_ACTIVE_TASKS_PER_DAG` | `1` | Одна активная задача внутри DAG |
| `AIRFLOW__WORKERS__EXECUTION_API_TIMEOUT` | `90` | Ожидание ответа Execution API задачей-исполнителем |
| `AIRFLOW__CORE__DAGBAG_IMPORT_TIMEOUT` | `150` | Импорт Python-файла DAG, секунд |
| `AIRFLOW__DAG_PROCESSOR__DAG_FILE_PROCESSOR_TIMEOUT` | `210` | Обработка файла DAG процессором, секунд |
| `AIRFLOW__DAG_PROCESSOR__MIN_FILE_PROCESS_INTERVAL` | `300` | Минимальный интервал повторного разбора DAG, секунд |
| `AIRFLOW__DAG_PROCESSOR__PARSING_PROCESSES` | `1` | Один процесс разбора DAG |

В `dbt/profiles.yml` сохранено `threads: 2`. Расписание `0 0 * * *`, `catchup=False`, `max_active_runs=1`, автоматическая активация и первый плановый запуск не менялись.

Проверки состояния `airflow-apiserver`, `airflow-scheduler` и `airflow-dag-processor` используют `/opt/airflow/healthcheck.py` из образа Airflow — короткий HTTP-запрос на стандартной библиотеке Python без импорта Airflow, Cosmos и dbt. Скрипт возвращает ненулевой код при HTTP-ошибке, сетевой ошибке, тайм-ауте, некорректном JSON, отсутствии или `null` нужного поля и любом статусе, кроме `healthy`; сообщение об ошибке называет проблемный компонент. На ответ `200` без статуса `healthy` проверка не проходит.

| Сервис | Адрес внутри сети Compose | Проверяемый ключ | Интервал / внешний тайм-аут / внутренний тайм-аут |
|---|---|---|---|
| `airflow-apiserver` | `http://localhost:8080/api/v2/monitor/health` | `metadatabase.status == "healthy"` | `10s` / `10s` / `5s` |
| `airflow-scheduler` | `http://airflow-apiserver:8080/api/v2/monitor/health` | `scheduler.status == "healthy"` | `30s` / `15s` / `10s` |
| `airflow-dag-processor` | `http://airflow-apiserver:8080/api/v2/monitor/health` | `dag_processor.status == "healthy"` | `30s` / `15s` / `10s` |

`start_period` (`30s` у API и `40s` у scheduler и DAG processor) и `retries: 15` сохранены. Проверка не требует `triggerer`: в этой конфигурации он не развёрнут, поэтому его возможный статус `unhealthy` в общем ответе API игнорируется. Агрегированный ответ API описывает один экземпляр каждого компонента и зависит от доступности API; если API недоступен дольше серии проверок, scheduler и DAG processor также становятся `unhealthy`. `airflow-dag-processor` может стартовать раньше API: в течение `start_period` неудачные проверки не переводят его в `unhealthy`, а после ответа API он становится `healthy`. Циклов `depends_on` нет, новый сервис не добавлен.

## Запуск и проверка RAW

Из корня проекта выполните первую команду. После готовности контейнеров проверьте DAG и дождитесь `success` в списке запусков.

```bash
docker compose up --build -d
docker compose ps -a
docker compose exec -T airflow-scheduler airflow dags list
docker compose exec -T airflow-scheduler airflow dags list-import-errors
docker compose exec -T airflow-scheduler airflow dags list-runs analytics_daily -o json
```

Название проекта Compose — `player-analytics`. Сборка при первом старте занимает несколько минут. `airflow-init` применяет миграции и создаёт локального администратора; `clickhouse-dashboard-init` идемпотентно готовит read-only пользователя дашборда. Ожидаются код выхода `0` у `airflow-init` и `clickhouse-dashboard-init` и `healthy` у PostgreSQL, ClickHouse, API server, scheduler, DAG processor и dashboard. Сервис `dashboard` слушает `0.0.0.0:8501` внутри сети Compose, публикует порт только на `127.0.0.1:8501` и проверяет себя через `/_stcore/health`.

Обновление ранее установленного стенда: остановите предыдущий стенд из папки прежней версии командой `docker compose stop` (не `down -v`), сохраните тома и выполните чистый запуск из актуальной версии. Проект Compose `player-analytics` создаёт отдельные тома, а Airflow обнаружит DAG `analytics_daily`; автоматический перенос истории прежних запусков и публикаций не выполняется.

Airflow автоматически обнаруживает определения DAG в каталоге `airflow/dags`: новый или изменённый файл DAG может быть подхвачен в течение интервала сканирования каталога (по умолчанию до пяти минут). При первом запуске стенда Airflow автоматически обрабатывает доступную историю: scheduler создаёт последнюю плановую обработку без ожидания следующей полуночи. Затем DAG `analytics_daily` запускается ежедневно в 00:00 по Москве. Изменения в `./data/` обрабатываются при очередном плановом или ручном запуске; замена файла сама по себе не запускает DAG. Каждый из восьми CSV представляет полный снимок своего источника. Для внепланового обновления дождитесь завершения записи файлов и запустите DAG командой из следующего абзаца. Загрузка охватывает весь снимок за один проход; затем тот же запуск через Cosmos строит STAGING, CORE и шесть витрин, выполняет проверки и публикует результат в `meta.mart_status` (`state = 'ready'`, `is_readable = 1`). Пока первая публикация не готова, дашборд показывает «Готовим первую загрузку»; после публикации автоматически открывается обзор. Перезапуск контейнеров с сохранённой историей Airflow сам по себе не создаёт новый запуск за уже обработанную дату и не теряет публикацию.

Для внепланового обновления после изменения CSV или ручного повтора выполните команду из корня проекта и снова проверьте список запусков. Состояние `queued` означает постановку в очередь.

```bash
docker compose exec -T airflow-scheduler airflow dags trigger analytics_daily
docker compose exec -T airflow-scheduler airflow dags list-runs analytics_daily -o json
```

В [Airflow UI](http://localhost:8080) откройте `analytics_daily`, выберите запуск, затем задачу и вкладку Logs. Файлы доступны в scheduler по шаблону `/opt/airflow/logs/dag_id=analytics_daily/run_id=<run_id>/task_id=<task_id>/attempt=<номер>.log`. В журнале задачи `load_raw` видны версия и вставки, в `verify_raw` — число актуальных строк по источникам.

### Сверка в ClickHouse

Блок выполняется целиком из корня проекта. В первом запросе пустой `source` означает итог попытки. Для детализации по файлам выберите строки с непустым `source`.

```bash
docker compose exec -T clickhouse bash -lc 'clickhouse-client --host 127.0.0.1 --user "$CLICKHOUSE_USER" --password "$CLICKHOUSE_PASSWORD" --multiquery' <<'SQL'
SELECT run_id, batch_version, batch_id, attempt_id, status, read_rows, new_rows, changed_rows, unchanged_rows, inserted_rows, new_keys, changed_keys
FROM meta.load_log WHERE source = '' ORDER BY event_time;
SELECT sum(total_rows) AS physical_rows, sumIf(total_rows, name IN ('deposits','withdrawals','bets')) AS events
FROM system.tables WHERE database = 'raw' AND engine = 'MergeTree';
SELECT
    (SELECT countIf(registration_date = '') FROM raw.current_registrations) AS missing_dates,
    (SELECT countIf(toDecimal64(amount_cur, 2) < 0) FROM raw.current_deposits) AS negative_deposits,
    (SELECT countIf(payment_provider_id = '') FROM raw.current_withdrawals) AS missing_providers,
    (SELECT countIf(toDecimal64(bet_amount_cur, 2) = 0) FROM raw.current_bets) AS zero_bets;
SELECT count(), uniqExact(currency_date, currency) FROM raw.current_currency_rates;
SELECT currency_date, currency, arraySort(groupArray(cur_to_usd_rate)) AS rates
FROM raw.current_currency_rates GROUP BY currency_date, currency HAVING count() > 1 ORDER BY currency_date, currency;
SQL
```

На исходных файлах с пустого RAW ожидаются `raw_ready` с 12 563 вставками и 12 557 новыми ключами, затем `checked` с 0 вставок для того же пакета. В истории остаются 12 563 строки, из них 10 075 событий. Четыре счётчика аномалий равны 3, 12, 15 и 5. Среди 1 418 строк курсов есть 1 412 пар даты и валюты, шесть пар содержат по два разных курса.

### Повторы и ошибки

- Каждый файл должен содержать полный снимок своего источника с исходным заголовком. Подмена файлом только за последний день приведёт к ошибке исчезновения ранее загруженных ключей. Исправьте причину в поставке и повторите запуск. Последнее готовое состояние останется доступным.
- После прерывания повторите запуск на том же комплекте. Загрузчик проверит фактически записанные строки и дозапишет недостающие. Если байты снимка изменились, предыдущий неполный пакет получает `abandoned`. Для чтения актуальных данных используйте `raw.current_*`. История включает и неподтверждённые строки.
- Для основных схем предусмотрен один писатель. Запускайте загрузку через DAG. Правила сравнения, состояния журнала и ограничения описаны в [архитектуре](ARCHITECTURE.md).

### STAGING в dbt

Проект находится в `dbt/` (имя проекта и профиля — `player_analytics`) и использует dbt-core 1.12.8 с адаптером dbt-clickhouse 1.10.4. Исходный код проекта смонтирован в `/opt/airflow/dbt` только для чтения; артефакты компиляции, `target`, логи и кеш направляются в `/tmp/analytics-dbt` внутри контейнера. Параметры подключения берутся из переменных окружения Compose: `CLICKHOUSE_HOST`, `CLICKHOUSE_HTTP_PORT`, `CLICKHOUSE_USER`, `CLICKHOUSE_PASSWORD`. Базы переопределяются переменными `DBT_RAW_DATABASE` (по умолчанию `raw`) и `DBT_TARGET_SCHEMA` (по умолчанию `core`); в ClickHouse схема dbt соответствует имени базы, поэтому рабочие представления создаются в `core`, а изолированные тесты используют базы `test_*`. При запуске полного стенда оставьте `DBT_RAW_DATABASE=raw` и `DBT_TARGET_SCHEMA=core`: `clickhouse-dashboard-init` и приложение дашборда используют фиксированные базы `raw`, `core`, `mart` и `meta`, а не значения `DBT_*`. Изменённые значения `DBT_*` применяйте только для отдельных изолированных запусков dbt; настройка схемы dbt не переключает источники данных дашборда.

Запуск из корня проекта:

```bash
docker compose exec -T airflow-scheduler dbt debug --project-dir /opt/airflow/dbt
docker compose exec -T airflow-scheduler dbt parse --project-dir /opt/airflow/dbt
docker compose exec -T airflow-scheduler dbt build --project-dir /opt/airflow/dbt
```

Полная команда `dbt build` создаёт десять представлений STAGING, девять таблиц CORE, шесть витрин `mart` и выполняет 163 проверки. Ниже описана часть STAGING; CORE и витрины описаны в следующих разделах. Таблица STAGING-моделей на исходном снимке:

| Модель в `core` | Назначение | Строк на исходном снимке |
|---|---|---:|
| `stg_registrations` | Типизированные регистрации; признак допуска в когорты и причина исключения | 1 000 |
| `stg_deposits` | Типизированные депозиты; признак успешного депозита и причина исключения | 2 737 |
| `stg_withdrawals` | Типизированные выводы; признак допустимого вывода и причина исключения | 1 321 |
| `stg_bets` | Типизированные ставки; отдельные признаки игровой активности и допуска в метрики ставок | 6 017 |
| `stg_currency_rates` | Все исходные варианты курсов с типизацией и причиной недопустимости значения | 1 418 |
| `stg_games` | Справочник игр | 50 |
| `stg_games_providers` | Справочник игровых провайдеров | 10 |
| `stg_payment_providers` | Справочник платёжных провайдеров | 10 |
| `stg_fx_rates_daily` | Плотный календарь курсов по дате и валюте с причиной замены | 1 460 |
| `stg_quality_issues` | Диагностика аномалий и ошибок преобразования | 41 |

Базовые модели читают только `source('raw', 'current_*')`, не историю RAW и не CSV, сохраняют каждую строку и проносят служебные поля `batch_version`, `batch_id`, `row_hash`, `loaded_at`. Даты приводятся к `Nullable(Date)` со строгой проверкой формата и календарной допустимости; идентификаторы — к `Nullable(UInt32)`; денежные суммы — к `Nullable(Decimal(18, 2))`, курсы — к `Nullable(Decimal(18, 4))`; валюта нормализуется в `currency_code` в верхнем регистре; страна сохраняется без маппинга (включая `UK`). Краевые пробелы удаляются, пустое значение отличается от некорректного в кодах причин.

Смысловые признаки и причины:

| Ситуация | Поле и значение | Контроль на исходном снимке |
|---|---|---:|
| Дата регистрации отсутствует | `is_cohort_eligible = 0`, `cohort_exclusion_reason = 'missing_registration_date'` | 3 из 1 000 |
| Депозит неположительный | `is_successful_deposit = 0`, `deposit_exclusion_reason = 'non_positive_deposit'` | 12 из 2 737; успешных 2 725 |
| Платёжный провайдер отсутствует | `payment_provider_id IS NULL`, `is_payment_provider_unknown = 1`; операция остаётся допустимой | 15 выводов, 0 депозитов |
| Нулевая ставка | `is_game_activity = 1`, `is_bet_metric_eligible = 0`, `bet_metric_exclusion_reason = 'zero_bet'` | 5 нулевых, 6 012 допустимых для метрик |
| Нулевой выигрыш | `win_amount_validation_reason IS NULL` | не считается ошибкой |
| Конфликт курсов | `rate_exclusion_reason IS NULL` у обоих вариантов, конфликт фиксируется в `stg_quality_issues` и календаре | 6 пар |

Аномалии в `stg_quality_issues`:

| Источник | `reason_code` | Уровень | Действие | Строк |
|---|---|---|---|---:|
| `registrations` | `missing_registration_date` | warning | `exclude_from_cohorts` | 3 |
| `deposits` | `non_positive_deposit` | warning | `exclude_from_payment_metrics_and_activity` | 12 |
| `withdrawals` | `missing_payment_provider` | warning | `map_to_unknown` | 15 |
| `bets` | `zero_bet` | warning | `exclude_from_bet_amount_metrics_keep_activity` | 5 |
| `currency_rates` | `conflicting_currency_rate` | warning | `calendar_fallback` | 6 |

Важно не складывать показатели с пересечением: 41 строка `stg_quality_issues` уже включает 6 пар `conflicting_currency_rate`. В календаре эти же 6 пар дают статус `fallback_conflict`, а ещё 36 дат с пропуском дают `fallback_missing`. Итого замен курса 42 (36 + 6), но 6 конфликтных пар уже учтены в 41 замечании; 41 + 6 = 47 не является числом независимых аномалий.

Календарь `stg_fx_rates_daily` имеет ключ `(currency_date, currency_code)` и поля `rate_to_usd`, `source_rate_date`, `rate_age_days`, `is_fallback`, `status`, `source_rows`, `valid_positive_values`. Статусы: `usd` (курс 1.0000; для USD `source_rate_date` равна дате календаря как семантика фиксированного курса), `exact`, `fallback_missing`, `fallback_conflict`, `unresolved`. Для конфликта или пропуска берётся только последний однозначный исходный курс той же валюты за предыдущие 1–3 календарных дня; цепочка восстановленных значений не используется. Для `unresolved` курс, дата источника и возраст равны `NULL`. На исходном снимке: `usd` — 365, `exact` — 1 053, `fallback_missing` — 36, `fallback_conflict` — 6, `unresolved` — 0, всего 1 460. Например, EUR 16.02.2025 получает 1.0819 от 15.02.2025 (возраст 1), RUB 19.04.2025 — 0.0123 от 16.04.2025 (возраст 3).

Постоянные dbt-тесты проверяют паритет количества и ключей с `raw.current_*`, типы колонок, роли и связи, согласованность признаков и причин, уникальность и инварианты календаря, полноту покрытия допустимых денежных операций и отсутствие потерь/размножения строк при соединении. Тесты не требуют фиксированных дат, количества строк или ID. Блокирующий тест `test_fx_event_coverage` падает, если положительная денежная операция не получила допустимый курс.

Примеры проверочных запросов:

```bash
docker compose exec -T clickhouse bash -lc 'clickhouse-client --host 127.0.0.1 --user "$CLICKHOUSE_USER" --password "$CLICKHOUSE_PASSWORD" --multiquery' <<'SQL'
SELECT table, name, type
FROM system.columns
WHERE database = 'core'
  AND ((table = 'stg_deposits' AND name = 'amount_cur')
    OR (table = 'stg_currency_rates' AND name = 'cur_to_usd_rate')
    OR (table = 'stg_fx_rates_daily' AND name = 'currency_date'))
ORDER BY table, name;

SELECT currency_date, currency_code, status, toString(rate_to_usd) AS rate_to_usd,
       source_rate_date, rate_age_days, is_fallback, source_rows, valid_positive_values
FROM core.stg_fx_rates_daily
WHERE currency_code = 'EUR' AND currency_date IN ('2025-02-15', '2025-02-16')
ORDER BY currency_date;

SELECT (SELECT count() FROM core.stg_deposits) AS deposits,
       (SELECT count() FROM core.stg_withdrawals) AS withdrawals,
       (SELECT count() FROM core.stg_bets) AS bets,
       (SELECT count() FROM core.stg_deposits)
         + (SELECT count() FROM core.stg_withdrawals)
         + (SELECT count() FROM core.stg_bets) AS events;
SQL
```

Суммы в USD до округления, проверенные по STAGING и календарю: положительные депозиты — 209073.026752, выводы — 126844.936005, положительные ставки — 32939.030922.

### CORE в dbt: измерения, факты и дневная активность

Модели CORE находятся в `dbt/models/core/`, читают только STAGING через `ref()` и материализуются таблицами `MergeTree` в `core`. Измерения пересобираются как небольшие таблицы текущего состояния; три факта операций обновляются инкрементально; дневная активность пересобирается из уже обновлённых фактов.

Измерения:

| Модель | Гранулярность и ключ | Строк | Сортировка `MergeTree` |
|---|---|---:|---|
| `dim_players` | Один `player_id`; дата, тип, страна, допуск в когорты и причина; игроки без даты сохранены | 1 000 | `ifNull(player_id, 0)` |
| `dim_game_providers` | Один игровой провайдер | 10 | `ifNull(provider_id, 0)` |
| `dim_games` | Одна игра и ссылка `provider_id` | 50 | `ifNull(game_id, 0)` |
| `dim_payment_providers` | 10 исходных провайдеров и одна запись `Unknown`; ключ `payment_provider_key Int64` | 11 | `payment_provider_key` |
| `dim_currency_rates` | Одна пара `(currency_date, currency_code)` с курсом, статусом, датой источника, возрастом и `is_fallback` | 1 460 | `(currency_date, currency_code)` |

Для `dim_payment_providers`: исходные провайдеры имеют положительный `payment_provider_key` и исходный `payment_provider_id`; техническая запись `Unknown` имеет `payment_provider_key = -1`, `payment_provider_id = NULL`, `provider_name = 'Unknown'`, `is_unknown = 1`. Коллизия с реальными ID исключена. В фактах сохраняется исходный nullable `payment_provider_id` и складской `payment_provider_key`:
- отсутствие провайдера в источнике даёт `payment_provider_id = NULL`, `is_payment_provider_unknown = 1` и `payment_provider_key = -1` (Unknown);
- непустое некорректное значение даёт `payment_provider_id = NULL`, `is_payment_provider_unknown = 0`, `payment_provider_key = NULL` и причину исключения `invalid_payment_provider_id`;
- непустой числовой ID, отсутствующий в справочнике, не подменяется Unknown: он сохраняется положительным `payment_provider_key` и диагностируется отдельным тестом `test_core_fact_provider_keys` как `unknown_nonzero_provider_reference`.

Факты операций:

| Модель | Уникальный ключ | Всего строк / для денежных метрик | Сортировка `MergeTree` |
|---|---|---:|---|
| `fct_deposits` | `id` | 2 737 / 2 725 | `(ifNull(event_date, toDate('1970-01-01')), ifNull(player_id, 0), ifNull(id, 0))` |
| `fct_withdrawals` | `id` | 1 321 / 1 321 | то же |
| `fct_bets` | `id` | 6 017 / 6 012 | то же |

Общие поля фактов: `id`, `player_id`, `event_date`, `currency_code`, исходная сумма (у ставок `bet_amount_cur` и `win_amount_cur`), `rate_to_usd`, `source_rate_date`, `rate_status`, `rate_age_days`, сумма в USD (`amount_usd` или `bet_amount_usd`/`win_amount_usd` типа `Decimal(38, 6)`), признаки допуска и причины исключения, а также `batch_version`, `batch_id`, `row_hash` операции. В платёжных фактах дополнительно есть `payment_provider_id`, `payment_provider_key`, `is_payment_provider_unknown`; в ставках — `game_id`. Версия события (`batch_version`) и происхождение курса (`source_rate_date`, `rate_status`, `rate_age_days`) хранятся раздельно.

Особенности типов и сортировки:
- исходные идентификаторы и даты STAGING остаются `Nullable`; отсутствующая дата бизнес-события не заменяется фиктивной датой в данных;
- в ClickHouse `ORDER BY` таблицы `MergeTree` не принимает nullable-колонки без изменения настройки сервера `allow_nullable_key`, поэтому в ключе сортировки используются только безопасные выражения `ifNull(...)`; сами бизнес-колонки не подменяются;
- суммы в исходной валюте — `Decimal(18, 2)`, курсы — `Decimal(18, 4)`; перед умножением оба операнда расширяются до `Nullable(Decimal(38, 2))` и `Nullable(Decimal(38, 4))`, результат сохраняется как `Nullable(Decimal(38, 6))` без перехода через Float и без поперационного округления до центов. При отсутствии курса USD-сумма остаётся `NULL`, а не 0 или 1.

Инкрементальное обновление фактов:
- `fct_deposits`, `fct_withdrawals`, `fct_bets` настроены как `incremental` с `unique_key = 'id'`, `incremental_strategy = 'legacy'`, `on_schema_change = 'fail'`, `engine = 'MergeTree()'`; в профиле явно отключён `use_lw_deletes` (false). Первый запуск загружает все актуальные операции.
- На последующих запусках модель строит кандидатов из STAGING и `dim_currency_rates`, затем сравнивает каждую материализованную колонку с `{{ this }}` по ID через null-безопасное сравнение `<=>`. В обновление попадают только новые ID и строки, у которых изменилось хотя бы одно поле: дата или сумма события, курс, дата источника курса, статус, возраст курса, USD-сумма, признаки/причины, ключ провайдера или служебные поля пакета.
- Благодаря этому изменение только курса пересчитывает все зависящие от него операции без изменения CSV операций; исправление положительного депозита на отрицательный заменяет строку с тем же ID, сохраняет её в факте и исключает из успешных метрик и активности; возврат значения снова заменяет строку.
- Адаптер `legacy` создаёт временную таблицу с кандидатами (`...__dbt_new_data`), копирует в промежуточную таблицу неизменённые строки старых фактов, добавляет кандидатов и меняет таблицы местами. Поэтому при повторе без изменений логическая дельта равна нулю (кандидатов 0, вставок в `__dbt_new_data` 0), но физически адаптер всё равно копирует неизменённые строки (2 737 / 1 321 / 6 017). Это осознанная стоимость стратегии `legacy` для небольшого объёма; при росте объёма нужно измерять затраты и переходить к партициям/CDC.

Дневная активность `fct_player_activity`:
- одна строка на `(player_id, activity_date)`, ключ сортировки `(player_id, activity_date)`;
- источники — успешные депозиты (`is_successful_deposit = 1`), допустимые выводы (`is_valid_withdrawal = 1`) и все допустимые игровые события (`is_game_activity = 1`, включая нулевые ставки); отрицательные депозиты и исключённые ставки не входят; наличие предыдущего депозита или попадание в когорту не требуется;
- поля: `deposit_events`, `withdrawal_events`, `bet_events`, `has_deposit`, `has_withdrawal`, `has_bet`; строки с отсутствующей датой или игроком не создают активность, пустых дней нет.

Контрольные значения CORE на исходном снимке:

| Проверка | Значение |
|---|---:|
| Строк в трёх фактах до фильтров | 10 075 |
| Сумма успешных депозитов, USD | 209073.026752 |
| Сумма допустимых выводов, USD | 126844.936005 |
| Выводы Unknown: количество и USD | 15 и 1224.916517 |
| Сумма положительных ставок, USD | 32939.030922 |
| Сумма выигрышей по всем 6 017 игровым событиям, USD | 27910.763853 |
| События активности до агрегации / уникальные пары / активные игроки | 10 063 / 6 608 / 425 |
| Пары игрок-день с депозитами / выводами / ставками | 2 725 / 1 321 / 3 814 |

Строка игрока 188 за 19.06.2025 сохранена в активности: в этот день у него одна нулевая ставка 3341 (`bet_events = 1`, `has_bet = 1`, остальные счётчики 0). Постоянные dbt-тесты CORE проверяют уникальность и обязательные ключи, типы и наличие девяти таблиц, паритет ID с STAGING, связи с измерениями, единственность Unknown и раздельную диагностику некорректных ссылок, соответствие курса и даты источника, точное равенство USD-сумм формуле Decimal, полноту покрытия допустимых денежных операций, отсутствие потерь/размножения строк при соединении, а также равенство дневных счётчиков активности потокам и отсутствие пустых дней. Проверки не привязаны к датам, количествам или ID исходного снимка.

Короткие SQL-запросы для проверки CORE:

```bash
docker compose exec -T clickhouse bash -lc 'clickhouse-client --host 127.0.0.1 --user "$CLICKHOUSE_USER" --password "$CLICKHOUSE_PASSWORD" --multiquery' <<'SQL'
-- Депозит 2699: одна строка, исходная сумма и USD по курсу
SELECT id, toString(event_date) AS event_date, toString(amount_cur) AS amount_cur,
       toString(rate_to_usd) AS rate_to_usd, toString(source_rate_date) AS source_rate_date,
       toString(amount_usd) AS amount_usd, is_successful_deposit
FROM core.fct_deposits WHERE id = 2699;

-- Unknown: техническая запись измерения и выводы без провайдера
SELECT
    (SELECT count() FROM core.fct_withdrawals WHERE payment_provider_key = -1) AS unknown_withdrawals,
    (SELECT toString(sum(amount_usd)) FROM core.fct_withdrawals WHERE payment_provider_key = -1) AS unknown_usd,
    (SELECT count() FROM core.dim_payment_providers WHERE is_unknown = 1 AND payment_provider_key = -1) AS unknown_dim_rows;

-- Дневная активность игрока 188 за 19.06.2025
SELECT player_id, toString(activity_date) AS activity_date, deposit_events, withdrawal_events,
       bet_events, has_deposit, has_withdrawal, has_bet
FROM core.fct_player_activity WHERE player_id = 188 AND activity_date = '2025-06-19';
SQL
```

### Витрины `mart` в dbt

Модели расположены в `dbt/models/marts/`, описаны в `dbt/models/marts/schema.yml` и читают только измерения и факты CORE через `ref()`. Рабочая схема — `core`, а модели с `+schema: mart` создаются в базе `mart`. Макрос `generate_schema_name` в `dbt/macros/schema_helpers.sql` выводит имя схемы так: для `DBT_TARGET_SCHEMA=core` — ровно `mart`; для `test_*` и `demo_*` — изолированную `<prefix>_mart` (суффикс `_core` заменяется на `_mart`, иначе `_mart` добавляется); для произвольной схемы без `test_`/`demo_` префикса сборка останавливается ошибкой компиляции. Поэтому `core_mart` не появляется, а полный `dbt build` в изолированной базе не затрагивает рабочие схемы. Служебные схемы dbt-тестов (`dbt_test__audit`) остаются в целевой схеме профиля.

Все шесть витрин материализованы как `table` с движком `MergeTree()` и полностью пересобираются при каждом запуске. Небольшой объём позволяет пересчитывать исторические месяцы, старые когорты и D7 при сдвиге `data_through`; инкрементальность оставлена только у трёх фактов CORE. Ключи сортировки: у месячных витрин — `(month, страна или провайдер)` с безопасными `ifNull(...)`, у когортных — `registration_date`. Это ускоряет фильтрацию по времени и разрезу; уникальность ключей проверяют тесты.

| Витрина | Ключ строки | Поля и типы |
|---|---|---|
| `mart_payments_by_country` | `month`, `country_code` | `deposit_count UInt64`, `deposit_sum_usd Decimal(38,6)`, `withdrawal_count UInt64`, `withdrawal_sum_usd Decimal(38,6)` |
| `mart_payments_by_provider` | `month`, `payment_provider_key` | `payment_provider_name`, те же четыре метрики |
| `mart_bets_by_country` | `month`, `country_code` | `bet_count UInt64`, `bet_sum_usd Decimal(38,6)`, `bet_avg_usd Decimal(38,18)`, `bet_median_usd Decimal(38,7)` |
| `mart_bets_by_provider` | `month`, `game_provider_id` | `game_provider_name`, те же четыре метрики |
| `mart_conversion_daily` | `registration_date` | `registrations`, `depositors`, `depositors_with_bet` (`UInt64`), `cr_reg_to_dep`, `cr_dep_to_bet` (`Nullable(Decimal(38,18))`) |
| `mart_retention_daily` | `registration_date` | `registrations UInt64`, `data_through Nullable(Date)`, `is_mature_d7 UInt8`, `retained_d7 Nullable(UInt64)`, `retention_d7 Nullable(Decimal(38,18))` |

Платежи:
- Используются только `is_successful_deposit = 1` и `is_valid_withdrawal = 1`. Депозиты и выводы объединяются через `UNION ALL` со своей датой события и агрегируются условно; месяц — первое число месяца события. Группы только с одним видом операций сохраняются с нулями во втором виде. На исходном снимке поэтому остаются 11 односторонних групп: 4 только с депозитами и 7 только с выводами.
- Платёжный провайдер берётся из `dim_payment_providers`; отсутствие провайдера даёт `payment_provider_key = -1` и имя `Unknown`. Суммы и количества в обоих разрезах и в фактах совпадают по каждому месяцу.
- Суммы хранятся в `Decimal(38,6)` без поперационного округления до центов; отображение процентов и округление до двух знаков относятся к будущему интерфейсу.

Ставки:
- Используются `is_bet_metric_eligible = 1` и `bet_amount_usd`; игровой провайдер определяется через `dim_games` и `dim_game_providers`. Ставки без депозита входят в метрику; нулевые ставки в неё не входят, но остаются в активности.
- Группируются отдельные ставки. Средняя равна `sum / count` в `Decimal(38,18)`. Медиана вычисляется из `arraySort(groupArray(bet_amount_usd))`: при нечётном числе берётся центральный элемент, при чётном — полусумма двух центральных; результат хранится в `Decimal(38,7)`. Макрос `exact_median_decimal` не теряет седьмой дробный знак; синтетический тест проверяет две различные центральные ставки и значение `0.0126075`.
- Точная медиана собирает значения группы в памяти; на текущем объёме это приемлемо, при росте объёма нужно оценивать расход памяти и времени. Общую медиану нельзя получить усреднением медиан подгрупп: для другого разреза или общего итога её пересчитывают по исходным ставкам либо ограничивают визуализацию исходным разрезом.

Воронка:
- Одна строка на день регистрации. `is_cohort_eligible = 1`; первый успешный депозит ищется в дату регистрации или позже. Игрок засчитывается на третьем шаге, если последняя допустимая ставка (включая нулевую с `is_game_activity = 1`) не раньше первого депозита; ставка до депозита не мешает более поздней. Игрок без депозита на третий шаг не попадает; временного окна нет.
- `cr_reg_to_dep = depositors / registrations`; `cr_dep_to_bet = depositors_with_bet / depositors`. При нулевом знаменателе возвращается `NULL`, при нулевом числителе и положительном знаменателе — `0`. Для нескольких когорт в общем итоге суммируются числители и знаменатели, а не усредняются дневные доли.

Удержание D7:
- День регистрации — D0; возврат — любая строка `fct_player_activity` (депозит, вывод или допустимая ставка, включая нулевую) ровно в `registration_date + 7`. Депозит для удержания не обязателен; D6 и D8 не заменяют D7; одна запись на игрока. Знаменатель — все допустимые регистрации когорты.
- Необязательный dbt-параметр `data_through` задаёт включительную границу полноты и принимает только корректную календарную дату ISO `YYYY-MM-DD`; некорректное значение останавливает компиляцию. Без параметра берётся минимум из трёх максимальных корректно распознанных дат `event_date` фактов `fct_deposits`, `fct_withdrawals`, `fct_bets` до бизнес-фильтров. Если в любом потоке нет дат, граница равна `NULL` и все когорты незрелые. Системная дата и календарь курсов не используются; на исходном снимке оценка равна 2025-12-29.
- При `registration_date + 7 > data_through` возвращаются `is_mature_d7 = 0`, `retained_d7 = NULL`, `retention_d7 = NULL`. Для зрелой когорты без возвратов — `is_mature_d7 = 1`, `retained_d7 = 0`, `retention_d7 = 0`. При общем агрегировании в знаменатель входят только зрелые когорты.
- Параметр не обрезает платежи, ставки и воронку; он влияет только на зрелость и D7. Продвижение `data_through` меняет D7 даже без новых операций. Для исторического снимка воронки ограничивайте сами тестовые источники датой снимка.

Пример сборки с явной границей и возврат к штатному параметру:

```bash
docker compose exec -T airflow-scheduler dbt build --project-dir /opt/airflow/dbt --vars '{"data_through":"2025-12-06"}'
docker compose exec -T airflow-scheduler dbt build --project-dir /opt/airflow/dbt
```

Контрольные значения витрин на полном исходном снимке:

| Витрина | Строк | Контроль |
|---|---:|---|
| `mart_payments_by_country` | 72 | 2 725 успешных депозитов на 209073.026752 USD, 1 321 вывод на 126844.936005 USD |
| `mart_payments_by_provider` | 127 | те же итоги; 4 группы только с депозитами и 7 только с выводами; у `Unknown` 15 выводов на 1224.916517 USD |
| `mart_bets_by_country` | 72 | 6 012 ставок на 32939.030922 USD |
| `mart_bets_by_provider` | 120 | те же 6 012 ставок и 32939.030922 USD |
| `mart_conversion_daily` | 309 | 997 регистраций, 399 депозиторов, 359 депозиторов со ставкой; у 74 когорт вторая конверсия `NULL` |
| `mart_retention_daily` | 309 | 309 зрелых когорт, 181 вернувшийся игрок из 997, у 168 когорт возвратов не было |

Дополнительные контрольные примеры: Германия за январь 2025 года — 6 ставок на 27.962243 USD, средняя 4.660373833333, точная медиана 4.7482375 (две центральные ставки 4.394435 и 5.102040), а также 14 депозитов на 984.407710 USD и 1 вывод на 22.357632 USD; платёжный провайдер 2 за январь — 27 депозитов на 1294.404943 USD и 0 выводов; `Unknown` за февраль — 3 вывода на 171.431802 USD; когорта 01.01.2025 — 2 регистрации, 0 депозиторов, первая конверсия 0, вторая `NULL`, зрелое D7 равно 0; когорта 23.04.2025 — 3 возврата из 4, D7 равен 0.75. При `data_through=2025-12-06` зрелых когорт 308, у 30.11.2025 числитель и D7 равны `NULL`; при `2025-12-07` зрелых когорт 309 и у последней появляются нули.

Постоянные dbt-проверки `mart` включают общие тесты `not_null`, `unique`, `accepted_values` и четыре сингулярных теста: `test_mart_catalog_and_types` (наличие ровно шести таблиц, движок и типы колонок), `test_mart_payments_reconciliation` (уникальность ключей, отсутствие пропущенных и лишних групп, точные количества и суммы, равенство итогов фактам, странам и провайдерам по месяцам), `test_mart_bets_invariants` (уникальность, полнота, средняя через сумму и количество, точная медиана, границы между минимумом и максимумом) и `test_mart_cohort_invariants` (покрытие дат, порядок численностей, доли, `NULL` при нулевом знаменателе, зрелость, единая граница `data_through`, независимый расчёт D7). Регулярные тесты не содержат конкретных дат, ID и чисел исходного набора.

### Оркестрация Cosmos и публикация в META

[Единственный DAG](airflow/dags/analytics_daily.py) `analytics_daily` сохранён с расписанием `0 0 * * *`, часовым поясом `Europe/Moscow`, `catchup=False`, `max_active_runs=1` и `is_paused_upon_creation=False`. При чистом запуске `docker compose up --build -d` scheduler сам создаёт плановый запуск без ожидания полуночи, ручного включения DAG или ручного запуска dbt. Граф задач:

| Задача | Назначение |
|---|---|
| `prepare_schema` | Идемпотентно создаёт и проверяет объекты RAW/META, включая `meta.mart_run_log` и `meta.mart_status` |
| `load_raw` | Загружает дельту или подтверждает неизменный снимок существующим загрузчиком |
| `verify_raw` | Проверяет версию RAW и возвращает точную пару `batch_version`, `batch_id` |
| `resolve_params` | Проверяет параметры запуска `data_through` и `force_recalculate` |
| `decide_publication` | Ветвит на `begin_calculation` или `confirm_reuse` только по подтверждённым условиям |
| `begin_calculation` | До первого запуска dbt записывает событие `updating` и закрывает чтение витрин |
| `dbt` | `DbtTaskGroup`: 25 задач моделей (`dbt.<model>_run`) с зависимостями dbt и одна задача `dbt.dbt_test` |
| `validate_and_publish` | Повторно проверяет неизменность пары RAW, артефакты моделей/проверок и каталог `mart`, затем пишет `ready` |
| `confirm_reuse` | Подтверждает ранее готовую публикацию событием `confirmed` без нового расчёта |
| `record_failure` | При ошибке расчёта или проверок записывает `failed` и сам завершает DAG с ошибкой |

Cosmos работает в `ExecutionMode.LOCAL` через существующее окружение `/opt/dbt-venv/bin/dbt` и профиль `/opt/airflow/dbt/profiles.yml`. Проект `/opt/airflow/dbt` остаётся смонтированным только для чтения. Граф моделей строится через `dbt ls` по фактическим `ref()` при импорте DAG; это не требует заранее подготовленного `target/` или manifest и не запускает модели. Выбран `TestBehavior.AFTER_ALL`: одна задача `dbt.dbt_test` выполняет все 163 активные проверки после успешной сборки всех моделей, поэтому проверяется согласованное состояние зависимостей. Непосредственно перед публикацией `validate_and_publish` разбирает `manifest.json` и `run_results.json` конкретного запуска и убеждается, что выполнены все 25 активных моделей и все 163 активные проверки (включая сингулярные) и что у всех статус успеха; расхождение набора или провал любой проверки блокируют публикацию. Для задач и повторов используются раздельные каталоги артефактов и логов `/tmp/analytics-dbt/<run_id>/<task_id>/try-<номер>/{target,logs}`. Параллелизм ограничен настройками Compose: одна активная задача DAG (`max_active_tasks_per_dag=1`), `parallelism=1` и 2 потока dbt на задачу.

Журнал расчётов хранится в `meta.mart_run_log` (`MergeTree`, порядок по `event_no`). События содержат `run_id`, `attempt_id`, `publication_id`, `batch_version`, `batch_id`, `params_mode` (`default` или `explicit`), `data_through`, `force_recalculate`, состояние (`updating`, `ready`, `failed`, `confirmed`), безопасное описание ошибки и время. Для чтения состояния предназначено одно представление `meta.mart_status`:

```sql
SELECT state, is_readable, publication_id, batch_version, batch_id,
       params_mode, toString(data_through) AS data_through, run_id, updated_at, error
FROM meta.mart_status;
```

Состояния `meta.mart_status`: `not_published` (первой публикации ещё нет), `updating` (идёт обновление, чтение закрыто), `ready` (ровно эта публикация подтверждена, `is_readable = 1`), `failed` (попытка завершилась ошибкой, чтение закрыто). Повтор без изменений пишет `confirmed` в `meta.mart_run_log`, но `meta.mart_status` сохраняет `ready` и прежний `publication_id`. При обновлении или ошибке старый `ready` перекрывается более поздним событием `updating`/`failed`; незавершённое обновление остаётся закрытым, даже если запись диагностики не удалась.

Решение о расчёте:

- первая публикация, состояние `updating`/`failed`, отсутствие готовой пары или несовпадение `batch_version`/`batch_id` требуют расчёта;
- изменение параметров (`data_through` или режима `default`/`explicit`) требует расчёта даже при тех же CSV; возврат к запуску без `data_through` восстанавливает штатный результат и создаёт новую публикацию;
- отсутствие хотя бы одной из шести ожидаемых витрин или несоответствие каталога контракту требует расчёта;
- `force_recalculate=true` принудительно запускает пересчёт даже при готовой публикации того же снимка; это документированный способ пересчитать витрины после изменения SQL или правил;
- только при `ready`, совпадении пары RAW, параметров и валидном каталоге выбирается `confirm_reuse`: dbt не запускается, RAW не получает вставок, данные и `publication_id` не меняются.

Параметры запуска передаются только через проверенные `Param` DAG и валидируются в `resolve_params`. `data_through` принимает `null` или корректную календарную дату ISO `YYYY-MM-DD` (например `2025-12-06`); некорректная дата или тип останавливают запуск до начала обновления. `force_recalculate` принимает только boolean. Примеры ручных запусков:

```bash
# обычный запуск (или подтверждение актуальной публикации)
docker compose exec -T airflow-scheduler airflow dags trigger analytics_daily

# принудительный пересчёт после изменения SQL/правил
docker compose exec -T airflow-scheduler airflow dags trigger analytics_daily --conf '{"force_recalculate": true}'

# явная граница полноты D7; запуск без conf возвращает штатный режим
docker compose exec -T airflow-scheduler airflow dags trigger analytics_daily --conf '{"data_through": "2025-12-06"}'
```

Перед записью `ready` проверяются: последняя готовая пара `batch_version`/`batch_id` в `meta.load_log` всё ещё равна паре из `verify_raw` (если за время расчёта появился другой готовый пакет, попытка отклоняется и закрывается), артефакты текущего запуска покрывают все активные модели и проверки, в `mart` находятся ровно шесть ожидаемых таблиц `MergeTree` с контрактными колонками и типами. Проверки dbt переиспользуют сверку фактов и витрин по месяцам, воронку, D7 и уникальность ключей. `record_failure` и `validate_and_publish` при ошибке фиксируют `failed` и завершают DAG ошибкой; ветка `confirm_reuse` при сбое также закрывает доступ. Повтор после сбоя с теми же файлами заново проверяет RAW, видит незавершённую/сбойную попытку, запускает Cosmos и подтверждает исправленную версию. Повторная запись `ready` или `failed` в рамках того же `run_id` идемпотентна и не создаёт вторую публикацию.

Витрины заменяются последовательно, общей транзакции на шесть таблиц нет; разрешение на чтение определяется только `meta.mart_status`. Дашборд читает `meta.mart_status` до и после получения всех шести витрин и показывает данные только если оба раза чтение разрешено и `publication_id` совпал; иначе буфер отбрасывается и показывается состояние `updating`/`failed`/`not_published`/ошибки (подробнее — в разделе «Дашборд Streamlit»).

Действия при сбое: проверьте `error` в `meta.mart_status`, состояния задач через `airflow tasks states-for-dag-run analytics_daily <run_id> -o json` и логи упавшей задачи; устраните причину во входных файлах, dbt-моделях/тестах или окружении. Не редактируйте журнал `meta.mart_run_log`, `meta.mart_status` и витрины вручную. Повторите `airflow dags trigger analytics_daily` с теми же файлами — незавершённая/сбойная попытка заставит выполнить расчёт заново, а RAW не получит лишних вставок. Если менялись SQL или правила и CSV те же, используйте `--conf '{"force_recalculate": true}'`; после успеха появится новый `publication_id` и `state = 'ready'`, `is_readable = 1`.

Ограничения единственного писателя: одновременно допускается один запуск DAG (`max_active_runs=1`) и один писатель в рабочие схемы. Ручной параллельный `dbt build` или загрузчик в рабочие базы во время работы DAG не допускается; изолированные тесты используют только базы `test_<uuid>_*` и временные каталоги артефактов. Сбой после записи RAW не требует повторной вставки: следующий запуск получает `checked` и завершает расчёт.

### Дашборд Streamlit

Сервис `dashboard` собирается из каталога `dashboard/` в компактный образ `player-analytics/dashboard:1.0.0` на `python:3.12.16-slim-bookworm` с закреплёнными версиями Streamlit 1.69.0, Plotly 7.2.0 и clickhouse-connect 1.14.0. Процесс работает не от root, слушает `0.0.0.0:8501` внутри сети Compose; наружу опубликован только `127.0.0.1:8501`. Healthcheck обращается к `http://127.0.0.1:8501/_stcore/health`. Приложение не загружает внешние CDN, шрифты и аналитику; браузерные инструменты в образ не входят. Параметры подключения берутся из окружения (`CLICKHOUSE_HOST`, `CLICKHOUSE_HTTP_PORT`, `DASHBOARD_CLICKHOUSE_USER`, `DASHBOARD_CLICKHOUSE_PASSWORD`, таймауты); значения по умолчанию и пример переопределения — в `.env.example`.

**Доступ к данным.** Одноразовый сервис `clickhouse-dashboard-init` запускает [clickhouse/bootstrap_dashboard.py](clickhouse/bootstrap_dashboard.py) после готовности ClickHouse. Скрипт идемпотентно вызывает `MartStore.prepare()` (создаёт и проверяет `meta.mart_run_log` и `meta.mart_status`, включая `SQL SECURITY DEFINER` для представления), создаёт или обновляет read-only пользователя `dashboard_reader` (имя меняется через `DASHBOARD_CLICKHOUSE_USER`) и выдаёт `SELECT` ровно на шесть таблиц `mart` и `meta.mart_status`. Пользователю не нужны права на `raw`, `core`, запись или `meta.mart_run_log`; представление выполняется с правами владельца. Это работает и на новом, и на существующем томе ClickHouse. Пароль в репозитории не хранится: локальное значение по умолчанию задаётся в Compose и `.env.example` и может быть переопределено через `.env`.

Приложение обращается только к `mart.mart_payments_by_country`, `mart.mart_payments_by_provider`, `mart.mart_bets_by_country`, `mart.mart_bets_by_provider`, `mart.mart_conversion_daily`, `mart.mart_retention_daily` и `meta.mart_status`. SQL-запросы имеют явные списки колонок, не содержат `SELECT *`, не читают `raw`/`core`/CSV/PostgreSQL Airflow и не подставляют значения фильтров в SQL: фильтрация, сортировка и агрегация выполняются в памяти по шести небольшим наборам.

**Согласованное чтение публикации.** Перед каждым новым отображением и при каждой автоматической проверке дашборд читает `meta.mart_status` без кэша (`state, is_readable, publication_id, batch_version, params_mode, data_through, updated_at`):
1. Статус A разрешает чтение только при одной строке, `state='ready'`, `is_readable=1` и непустом `publication_id`. Иначе показатели (включая ранее показанные) убираются, и экран показывает состояние ожидания/обновления/ошибки.
2. Все шесть витрин читаются в локальный буфер; до завершения проверки из буфера ничего не отображается. При ошибке, таймауте или отсутствии таблицы весь буфер отбрасывается.
3. Статус B читается заново без кэша. Показ разрешён, только если чтение по-прежнему разрешено и `publication_id` совпадает с A. Иначе буфер отбрасывается, и предпринимается ограниченный повтор с шага 1 (не более двух попыток); два разных `ready` с разными ID тоже означают смену результата.
4. Таймауты подключения и запроса ограничены (по умолчанию 2 и 5 секунд). Если представление ещё не создано, это состояние ожидания первой загрузки; некорректный статус или ошибка чтения дают безопасный экран «Не удалось получить данные».
5. Данные не кэшируются в `st.cache`. Открытая страница перепроверяет состояние автоматически: раз в 4 секунды при ожидании, обновлении или ошибке и раз в 12 секунд при готовности. При переходе в обновление/ошибку видимые карточки, графики, таблицы и прежние сообщения очищаются; новая готовая публикация подхватывается без ручной перезагрузки. Допустимые фильтры разделов при этом сохраняются.

**Разделы и фильтры.**
- **Обзор** по умолчанию показывает весь снимок: фактические периоды месяцев операций и регистраций, границу наблюдения D7, четыре карточки (депозиты и выводы в USD с числом операций, взвешенная средняя ставка с числом положительных ставок, D7 с числителем и знаменателем), платежи по месяцам, воронку из трёх шагов со сквозной конверсией и D7 по месяцу регистрации. Для глобальных итогов платежей и ставок используется один разрез (`country`), чтобы не удвоить суммы. Декабрь не создаётся как фиктивная когорта, если его нет в данных; последний месяц может быть неполным. Фильтры детальных разделов обзор не меняют. Граница D7 берётся из фактического `mart_retention_daily.data_through` согласованного снимка (проверяется единообразие всех строк, включая `NULL`: смешение даты и `NULL` отклоняется), а не из `NULL` штатного режима `meta.mart_status` и не из текущей даты; если граница неизвестна, выводится «не определена».
- **Платежи** используют `mart_payments_by_country` или `mart_payments_by_provider` (активный разрез переключается, значения групп обновляются). Фильтры: месяц операции включительно (с месяца / по месяц) и одна или несколько групп выбранного разреза; пустой выбор означает все группы. Группа `Unknown` сохраняется, платёжные провайдеры идентифицируются по ключу и отображаются по имени. Показаны суммы депозитов и выводов по месяцам в USD, отдельно количество операций, сравнение групп за период и детальная таблица «одна строка на месяц и группу» с четырьмя метриками. Нули в группах только с одним видом операций сохраняются; отсутствующая строка не заменяется выдуманной операцией или курсом.
- **Ставки** используют `mart_bets_by_country` или `mart_bets_by_provider`; переключатель «Страна / Игровой провайдер», диапазон месяцев и выбор группы. Показаны две серии «Средняя» и «Медиана» по месяцам для выбранной группы, число ставок, детальная таблица и сравнение групп за один месяц. Взвешенная средняя за период считается как `sum(bet_sum_usd) / sum(bet_count)`. Медиана берётся из `bet_median_usd` только для пары «месяц + конкретная группа»; медианы не усредняются и не выдаются за медиану периода. В таблице и подсказках сохранены точные значения (средняя до 12 знаков, медиана до 7 знаков). Нулевые ставки в денежную статистику не входят.
- **Воронка** использует `mart_conversion_daily` с фильтром по дню регистрации. День регистрации определяет состав когорты, а последующие события учитываются за всё доступное время; ставка в день первого успешного депозита засчитывается. Показаны три численности, конверсии `sum(depositors)/sum(registrations)`, `sum(depositors_with_bet)/sum(depositors)` и сквозная `sum(depositors_with_bet)/sum(registrations)`, динамика по дням регистрации (пропуски не соединяются линией) и таблица когорт.
- **Удержание D7** использует `mart_retention_daily` с фильтром по дню регистрации и переключателем гранулярности «По дням / По месяцам». Активность на D7 — допустимый депозит, вывод или ставка ровно на седьмой день после регистрации. Показаны доля, числитель, знаменатель и число зрелых когорт; в таблице — день регистрации, размер когорты, признак зрелости, вернувшиеся и доля; незрелые строки остаются видимыми с «—» и пояснением. В итог и на график входят только строки с `is_mature_d7=1` (в месячном графике — только зрелые когорты); при отсутствии зрелых когорт выводится «Период наблюдения ещё не завершён». У зрелой когорты без возвратов отображаются 0 и 0,00 %; пропуски не соединяются линией.

**Когорты и операции.** Даты в платежах и ставках — это месяцы самих операций и ставок; в воронке и D7 фильтр относится к дате регистрации, а события могут происходить позже и учитываются в пределах доступного снимка. Поэтому периоды операций и регистраций на обзоре различаются (например, операции могут быть за декабрь, а регистрации — только по ноябрь), а фильтры воронки и D7 не содержат страны или провайдера, которых нет в этих витринах.

**NULL, нули и форматирование.** В расчётах сохраняется `Decimal`; для Plotly числа преобразуются только перед отрисовкой. При нулевом знаменателе выводится «—» с пояснением; при положительном знаменателе и нулевом числителе сохраняется 0,00 %. Для незрелой когорты возвраты и доля неизвестны и показываются как «—», а не как ноль. Если `data_through` в статусе равен NULL (штатный режим), граница наблюдения D7 берётся из витрины; дата подтверждения публикации не используется как последняя дата операций. Числа выводятся с пробелами между разрядами и запятой в десятичной части, суммы — в USD, проценты — с двумя знаками, даты — в формате ДД.ММ.ГГГГ; сортировка дат учитывает год, границы интервалов включительны.

**Состояния экрана и ошибки.** «Готовим первую загрузку» — представление ещё не создано или `state='not_published'`; «Обновляем показатели» — `updating`; «Проверка данных не пройдена» — `failed` с безопасной подсказкой проверить запуск `analytics_daily` в Airflow и выполнить успешный повторный запуск DAG; «Не удалось получить данные» — таймаут, недоступная БД или некорректный статус, с кнопкой «Повторить запрос» и автоматической проверкой. Фильтр, не давший строк, показывает «За выбранный период данных нет» и кнопку сброса; это не ошибка публикации. Неверный диапазон (начало позже конца) сопровождается предупреждением и сбросом. Реквизиты подключения, SQL, стеки исключений и служебные ошибки в интерфейс не выводятся. Если публикация упала или данные не читаются, проверьте `meta.mart_status` и запуск `analytics_daily` в Airflow, логи задач и здоровье сервисов; после устранения причины публикация или её чтение восстановятся без ручного вмешательства в витрины.

**Проверка дашборда.** Автоматические тесты расчётов, фильтров, форматирования, SQL-контракта и согласованного чтения находятся в [tests/test_dashboard.py](tests/test_dashboard.py) (состав и количество — в разделе «Текущая готовность»); они запускаются командой из раздела «Интеграционные тесты». Для переходов состояний используются управляемые fake-клиенты: `ready A → updating`, `ready A → failed`, `ready A → ready B`, ошибка чтения одной витрины и восстановление, исчезновение представления, некорректный статус, исчерпание попыток и отсутствие кэша.

### Демонстрация инкрементальной загрузки

```bash
bash scripts/demo_incremental.sh
```

Команда запускает тот же DAG в отдельном проекте Compose с временными CSV,
новыми томами и свободными портами на локальном интерфейсе. Пять запусков
проверяют накопительные снимки на 9, 10 и 11 декабря 2025 года, повтор
последнего снимка и загрузку полного набора. В выводе видны версия RAW,
вставки, количество событий, воронка когорты 19 ноября и идентификатор
публикации. При расхождении команда возвращает ошибку.

Ожидание планового запуска ограничено 600 секундами, завершение каждого DAG — 900 секундами; для теста лимиты можно уменьшить переменными `DEMO_WAIT_RUN_TIMEOUT` и `DEMO_WAIT_DAG_TIMEOUT`. Срок считается по прошедшему времени, успешный шаг продолжается сразу после готовности, а при `failed` команда выходит немедленно. До очистки при ошибке или тайм-ауте в stderr выводятся шаг, `run_id`, последнее состояние и первые проблемные задачи без секретов. В завершение Compose удаляет только ресурсы собственного демонстрационного проекта; общие теги образов не удаляются. На итоговой версии проверка прошла со вставками RAW 12 321, 15, 14, 0 и 213; повтор 11.12 сохранил `publication_id`, временные ресурсы удалены.

Перенос депозита 2699 в демонстрационный скрипт не входит; он проверяется отдельными тестами в `tests/test_marts.py` и `tests/test_core.py`.

### Интеграционные тесты

На работающем стенде выполните команды из корня проекта.

```bash
docker compose exec -T -e PYTHONPATH=/opt/airflow/dags airflow-scheduler python - < tests/test_raw.py
docker compose exec -T airflow-scheduler python - < tests/test_staging.py
docker compose exec -T -e PYTHONPATH=/opt/airflow/dags airflow-scheduler python - < tests/test_core.py
docker compose exec -T -e PYTHONPATH=/opt/airflow/dags airflow-scheduler python - < tests/test_marts.py
docker compose exec -T -e PYTHONPATH=/opt/airflow/dags airflow-scheduler python - < tests/test_orchestration.py
docker compose exec -T airflow-scheduler python - < tests/test_healthcheck.py
docker compose exec -T dashboard python - < tests/test_dashboard.py
```

[Тесты healthcheck](tests/test_healthcheck.py) используют стандартную библиотеку и локальный тестовый HTTP-сервер; они не останавливают рабочие контейнеры. Восемь тестов проверяют здоровый компонент при отсутствующем или нездоровом `triggerer`, разные ключи `scheduler` и `dag_processor`, HTTP 200 с нездоровым компонентом, отсутствие поля, `null`, неверный тип и статус, некорректный JSON, HTTP-ошибку, недоступный API и тайм-аут. Каждый тест проверяет ненулевой код выхода и имя проблемного компонента в сообщении.

[Тесты RAW](tests/test_raw.py) используют Python scheduler, временные копии файлов и отдельные базы `test_<uuid>_raw` и `test_<uuid>_meta` в локальном ClickHouse. После проверки тесты удаляют созданные ими базы. Проверяются последовательные снимки, повтор, исправление и возврат значения, кратность курсов, повреждённые входы, потеря ответов RAW и META, отказ от неполной версии и совпадение всех полей с чистой загрузкой.

[Тесты STAGING](tests/test_staging.py) создают синтетические исходные таблицы в отдельных базах `test_<uuid>_raw` и `test_<uuid>_core`, запускают реальный `dbt build` с переопределёнными `DBT_RAW_DATABASE` и `DBT_TARGET_SCHEMA` и удаляют тестовые базы после проверки. Сценарии проверяют одинаковые дубли курса, конфликт с предыдущим курсом, покрытие дней 1–3 и `unresolved` на день 4 без цепочки, запрет будущего курса, падение блокирующего теста покрытия на положительной операции без курса, а также признаки нулевой ставки и вывода без провайдера.

[Тесты CORE](tests/test_core.py) используют действующий загрузчик и реальный `dbt build` в изолированных базах `test_<uuid>_raw`, `test_<uuid>_meta`, `test_<uuid>_core` и удаляют их после каждого сценария. Проверяются контрольные значения исходного снимка, повтор без изменений (нулевые кандидаты в `__dbt_new_data` и физическая копия legacy в `__dbt_tmp`), перенос депозита `2699` с частичным обновлением только `fct_deposits` и последующим полным повтором, смена знака и возврат депозита, исправление только курса EUR 15.02.2025 с пересчётом 17 операций и повтор без изменений, раздельная диагностика Unknown и несуществующего ненулевого провайдера, а также полное совпадение инкрементальной сборки с чистой полной сборкой по всем девяти таблицам CORE. Поскольку полный `dbt build` теперь включает и витрины, тесты STAGING и CORE удаляют производные изолированные базы `test_<uuid>_mart`.

[Тесты `mart`](tests/test_marts.py) работают в изолированных базах `test_<uuid>_raw`, `test_<uuid>_meta`, `test_<uuid>_core` и `test_<uuid>_mart` с временными каталогами артефактов dbt. Восемь сценариев проверяют: базовую сверку всех шести витрин с независимым расчётом на Python `Decimal` и точной медианой; параметр `data_through` (2025-12-06, 2025-12-07, возврат к штатному значению, некорректные даты и неизменность остальных витрин); последовательные снимки когорты 19.11.2025 по 09, 10 и 11 декабря и повтор последнего; перенос депозита `2699` с 10.12 на 30.11 с проверкой обоих месяцев в обоих платёжных разрезах и совпадением с полной сборкой в другой схеме по всем шести витринам; синтетические случаи равных дат, ставки до и после депозита, ставки без депозита, нескольких событий в D7, только D6/D8, нулевой ставки, Unknown, чётной и нечётной медианы с сохранением седьмого знака; отсутствие дат в потоке и явную границу; использование дат событий до бизнес-фильтров при выборе `data_through`.

[Тесты оркестрации](tests/test_orchestration.py) работают с изолированными базами `test_<uuid>_raw`, `test_<uuid>_meta`, `test_<uuid>_core`, `test_<uuid>_mart` и временными артефактами. Семь сценариев проверяют идемпотентную подготовку META и начальный статус `not_published`, проверку параметров и вывод схемы, решение о расчёте/повторе при смене параметров, force, версии RAW и отсутствии витрин, закрытие доступа при обновлении/сбое и открытие новой публикации после восстановления, отклонение старой попытки при появлении нового готового пакета RAW, проверку полного покрытия моделей/тестов по артефактам и каталога, идемпотентность повторной записи `ready`, а также отражение явного и штатного `data_through` в `meta.mart_status`.

[Тесты дашборда](tests/test_dashboard.py) запускаются в контейнере `dashboard` и не требуют реальной базы: чтение подменяется управляемыми клиентами. 19 тестов проверяют форматирование и округление без потери Decimal, фильтры и нули платежей, взвешенную среднюю и точную медиану ставок, нулевые знаменатели и разрывы воронки, зрелые и незрелые когорты D7, единый разрез и фактическую границу D7 на обзоре, отклонение смешанной границы D7 (если в одной публикации часть строк содержит дату наблюдения, а часть — `NULL`, набор отклоняется), явные SQL-списки колонок и допустимые объекты, а также все переходы согласованного чтения: `ready A → updating`, `ready A → failed`, `ready A → ready B`, исчерпание попыток, ошибка одной витрины и восстановление, отсутствие представления, некорректный статус и отсутствие кэша. Состав и общее количество Python-тестов приведены в разделе «Текущая готовность».

## Локальный доступ

- **Дашборд** доступен на `http://localhost:8501` (порт опубликован только на `127.0.0.1:8501`). Read-only пользователь и права готовятся сервисом `clickhouse-dashboard-init`.
- **Airflow UI** доступен на `http://localhost:8080` (порт опубликован только на `127.0.0.1:8080`). Параметры администратора для `FabAuthManager` задают `_AIRFLOW_WWW_USER_USERNAME` и `_AIRFLOW_WWW_USER_PASSWORD`. Значения по умолчанию для первой локальной установки — `airflow` и `airflow`; пример переменных приведён в `.env.example`. Изменение этих переменных после создания администратора не гарантирует смену пароля в сохранённой базе.
- **ClickHouse HTTP** доступен на `http://127.0.0.1:8123` (порт опубликован только на `127.0.0.1:8123`). Параметры клиента задают `CLICKHOUSE_USER` и `CLICKHOUSE_PASSWORD`. Локальные значения по умолчанию приведены в `.env.example`.
- **PostgreSQL:** порт `5432` не опубликован на хосте и доступен только внутри сети Compose.

## Диагностика

<details>
<summary><b>Команды диагностики, проверки ресурсов и безопасного повтора</b></summary>

Команды ниже выполняются из папки с `docker-compose.yml`. Если запуск `analytics_daily` ещё в состоянии `running` или `queued`, не запускайте второй для ускорения: дождитесь завершения либо сохраните состояние и логи. Не удаляйте тома и не редактируйте таблицы META вручную. Команды с SQL в двойных кавычках работают и в PowerShell, и в терминале macOS/Linux; подстановки `$(...)`, перенаправления и блоки `<<'SQL'` относятся к POSIX-оболочкам.

**1. Состояние контейнеров и метаданные последнего запуска.** Сначала посмотрите, какие сервисы работают и что записано в PostgreSQL Airflow:

```bash
docker compose ps -a
docker compose exec -T postgres psql -U airflow -d airflow -c "SELECT run_id, state, start_date, end_date FROM dag_run WHERE dag_id='analytics_daily' ORDER BY id DESC LIMIT 1"
```

**2. Первые проблемные задачи.** `upstream_failed` и итоговая `record_failure` могут быть следствиями первой ошибки:

```bash
docker compose exec -T postgres psql -U airflow -d airflow -c "SELECT task_id, state, try_number, end_date FROM task_instance WHERE dag_id='analytics_daily' AND run_id=(SELECT run_id FROM dag_run WHERE dag_id='analytics_daily' ORDER BY id DESC LIMIT 1) AND state IN ('failed','up_for_retry') ORDER BY end_date NULLS LAST LIMIT 5"
```

**3. Логи первой реально упавшей задачи.** Откройте в [Airflow](http://localhost:8080) последний запуск `analytics_daily`, найдите первую красную задачу со статусом `failed` и её вкладку **Логи / Logs**. Файлы лежат в scheduler по пути `/opt/airflow/logs/dag_id=analytics_daily/run_id=<run_id>/task_id=<task_id>/attempt=<номер>.log`. Задачи `upstream_failed` не выполнялись из-за предыдущей ошибки, а `record_failure` намеренно завершается ошибкой после записи `failed` в META. Для первичной картины:

```bash
docker compose logs --tail=60 airflow-scheduler airflow-dag-processor airflow-apiserver
docker compose exec -T airflow-scheduler airflow dags list-import-errors
docker compose exec -T clickhouse bash -lc 'clickhouse-client --host 127.0.0.1 --user "$CLICKHOUSE_USER" --password "$CLICKHOUSE_PASSWORD" --query "SELECT state, is_readable, publication_id, run_id, error FROM meta.mart_status FORMAT Vertical"'
```

**4. Проверка состояния компонентов.** Healthcheck использует `/opt/airflow/healthcheck.py`; вручную его можно повторить так:

```bash
curl -fsS http://localhost:8080/api/v2/monitor/health
docker compose exec -T airflow-apiserver python /opt/airflow/healthcheck.py metadatabase --url http://localhost:8080/api/v2/monitor/health --timeout 5
docker compose exec -T airflow-scheduler python /opt/airflow/healthcheck.py scheduler --url http://airflow-apiserver:8080/api/v2/monitor/health --timeout 10
docker compose exec -T airflow-dag-processor python /opt/airflow/healthcheck.py dag_processor --url http://airflow-apiserver:8080/api/v2/monitor/health --timeout 10
curl -fsS http://127.0.0.1:8501/_stcore/health
```

`triggerer` в этой конфигурации не запущен, его `unhealthy` в общем ответе API ожидаем. Если остановить `airflow-apiserver`, проверки scheduler и DAG processor вернут ненулевой код, а после сохранённых `retries: 15` и интервала `30s` контейнеры станут `unhealthy`; после возврата API они снова станут `healthy`.

**5. Ресурсы движка, ClickHouse, Cosmos и dbt.**

```bash
docker info --format '{{.NCPU}} CPU, {{.MemTotal}} bytes'
docker compose exec -T airflow-scheduler airflow db check
docker compose exec -T airflow-scheduler airflow config get-value core parallelism
docker compose exec -T airflow-scheduler airflow config get-value core max_active_tasks_per_dag
docker compose exec -T airflow-scheduler airflow config get-value workers execution_api_timeout
docker compose exec -T airflow-scheduler airflow config get-value core dagbag_import_timeout
docker compose exec -T airflow-scheduler airflow config get-value dag_processor dag_file_processor_timeout
docker compose exec -T airflow-scheduler airflow config get-value dag_processor min_file_process_interval
docker compose exec -T airflow-scheduler airflow config get-value dag_processor parsing_processes
docker compose exec -T airflow-scheduler python -c "from cosmos import DbtTaskGroup; print('DbtTaskGroup OK')"
docker compose exec -T airflow-scheduler dbt --version
docker compose exec -T airflow-scheduler python -m pip check
docker compose exec -T airflow-scheduler /opt/dbt-venv/bin/pip check
```

Проверка ClickHouse и списка баз:

```bash
docker compose exec -T clickhouse bash -lc 'clickhouse-client --host 127.0.0.1 --user "$CLICKHOUSE_USER" --password "$CLICKHOUSE_PASSWORD" --query "SELECT 1"'
docker compose exec -T clickhouse bash -lc 'clickhouse-client --host 127.0.0.1 --user "$CLICKHOUSE_USER" --password "$CLICKHOUSE_PASSWORD" --query "SHOW DATABASES"'
```

**Повтор после устранения причины.** Сначала убедитесь, что последний запуск не `running` и не `queued`, затем исправьте причину во входных CSV, моделях/тестах или окружении. Тома не удаляйте. Для внепланового повтора выполните `docker compose exec -T airflow-scheduler airflow dags trigger analytics_daily`. Если нужен принудительный пересчёт при готовой публикации после изменения SQL или правил, добавьте `--conf '{"force_recalculate": true}'`; при тех же файлах после `failed`/`updating` расчёт пересчитается сам, а RAW не получит лишних вставок.

</details>

## Остановка без удаления данных

```bash
docker compose stop
docker compose down
```

`docker compose down` удаляет контейнеры и сеть, но сохраняет именованные тома с данными PostgreSQL, ClickHouse и логами Airflow. Команда `docker compose down -v` удаляет тома и данные — использовать её для сохранения состояния не следует.

## Структура репозитория

| Путь | Назначение |
|---|---|
| `data/` | Восемь исходных CSV-файлов; монтируется только для чтения в scheduler по пути `/opt/airflow/data` |
| `airflow/` | `Dockerfile` образа Airflow, `healthcheck.py` для проверки состояния через HTTP API, списки зависимостей Airflow и отдельного окружения dbt, `.dockerignore`, [DAG](airflow/dags/analytics_daily.py), загрузчик `dags/analytics_raw/` и модуль журнала публикаций `dags/analytics_mart/` |
| `clickhouse/init/` | Идемпотентный SQL для создания баз `raw`, `core`, `mart`, `meta`; монтируется в `/docker-entrypoint-initdb.d` только для чтения |
| `clickhouse/bootstrap_dashboard.py` | Идемпотентная подготовка представления статуса и read-only пользователя дашборда с минимальными грантами; запускается одноразовым сервисом `clickhouse-dashboard-init` |
| `dbt/` | dbt-проект STAGING, CORE и `mart`: `dbt_project.yml`, `profiles.yml`, `models/sources.yml`, модели и документация `models/staging/`, `models/core/` и `models/marts/`, макросы `macros/`, сингулярные тесты `tests/`; монтируется только для чтения в `/opt/airflow/dbt`; артефакты пишутся в `/tmp/analytics-dbt` |
| `dashboard/` | Streamlit-приложение: `app.py`, пакет `analytics_dashboard/` (конфигурация, согласованное чтение, расчёты, форматирование, графики), `.streamlit/config.toml`, `Dockerfile` и `requirements.txt` |
| `tests/` | Интеграционные проверки загрузки RAW (`test_raw.py`), STAGING (`test_staging.py`), CORE (`test_core.py`), витрин (`test_marts.py`), оркестрации публикации (`test_orchestration.py`), лёгкого healthcheck (`test_healthcheck.py`) и тесты дашборда (`test_dashboard.py`) |
| `docs/` | Снимки пяти разделов дашборда в `docs/images/`; ER-диаграмма Mermaid приведена в разделе «Логические связи CORE» файла [ARCHITECTURE.md](ARCHITECTURE.md) |
| `docker-compose.yml` | Описание сервисов (включая `clickhouse-dashboard-init` и `dashboard`), сетей, портов, healthcheck и именованных томов |
| `.env.example` | Пример локальных параметров; реальный `.env` не обязателен и не входит в репозиторий |
| `ARCHITECTURE.md` | Архитектура, правила обработки и расчёта, условия приёмки |

## Входные данные

Файлы находятся в `data/`. Оригинальные CSV не изменяются; каждый файл рассматривается как полный снимок источника.

| Файл | Содержание | Бизнес-ключ | Строк в исходном снимке |
|---|---|---|---:|
| `data/registrations.csv` | Игроки, дата и тип регистрации, страна | `player_id` | 1 000 |
| `data/deposits.csv` | Депозиты: игрок, дата, провайдер, сумма и валюта | `id` | 2 737 |
| `data/withdrawals.csv` | Выводы: игрок, дата, провайдер, сумма и валюта | `id` | 1 321 |
| `data/bets.csv` | Ставки: игрок, дата, игра, сумма ставки и выигрыша, валюта | `id` | 6 017 |
| `data/currency_rates.csv` | Курсы валют к USD по датам | `currency_date`, `currency` | 1 418 |
| `data/games.csv` | Игры и их игровые провайдеры | `game_id` | 50 |
| `data/games_providers.csv` | Справочник игровых провайдеров | `provider_id` | 10 |
| `data/payment_providers.csv` | Справочник платёжных провайдеров | `provider_id` | 10 |

Всего 12 563 строки, из них 10 075 событий в таблицах депозитов, выводов и ставок.

## Схема данных

Реализованный поток: `data/*.csv` → `raw` (история версий) и `meta` (журнал загрузок и публикаций) → `core.stg_*` (dbt view) → `core.dim_*` и `core.fct_*` (таблицы CORE) → `mart` (шесть витрин dbt `table` на `MergeTree`) с разрешением чтения через `meta.mart_status`. Всем потоком управляет один DAG `analytics_daily` через Cosmos. `dashboard` на Streamlit + Plotly читает шесть витрин и статус через read-only пользователя и согласованный слой по `publication_id`.

| Витрина `mart` | Уникальный ключ | Показатели |
|---|---|---|
| `mart_payments_by_country` | Месяц операции, страна | Количество и сумма USD депозитов и выводов |
| `mart_payments_by_provider` | Месяц операции, платёжный провайдер | Количество и сумма USD депозитов и выводов |
| `mart_bets_by_country` | Месяц ставки, страна | Средняя и медианная ставка в USD |
| `mart_bets_by_provider` | Месяц ставки, игровой провайдер | Средняя и медианная ставка в USD |
| `mart_conversion_daily` | Дата регистрации | Три численности и две конверсии воронки |
| `mart_retention_daily` | Дата регистрации | Размер когорты, вернувшиеся на D7, доля и признак зрелости |
