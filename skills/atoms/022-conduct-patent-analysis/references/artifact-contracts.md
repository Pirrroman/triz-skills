# Контракты артефактов АТОМА-022

## Оглавление

1. Общие правила
2. Вход АРТ-001
3. Условный вход АРТ-006
4. Выход АРТ-004
5. Выход АРТ-005
6. Выход АРТ-008
7. Выход АРТ-009
8. Выход АРТ-010
9. Машинный пакет JSON
10. Совместимость с контрактами стандарта 1.14

## 1. Общие правила

- Сохранять у каждого артефакта `artifact_id`, `artifact_type`, `schema_version`, `artifact_version`, `created_at`, `created_by`, `source_input_refs` и `status`.
- Ссылаться на конкретные версии входов; не переписывать исторический пакет при повторном проходе.
- Хранить изменяемые статусы вместе с датой среза.
- Не смешивать `unknown`, `not_applicable`, `not_found`, `not_checked` и отрицательный результат.
- Сохранять источники/локаторы так, чтобы другой исполнитель мог проверить строку.
- Патентный документ хранить в АРТ-008, а не дублировать в АРТ-004. АРТ-004 использовать для непатентных, контекстных и иных внешних источников.

## 2. Вход АРТ-001

`ИССЛЕДОВАТЕЛЬСКОЕ_ЗАДАНИЕ` обязательно должно содержать:

- `artifact_id`, `artifact_version`, `target_atom: "022"`;
- `mode`: `patent_landscape`, `prior_art`, `preliminary_fto` или `combined`;
- `technical_object`: конкретный технический объект/поле;
- `purpose`: зачем нужен анализ;
- `dependent_decision`: решение, которое зависит от результата;
- `owner`: человек/роль, утверждающие режим и результат;
- `completion_criteria`: минимальный достаточный результат;
- `allowed_sources_and_tools`, `access_constraints`, `data_handling_constraints`;
- `known_patent_documents`, `known_non_patent_sources`, `internal_constraints` при наличии.

Режимные поля:

- landscape: `technical_boundaries`, `period`, `analysis_unit`;
- prior art: `essential_features`, `critical_date`;
- preliminary FTO: `concrete_product_or_process`, `jurisdictions`, `status_as_of` или `time_horizon`;
- combined: `submodes[]` с отдельными вопросами и критериями готовности, а в машинном пакете — `scope.submode_scopes.<mode>` с режимными полями каждой ветви.

Если существенное поле отсутствует, возвращать `blocked_inputs`; не заполнять его догадкой и не создавать фиктивные ИД/версии «чернового АРТ-001».

## 3. Условный вход АРТ-006

`РЕЕСТР_ТЕХНОЛОГИЧЕСКИХ_КАНДИДАТОВ` от АТОМА-021 использовать для:

- выбора конкретных технологий/организаций для углубления;
- переноса уже подтверждённой функции, сценария, критериев и источников;
- формирования семенных документов/заявителей;
- адресной передачи вопросов, которые 021 не может решить без патентного анализа.

Проверять `artifact_version`, границы, дату среза, доказательность кандидата и совместимость с АРТ-001. Не считать статус shortlist доказательством патентоспособности или FTO.

## 4. Выход АРТ-004

`РЕЕСТР_ИСТОЧНИКОВ_ИССЛЕДОВАНИЯ` применять к непатентным/контекстным источникам.

Поля записи:

- `source_id`;
- `title` и библиографические/документные сведения;
- `url_or_persistent_id`;
- `accessed_at` для изменяемых материалов;
- `source_class`: `scientific`, `standard`, `technical_documentation`, `official_register`, `context`, `other`;
- `role`: `non_patent_prior_art`, `context`, `method`, `status_confirmation`, `other`;
- `fitness`: `primary`, `confirmatory`, `discovery_only`, `limited`;
- `caveats`;
- `supports`: идентификаторы выводов/признаков.

Для патентного документа роль источника и официальный URL хранить в АРТ-008. Не создавать дубли только ради заполнения АРТ-004.

## 5. Выход АРТ-005

`ЖУРНАЛ_ПОИСКА` — источник истины по фактически выполненному поиску.

Поля записи:

- `search_id`, `iteration`, `run_at`;
- `database` и `database_role`: `discovery`, `analytics`, `official_status`;
- `coverage` и `access_limitations`;
- `query_language`;
- `exact_query` с точным синтаксисом базы;
- `terms`, `ipc`, `cpc`, `fields`, `date_filters`, `jurisdiction_filters`;
- `result_count` или `unknown`, `selection_rule`, `included_count`;
- `expansion_from` и `notes`.

Не восстанавливать запрос постфактум. Если инструмент не показывает точный синтаксис, фиксировать его доступное представление и ограничение воспроизводимости.

## 6. Выход АРТ-008

`РЕЕСТР_ПАТЕНТНЫХ_СЕМЕЙ` — нормализованный объектный корпус.

Поля семейства:

- `family_id`, `family_definition`, `representative_publication`;
- `title`, `technical_theme`, `relevance_status`;
- `earliest_priority_date`, `earliest_priority_number`;
- `applicants_original`, `applicants_normalized`, `current_owners_normalized`;
- `inventors`;
- `ipc`, `cpc`;
- `documents[]`;
- `relevant_claims_or_passages`;
- `inclusion_reason`, `exclusion_reason`;
- `source_search_ids`, `analytical_notes`.

Поля `documents[]`:

- `document_id`, `publication_number`, `application_number`, `grant_number` при наличии;
- `document_type`: `application`, `publication`, `grant`, `other`;
- `jurisdiction`;
- `filing_date`, `publication_date`, `grant_date`, `expiry_date` при наличии;
- `legal_status`, `status_as_of`, `status_source_url`, `status_source_type`;
- `claims_basis`: номер/версия релевантной формулы или `not_reviewed`;
- `official_url`;
- `pending_claims: true|false|unknown`;
- `translation_basis`: `original`, `official_translation`, `machine_navigation`, `unknown`.

Для preliminary FTO существенный документ должен иметь конкретную юрисдикцию, дату статуса и официальный источник. Статус на уровне семейства не заменяет поля документа.

## 7. Выход АРТ-009

`МАТРИЦА_СОПОСТАВЛЕНИЯ_ПАТЕНТНЫХ_ПРИЗНАКОВ` содержательно обязательна для prior art и preliminary FTO.

Поля записи:

- `mapping_id`, `feature_id`, `feature_text`;
- `family_id`, `document_id`;
- `mode`;
- `claim_or_disclosure_location`;
- `mapping_status`: `explicit`, `partial`, `absent`, `ambiguous`;
- `verbatim_locator` и короткое допустимое извлечение/парафраз;
- `technical_comment`;
- `confidence`: `high`, `medium`, `low`;
- `requires_specialist_review`;
- `review_question` при необходимости;
- `source_ref`.

Для prior art допустимо сопоставление с формулой, описанием, чертежами и иными местами раскрытия. Для preliminary FTO фокусировать сопоставление на релевантной действующей формуле конкретного документа; не делать юридическое толкование объёма прав.

## 8. Выход АРТ-010

`ПАКЕТ_ПАТЕНТНОГО_АНАЛИЗА` должен быть самодостаточной передачей.

Обязательные разделы:

- `passport`: режим, цель, объект, технические границы, даты, юрисдикции, единица и семейная модель;
- `search_strategy`: базы, языки, термины, IPC/CPC, расширения, ограничения и правило остановки;
- `corpus_characteristics`: найденные публикации, релевантные публикации, семейства, исключения и покрытие;
- `artifact_refs`: ссылки на АРТ-004/005/008/009 с применимостью и версиями;
- `mode_findings`: отдельный результат каждого режима;
- `conclusions[]` с типом `patent_fact`, `analytical_interpretation` или `legal_question`;
- `sensitivity`: устойчивые и чувствительные выводы;
- `limitations`, `unknowns`, `open_questions`;
- `human_gates` и `handoff`;
- `legal_boundary`.

`legal_boundary`:

- `legal_conclusion_produced: false`;
- `disclaimer`: явное указание, что пакет не подтверждает патентоспособность, действительность, отсутствие нарушения или свободу действий;
- `questions_for_specialist[]`;
- `status_checks_needing_confirmation[]`.

## 9. Машинный пакет JSON

Минимальная верхнеуровневая структура:

```json
{
  "schema_version": "0.1",
  "atom_id": "022",
  "atom_card_version": "0.3",
  "package_id": "PAT-022-example",
  "package_version": "1.0",
  "status": "complete",
  "mode": "patent_landscape",
  "submodes": [],
  "execution_profile": "standalone",
  "research_task": {},
  "scope": {"submode_scopes": {}},
  "human_gates": [],
  "artifacts": {
    "ART-004": {"applicability": "not_applicable", "reason": "Патентный корпус без непатентных материалов", "records": []},
    "ART-005": {"applicability": "applicable", "records": []},
    "ART-008": {"applicability": "applicable", "records": []},
    "ART-009": {"applicability": "not_applicable", "reason": "Чистый landscape", "records": []},
    "ART-010": {"applicability": "applicable", "content": {}}
  },
  "quality": {},
  "stop_rule": {},
  "limitations": [],
  "legal_boundary": {},
  "handoff": {}
}
```

Разрешённые значения:

- `status`: `blocked_inputs`, `blocked_access`, `scope_change_required`, `not_applicable`, `partial`, `pending_human_approval`, `pending_specialist_review`, `complete`;
- `mode`: `patent_landscape`, `prior_art`, `preliminary_fto`, `combined`;
- `execution_profile`: `standalone`, `pb002_quarterly_trends`, `pb003_innovation_potential`, `from_atom_021`, `rebuild`;
- `applicability`: `applicable`, `not_applicable`.

`quality` для `complete`:

- `search_reproducible`;
- `terminology_and_classification_combined`;
- `family_definition_recorded`;
- `documents_traceable`;
- `dates_distinguished`;
- `status_officially_checked_when_material`;
- `facts_interpretations_legal_questions_separated`;
- `limitations_visible`;
- `sensitivity_checked`.

`stop_rule` для `complete`:

- `search_fields_covered`;
- `classification_search_used`;
- `relational_expansion_used`;
- `diminishing_returns_observed`;
- `residual_gaps_documented`;
- `no_findings_not_treated_as_absence`;
- `coverage_claim: "sufficient_for_current_decision_not_exhaustive"`.

## 10. Совместимость с контрактами стандарта 1.14

В У1/У2 АРТ-009 условна по режиму, а АРТ-004 условна по использованию непатентных материалов. На листе «Контракты атомов» обе строки помечены `REQUIRED`.

Применять совместимое правило:

1. Всегда включать слоты АРТ-004 и АРТ-009 в машинный манифест.
2. При содержательной применимости ставить `applicable` и заполнять записи.
3. При неприменимости ставить `not_applicable`, явную `reason` и пустые `records`.
4. Не создавать фиктивные источники или сопоставления ради машинной обязательности.
5. Сохранять `contract_discrepancy: "ATOM-022-ART-004-009-CONDITIONALITY-v1.14"` в АРТ-010 или верхнеуровневом `limitations`, пока источник не исправлен.
