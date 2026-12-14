# ТРИЗ для ИИ-агентов

Библиотека методов для исследования рынка, поиска решений и оценки инновационного потенциала. Агент может взять отдельный метод, например сформулировать идеальный конечный результат, или выбрать плейбук для исследования в несколько этапов.

**87 атомов** · **3 плейбука** · **1 центральный оркестратор** · [Каталог пакетов](catalog.json) · [Проверка перед публикацией](SECURITY_REVIEW.md)

> [!TIP]
> Для отдельного атома начните с его `SKILL.md`. Для PB-001 возьмите два пакета из одной версии каталога — `PB-001` и `central`. В центральном пакете есть [архив ядра](skills/orchestrators/central-orchestrate-innovation-requests/assets/orchestrator-v0.1.0.zip), который нужен контроллеру для запуска.

## Как выбрать метод

| Задача | С чего начать | Что получится |
| --- | --- | --- |
| Описать идеальное решение без привязки к технологии | [АТОМ-043 · Идеальный конечный результат](skills/atoms/043-formulate-ideal-final-result/SKILL.md) | Формулировка желаемого эффекта и условий, которые важно сохранить |
| Подобрать методы под задачу | [АТОМ-016 · Выбор маршрута](skills/atoms/016-design-methodological-route/SKILL.md) | Последовательность шагов с обоснованием выбора |
| Найти способ радикально изменить ИТ-продукт | [PB-001 · Дизрапт ИТ-продукта](skills/playbooks/PB001-run-it-product-disruption-playbook/SKILL.md) | Маршрут от постановки задачи через поиск и проверку идей до рекомендации |
| Понять, какие изменения технологий влияют на продукт | [PB-002 · Ежеквартальный анализ трендов](skills/playbooks/PB002-run-quarterly-technology-trends-playbook/SKILL.md) | Первый обзор или изменения относительно согласованного прошлого выпуска |
| Оценить способность компании создавать и внедрять новое | [PB-003 · Инновационный потенциал компании](skills/playbooks/PB003-run-company-innovation-potential-playbook/SKILL.md) | Профиль по 11 направлениям и 33 критериям с указанием пробелов в данных |

**Атом** решает отдельную задачу и определяет, какой результат передать дальше. **Плейбук** задаёт маршрут, развилки и решения, которые принимает человек. [Центральный оркестратор](skills/orchestrators/central-orchestrate-innovation-requests/SKILL.md) описывает выбор маршрута и работу с состоянием исследования.

## Быстрый старт

Скопируйте запрос в чат агента с доступом к GitHub.

> Открой https://github.com/Pirrroman/triz-skills и найди в catalog.json атом 043. Прочитай его SKILL.md и материалы, нужные для этой задачи. Сформулируй идеальный конечный результат для сервиса записи на приём. Цель — сократить число пропусков без дополнительных звонков администратора. Уточни, каких исходных данных не хватает. Покажи, как проверить достижение результата.

Для исследования из нескольких шагов укажите плейбук и условия выбора маршрута.

> Используй PB-002 из https://github.com/Pirrroman/triz-skills для обзора технологий автоматизации закупок. Если утверждённого прошлого отчёта нет, выбери BASELINE. Если он есть, работай в режиме QUARTERLY_DELTA. Согласуй границы обзора, затем загружай только методы для текущего шага. Для каждого вывода укажи источник, дату и степень уверенности.

## Как получить один пакет

1. Зафиксируйте SHA коммита на время работы. В [catalog.json](catalog.json) найдите элемент массива `packages` по `identifier` или `skill_name`.
2. Начните с `repo_path/SKILL.md`. Относительные пути в `files` отсчитываются от `repo_path`. Для переноса всего пакета сохраните структуру этих путей.
3. Открывайте справочники, шаблоны и скрипты по мере необходимости. Поле `dependencies.referenced_atoms_not_asserted_as_runtime_dependencies` перечисляет упоминания других атомов. Обязательные шаги определяются инструкцией активного узла.
4. Сверяйте размер и SHA-256 каждого полученного файла. Если обязательный ресурс недоступен, сообщите о пропуске и остановитесь перед зависимым шагом. Не присваивайте решению статус согласованного без подтверждения человека.

Пример для Python 3 получает пакет АТОМ-043 в память и выводит его инструкцию. Файлы пакета остаются в словаре `files`. Код из них не выполняется. Для другого пакета измените `skill_id`.

