# Контракты АТОМА-013

## Оглавление

1. Входной контракт
2. Корневой машинный пакет
3. АРТ-120
4. АРТ-121
5. АРТ-122
6. АРТ-123
7. Человеческое утверждение
8. Инварианты согласованности
9. Допустимые состояния

## 1. Входной контракт

Принимать один базовый вход:

- АРТ-113 `ПАКЕТ_РЕФРЕЙМИНГА_ЗАДАЧИ`; либо
- документированный эквивалент утверждённой рамки и желаемого результата с ИД, версией, происхождением и человеческим утверждением.

Подключать условно:

- АРТ-108–110 из 009 — стороны, интересы и значимые группы;
- АРТ-114–116 из 011 — работы, контексты и качественные желаемые результаты;
- АРТ-117–119 из 012 — ограничения, допущения и границы;
- АРТ-018/074/084, словари показателей и результаты 079/081/082/080 — существующие данные/измерения.

Не считать отсутствие текущих данных блокировкой проектирования. Сохранять `not_measured` и пробел данных. Не создавать фиктивные связи с 009/011/012, когда соответствующая линза неприменима.

## 2. Корневой машинный пакет

Использовать UTF-8 JSON:

```json
{
  "schema_version": "0.2",
  "atom": "013",
  "status": "complete",
  "mode": "standard",
  "execution_context": {},
  "art_120": {},
  "art_121": {},
  "art_122": {},
  "art_123": {}
}
```

### `execution_context`

Обязательные поля:

- `purpose` — назначение измерения;
- `supported_decision` — решение/действие, которое поддерживает система показателей;
- `owner` — владелец измерительного контракта;
- `frame` — объект с `id`, `version`, `approval_status`, `approved_by`, `approval_date`;
- `desired_outcomes` — массив `{id, statement, source_refs, status}`;
- `input_artifacts` — массив канонических ИД входных артефактов;
- `data_sources` — массив известных источников `{id, version, kind, owner, locator, access_status}`.

Для `complete` требовать утверждённую рамку и непустой список результатов. Статус отсутствующего источника данных сохранять явно; не удалять метрику из-за недоступности данных.

## 3. АРТ-120

Использовать:

```json
{
  "artifact_id": "АРТ-120",
  "version": "1.0",
  "frame_ref": "FRAME-1@1.0",
  "records": []
}
```

Одна запись — один критерий или одна метрика.

### Общие поля записи

- `id`, `version`, `record_type` (`success_criterion` или `metric`);
- `desired_outcome_ref`, `construct`, `status`;
- `stakeholder_refs`, `job_refs`, `condition_refs` — массивы по применимости;
- `human_approval` — объект решения человека.

### Критерий успеха

Дополнительно требовать:

- `statement` — содержательное правило успеха без подмены числом;
- `interpretation` — допустимый смысл выполнения/невыполнения;
- `metric_refs` — связанные метрики либо пустой массив при явном непокрытии в АРТ-122.

### Метрика

Дополнительно требовать:

- `name`, `criterion_refs`, `role` (`primary`, `diagnostic`, `guardrail`);
- `measurement_type` (`direct`, `proxy`, `qualitative_protocol`);
- `direction`, `unit`, `population`, `segments`, `time_window`;
- `incentive_linked` — влияет ли показатель на стимулы/решения;
- `baseline`, `target`, `decision_rule`;
- `proxy_rationale`, `validity_threats`, `gaming_scenarios`, `interpretation_limits`.

### `baseline`

Использовать:

- `status`: `measured`, `not_measured` или `not_applicable`;
- `value`, `unit`, `source_ref`, `period` — обязательны для `measured`;
- `note` — основание статуса.

Не хранить значение при `not_measured`.

### `target`

Использовать:

- `status`: `approved`, `pending` или `not_set`;
- `kind`: `absolute`, `relative`, `range`, `directional`, `threshold` или `none`;
- `value` — число, строка или объект диапазона по типу;
- `basis`, `owner`, `effective_period`;
- `human_approval`.

Для `complete` требовать человеческое решение даже для осознанного `not_set`.

### `decision_rule`

Требовать:

- `condition` — проверяемое условие;
- `action` — конкретное действие при выполнении/невыполнении;
- `owner` — уполномоченный принимающий решение;
- `interpretation_limit` — запрещённый вывод.

## 4. АРТ-121

Использовать:

```json
{
  "artifact_id": "АРТ-121",
  "version": "1.0",
  "art_120_ref": "АРТ-120@1.0",
  "specifications": []
}
```

Для каждой версии метрики создавать одну спецификацию:

- `id`, `version`, `metric_ref`, `operational_definition`;
- `source_ref`, `fields`, `keys`, `observation_unit`;
- `numerator`, `denominator`, `formula_or_protocol`, `unit`;
- `inclusion_rules`, `exclusion_rules`, `deduplication`, `missing_values`;
- `temporal_semantics` с `event_time`, `recording_time`, `window`, `lag`, `periodicity`;
- `aggregation`, `required_segments`, `weights`, `transformations`;
- `precision`, `quality_checks`, `data_schema_version`;
- `definition_owner`, `effective_from`, `effective_to`, `change_log`, `code_ref`.

