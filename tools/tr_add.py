r"""Add translations: reads JSON {"texto em português": ["English", "Español"]} from a file and merges it into
app/locales/en.json and es.json (sorted, UTF-8). Usage: runtime\python.exe -I -X utf8 tools\tr_add.py novos.json"""
import json
import sys
from pathlib import Path

LOCALES = Path(__file__).resolve().parents[1] / "app" / "locales"
new = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
for index, language in enumerate(("en", "es")):
    path = LOCALES / f"{language}.json"
    table = json.loads(path.read_text(encoding="utf-8"))
    for key, values in new.items():
        table[key] = values[index]
    path.write_text(json.dumps(dict(sorted(table.items())), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print(len(new), "added")
