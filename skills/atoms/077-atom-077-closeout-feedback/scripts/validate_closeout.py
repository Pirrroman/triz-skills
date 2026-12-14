#!/usr/bin/env python3
import json, re, sys
from pathlib import Path

ALLOWED_FINAL = {
    'закрыто — результат принят',
    'закрыто с оговорками',
    'возвращено на доработку',
    'прекращено',
}
FORBIDDEN_SILENCE = [
    'замечаний нет', 'заказчик удовлетвор', 'результат принят', 'согласовано молчанием'
]
REQUIRED = ['287','288','289','290','291','292']

def load_text(path: Path):
    if path.suffix.lower()=='.json':
        try:
            obj=json.loads(path.read_text('utf-8'))
            return json.dumps(obj, ensure_ascii=False), obj
        except Exception:
            return path.read_text('utf-8', errors='ignore'), None
    return path.read_text('utf-8', errors='ignore'), None

def main():
    if len(sys.argv)<2:
        print('usage: validate_closeout.py <folder-or-file>'); return 2
    p=Path(sys.argv[1])
    files=list(p.rglob('*')) if p.is_dir() else [p]
    files=[f for f in files if f.is_file() and f.suffix.lower() in {'.md','.txt','.json'}]
    text='\n'.join(load_text(f)[0] for f in files)
    issues=[]
    for n in REQUIRED:
        if f'АРТ-{n}' not in text:
            issues.append(f'MISSING: АРТ-{n}')
    lower=text.lower()
    if 'обратная связь не получена' in lower:
        for phrase in FORBIDDEN_SILENCE:
            if phrase in lower:
                issues.append(f'SILENCE_CONTRADICTION: найдено «{phrase}» при отсутствии обратной связи')
    statuses=[s for s in ALLOWED_FINAL if s in lower]
    if 'АРТ-292' in text and len(statuses)==0:
        issues.append('ART292: не найден допустимый финальный статус')
    if len(statuses)>1:
        issues.append('ART292: найдено несколько финальных статусов; должен быть выбран один')
    if 'АРТ-292' in text:
        for n in ['287','288','289','290','291']:
            if f'АРТ-{n}' not in text:
                issues.append(f'ART292_TRACE: отсутствует ссылка/упоминание АРТ-{n}')
    bad_effort_patterns=[r'оценил[аи]? трудозатрат.*(?:сообщени|коммит|файл)', r'человеко-час.*(?:сообщени|коммит|файл)']
    for pat in bad_effort_patterns:
        if re.search(pat, lower):
            issues.append('EFFORT_INFERENCE: вероятная реконструкция трудозатрат по косвенным цифровым следам')
    if issues:
        print('FAIL')
        for x in issues: print('-',x)
        return 1
    print('PASS')
    return 0

if __name__=='__main__':
    raise SystemExit(main())
