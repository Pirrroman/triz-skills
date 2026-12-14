# Скиллы для ТРИЗ

Публичный каталог атомарных методик и оркестраторов для исследования инновационных задач, поиска решений и проверки рекомендаций. Репозиторий предназначен прежде всего для ИИ-агентов, которые умеют читать `SKILL.md`, подключать связанные материалы и сохранять состояние длинных маршрутов.

## Состав

- 87 отдельных атомов из диапазона 001–088;
- три оркестратора плейбуков: PB-001, PB-002 и PB-003;
- центральный оркестратор `orchestrate-innovation-requests`;
- 91 файл `SKILL.md` и разрешённые к публикации сопровождающие `scripts`, `references`, `assets`, `agents`, `evals` и другие файлы установленных пакетов;
- машиночитаемый [catalog.json](catalog.json) с путями, ID пакетов, версиями, зависимостями и контрольными суммами.

**АТОМ-076 отсутствует как отдельный установленный пакет и не был восстановлен или реконструирован.** В исходном архивном ресурсе центрального оркестратора остаются его штатные упоминания и встроенная методическая копия; это часть оригинала центрального пакета, а не самостоятельный экспортированный скилл 076.

Бинарный ресурс `assets/orchestrator-v0.1.0.zip` центрального оркестратора не опубликован: внутри него находится вторичный комплект исходных методических документов и корпоративных Wiki-материалов, для которого не подтверждено отдельное публичное разрешение. Вместо архива сохранена запись `orchestrator-v0.1.0.zip.OMITTED.md`. Поэтому публичная копия центрального оркестратора пригодна для изучения контрактов, но не для запуска его исполняемого контроллера.

По той же границе из PB-001 исключены производная статья корпоративной Wiki и манифест с именами исходных корпоративных документов. На их местах находятся файлы `.OMITTED.md`; операционный протокол, маршруты, профили, переходы и проверочный скрипт PB-001 опубликованы.

Лицензия намеренно не назначена. Отсутствие файла лицензии не означает разрешения на любое использование, изменение или распространение.

## Структура

```text
skills/
  atoms/
    001-register-incoming-request/
    ...
    088-assess-capability-profile/
  playbooks/
    PB001-run-it-product-disruption-playbook/
    PB002-run-quarterly-technology-trends-playbook/
    PB003-run-company-innovation-potential-playbook/
  orchestrators/
    central-orchestrate-innovation-requests/
catalog.json
SECURITY_REVIEW.md
```

Каждая папка — самостоятельный пакет. Основная инструкция находится в `SKILL.md`; дополнительные материалы следует открывать только по ссылкам из неё или когда они нужны активному этапу.

## Как выбрать маршрут

- [Центральный оркестратор](skills/orchestrators/central-orchestrate-innovation-requests/SKILL.md) — когда плейбук ещё не выбран, нужен индивидуальный маршрут или требуется продолжить сохранённую работу. Он сравнивает применимость всех трёх плейбуков и при отсутствии совпадения строит маршрут из доступных атомов.
- [PB-001 «Дизрапт IT-продукта»](skills/playbooks/PB001-run-it-product-disruption-playbook/SKILL.md) — для радикального изменения цифрового продукта: от постановки и исследования до концепций, проверки, рекомендации и передачи результата.
- [PB-002 «Ежеквартальный отчёт о трендах»](skills/playbooks/PB002-run-quarterly-technology-trends-playbook/SKILL.md) — для первого базового среза или очередного квартального обновления технологических и сопутствующих трендов.
- [PB-003 «Инновационный потенциал компании»](skills/playbooks/PB003-run-company-innovation-potential-playbook/SKILL.md) — для доказательной оценки способностей компании создавать и внедрять инновации без сведения результата к необоснованному единому баллу.

Плейбук — не обязательный проход по всем атомам. Фактический маршрут зависит от задачи, доступных данных, доказательных пробелов и человеческих контрольных точек.

## Как агенту получить только нужные атомы

