# Вычислительный контур

## Содержание

1. Назначение
2. Двухфазная дисциплина
3. Спецификация профилирования
4. Спецификация анализа
5. Результат
6. Ограничения
7. Валидатор

## 1. Назначение

`scripts/correlation_engine.py` читает уже подготовленный АРТ-018 и выполняет проверяемую численную часть АТОМА-030. Использовать bundled Python с pandas, NumPy и SciPy. Движок не определяет предметный смысл переменных и не выбирает метод по привлекательности результата.

Поддерживать CSV/TSV, XLSX/XLS, Parquet и JSON через pandas. Для XLSX явно задавать `sheet_name`. Сохранять входную спецификацию, контрольную сумму файла, выход, среду и команду запуска.

## 2. Двухфазная дисциплина

Сначала выполнять `profile`: движок показывает доступность данных, вариацию, связки, выбросы и создаёт SVG-графики, но не возвращает итоговые коэффициенты/p-значения.

После просмотра графиков фиксировать в спецификации основной метод, форму, обоснование и `method_selected_before_coefficient: true`. Только затем выполнять `analyze`.

Команды:

```bash
python3 scripts/correlation_engine.py profile spec.json \
  --output profile.json --plots-dir plots

python3 scripts/correlation_engine.py analyze locked-spec.json \
  --output correlation-package.json
```

## 3. Спецификация профилирования

Минимальный контракт:

```json
{
  "analysis_id": "CA-DEMO-001",
  "status": "profiling",
  "mode": "specified_pairs",
  "goal": "inferential",
  "decision": "Понять, нужна ли следующая проверка",
  "user_of_result": "Владелец исследования",
  "research_task": {
    "artifact_id": "АРТ-001",
    "version": "1.0",
    "question": "Как связаны approval_count и signing_hours",
    "unit_of_observation": "Документ"
  },
  "data": {
    "artifact_id": "АРТ-018",
    "version": "1.0",
    "path": "documents.csv",
    "unit_of_observation": "Документ",
    "independence_status": "independent",
    "dictionary_ref": "АРТ-018:v1#dictionary",
    "variables": {
      "approval_count": {"scale": "quantitative", "unit": "count", "missing_codes": []},
      "signing_hours": {"scale": "quantitative", "unit": "hour", "missing_codes": [-1]}
    }
  },
  "pairs": [
    {"id": "PAIR-001", "x": "approval_count", "y": "signing_hours"}
  ],
  "analysis_plan": {
    "missing_policy": "pairwise_complete",
    "confidence_level": 0.95,
    "multiple_testing": {
      "family_id": "FAMILY-1",
      "method": "none",
      "rationale": "Одна заранее заданная пара"
    },
    "seed": 20260824,
    "bootstrap_iterations": 5000,
    "permutation_iterations": 10000
  },
  "human_checkpoints": {
    "research_question": "approved",
    "transformations_and_exclusions": "not_applicable",
    "method_and_inference_plan": "pending",
    "interpretation_and_use": "pending"
  }
}
```

Допустимые шкалы: `quantitative`, `ordinal`, `binary`, `nominal`. Номинальную многокатегориальную переменную профилировать можно, но для Пирсона/Спирмена/Кендалла возвращать неприменимость.

Для строковой порядковой переменной задавать `order`, например `{"scale":"ordinal","order":["low","medium","high"]}`. Не полагаться на алфавитный порядок.

Для `exploratory_map` разрешать вместо `pairs` поле `variable_set`; движок строит все уникальные пары в зафиксированном наборе.

## 4. Спецификация анализа

После диагностики добавить к каждой паре:

```json
{
  "id": "PAIR-001",
  "x": "approval_count",
  "y": "signing_hours",
  "method": "spearman",
  "method_rationale": "Обе шкалы допустимы; график показывает монотонную нелинейную форму",
  "shape_assessment": "monotonic_nonlinear",
  "method_selected_before_coefficient": true,
  "method_locked_at": "2026-08-24T18:00:00Z",
  "p_value_method": "permutation"
}
```

Допустимые методы: `pearson`, `spearman`, `kendall_tau_b`, `not_applicable`.

Для `goal=inferential`:

- требовать `independence_status=independent`;
- выбирать `p_value_method=library` либо `permutation`;
- применять интервал Фишера для Пирсона и повторно-выборочный процентильный интервал для ранговых коэффициентов;
- задавать положительное число `bootstrap_iterations` для ранговых интервалов;
- при нескольких тестах выбирать `fdr_bh`, `holm` или `bonferroni`; `none` разрешать только для одной пары.

## 5. Результат

`profile` возвращает контрольную сумму, сведения среды и по каждой паре:

- число строк и полных пар;
- пропуски X/Y и совместные пропуски;
- минимум/максимум и число уникальных значений;
- долю связок;
- число робастно обнаруженных экстремальных значений;
- флаги константы/малой вариации;
- ссылку на SVG-график.

`analyze` создаёт машинный пакет с АРТ-019-совместимыми строками:

- коэффициент и направление;
- интервал/метод;
- исходное и скорректированное p;
- диагностику;
- leave-one-out чувствительность;
- альтернативные совместимые коэффициенты как чувствительность;
- применимость инференциального вывода;
- среду, версии, seed и ИД запуска.

Не считать вычисленные альтернативные коэффициенты новым основным методом.

## 6. Ограничения

- График и числовой профиль не заменяют предметную проверку формы человеком/ИИ.
- Робастный флаг выброса не разрешает автоматическое исключение строки.
- Библиотечное p-значение корректно только при предпосылках соответствующего метода.
- Пермутационный тест требует обменяемости наблюдений и не исправляет зависимые строки.
- Bootstrap-интервал является вычислительной реализацией, а не универсальной гарантией покрытия.
- Движок не выполняет импутацию, регрессию, анализ временных рядов, причинный вывод или согласие измерений.
- Для очень больших данных/числа пар использовать профильный масштабируемый контур, сохраняя тот же контракт.

## 7. Валидатор

Проверить пакет:

```bash
python3 scripts/validate_correlation_package.py correlation-package.json
```

Код возврата `0` означает отсутствие структурных ошибок. Предупреждения требуют явного разрешения либо сохранения как ограничения. Валидатор не подтверждает предметную причинность, репрезентативность и практическую значимость.
