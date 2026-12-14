# Контракты АТОМА-021

## Оглавление

1. Входной контракт АРТ-001
2. Корневой машинный пакет
3. Контекст исполнения
4. АРТ-004
5. АРТ-005
6. АРТ-006
7. АРТ-007
8. Человеческие решения
9. Инварианты согласованности
10. Версионирование и передача

## 1. Входной контракт АРТ-001

Обязательно принимать АРТ-001 `ИССЛЕДОВАТЕЛЬСКОЕ_ЗАДАНИЕ`, материализованный АТОМОМ-016 или совместимый утверждённый экземпляр. Требовать:

- `artifact_id: "АРТ-001"`, версию, ссылку на узел маршрута и `target_atom: "021"`;
- проблему или требуемую функцию, сценарий применения, требуемый результат и зависимое решение;
- объект/единицу поиска и границы: включения, исключения, географию, горизонт актуальности и типы носителей;
- известные факты, гипотезы, идеи, неизвестности и уже известные решения с происхождением;
- технические/организационные ограничения, доступы, разрешённые источники и правила обращения с данными;
- ожидаемые АРТ-004–007, критерий достаточности и владельца человеческих решений.

Не исполнять полный поиск при нечитаемом АРТ-001. Не достраивать критичные ограничения из памяти или соседних атомов. Разрешать подготовительный статус `qualifying` до утверждения профиля.

Машинное представление:

```json
{
  "artifact_id": "АРТ-001",
  "version": "1",
  "route_node_ref": "016:node-021",
  "target_atom": "021",
  "problem_or_required_function": "найти внешний механизм для функции",
  "application_scenario": "где и кем он будет использоваться",
  "intended_result": "длинный и короткий список кандидатов",
  "supported_decision": "что будет решаться после скаутинга",
  "scope": {
    "inclusions": ["классы решений"],
    "exclusions": ["явно исключённые классы"],
    "geography": "целевые юрисдикции или global",
    "horizon": "дата среза/горизонт актуальности",
    "carrier_types": ["technology", "startup"]
  },
  "known_items": [
    {
      "type": "known_solution",
      "statement": "известный ранее кандидат",
      "provenance": "человек/артефакт/источник"
    }
  ],
  "constraints": ["жёсткое ограничение"],
  "allowed_sources": ["public_web"],
  "provided_inputs": [],
  "expected_outputs": ["АРТ-004", "АРТ-005", "АРТ-006", "АРТ-007"],
  "sufficiency_criterion": "условие достаточности для решения",
  "owner": "роль или человек"
}
```

## 2. Корневой машинный пакет

Использовать UTF-8 JSON:

```json
{
  "schema_version": "0.3",
  "atom": "021",
  "status": "complete",
  "search_mode": "targeted",
  "execution_profile": "standalone",
  "execution_context": {},
  "art_001": {},
  "art_004": {},
  "art_005": {},
  "art_006": {},
  "art_007": {},
  "human_gates": {}
}
```

Допустимые `status`:

`qualifying`, `scoping`, `designing_search`, `searching`, `expanding`, `normalizing`, `filtering`, `confirming`, `comparing`, `shortlisting`, `pending_human_approval`, `blocked_inputs`, `blocked_access`, `scope_change_required`, `not_applicable`, `partial`, `blocked`, `complete`.

Допустимые `search_mode`: `targeted`, `exploratory`.

Допустимые `execution_profile`: `standalone`, `pb001_disrupt`, `pb002_quarterly_trends`, `pb003_innovation_potential`.

## 3. Контекст исполнения

`execution_context`:

```json
{
  "run_id": "TS-2026-001",
  "research_date": "2026-08-26",
  "date_cutoff": "2026-08-26",
  "owner": "роль или человек",
  "purpose": "зачем выполняется скаутинг",
  "supported_decision": "какое решение поддерживается",
  "criticality": "medium",
  "input_artifacts": [{"artifact_id": "АРТ-001", "version": "1"}],
  "tool_access": ["public_web"],
  "access_limitations": [],
  "content_handling_constraints": [],
  "previous_package_ref": null,
  "delta_policy": "not_applicable",
  "limitations": []
}
```

Требовать `date_cutoff` для изменчивого внешнего поля. `previous_package_ref` использовать при обновлении/квартальном delta. Не переписывать старый пакет; выпускать новую версию.

## 4. АРТ-004 — реестр источников

Переиспользовать общую схему АРТ-004 вместе с 002/017/022/023 и другими совместимыми поисковыми атомами. Не создавать специализированный почти-дубликат только для технологий.

```json
{
  "artifact_id": "АРТ-004",
  "version": "1",
  "sources": [
    {
      "source_id": "SRC-001",
      "title_or_description": "Официальная техническая документация",
      "bibliographic_or_document_details": "издатель, дата, версия",
      "locator_or_identifier": "https://example.com/doc",
      "accessed_at": "2026-08-26",
      "source_class": "developer_technical_documentation",
      "roles": ["discovery", "confirmation"],
      "suitability": "suitable",
      "confirmed_candidate_ids": ["CAND-001"],
      "confirmed_properties": ["поддерживаемая функция"],
      "caveats": []
    }
  ]
}
```

