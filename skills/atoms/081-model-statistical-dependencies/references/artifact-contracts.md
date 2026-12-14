# Контракты артефактов АТОМА-081

## Содержание

1. Входной контракт
2. АРТ-090
3. АРТ-091
4. АРТ-092
5. Машинный пакет

## 1. Входной контракт

### АРТ-001 `ИССЛЕДОВАТЕЛЬСКОЕ_ЗАДАНИЕ` — REQUIRED / READ

Требовать точную версию задания, вопрос, зависимое решение, объект и единицу наблюдения, совокупность, период, известные факты/гипотезы/неизвестности с происхождением, ограничения и доступы, предоставляемые входы, ожидаемый выход и критерий достаточности.

Для 081 дополнительно зафиксировать исход, основные факторы или сравнения и допустимый класс вывода. Ранний черновик без квалифицированного узла не считать полным исполняемым входом.

### АРТ-018 `ПАКЕТ_СТРУКТУРИРОВАННЫХ_ДАННЫХ` — REQUIRED / READ

Требовать:

- идентификатор, версию, дату фиксации и устойчивый идентификатор снимка;
- путь, таблицу или воспроизводимый запрос;
- единицу наблюдения, совокупность, охват, период и дату отсечения;
- словарь переменных: имя, смысл, тип/шкала, единица, допустимые значения;
- коды и механизм пропусков, если известен;
- происхождение, владельца, права, чувствительность и ограничения использования;
- правила включения/исключения и способ выборки;
- размер исходной совокупности и аналитической выборки;
- преобразования до передачи;
- веса и их происхождение, если применимо;
- известные повторные, кластерные, иерархические или временные зависимости;
- различение времени события и времени записи, если оно влияет на доступность факторов.

Не изменять исходный снимок. Производный набор должен иметь новую версию и полную цепочку преобразований.

### АРТ-084 `ПАКЕТ_РАЗВЕДОЧНОГО_И_ОПИСАТЕЛЬНОГО_АНАЛИЗА` — CONDITIONAL / READ

При наличии использовать версии АРТ-018/081, охват и знаменатели, профили распределений/срезов, пропуски и крайние значения, малые группы, чувствительность к фильтрам/весам, наблюдения и гипотезы, ограничения и рекомендуемые маршруты.

АРТ-084 помогает спецификации, но не заменяет подтверждающую модель и не обязывает принимать разведочную гипотезу.

## 2. АРТ-090 `СПЕЦИФИКАЦИЯ_СТАТИСТИЧЕСКОЙ_МОДЕЛИ` — REQUIRED / CREATE

Назначение: до интерпретации зафиксировать вопрос, исход, ковариаты, структуру данных и статистическое семейство.

Обязательные поля верхнего уровня:

- `id`, `version`, `research_question`, `inference_class`;
- `population`, `observation_unit`, `period`, `primary_outcome`;
- `data_version`, `model_specifications`;
- `human_gates`, `stop_rule`, `traceability`.

Для каждой записи `model_specifications`:

- `model_id`, `model_version`, `role`;
- `outcome`, `family`, `link`, `formula_or_terms`;
- `focal_terms`, `covariates`, `interactions`, `nonlinear_terms`;
- `dependence_structure`, `missing_data_policy`, `weights_policy`;
- `contrasts`, `multiplicity_policy`, `diagnostics_plan`;
- `selection_policy`;
- `continuous_predictor_policy` и при предметном пороге `threshold_justification`;
- `specification_timing`: `prespecified`, `post_diagnostic` или `exploratory`;
- `change_reason`, `data_version`, `code_plan`, `human_approval_status`.

Допустимые `role`: `primary`, `exploratory`, `sensitivity`. Не использовать автоматический stepwise/p-value поиск как `selection_policy`.

## 3. АРТ-091 `РЕЕСТР_ОЦЕНОК_СТАТИСТИЧЕСКИХ_МОДЕЛЕЙ` — REQUIRED / CREATE

Назначение: хранить коэффициенты, контрасты, неопределённость и диагностику по точным версиям моделей.

Обязательные поля записи:

- `estimate_id`, `model_id`, `model_version`, `outcome`;
- `parameter_or_contrast`, `scale`, `estimate`, `interval`;
- `n_total`, `n_effective`, `method`;
- `diagnostic_status`, `multiplicity_adjustment`, `sensitivity_status`;
- `data_version`, `code_version`;
- `interpretation_status`, `record_status`, `limitations`;
- для неоцениваемой записи — `failure_reason`.

Допустимые `record_status`: `estimated`, `unstable`, `non_estimable`, `failed_diagnostic`. Для `estimated` и `unstable` требуются числовая оценка и интервал. Не удалять запись только из-за отрицательного или незначимого результата.

## 4. АРТ-092 `ПАКЕТ_СТАТИСТИЧЕСКОГО_МОДЕЛИРОВАНИЯ` — REQUIRED / CREATE

Назначение: передать самодостаточный результат 081.

Обязательные поля:

- `package_id`, `version`, `question`, `art_090_version`;
- `model_ids`, `estimate_ids`, `data_versions`;
- `diagnostics_summary`, `sensitivity_summary`;
- `interpretation`, `limitations`;
- `causal_claim_status`: `not_claimed` или `requires_separate_identification`;
- `code_environment`, `code_references`;
- `human_decisions`, `next_routes`;
- `model_instruction_version`, `traceability`.

АРТ-092 является прямым входом АТОМА-080 и потенциальным квалифицированным результатом для последующих аналитических, генеративных и валидационных атомов. Он не является финальной рекомендацией.

## 5. Машинный пакет

Использовать верхний уровень:

```json
{
  "atom": "081",
  "atom_version": "0.3",
  "mode": "generalized_linear_model",
  "status": "complete_with_limitations",
  "art_090": {},
  "art_091": [],
  "art_092": {}
}
```

Допустимые терминальные `status`: `complete`, `complete_with_limitations`, `complete_no_applicable_model`. Состояние `blocked` допустимо в рабочем ответе, но не требует искусственно полного машинного пакета.

Использовать английские перечисления из этого справочника, а человекочитаемые формулировки сохранять на языке пользователя. Проверять пакет скриптом `scripts/validate_statistical_modeling_package.py`.
