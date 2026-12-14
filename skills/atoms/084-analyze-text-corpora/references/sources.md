# Методические источники АТОМА-084

- **ИСТ-245.** Grimmer J., Stewart B. M. Text as Data: The Promise and Pitfalls of Automatic Content Analysis Methods for Political Texts. 2013. DOI: https://doi.org/10.1093/pan/mps028 — дизайн, валидация и ограничения автоматической семантической интерпретации.
- **ИСТ-246.** Denny M. J., Spirling A. Text Preprocessing for Unsupervised Learning: Why It Matters, When It Misleads, and What to Do about It. 2018. DOI: https://doi.org/10.1017/pan.2017.44 — чувствительность неконтролируемых методов к предобработке.
- **ИСТ-247.** Manning C. D., Raghavan P., Schütze H. Introduction to Information Retrieval. 2008. DOI: https://doi.org/10.1017/CBO9780511809071 — токенизация, индексирование, векторные представления, классификация и оценка.
- **ИСТ-248.** Blei D. M., Ng A. Y., Jordan M. I. Latent Dirichlet Allocation. 2003. https://www.jmlr.org/papers/v3/blei03a.html — вероятностная тематическая модель и латентная структура.
- **ИСТ-249.** Monroe B. L., Colaresi M. P., Quinn K. M. Fightin' Words. 2008. DOI: https://doi.org/10.1093/pan/mpn018 — статистическое сравнение относительного употребления лексики.
- **ИСТ-250.** Roberts M. E., Stewart B. M., Tingley D. et al. Structural Topic Models for Open-Ended Survey Responses. 2014. DOI: https://doi.org/10.1111/ajps.12103 — связь тематической структуры с метаданными и предметная проверка тем.
- **ИСТ-603.** Gentzkow M., Kelly B., Taddy M. Text as Data. 2019. DOI: https://doi.org/10.1257/jel.20181020 — статистическая рамка text-as-data и границы вычислительного вывода.
- **ИСТ-604.** Reimers N., Gurevych I. Sentence-BERT. 2019. DOI: https://doi.org/10.18653/v1/D19-1410 — контекстные векторные представления для семантического сходства и поиска.
- **ИСТ-605.** Ziems C. et al. Can Large Language Models Transform Computational Social Science? 2024. DOI: https://doi.org/10.1162/coli_a_00502 — LLM как инструмент исследовательского конвейера, контрольный набор и партнёрство с человеком.
- **ИСТ-606.** Gilardi F., Alizadeh M., Kubli M. ChatGPT outperforms crowd-workers for text-annotation tasks. 2023. DOI: https://doi.org/10.1073/pnas.2305016120 — контекстно ограниченное свидетельство качества LLM-аннотации, не заменяющее локальную проверку.

Использовать источники как опору методики, а не как замену предметной семантики, прав, фактического корпуса, эталонной выборки и локальной проверки.

Методологическая проверка версии 0.3 зафиксировала:

- сильную поддержку предварительной фиксации корпуса, единицы, прав, языков и происхождения;
- сохранение лексических и тематических методов при подходящем вопросе;
- самостоятельность контекстных векторов для семантического поиска, сходства и кластеризации;
- допустимость LLM как аннотатора или экстрактора, но не как ground truth;
- обязательность человеческой эталонной выборки или специального контрольного набора для LLM-разметки;
- обязательность версии поставщика, модели, инструкции, параметров и схемы результата;
- защиту разбиения от утечки связанных документов, авторов и времени;
- выбор минимально достаточного инструмента как инженерную эвристику, фактическую ресурсную эффективность которой следует проверять на прототипе.
