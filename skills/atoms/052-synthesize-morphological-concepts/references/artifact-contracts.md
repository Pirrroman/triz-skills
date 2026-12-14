# Контракты артефактов АТОМА-052

## Содержание

1. Общие правила
2. АРТ-042
3. АРТ-043
4. АРТ-165
5. Обновление АРТ-137
6. АРТ-166
7. Минимальный JSON-пакет

## 1. Общие правила

Использовать контракт АТОМА-052 версии 0.1. В исходной базе АРТ-042/043 имеют рабочую схему 0.3, АРТ-137 — 1.6, АРТ-165/166 — 0.1.

Сохранять устойчивые ИД, версии, происхождение и эпистемический статус. Разделять:

- вычислительную модель АРТ-042;
- формальные конфигурации АРТ-043;
- инженерную интеграцию АРТ-165;
- цельные идеи АРТ-137;
- пакет передачи АРТ-166.

Не перезаписывать сырой кортеж после интерфейсного ремонта. Все добавленные функции, адаптеры и ресурсы хранить в АРТ-165.

`enumerate_solution_space.py` проверяет вычислительную проекцию АРТ-042 и создаёт реестр АРТ-043. `validate_synthesis_package.py` проверяет полный семантический контракт и трассировку.

## 2. АРТ-042 — МОРФОЛОГИЧЕСКАЯ_МОДЕЛЬ

Обязательные поля:

- `model_id`, `version`, `mode: solution_space`, `purpose`;
- `boundary.unit`, `boundary.target_result`, `boundary.architecture_level`, `boundary.inclusions`, `boundary.exclusions`;
- `dimensions[]`: ИД, имя, определение, функция/аспект, уровень, кардинальность;
- `dimensions[].values[]`: ИД, метка, принцип реализации, происхождение, доказательный статус;
- `nominal_size`, рассчитанный по кардинальностям;
- `constraints[]`: ИД, вид, селекторы, тип основания, объяснение, происхождение/владелец, статус;
- `unassessed_pairs[]`: ИД, два селектора, причина и владелец проверки;
- `uncovered_functions`, `disputed_constraints`;
- `computation`: решатель, версия, среда и правило генерации.

Селектор записывать как `dimension_id:value_id`.

Поддерживаемые вычислительным скриптом виды ограничений:

- `forbid`: исключить конфигурацию, содержащую все `if_all`;
- `conditional`: оставить конфигурацию условной при совпадении `if_all`; хранить непустое `condition`;
- `require_all`: при наличии всех `if_all` потребовать все `then_all`.

Сочетание с тремя и более селекторами считать ограничением высокого порядка.

Происхождение значения хранить объектом, например `{"type": "atom_result", "ref": "АРТ-157@0.2"}` или `{"type": "ai_hypothesis", "ref": "session-17"}`. Доказательный статус не повышать автоматически.

## 3. АРТ-043 — РЕЕСТР_МОРФОЛОГИЧЕСКИХ_КОНФИГУРАЦИЙ

На уровне реестра хранить:

- `complete_evaluation` — весь номинальный простор оценён либо отсечён;
- `complete_enumeration` — все жизнеспособные конфигурации материализованы;
- `materialization_rule`;
- `materialized_count`;
- `configurations[]`.

Для каждой конфигурации хранить:

- `configuration_id`;
- ссылку на `model_id`, `version`, `mode`;
- `selections`: выбранные значения по каждой оси;
- `generation_method`;
- статус `admissible`, `conditional`, `unassessed` или `incompatible`;
- сработавшие условные ограничения и неоценённые пары;
- `manual_adjustments`, `expert_status`;
- `integration_status`: `raw_tuple`, `integration_planned`, `integrated`, `requires_repair` или `rejected`;
- `synthesis_branch_ref` после открытия АРТ-165;
- `target_next_atom` при маршрутизации.

Не трактовать строку реестра как идею, механизм или доказанно осуществимую систему.

## 4. АРТ-165 — КАРТА_СИНТЕЗА_МОРФОЛОГИЧЕСКИХ_КОНЦЕПЦИЙ

На уровне карты хранить `map_id`, `version` и `branches[]`.

Для каждой ветви хранить:

- `branch_id`, `configuration_ref`, `model_ref`;
- `target_result`;
- `selected_principles`, совпадающие с исходной АРТ-043;
- `interaction_sequence` и `architecture`;
- `missing_interfaces`;
- `bridging_functions` и добавленные механизмы;
- `added_resources`;
- `arising_contradictions` и критические зависимости;
- `new_assumptions`;
- `technical_claims[]` с доказательным статусом и маршрутом проверки;
- статус `raw_tuple`, `requires_repair`, `integrated_concept`, `needs_validation` или `rejected`;
- `rejection_reason` для отклонённой ветви;
- `concept_ref` только для связной концепции;
- `human_decisions`;
- `next_routes`.

`selected_principles` не изменять при ремонте. Новые элементы хранить в `bridging_functions` и `added_resources`.

`technical_claims[]` должен содержать `claim`, `evidence_status` и `verification_route`. Для подтверждённого утверждения `verification_route` может быть `null`; для гипотезы или неизвестного свойства маршрут обязателен.

## 5. Обновление АРТ-137 — РЕЕСТР_ИДЕЙ_РЕШЕНИЯ

Каждая запись `concept_registry_updates[]` должна содержать:

- `idea_id`, `branch_ref`, `configuration_ref`;
- исходную и нормализованную формулировку;
- `idea_type: concept` либо другой точный тип цельного механизма;
- `mechanism`;
- целевой результат;
- условия, неизвестности и доказательный статус;
- происхождение `atom: 052`;
- `next_routes`.

