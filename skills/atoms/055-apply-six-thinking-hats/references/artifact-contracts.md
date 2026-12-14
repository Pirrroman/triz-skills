# Контракты входов и выходов АТОМА-055

## Содержание

1. Входной контракт
2. АРТ-172
3. Обновление АРТ-137
4. АРТ-173
5. JSON-пакет навыка
6. Прямые потребители

## 1. Входной контракт

### Альтернативный задачеспецифичный/маршрутный контекст

Получить хотя бы один из:

- АРТ-001 `ИССЛЕДОВАТЕЛЬСКОЕ_ЗАДАНИЕ`;
- АРТ-133 `ГРАФ_МЕТОДОЛОГИЧЕСКОГО_МАРШРУТА`;
- АРТ-134 `ПАКЕТ_МЕТОДОЛОГИЧЕСКОГО_МАРШРУТА`.

Не требовать все три одновременно.

### Фокусная идея

Получить конкретную версию АРТ-137 `РЕЕСТР_ИДЕЙ_РЕШЕНИЯ` либо содержательно эквивалентную концепцию с устойчивым ИД и версией.

Не запускать 055 на одном направлении, вопросе, ресурсе, проблеме или лозунге без связной идеи.

### Границы и критерии по наличию

Использовать:

- АРТ-117 `РЕЕСТР_ОГРАНИЧЕНИЙ_ДОПУЩЕНИЙ_И_ГРАНИЧНЫХ_УСЛОВИЙ`;
- АРТ-119 `ПАКЕТ_ОГРАНИЧЕНИЙ_ДОПУЩЕНИЙ_И_ГРАНИЦ_ЗАДАЧИ`;
- АРТ-120 `РЕЕСТР_КРИТЕРИЕВ_УСПЕХА_И_МЕТРИК`;
- АРТ-121 `СПЕЦИФИКАЦИЯ_ИЗМЕРЕНИЯ_И_РАСЧЁТА_МЕТРИК`;
- АРТ-122 `МАТРИЦА_ПОКРЫТИЯ_УСПЕХА_КОМПРОМИССОВ_И_ЗАЩИТНЫХ_МЕТРИК`;
- АРТ-123 `ПАКЕТ_КРИТЕРИЕВ_УСПЕХА_И_МЕТРИК`.

Отдельные файлы этих типов могут отсутствовать, но смысловые цель, граница и обязательные ограничения должны быть известны либо получены через human gate.

### Доказательные результаты

Читать через селектор квалифицированные результаты 017–040/078–084, относящиеся к фокусной идее и вопросу. Не считать их обязательным полным набором.

### Условные пакеты предыдущей генерации

Использовать по наличию:

- АРТ-138 — пакет мозгового штурма 041;
- АРТ-141 — пакет разрешения противоречий 042;
- АРТ-144 — пакет формулировки ИКР 043;
- АРТ-146 — пакет АРИЗ 044;
- АРТ-149 — пакет вепольного анализа 045;
- АРТ-152 — пакет анализа эволюционных линий 046;
- АРТ-154 — пакет применения 76 стандартов 047;
- АРТ-156 — пакет принципов разделения 048;
- АРТ-159 — пакет ресурсного анализа 049;
- АРТ-161 — пакет оператора РВС 050;
- АРТ-164 — пакет метода маленьких человечков 051;
- АРТ-166 — пакет морфологического синтеза 052;
- АРТ-169 — пакет метода аналогий 053;
- АРТ-171 — пакет систематической модификации 054.

### Человеческий ввод

Получить или явно отметить отсутствие:

- утверждённого вопроса и границы;
- уполномоченного владельца нормативных решений;
- разрешённых человеческих/стейкхолдерских реакций;
- правил доступа, приватности, цитирования и агрегации;
- реального красного сигнала, если заявлен `FULL_SIX_HATS`.

## 2. АРТ-172 — карта параллельного мышления

Назначение: хранить прослеживаемый проход конкретной версии идеи через переключаемые режимы и отличать человеческие, машинные и доказательные вклады.

Обязательные поля:

```yaml
artifact_id: ART-172
schema_version: "0.2"
pass_id: string
focus:
  idea_id: string
  idea_version: string
  question: string
  purpose: string
  boundary: string
  source_refs: [string]
completion_mode: FULL_SIX_HATS | TASK_SUITABLE_PROFILE
execution_mode: AI-led | individual-human+AI | group | hybrid
participants:
  - participant_id: string
    source_type: human | ai | evidence | joint | human_material
    role: string
privacy_rules: [string]
planned_sequence: [blue, white, red, yellow, black, green, blue]
actual_sequence: [string]
sequence_changes:
  - from_plan: string
    to_plan: string
    reason: string
hats:
  blue: {status, iterations, entries}
  white: {status, iterations, entries}
  red: {status, iterations, entries}
  yellow: {status, iterations, entries}
  black: {status, iterations, entries}
  green: {status, iterations, entries}
machine_reaction_hypotheses: []
parking_lot: []
human_gates: []
```

Разрешённые `status` шляпы: `passed`, `repeated`, `justifiably_skipped`, `incomplete`. Для пропуска требовать `skip_reason` и `interpretation_impact`.

Каждая запись любой шляпы должна содержать:

```yaml
entry_id: string
iteration: integer
source_id: string
source_type: human | ai | evidence | joint | human_material
raw_text: string
normalized_claim: string
focus_idea_id: string
focus_idea_version: string
source_ref: string | null
```

Добавлять поля соответствующей шляпы из `method.md`.

Парковка:

```yaml
parking_id: string
raw_text: string
source_id: string
source_type: string
from_hat: string
target_hat: string
reason: string
return_status: pending | returned | unresolved
returned_entry_id: string | null
unresolved_reason: string | null
```

Human gate:

```yaml
gate_id: string
trigger: focus_change | normative_decision | red_authenticity | sensitive_interpretation | candidate_acceptance
required: boolean
reason: string
decision_owner: string | null
status: not_triggered | pending | resolved
result: string | null
```

## 3. Обновление АРТ-137

Создавать только для конкретной зелёной ветви со связным механизмом.

Обязательные поля обновления:

```yaml
idea_id: string
idea_version: string
parent_idea_id: string
parent_idea_version: string
origin_atom: "055"
origin_pass_id: string
origin_art_172_ref: string
green_entry_ids: [string]
exact_change: string
target_problem_or_job: string
proposed_mechanism: string
affected_elements: [string]
conditions: [string]
unknowns: [string]
constraints_conflicts: [string]
provenance: string
status: raw_candidate | normalized | needs_clarification | explicit_conflict | routed_to_058
```

Не создавать обновление для эмоции, преимущества, риска, вопроса, лозунга или сырого хода без механизма.

## 4. АРТ-173 — пакет многоаспектного рассмотрения

Назначение: передать следующему исполнителю самодостаточный результат 055.

Обязательные поля:

```yaml
artifact_id: ART-173
schema_version: "0.2"
pass_id: string
focus: object
completion_mode: string
execution_status: string
execution_mode: string
participants_and_sources: []
planned_and_actual_sequence: object
coverage:
  blue: {status, reason}
  white: {status, reason}
  red: {status, reason}
  yellow: {status, reason}
  black: {status, reason}
  green: {status, reason}
human_red_signal_present: boolean
art_172_ref: string
white_summary: object
red_summary: object
yellow_summary: object
black_summary: object
green_summary: object
blue_summary:
  perspective_tensions: []
  evidence_gaps: []
  unresolved_parking: []
  routes: []
art_137_updates: [string]
human_gates: []
limitations: []
interpretation_boundary: string
```

В `red_summary` хранить реальные человеческие реакции и машинные гипотезы отдельно. В `blue_summary` не хранить рейтинг или победителя.

## 5. JSON-пакет навыка

Для автоматизации использовать:

```json
{
  "atom_id": "055",
  "atom_version": "0.2",
  "execution_status": "complete_task_profile",
  "completion_mode": "TASK_SUITABLE_PROFILE",
  "execution_mode": "AI-led",
  "focus": {},
  "art_172": {},
  "art_137_updates": [],
  "art_173": {},
  "routes": [],
  "limitations": []
}
```

Проверять пакет `scripts/validate_six_hats_package.py`.

## 6. Прямые потребители

- АРТ-172 напрямую используют 057, 060 и 061; контекстно — 055–069, 016 и владелец решения.
- АРТ-173 напрямую используют 057, 060 и 061; контекстно — 056–069, 016 и владелец решения.
- Обновлённый АРТ-137 является общим межатомным интерфейсом. Его прямые потребители по У1: 036, 042–052, 054–064, 067–070, 085 и 086; контекстно он также доступен 053 и другим атомам через селектор квалифицированных результатов.
- Запросы доказательств адресовать конкретным 017–040, а не ссылаться на весь диапазон без вопроса.
- Не считать АРТ-172/173 доказательной линией самими по себе: они профилируют идею и формируют маршруты проверки.