Допустимые `roles`: `discovery`, `confirmation`. Разрешать обе роли одновременно.

Рекомендуемые `source_class`:

- `peer_reviewed_primary`, `scientific_database`, `patent_record`;
- `official_registry_or_certification`, `developer_technical_documentation`;
- `startup_or_technology_catalog`, `venture_or_deal_database`;
- `university_or_accelerator_portfolio`, `conference_program`, `industry_catalog`;
- `expert_network`, `company_primary`, `independent_research`, `news_or_press`, `search_result`, `other_defined`.

Допустимые `suitability`: `suitable`, `suitable_with_caveat`, `discovery_only`, `do_not_use`.

Источник с `discovery_only` не должен быть единственным подтверждением значимого свойства кандидата короткого списка. `confirmed_properties` описывает только реально подтверждённые данным материалом свойства.

## 5. АРТ-005 — журнал поиска

Переиспользовать общую схему АРТ-005. Точный синтаксис технологических, патентных или каталожных запросов хранить внутри `query`/`constraints`, не создавать отдельный журнал 021.

```json
{
  "artifact_id": "АРТ-005",
  "version": "1",
  "searches": [
    {
      "search_id": "SEARCH-001",
      "search_field_id": "FIELD-001",
      "executed_at": "2026-08-26",
      "channel_or_database": "поисковая поверхность",
      "query": "точная формулировка",
      "constraints": ["период", "язык"],
      "result_count": 120,
      "selection_rule": "что включалось",
      "included_count": 8,
      "iteration_type": "primary",
      "new_terms_or_links": ["новый термин"],
      "comments": "ограничения интерфейса/результата"
    }
  ]
}
```

Допустимые `iteration_type`: `primary`, `expansion`, `targeted_confirmation`, `gap_closure`.

`result_count` и `included_count` хранить числом или `null`, если инструмент не показывает значение. Не выдумывать числа. При `complete` требовать хотя бы одну запись `expansion`.

## 6. АРТ-006 — реестр технологических кандидатов

Хранить доказательства ссылками непосредственно в строках кандидатов. АРТ-003 `МАТРИЦА_ДОКАЗАТЕЛЬСТВ` не входит в контракт 021: его единица — утверждение, тогда как единица АРТ-006 — кандидат относительно критериев.

```json
{
  "artifact_id": "АРТ-006",
  "version": "1",
  "candidates": [
    {
      "candidate_id": "CAND-001",
      "entity_type": "startup_solution",
      "technology_class": "класс технологии",
      "technology_or_solution": "конкретная реализация",
      "carrier_organization": "организация-носитель",
      "identity": {
        "official_name": "официальное имя",
        "official_domain_or_registry": "example.com",
        "jurisdiction": "unknown",
        "dedup_key": "example.com|product"
      },
      "required_function_or_scenario": "что должно быть выполнено",
      "mandatory_criteria": [
        {
          "criterion_id": "MUST-001",
          "criterion": "жёсткое условие",
          "status": "pass",
          "evidence_source_ids": ["SRC-001"],
          "notes": ""
        }
      ],
      "comparative_criteria": [
        {
          "criterion_id": "CMP-001",
          "criterion": "сравнительный параметр",
          "assessment": "strong",
          "confidence": "medium",
          "weight": null,
          "evidence_source_ids": ["SRC-001"],
          "notes": ""
        }
      ],
      "confirming_source_ids": ["SRC-001"],
      "evidence_confidence": "medium",
      "maturity_signals": ["сигнал без формального TRL"],
      "geography_and_availability": "доступность и ограничения",
      "technical_fit": "fit",
      "organizational_readiness": "unknown",
      "status": "shortlist",
      "exclusion_reason": null,
      "data_gaps": ["коммерческие условия не проверены"],
      "next_check": "техническое испытание"
    }
  ]
}
```

Допустимые `entity_type`:

`technology_class`, `concrete_solution`, `startup_solution`, `company_solution`, `research_output`, `open_source_project`, `other_defined`.

Допустимые статусы обязательного критерия: `pass`, `fail`, `unknown`, `not_applicable`.

Допустимые `confidence`: `low`, `medium`, `high`, `unknown`. Допустимые `technical_fit`: `fit`, `partial_fit`, `not_fit`, `unknown`. Допустимые `organizational_readiness`: `ready_signal`, `partial_signal`, `not_ready_signal`, `unknown`, `not_applicable`.

Допустимые `status`: `longlist`, `shortlist`, `reserve`, `excluded`.

Инварианты кандидата:

- `shortlist` допускает только `pass`/`not_applicable` по обязательным критериям; `unknown` остаётся в `reserve` до доказательства или версионированного изменения критерия;
- `excluded` обязан иметь `exclusion_reason`;
- `shortlist` обязан иметь подтверждающий источник, пробелы и `next_check`;
- стартап обязан иметь независимые `technical_fit` и `organizational_readiness`;
- `weight` разрешён только при утверждённых критериях/весах; отсутствие веса не заменять нулём;
- `maturity_signals` не превращать в формальный TRL.