1. Прочитать верхнеуровневые поля `catalog.json` и найти пакет по `identifier` или `skill_name`.
2. Открыть только `SKILL.md` выбранного оркестратора или атома.
3. Использовать `dependencies.referenced_atoms_not_asserted_as_runtime_dependencies` как навигацию, а не как приказ выполнить всё перечисленное.
4. Для активного узла открыть его `SKILL.md`, затем только прямо указанные `references`, `scripts`, `assets` или другие ресурсы.
5. Не загружать все 87 атомов в контекст заранее. После изменения цели, входов или существенного допущения пересобрать маршрут через АТОМ-016.
6. Не считать планы интервью, синтетические данные или машинную проверку доказательством реального человеческого действия, пилота либо утверждения.

Минимальный пример поиска пакета в `catalog.json`:

```python
import json
from pathlib import Path

catalog = json.loads(Path("catalog.json").read_text(encoding="utf-8"))
package = next(p for p in catalog["packages"] if p["identifier"] == "016")
skill_path = Path(package["repo_path"]) / "SKILL.md"
print(skill_path)
```

## Пример 1: поиск дизрапта IT-продукта

1. Начать с `run-it-product-disruption-playbook`.
2. В `design-methodological-route` сформировать минимально достаточный маршрут конкретной задачи.
3. Для первичного доказательного прохода подключить `conduct-desk-research`, а затем `synthesize-research-evidence`.
4. После требуемых проверок оформить решение через `prepare-final-recommendation`.

Прямые пути:

- [run-it-product-disruption-playbook](skills/playbooks/PB001-run-it-product-disruption-playbook/SKILL.md)
- [design-methodological-route](skills/atoms/016-design-methodological-route/SKILL.md)
- [conduct-desk-research](skills/atoms/017-conduct-desk-research/SKILL.md)
- [synthesize-research-evidence](skills/atoms/080-synthesize-research-evidence/SKILL.md)
- [prepare-final-recommendation](skills/atoms/069-prepare-final-recommendation/SKILL.md)

Это пример выбора, а не универсальная фиксированная последовательность: развилки и человеческие остановки определяются контрактами плейбука и активных атомов.

## Пример 2: квартальный обзор технологий

1. Начать с `run-quarterly-technology-trends-playbook` и выбрать режим `BASELINE` либо `QUARTERLY_DELTA`.
2. Использовать `analyze-external-context` для структуры внешней среды.
3. Подключить `conduct-technology-scouting` только к сформулированным вопросам поиска.
4. Свести доказательства через `synthesize-research-evidence` и подготовить материал для заинтересованных сторон через `atom-072-stakeholder-presentation`.

Прямые пути:

- [run-quarterly-technology-trends-playbook](skills/playbooks/PB002-run-quarterly-technology-trends-playbook/SKILL.md)
- [analyze-external-context](skills/atoms/014-analyze-external-context/SKILL.md)
- [conduct-technology-scouting](skills/atoms/021-conduct-technology-scouting/SKILL.md)
- [synthesize-research-evidence](skills/atoms/080-synthesize-research-evidence/SKILL.md)
- [atom-072-stakeholder-presentation](skills/atoms/072-atom-072-stakeholder-presentation/SKILL.md)

## Целостность и безопасность

Публикационная копия подготовлена из проверенного экспорта с SHA-256 `4b9f5197ad40cd9a13e5c8665d70c62f40ee78bf44137822e10d6f0e5eeaa8bb`. Исходный экспортный ZIP и его исходный манифест в репозиторий не включены.

Пакет проверен статически без исполнения скриптов. Подробности и границы проверки приведены в [SECURITY_REVIEW.md](SECURITY_REVIEW.md). Скрипты в пакетах являются исходным кодом: перед запуском изучите их и используйте изолированную среду с минимальными правами.

Публичная копия отличается от источника обезличиванием продуктовых учебных примеров, исключением вложенного бинарного архива центрального оркестратора и двух производных корпоративных файлов PB-001. Оригинальные пакеты при подготовке не изменялись. Контрольные суммы исходных и опубликованных деревьев приведены отдельно для каждого пакета в `catalog.json`.
