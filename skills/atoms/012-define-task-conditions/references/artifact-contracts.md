# Контракты АТОМА-012

## Оглавление

1. Входной контракт
2. Корневой машинный пакет
3. АРТ-117
4. АРТ-118
5. АРТ-119
6. Согласованность артефактов

## 1. Входной контракт

Принимать:

- АРТ-113 как альтернативный основной вход либо эквивалентную утверждённую рамку;
- АРТ-114–116 опционально, если 011 применим и выполнен;
- АРТ-105–110 и АРТ-001 условно как трассировочный контекст;
- договоры, политики, регламенты, бюджеты, сроки, архитектурные ограничения и сведения о доступе как внешние/внутренние материалы с происхождением;
- человеческие решения о полномочиях, значимых границах и принятии неопределённости как отдельные записи, а не скрытые выводы ИИ.

Не требовать АРТ-114–116 при эквивалентной утверждённой рамке, если работа пользователя неприменима.

## 2. Корневой машинный пакет

Использовать JSON-объект:

```json
{
  "atom": "012",
  "card_version": "0.2",
  "system_version": "1.14",
  "status": "structuring_contract",
  "mode": "standard",
  "execution_context": {},
  "art_117": {},
  "art_118": {},
  "art_119": {},
  "routing": {}
}
```

В `execution_context` хранить `purpose`, `owner`, `frame`, `input_artifacts`, `source_materials` и при необходимости `playbook_focus`.

`frame` должен содержать `id`, `version`, `approval_status`, `approved_by`, `approval_date`. Для `complete` требовать `approved` или `approved_with_changes`.

`source_materials[]` должен содержать `id`, `version`, `kind`, `owner_or_issuer`, `locator` и `access_status`. Не использовать источник без устойчивой ссылки либо объяснения происхождения.

## 3. АРТ-117

Использовать:

```json
{
  "artifact_id": "АРТ-117",
  "version": "1.0",
  "frame_id": "АРТ-113@1.0",
  "conditions": []
}
```

Общие поля `conditions[]`:

- `id`, `version`, `type`, `subtype`, `statement`, `original_wording`;
- `record_status`: `candidate`, `approved`, `supported`, `disputed`, `refuted`, `retired`, `unknown`;
- `critical`: логическое значение;
- `frame_refs`, `job_refs`, `source_refs`, `conflicts_with`, `tags`;
- `scope`, `valid_from`, `valid_until`, `review_trigger`;
- `human_approval` с `status`, `approver`, `role`, `date`, `rationale`.

Поля по типу:

### `constraint`

Добавлять `authority`:

```json
{
  "source": "POLICY-7@3",
  "basis_type": "policy",
  "owner": "CISO",
  "changeability": "authorized_change",
  "change_consequence": "Нужна повторная оценка безопасности"
}
```

Разрешать `basis_type`: `law`, `regulation`, `contract`, `mandate`, `policy`, `ethics`, `safety`, `physical`, `technical`, `resource`, `organizational`, `agreed_decision`, `unknown`.

Разрешать `changeability`: `immutable_in_scope`, `authorized_change`, `negotiable`, `unknown`. Для `complete` запрещать `unknown` у утверждённого ограничения.

### `assumption`

Добавлять `assumption` с `basis`, `knowledge_status`, `depends_on`, `falsifiers`, `verification_route`, `owner`, `review_trigger`.

`verification_route` должен содержать `question`, `required_evidence`, `atom_or_owner`, `due_or_trigger`. Не требовать фактическую проверку внутри 012.

### `boundary_condition`

Добавлять `boundary` с `dimension`, `included`, `excluded`, `rationale`, `affected_parties`, `exclusion_risks`, `review_trigger`.

Разрешать измерения: `performer`, `stakeholders`, `geography`, `jurisdiction`, `time`, `lifecycle`, `organization`, `process`, `technology`, `channel`, `data`, `access`, `system`, `environment`, `ethics`, `safety`, `legal_entity`, `observation_scope`, `other`.

### `external_dependency`