Для качественной метрики оставлять `numerator`/`denominator` как `not_applicable`, а в `formula_or_protocol` описывать воспроизводимый протокол. Для неизвестного источника использовать адресный `data_gap_ref`, но не подменять определение доступной колонкой.

## 5. АРТ-122

Использовать:

```json
{
  "artifact_id": "АРТ-122",
  "version": "1.0",
  "art_120_ref": "АРТ-120@1.0",
  "coverage_rows": [],
  "tradeoffs": [],
  "gaming_tests": [],
  "data_gaps": []
}
```

### `coverage_rows`

Требовать:

- `id`, `desired_outcome_ref`, `criterion_refs`, `metric_refs`;
- `stakeholder_ref`, `job_ref`, `condition_ref` — `not_applicable` при неприменимости;
- `coverage_type`: `direct`, `partial`, `proxy` или `not_covered`;
- `hidden_by_aggregation`, `required_segments`, `conflicts`;
- `data_gap_refs`, `human_decision_ref`.

### `tradeoffs`

Требовать:

- `id`, `metric_refs`, `description`, `affected_parties`;
- `severity`, `options`, `human_decision`;
- `residual_uncertainty`.

Не использовать универсальное числовое усреднение конфликтующих целей по умолчанию.

### `gaming_tests`

Требовать:

- `id`, `metric_ref`, `gaming_scenario`;
- `what_can_worsen`, `detection_metric_refs`, `audit_rule`;
- `residual_risk`, `human_decision_ref`.

Создавать тест для каждой метрики с `incentive_linked: true`.

### `data_gaps`

Требовать:

- `id`, `metric_ref`, `missing`, `consequence`;
- `required_evidence`, `route_atom_or_owner`, `owner`, `due_or_trigger`;
- `status`: `open`, `planned`, `in_progress`, `resolved` или `accepted`.

Каждый `not_measured` baseline должен иметь адресный пробел данных.

## 6. АРТ-123

Использовать:

```json
{
  "artifact_id": "АРТ-123",
  "version": "1.0",
  "frame_ref": "FRAME-1@1.0",
  "summary": "...",
  "approved_criterion_refs": [],
  "approved_metric_refs": [],
  "approved_target_metric_refs": [],
  "specification_refs": [],
  "coverage_ref": "АРТ-122@1.0",
  "tradeoff_refs": [],
  "proxy_metric_refs": [],
  "required_segments": [],
  "data_gap_refs": [],
  "update_rules": [],
  "causal_disclaimer": "...",
  "human_approval": {},
  "handoffs": []
}
```

Каждая передача содержит:

- `atom_or_owner`, `purpose`, `artifact_refs`;
- `required_decision_or_evidence`;
- `status`: `proposed`, `ready`, `sent` или `blocked`.

АРТ-123 задаёт, что и как считать успехом. Не оформлять его как отчёт о фактическом достигнутом эффекте, экспериментальный протокол или систему мониторинга.

## 7. Человеческое утверждение

Использовать объект:

```json
{
  "status": "approved",
  "approver": "Имя или устойчивый ИД",
  "role": "Владелец решения",
  "date": "2026-08-26",
  "rationale": "Основание решения",
  "changes": []
}
```

Допустимые статусы: `pending`, `approved`, `approved_with_changes`, `rejected`, `not_required`. Для `complete` требовать `approved` или `approved_with_changes` у рамки, критериев, основных/защитных метрик, существенных прокси, целей и всего АРТ-123.

## 8. Инварианты согласованности

Проверять:

1. Все ИД уникальны, а ссылки разрешаются внутри пакета или во входных артефактах.
2. Каждый результат имеет критерий и измеримое покрытие либо явный `not_covered` с `data_gap`.
3. Каждая метрика имеет одну спецификацию АРТ-121 той же версии.
4. Каждый `not_measured` связан с пробелом данных, а каждый прокси — с угрозами валидности и АРТ-123.
5. Каждая стимулируемая метрика имеет gaming-test; каждое нормативное решение имеет владельца и человеческое утверждение.

Дополнительно проверять, что утверждённые ссылки АРТ-123 действительно утверждены, обязательные срезы совпадают с АРТ-121/122, все пробелы и компромиссы переданы, а оговорка о причинности присутствует.

## 9. Допустимые состояния

Корневой `status`:

- рабочие: `qualifying`, `designing_contract`, `specifying_measurement`, `data_gap`, `pending_human_approval`;
- возвраты/эскалации: `blocked_inputs`, `conflict_escalation`, `reentry_required`, `causal_validation_required`;
- конечные: `not_applicable`, `blocked`, `complete`.

Не понижать ошибки готовности до предупреждений при `complete`. Для черновых состояний сохранять структурные ошибки как ошибки, а незавершённость содержательных полей — как предупреждения только там, где схема допускает постепенное заполнение.
