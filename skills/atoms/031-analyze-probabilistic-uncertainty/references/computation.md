# Вычислительный контур

## Содержание

1. Назначение
2. Распространение неопределённости
3. Условный байесовский вывод
4. Ограничения
5. Валидатор пакета

## 1. Назначение

`scripts/probability_engine.py` исполняет только декларативно заданную модель. Он не выбирает предметную формулу, распределения, зависимости или свидетельства.

Использовать bundled Python с NumPy/SciPy. Перед передачей результата сохранять входной JSON, выходной JSON, версии среды и команду запуска.

## 2. Распространение неопределённости

Минимальный контракт:

```json
{
  "analysis_id": "PA-DEMO-001",
  "mode": "uncertainty_propagation",
  "model": {
    "id": "MODEL-001",
    "version": "1.0",
    "approval_status": "approved",
    "outputs": [{"id": "profit", "expression": "clients * adoption * margin - fixed_cost"}]
  },
  "inputs": [
    {"id": "clients", "distribution": {"family": "constant", "value": 1000}},
    {"id": "adoption", "distribution": {"family": "beta", "alpha": 8, "beta": 12}},
    {"id": "margin", "distribution": {"family": "triangular", "low": 400, "mode": 600, "high": 900}},
    {"id": "fixed_cost", "distribution": {"family": "constant", "value": 250000}}
  ],
  "sampling": {"sample_size": 100000, "seed": 20260824, "batch_count": 20},
  "targets": [{
    "output_id": "profit",
    "quantiles": [0.05, 0.5, 0.95],
    "thresholds": [{"operator": ">=", "value": 0}]
  }]
}
```

Поддерживаемые распределения:

- `constant`;
- `uniform`, `triangular`;
- `normal`, `truncated_normal`, `lognormal`;
- `beta`, `gamma`;
- `discrete` с `values` и `probabilities`.

Поддерживаемые выражения: арифметика, сравнения, `abs`, `min`, `max`, `sqrt`, `log`, `exp`, `where`, `clip`. Идентификаторы входов должны быть допустимыми именами Python.

Для зависимых непрерывных входов задать:

```json
{
  "dependence": {
    "method": "gaussian_copula",
    "variables": ["adoption", "margin"],
    "correlation": [[1.0, 0.35], [0.35, 1.0]],
    "rationale": "Основание зависимости"
  }
}
```

Корреляционная матрица должна быть симметричной, иметь единичную диагональ и быть положительно полуопределённой. Копула не доказывает физический механизм зависимости.

Команда:

```bash
python3 scripts/probability_engine.py propagate spec.json --output result.json
```

Движок возвращает сводки, вероятности порогов, стандартную ошибку вероятности, пакетную оценку устойчивости квантилей и диагностику фактических выборок.

## 3. Условный байесовский вывод

Использовать только для малой дискретной байесовской сети с уже утверждённой структурой и таблицами условных вероятностей.

```json
{
  "analysis_id": "BN-DEMO-001",
  "mode": "conditional_inference",
  "model": {
    "id": "BN-001",
    "version": "1.0",
    "approval_status": "approved",
    "nodes": [
      {
        "id": "cause",
        "states": ["no", "yes"],
        "parents": [],
        "cpt": {"": [0.9, 0.1]}
      },
      {
        "id": "signal",
        "states": ["negative", "positive"],
        "parents": ["cause"],
        "cpt": {
          "cause=no": [0.8, 0.2],
          "cause=yes": [0.1, 0.9]
        }
      }
    ]
  },
  "evidence": {"signal": "positive"},
  "queries": ["cause"]
}
```

Команда:

```bash
python3 scripts/probability_engine.py bayes spec.json --output result.json
```

Движок проверяет ацикличность, полноту и нормировку CPT, допустимость свидетельств и вычисляет точный posterior полным перебором. Не применять к большим сетям: использовать профильную библиотеку и сохранить эквивалентный контракт.

## 4. Ограничения

- Движок не оценивает распределения по данным и не извлекает экспертные вероятности.
- Движок не обучает модель или структуру сети.
- Гауссова копула поддерживает только один непрерывный блок; дискретные переменные в блок не включать.
- Пакетная диагностика квантилей является вычислительным индикатором, а не универсальным доказательством сходимости.
- Для редких событий, тяжёлых хвостов и дорогих моделей применять специализированный метод.
- Результат движка не заменяет АРТ-022/024 и человеческие контрольные точки.

## 5. Валидатор пакета

Проверить собранный пакет:

```bash
python3 scripts/validate_probability_package.py probability-package.json
```

Код возврата `0` означает отсутствие структурных ошибок. Предупреждения требуют явного разрешения или сохранения как ограничения.