Добавлять `dependency` с `object`, `controller`, `availability_status`, `interface_or_commitment`, `linked_assumption_ids`, `failure_consequence`.

### Остальные типы

Для `fact` требовать достаточный `source_refs`. Для `preference` требовать владельца предпочтения и отсутствие ложной обязательности. Для `risk` фиксировать связь с условием и маршрут профильного управления риском. Для `unclear` фиксировать уточняющий вопрос; запрещать `unclear` при `complete`.

## 4. АРТ-118

Использовать:

```json
{
  "artifact_id": "АРТ-118",
  "version": "1.0",
  "art_117_ref": "АРТ-117@1.0",
  "links": [],
  "conflict_groups": [],
  "verification_queue": []
}
```

`links[]` должен содержать:

- `id`, `condition_id`, `dependent_object_id`, `dependent_object_type`;
- `relation`: `requires`, `constrains`, `assumes`, `applicable_if`, `excludes`, `conflicts_with`;
- `direction`, `consequence`, `severity`, `knowledge_status`;
- `verification` с вопросом, требуемым доказательством, маршрутом, владельцем и триггером;
- `conflict_group_id` и `decision_ref` при применимости.

Использовать качественную `severity`: `low`, `medium`, `high`, `critical`, `unknown`. Не вычислять универсальный суммарный балл.

`conflict_groups[]` должен содержать `id`, `condition_ids`, `compatibility_status`, `resolution_status`, `human_decision`, `resolution_route`.

Разрешать `compatibility_status`: `compatible`, `conflict`, `unknown`. Разрешать `resolution_status`: `resolved`, `reentry_required`, `infeasible`, `pending`.

`verification_queue[]` должен содержать `id`, `condition_ids`, `question`, `required_evidence`, `route_atom_or_owner`, `priority_basis`, `owner`, `due_or_trigger`, `status`.

## 5. АРТ-119

Использовать:

```json
{
  "artifact_id": "АРТ-119",
  "version": "1.0",
  "frame_ref": "АРТ-113@1.0",
  "focus_job_refs": [],
  "art_117_ref": "АРТ-117@1.0",
  "art_118_ref": "АРТ-118@1.0",
  "mandatory_constraint_ids": [],
  "negotiable_condition_ids": [],
  "critical_assumption_ids": [],
  "boundary_condition_ids": [],
  "external_dependency_ids": [],
  "conflict_group_ids": [],
  "research_questions": [],
  "reentry_requests": [],
  "downstream_handoffs": [],
  "out_of_scope_confirmed": [],
  "human_checkpoint": {},
  "change_log": []
}
```

`research_questions[]` должен содержать `question`, `condition_ids`, `required_evidence`, `route_atom_or_owner`, `decision_impact`.

`reentry_requests[]` должен содержать `atom`, `condition_ids`, `reason`, `required_update` и `status`.

`downstream_handoffs[]` должен содержать `atom`, `artifact_refs`, `condition_ids`, `instructions` и `applicability`.

Для `complete` включать в `out_of_scope_confirmed` как минимум `metrics_013`, `external_context_014`, `solution_generation_015`, `route_selection_016`, `risk_management`, `toc_optimization`.

`human_checkpoint` должен содержать `status`, `approver`, `role`, `date`, `decisions`, `accepted_residual_uncertainty`, `remaining_disagreements`. Разрешать `approved`, `approved_with_changes`, `pending`, `rejected`, `escalated`.

## 6. Согласованность артефактов

Проверять:

- все ИД в АРТ-118/119 существуют в АРТ-117;
- каждое критичное условие имеет зависимость либо явное обоснование отсутствия зависимых элементов;
- обязательные ограничения входят в `mandatory_constraint_ids` только при подтверждённом полномочии и человеческом утверждении;
- критичные допущения имеют маршрут проверки и входят в `critical_assumption_ids`;
- конфликтная группа со статусом `pending` или `infeasible` не совместима со статусом пакета `complete`;
- все маршруты и возвраты соответствуют [quality-routing.md](quality-routing.md).

Не считать прохождение валидатора доказательством истинности источника, фактического полномочия или юридической силы.
