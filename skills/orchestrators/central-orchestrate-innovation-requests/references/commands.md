# Контракт локальных команд

Это контракт строгого режима. Для явно делегированной аналитической работы использовать отдельный [контракт delegated-analysis.md](delegated-analysis.md), не смешивая сессии и статусы.

## Запуск

Использовать абсолютный путь к скрипту этого навыка. Python 3.10+ и стандартная библиотека достаточны для рабочих команд.

```bash
python /path/to/skill/scripts/orchestrator.py verify
python /path/to/skill/scripts/orchestrator.py call --input /path/to/run/requests/001.json --output /path/to/run/results/001.json
```

Вход `call`: `{"operation": "имя", "arguments": {...}}`. Аргументы — значения JSON, не пути к JSON: загрузить сохранённые файлы кодом при сборке запроса. Выход всегда писать в новый файл. При ошибке команда возвращает ненулевой код и JSON с причиной; результат не создавать и предыдущие данные не изменять.

Промпты, схемы и весь каталог из больших ответов читать из файла частями с помощью Python. Выполнить модельную часть текущей моделью чата, сохранить JSON-кандидат и вызвать следующую программную проверку. Не включать примеры из комплекта как будто это сведения о текущем пользователе.

## Учёт токенов

Для обоих режимов доступны [команды учёта](token-usage.md) `usage bind`, `usage record`, `usage mark`, `usage sync`, `usage snapshot` и `usage report`. При вызове `call --ledger <папка>` можно передать фактическое измерение в поле `usage_event` запроса. При создании сессии параметр `--ledger` регистрирует маршрут. Без этого параметра прежние вызовы продолжают работать.

## Операции

| Операция | Обязательные аргументы | Возвращает |
|---|---|---|
| `profile_job` | `raw_request`, `profile_id`, `created_at` | Промпт и схему профиля |
| `accept_profile` | `profile`, `raw_request`, `profile_id` | Проверенный профиль с точными цитатами |
| `intake_job` | `profile`, `signal_set_id`, `created_at` | Промпт и схему признаков применимости |
| `applicability` | `profile`, `signals` | `decision`, `questions`, `diagnostics` |
| `assessment_job` | `profile`, `applicability`, `signal_set_id`, `created_at` | Задание сравнения трёх PB |
| `match` | `profile`, `applicability`, `signals` | `match`, `questions`, `diagnostics` |
| `planning_job` | `profile`, `applicability`, `match`, `candidate_id`, `created_at` | Каталог, выбранный PB, промпт и схему кандидата |
| `compile` | `profile`, `applicability`, `match`, `candidate` | `route`, `report`, `diagnostics` |
| `create_session` | `route`, `report`, `orchestration_id` | Сессию непосредственно |
| `approve` | `session`, `human_evidence` | `session`, свидетельство утверждения |
| `decision` | `session`, `node_id`, `condition_id`, `decision`, `human_evidence` | `session`, свидетельство решения |
| `start` | `session`, `node_id` | `session`, разрешённое задание `job` |
| `method` | `session`, `node_id` | Метод, контракт и структуры артефактов работающего узла |
| `schema` | `name`: `node_result`, `execution_session` или `replan` | Соответствующую схему |
| `complete` | `session`, `result`, `artifact_records`; при утверждении — `human_evidence` | `session`, проверенные записи файлов |
| `status` | `session` | Проверенное состояние, выполняющиеся узлы, версию и вершину журнала |
| `replan` | `session`, `trigger_event_id`, `reasons`, `changes`, `human_evidence` | `session`, решение о пересборке |
| `attach_replan` | `session`, `decision_id`, `new_route`, `new_report` | `session` |
| `catalog` | Нет | ИД, названия, версии и принадлежность 88 атомов |

Для `applicability` передавать `clarification_cycle` (с нуля) и `prior_gap_paths` из предыдущей диагностики при уточнениях. Для `compile` при пересборке передавать `route_id` и `route_version` (прежняя + 1). Время можно передать через `now` в проверочные и исполнительные операции; использовать настоящее время, не копировать дату примера.

`applicability` следующего этапа — поле `decision` ответа применимости, а `match` планировщика — поле `match` ответа сопоставления. Не передавать вместо них весь ответ.

Расширения 073/074/076 закрыты: `planning_job` и `compile` допускают `extension_procedures` только из явно утверждённого реестра локальных процедур. Не создавать его одобрения из собственного предположения. Схему реестра читать из задания планирования/встроенного контракта при фактической необходимости.

## Пример первого задания

```json
{
  "operation": "profile_job",
  "arguments": {
    "raw_request": "Нужно понять, какие технологии наблюдать в следующем квартале.",
    "profile_id": "RQP-EXAMPLE-001",
    "created_at": "2026-09-11T10:00:00+00:00"
  }
}
```

Это только образец формата. Для нового запуска назначить собственные ИД и фактическое время. Префиксы: профиль `RQP-`, признаки `ISG-`/схема соответствующего задания, кандидат `RPC-`, оркестрация `ORCH-`; окончательные ограничения всегда брать из `output_schema`.

## Свидетельство человеческого решения

```json
{
  "actor_id": "user",
  "message_ref": "ссылка-или-идентификатор-фактического-сообщения",
  "message_text": "Показанный маршрут утверждаю, можно начинать.",
  "quote": "Показанный маршрут утверждаю",
  "scope": "route_approval",
  "route_sha256": "контрольная-сумма-из-validation_report"
}
```

Для `decision`: `scope=condition_decision`, добавить точные `node_id`, `condition_id`, `decision`; значение решения брать из открытого условия, а не угадывать семейство `true/false` или `approved/rejected`.

Для утверждения результата: `scope=node_result`, добавить `node_id` и `result_id`. Для пересборки: `scope=replan`. Запись доказывает связь с сохранённым текстом, но не подлинность автора — это предел режима чата.

## Запись артефакта

```json
{
  "artifact_id": "ART-002",
  "artifact_version": "1",
  "path": "/absolute/path/to/run/artifacts/ART-002-v1.md",
  "relative_path": "artifacts/ART-002-v1.md",
  "evidence_ref": "artifact:ART-002:v1",
  "sources": ["источник и место в нём"],
  "quality_check": "Как проверена обязательная структура и качество по методике"
}
```

`complete` вычисляет SHA-256 и размер файла. Допустимо передать ожидаемый `sha256`: расхождение блокирует завершение. Записи должны точно покрывать все фактически заявленные артефакты; каждый `evidence_ref` должен присутствовать в `result.evidence_refs`. Для файла с несколькими артефактами указать ещё `section` с конкретным разделом.

`NodeResult` не содержит произвольный текст отчёта: его структура выдаётся `schema(node_result)`. Все требуемые выходы узла должны быть фактически созданы; `FAIL` регистрирует неудачное выполнение и переводит управление к пересборке.

## Контрольный пакет

```bash
python /path/to/skill/scripts/orchestrator.py checkpoint --folder /path/to/run --output /path/to/innovation-checkpoint-001.zip
python /path/to/skill/scripts/orchestrator.py restore --archive /path/to/innovation-checkpoint-001.zip --folder /path/to/restored-run
```

Выходной ZIP должен быть новым файлом ВНЕ папки задачи; папка восстановления не должна существовать. Не включать ключи, токены и ненужные личные данные. Успех команды означает локальное создание; после этого сохранить пакет через Library и дать пользователю ссылку. Для больших исходных данных свыше 100 МБ хранить отдельные устойчивые ссылки и проверяемое происхождение вместо включения в пакет.
