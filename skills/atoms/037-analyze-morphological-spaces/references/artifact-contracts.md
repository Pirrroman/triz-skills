# Контракты артефактов АТОМ-037

## Содержание

1. Общие правила
2. АРТ-042
3. АРТ-043
4. АРТ-044
5. Минимальный JSON-пакет

## 1. Общие правила

Контракт сверён с АТОМОМ-037 версии 1.1: АРТ-042/043 имеют версию схемы 0.3, АРТ-044 — 0.1.

Использовать устойчивые ИД и версии. Не смешивать подтверждённые факты, экспертные решения, гипотезы ИИ и неизвестности. Визуальная матрица не заменяет машиночитаемую модель.

Общий тип АРТ-042/043 используется 037 и 052 только с обязательным полем `mode`. Для этого навыка допустим только `problem_configuration_space`.

Различать вычислительную проекцию и пакет передачи. `solve_morphology.py` принимает минимальные поля, нужные для воспроизводимого перебора; `validate_morphology_package.py` проверяет полный семантический контракт АРТ-042/043/044.

## 2. АРТ-042 — МОРФОЛОГИЧЕСКАЯ_МОДЕЛЬ

Обязательные поля:

- `model_id`, `version`, `mode`, `purpose`;
- `boundary.unit`, `boundary.inclusions`, `boundary.exclusions`, `boundary.abstraction_level`;
- `dimensions[]`: ИД, имя, определение, роль, уровень, кардинальность;
- `dimensions[].values[]`: ИД, метка, определение, происхождение, статус;
- `nominal_size`, воспроизводимо рассчитанный по кардинальностям;
- `constraints[]`: ИД, вид, селекторы, тип основания, объяснение, происхождение/владелец, статус;
- `unassessed_pairs[]`: ИД, два селектора, причина отсутствия оценки и владелец проверки;
- `uncovered_areas` и `disputed_constraints`;
- `computation`: имя/версия решателя, среда и правило генерации.

Селектор состояния записывать как `dimension_id:value_id`.

Поддерживаемые вычислительным скриптом виды ограничений:

- `forbid`: исключить конфигурацию, содержащую все `if_all`;
- `conditional`: оставить конфигурацию условной при совпадении `if_all`;
- `require_all`: если присутствуют все `if_all`, потребовать все `then_all`.

Ограничение с тремя и более селекторами является допустимым ограничением высокого порядка.

Для `conditional` дополнительно хранить непустое поле `condition`. Неоценённую пару задавать объектом `{"id": "U1", "selectors": ["D1:V1", "D2:V2"], "basis": "Требуется экспертиза", "owner": "Эксперт домена"}`.

## 3. АРТ-043 — РЕЕСТР_МОРФОЛОГИЧЕСКИХ_КОНФИГУРАЦИЙ

На уровне реестра хранить `complete_evaluation`, `complete_enumeration`, `materialization_rule` и `materialized_count`.

Для каждой строки хранить:

- `configuration_id`;
- ссылку на ИД/версию/режим АРТ-042;
- `selections`: выбранные значения по каждому измерению;
- способ генерации;
- статус `admissible`, `conditional`, `unassessed` или `incompatible`;
- сработавшие ограничения и условия;
- ручные корректировки и экспертный статус;
- целевой следующий атом; для черновика до утверждения допускается `null`.

Не трактовать строку автоматически как сценарий, идею или инженерную концепцию.

## 4. АРТ-044 — ПАКЕТ_МОРФОЛОГИЧЕСКОГО_АНАЛИЗА

Пакет должен включать:

- цель, режим, границу и единицу;
- логику декомпозиции и словарь измерений/состояний;
- ссылку или вложенную АРТ-042;
- номинальный размер и статистику совместимости;
- ограничения высокого порядка;
- точный/оценочный сокращённый размер;
- правило материализации и ссылку/вложенную АРТ-043;
- контроль покрытия, редундантности и осиротевших значений;
- спорные и неоценённые сочетания;
- решения человека и ограничения полноты;
- маршрут в 036/040/052/067/069, через селектор квалифицированных результатов в 080 или другой атом;
- статус исполнения.

В `analysis.space_summary` хранить номинальный и сокращённый размеры, признак точности сокращённого размера и числа допустимых, условных, неоценённых и несовместимых конфигураций. В черновике ещё не рассчитанные значения допускаются как `null`; в готовом пакете они должны быть точными числами и согласовываться с номинальным размером.

Для результата PB-001/PB1-N033 дополнительно хранить `analysis.playbook_context`: `playbook_id`, `playbook_version`, `node_id`, `inclusion_decision`, основание включения, точную ссылку на входной АРТ-001 и семантику будущих условий. В готовом пакете `transition_result` равен `EVIDENCE_STREAM`, а в `next_routes` присутствует 080. В блокированном черновике при отсутствующей трассировке `input_artifact_ref` и `transition_result` равны `null`; заглушка не считается ссылкой.

## 5. Минимальный JSON-пакет

```json
{
  "schema_version": "1.1",
  "atom": "037",
  "execution_status": "draft_pending_human_validation",
  "model": {
    "model_id": "MORPH-001",
    "version": "0.1",
    "mode": "problem_configuration_space",
    "purpose": "Структурировать клиентские ситуации",
    "boundary": {
      "unit": "Одна клиентская ситуация",
      "inclusions": ["Рабочие ситуации доступа"],
      "exclusions": ["Техническая архитектура решения"],
      "abstraction_level": "problem_context"
    },
    "dimensions": [
      {
        "id": "D1",
        "name": "Роль",
        "definition": "Роль пользователя в ситуации",
        "role": "Аналитический аспект ситуации",
        "level": "problem_context",
        "cardinality": {"min": 1, "max": 1},
        "values": [
          {
            "id": "V1",
            "label": "Бухгалтер",
            "definition": "Пользователь-бухгалтер",
            "origin": {"type": "source", "ref": "SRC-1"},
            "status": "candidate"
          }
        ]
      }
    ],
    "nominal_size": 1,
    "constraints": [],
    "unassessed_pairs": [],
    "uncovered_areas": [],
    "disputed_constraints": [],
    "computation": {
      "solver_name": "solve_morphology.py",
      "solver_version": "1.1",
      "environment": "Python 3",
      "generation_rule": "deterministic_depth_first_lexicographic"
    }
  },
  "registry": {
    "complete_evaluation": false,
    "complete_enumeration": false,
    "materialization_rule": "deterministic_lexicographic_prefix",
    "materialized_count": 0,
    "configurations": []
  },
  "analysis": {
    "limitations": ["Семантика требует экспертного подтверждения"],
    "human_decisions": [],
    "next_routes": ["036"],
    "space_summary": {
      "nominal_size": 1,
      "reduced_size": null,
      "reduced_size_exact": false,
      "admissible_count": null,
      "conditional_count": null,
      "unassessed_count": null,
      "incompatible_count": null
    },
    "quality_checks": {
      "coverage": "pending",
      "redundancy": "pending",
      "orphan_values": [],
      "constraint_pressure": "pending"
    }
  }
}
```

Передавать скрипту `solve_morphology.py` либо объект `model`, либо весь пакет с верхнеуровневым полем `model`. Результат решателя помещать в `registry` и вычислительную часть `analysis` без уничтожения исходной модели.