## 7. АРТ-007 — пакет технологического скаутинга

```json
{
  "artifact_id": "АРТ-007",
  "version": "1",
  "search_passport": {
    "search_mode": "targeted",
    "execution_profile": "standalone",
    "scope_summary": "граница поиска",
    "required_function": "требуемая функция",
    "search_fields": ["FIELD-001"],
    "mandatory_criteria_ids": ["MUST-001"],
    "comparative_criteria_ids": ["CMP-001"],
    "channels_planned": ["channel-a"],
    "channels_completed": ["channel-a"],
    "channels_unavailable": []
  },
  "landscape_overview": "обнаруженные классы и структура поля",
  "candidate_registry_ref": "АРТ-006",
  "source_registry_ref": "АРТ-004",
  "search_log_ref": "АРТ-005",
  "shortlist_candidate_ids": ["CAND-001"],
  "reserve_candidate_ids": [],
  "exclusion_summary": "основные причины исключения",
  "stopping_rule": {
    "required_fields_covered": true,
    "mandatory_channels_covered_or_documented": true,
    "expansion_iteration_completed": true,
    "diminishing_returns_observed": true,
    "shortlist_evidence_sufficient_for_primary_selection": true,
    "residual_uncertainties_routed": true,
    "coverage_claim": "sufficient_for_current_decision_not_exhaustive",
    "rationale": "почему поиск можно остановить"
  },
  "limitations": [],
  "open_questions": [],
  "recommended_next_checks": ["техническое испытание"],
  "routes": [
    {
      "target_atom": "087",
      "candidate_ids": ["CAND-001"],
      "question": "оценить готовность в заданной среде",
      "reason": "скаутинг не присваивает TRL"
    }
  ],
  "no_shortlist_reason": null,
  "handoff_status": "ready"
}
```

Допустимые `handoff_status`: `draft`, `partial`, `blocked`, `pending_human_approval`, `ready`.

Разрешать пустой короткий список, если выполнен достаточный поиск и заполнен `no_shortlist_reason`. Не создавать фиктивного кандидата ради формального выхода.

Не назначать «предварительного победителя» из резерва. Без утверждённых весов общий порядок не материализуется: АРТ-007 показывает покритериальные различия. При утверждённых весах разрешён лидер первичного сравнения, но не победитель/выбранный поставщик; окончательный выбор остаётся следующему решенческому контуру.

## 8. Человеческие решения

```json
{
  "profile_approval": {
    "status": "approved",
    "decided_by": "владелец",
    "decided_at": "2026-08-26",
    "notes": ""
  },
  "criteria_approval": {
    "status": "approved",
    "weights_approved": false,
    "decided_by": "владелец",
    "decided_at": "2026-08-26",
    "notes": ""
  },
  "shortlist_approval": {
    "status": "approved_with_changes",
    "decided_by": "владелец",
    "decided_at": "2026-08-26",
    "notes": ""
  },
  "escalations": [
    {
      "issue_id": "HG-001",
      "trigger": "weight_sensitivity",
      "description": "порядок кандидатов меняется",
      "status": "resolved",
      "decision": "не выбирать победителя автоматически"
    }
  ]
}
```

Допустимые статусы утверждения: `pending`, `approved`, `approved_with_changes`, `rejected`, `not_required`. Для `complete` три основные точки должны быть `approved` или `approved_with_changes`.

Триггеры эскалации: `criteria_conflict`, `mandatory_data_missing`, `weight_sensitivity`, `scope_change`, `identity_conflict`, `source_conflict`, `strategic_risk`, `ethical_risk`, `legal_risk`, `other_defined`.

## 9. Инварианты согласованности

Перед `complete` проверять:

- все ссылки на источники существуют в АРТ-004;
- все записи короткого списка/резерва существуют в АРТ-006 и имеют соответствующий статус;
- `dedup_key` кандидатов уникальны либо конфликт явно не разрешён и пакет не `complete`;
- АРТ-005 содержит первичный и расширяющий проход;
- критерии АРТ-006 принадлежат профилю АРТ-007;
- `weight != null` встречается только при `weights_approved: true`;
- все маршруты ссылаются на существующих кандидатов;
- правило остановки выполнено и не заявляет полноту открытого мира;
- короткий список утверждён человеком или честно отсутствует с причиной.

## 10. Версионирование и передача

Хранить версию каждого артефакта и входного АРТ-001. При изменении профиля, критериев, даты среза или доступных каналов создавать новую версию, не переписывать прошлое.

Для `pb002_quarterly_trends` сопоставлять кандидатов с предыдущим пакетом и хранить изменения: `new`, `strengthened`, `weakened`, `confirmed`, `refuted`, `retired`, `unchanged`. Не требовать delta-поля в обычном `standalone`.

Передавать минимально самодостаточный комплект АРТ-004–007. Следующий атом обязан наследовать границы доказательств: наличие в коротком списке не доказывает патентную свободу, TRL, безопасность, соответствие требованиям, коммерческую ценность или оптимальность.