Не хранить внутри 052 финальные баллы, ранг, победителя или скрытое предпочтение. Оценка и выбор принадлежат 058–069/085.

## 6. АРТ-166 — ПАКЕТ_МОРФОЛОГИЧЕСКОГО_СИНТЕЗА

Пакет должен включать:

- `schema_version: 0.1`, `atom: 052`, `execution_status`;
- цель, границу и единицу концепции через АРТ-042;
- ссылку или вложенную АРТ-042;
- размер пространства и статистику вычисления;
- ссылку или вложенную АРТ-043;
- АРТ-165 с интегрированными и незавершёнными ветвями;
- обновления АРТ-137;
- `analysis.limitations`, `human_decisions`, `next_routes`;
- `analysis.space_summary`;
- `analysis.quality_checks`;
- playbook-контекст при исполнении PB1-N041.

В `analysis.space_summary` хранить номинальный и сокращённый размеры, точность сокращённого размера и числа допустимых, условных, неоценённых и несовместимых конфигураций.

В `analysis.quality_checks` хранить:

- `axis_semantics`;
- `origin_traceability`;
- `coverage`;
- `redundancy`;
- `orphan_values`;
- `constraint_pressure`;
- `higher_order_constraints`;
- `integration_traceability`;
- `hidden_ranking_absent`.

Для PB-001/PB1-N041 дополнительно хранить `analysis.playbook_context`: `playbook_id`, `playbook_version`, `node_id`, решение и основание включения, точную ссылку на входной АРТ-001/133/134, наличие прототипируемой концепции и следующий узел.

## 7. Минимальный JSON-пакет

```json
{
  "schema_version": "0.1",
  "atom": "052",
  "execution_status": "draft_pending_human_validation",
  "model": {
    "model_id": "SOL-MORPH-001",
    "version": "0.1",
    "mode": "solution_space",
    "purpose": "Синтезировать варианты агента обработки документов",
    "boundary": {
      "unit": "Одна целостная концепция агента",
      "target_result": "Обнаруживать и разбирать зависшие документы",
      "architecture_level": "service_mechanism",
      "inclusions": ["Получение событий", "Диагностика", "Воздействие"],
      "exclusions": ["Финальный выбор", "Промышленная реализация"]
    },
    "dimensions": [
      {
        "id": "F1",
        "name": "Получение событий",
        "definition": "Принцип получения изменений документов",
        "function_or_aspect": "Получать изменения",
        "level": "service_mechanism",
        "cardinality": {"min": 1, "max": 1},
        "values": [
          {
            "id": "V1",
            "label": "Поток событий",
            "definition": "Подписка на последовательность событий",
            "origin": {"type": "source", "ref": "SRC-1"},
            "evidence_status": "confirmed_available"
          }
        ]
      }
    ],
    "nominal_size": 1,
    "constraints": [],
    "unassessed_pairs": [],
    "uncovered_functions": [],
    "disputed_constraints": [],
    "computation": {
      "solver_name": "enumerate_solution_space.py",
      "solver_version": "0.1",
      "environment": "Python 3",
      "generation_rule": "deterministic_depth_first_lexicographic"
    }
  },
  "registry": {
    "complete_evaluation": true,
    "complete_enumeration": true,
    "materialization_rule": "all_viable_configurations",
    "materialized_count": 1,
    "configurations": [
      {
        "configuration_id": "CFG-001",
        "model_ref": {"model_id": "SOL-MORPH-001", "version": "0.1", "mode": "solution_space"},
        "selections": {"F1": ["V1"]},
        "status": "admissible",
        "conditional_constraint_ids": [],
        "unassessed_pairs": [],
        "generation_method": "deterministic_depth_first_lexicographic",
        "manual_adjustments": [],
        "expert_status": "pending_review",
        "integration_status": "integration_planned",
        "synthesis_branch_ref": "BR-001",
        "target_next_atom": null
      }
    ]
  },
  "synthesis_map": {
    "map_id": "SYN-001",
    "version": "0.1",
    "branches": [
      {
        "branch_id": "BR-001",
        "configuration_ref": "CFG-001",
        "model_ref": "SOL-MORPH-001@0.1",
        "target_result": "Обнаруживать и разбирать зависшие документы",
        "selected_principles": {"F1": ["V1"]},
        "interaction_sequence": [],
        "architecture": "Черновик",
        "missing_interfaces": ["Авторизация и права"],
        "bridging_functions": [],
        "added_resources": [],
        "arising_contradictions": [],
        "new_assumptions": [],
        "technical_claims": [],
        "status": "requires_repair",
        "rejection_reason": null,
        "concept_ref": null,
        "human_decisions": [],
        "next_routes": ["053"]
      }
    ]
  },
  "concept_registry_updates": [],
  "analysis": {
    "limitations": ["Требуется предметная проверка интерфейсов"],
    "human_decisions": [],
    "next_routes": ["053"],
    "space_summary": {
      "nominal_size": 1,
      "reduced_size": 1,
      "reduced_size_exact": true,
      "admissible_count": 1,
      "conditional_count": 0,
      "unassessed_count": 0,
      "incompatible_count": 0
    },
    "quality_checks": {
      "axis_semantics": "pending",
      "origin_traceability": "pass",
      "coverage": "pending",
      "redundancy": "pass",
      "orphan_values": [],
      "constraint_pressure": "pass",
      "higher_order_constraints": "not_applicable",
      "integration_traceability": "pending",
      "hidden_ranking_absent": true
    }
  }
}
```

Передавать `enumerate_solution_space.py` либо объект `model`, либо весь пакет с полем `model`. Результат решателя переносить в `registry` и `analysis.space_summary`, не уничтожая модель и семантические решения.
