# Методические источники АТОМА-082

- **ИСТ-043.** Tashman L. J. Out-of-sample tests of forecasting accuracy: an analysis and review. 2000. DOI: https://doi.org/10.1016/S0169-2070(00)00065-0 — вневыборочная оценка прогнозов.
- **ИСТ-044.** Armstrong J. S. (ed.). Principles of Forecasting. 2001. DOI: https://doi.org/10.1007/978-0-306-47630-3 — принципы постановки и оценки прогнозных задач.
- **ИСТ-237.** Box G. E. P., Jenkins G. M., Reinsel G. C., Ljung G. M. Time Series Analysis: Forecasting and Control. 5th ed. 2015. ISBN 9781118674918: https://www.wiley.com/en-us/Time-Series-Analysis-Forecasting-and-Control-5th-Edition-p-9781118674918 — модели, диагностика и прогноз временных рядов.
- **ИСТ-238.** Hamilton J. D. Time Series Analysis. 1994. ISBN 9780691042893: https://press.princeton.edu/books/hardcover/9780691042893/time-series-analysis — статистическая теория временных процессов, стационарность, динамические модели и режимы.
- **ИСТ-239.** Hyndman R. J., Koehler A. B. Another look at measures of forecast accuracy. 2006. DOI: https://doi.org/10.1016/j.ijforecast.2006.03.001 — выбор и ограничения мер прогнозной ошибки.
- **ИСТ-240.** Bai J., Perron P. Computation and analysis of multiple structural change models. 2003. DOI: https://doi.org/10.1002/jae.659 — обнаружение структурных разрывов и границы интерпретации.
- **ИСТ-600.** Bergmeir C., Hyndman R. J., Koo B. A note on the validity of cross-validation for evaluating autoregressive time series prediction. 2018. DOI: https://doi.org/10.1016/j.csda.2017.11.003 — условия, при которых обычная K-fold CV может быть валидна, и границы такого вывода.
- **ИСТ-601.** Gneiting T., Raftery A. E. Strictly Proper Scoring Rules, Prediction, and Estimation. 2007. DOI: https://doi.org/10.1198/016214506000001437 — строго правильные правила оценки вероятностных прогнозов.

Источники поддерживают методику, но не заменяют предметную семантику, права, квалифицированный АРТ-018, фактический backtest и человеческие решения.

Методологическая проверка версии 0.3 уточнила:

- time-respecting проверка остаётся безопасным общим режимом;
- обычная K-fold CV не запрещена абсолютно, но требует специальных обоснованных условий без look-ahead;
- горизонт, origin, baseline и метрики фиксируются до сравнения;
- внешние признаки допустимы только при доступности в origin/horizon;
- вероятностные прогнозы оцениваются scoring rule и/или калибровкой/покрытием;
- структурный разрыв не является доказательством внешней причины.