```python
from hashlib import sha256
import json
from urllib.parse import quote
from urllib.request import urlopen

repo = "Pirrroman/triz-skills"
skill_id = "043"
# Зафиксированная версия библиотеки. Для обновления укажите SHA нужного коммита.
revision = "725b342176618f5e6af8faaac9b6115c76ffd4da"
base = f"https://raw.githubusercontent.com/{repo}/{revision}/"

def read(path):
    with urlopen(base + quote(path, safe="/"), timeout=30) as response:
        return response.read()

catalog = json.loads(read("catalog.json"))
packages = {p["identifier"]: p for p in catalog["packages"]}
if skill_id not in packages:
    raise KeyError(f"В каталоге нет пакета {skill_id}")
package = packages[skill_id]
files = {}
for entry in package["files"]:
    path = entry["path"]
    data = read(f"{package['repo_path']}/{path}")
    if len(data) != entry["size_bytes"] or sha256(data).hexdigest() != entry["sha256"]:
        raise ValueError(f"Файл не прошёл проверку — {path}")
    files[path] = data

print(files["SKILL.md"].decode("utf-8-sig"))
```

Сверка с каталогом проверяет целостность файлов. Перед запуском любого скрипта изучите его код, требования и разрешения.

## Как проверить комплект для PB-001

Сохраните оба пакета с их внутренней структурой. Оставьте архив ядра в папке `assets` в исходном виде. В среде агента с Python 3.10 или новее выполните из корня репозитория команду проверки целостности.

```bash
python skills/orchestrators/central-orchestrate-innovation-requests/scripts/orchestrator.py verify
```

При успехе команда возвращает `"status": "PASS"`. Она проверяет контрольную сумму ZIP и все файлы его внутреннего манифеста. Исследование при этом не запускается. Дальнейшие шаги описаны в [протоколе PB-001](skills/playbooks/PB001-run-it-product-disruption-playbook/references/operating-protocol.md) и [справочнике команд](skills/orchestrators/central-orchestrate-innovation-requests/references/commands.md).

## Примеры связей между атомами

- **Исследование продукта.** [016 · Выбор маршрута](skills/atoms/016-design-methodological-route/SKILL.md) → [017 · Кабинетное исследование](skills/atoms/017-conduct-desk-research/SKILL.md) → [080 · Синтез результатов](skills/atoms/080-synthesize-research-evidence/SKILL.md) → [069 · Рекомендация](skills/atoms/069-prepare-final-recommendation/SKILL.md).
- **Технологический обзор.** [014 · Внешняя среда](skills/atoms/014-analyze-external-context/SKILL.md) → [021 · Поиск технологий](skills/atoms/021-conduct-technology-scouting/SKILL.md) → [080 · Синтез результатов](skills/atoms/080-synthesize-research-evidence/SKILL.md) → [072 · Презентация](skills/atoms/072-atom-072-stakeholder-presentation/SKILL.md).

Эти цепочки иллюстрируют передачу результатов. Конкретный маршрут зависит от задачи, данных и условий перехода в плейбуке. Сохраняйте источники, допущения и решения человека вместе с результатом каждого шага.

## Что вошло в публичную версию

В [каталоге](catalog.json) описан 91 пакет. Для каждого указаны путь, имя, известные версии, состав и контрольные суммы. Версии методик у отдельных атомов и плейбуков могут различаться.

- [Атомы](skills/atoms) охватывают номера 001–088 за исключением 076. Пропущенный пакет не реконструировался.
- В [плейбуках](skills/playbooks) есть инструкции и маршруты. В PB-001 также доступны [статья по методологии 1.15](skills/playbooks/PB001-run-it-product-disruption-playbook/references/pb001-methodology-v1.15.md) и [манифест её источников](skills/playbooks/PB001-run-it-product-disruption-playbook/references/source-manifest.json).
- [Центральный оркестратор](skills/orchestrators/central-orchestrate-innovation-requests) включает ядро версии 0.1.0 со встроенной базой методов. Встроенная база содержит 88 методик. Из них 87 также доступны как отдельные пакеты.
- В учебных примерах обобщены названия продуктов. Общий ZIP всей выгрузки и его служебный манифест не опубликованы. Подробности приведены в [отчёте о проверке](SECURITY_REVIEW.md).

Лицензия на использование и распространение автором пока не указана.
