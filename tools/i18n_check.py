"""Check the interface translations: every tr("...") text in app/*.py must exist in app/locales/en.json and es.json,
with the same {placeholders}. Exit code 1 when something is missing.

    runtime\\python.exe -I -X utf8 tools\\i18n_check.py            report
    runtime\\python.exe -I -X utf8 tools\\i18n_check.py --missing  print missing keys as JSON (to translate)
"""
import ast
import json
import re
import string
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "app"
LOCALES = APP / "locales"


def keys():
    found = {}
    for path in sorted(APP.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "tr":
                first = node.args[0] if node.args else None
                if isinstance(first, ast.Constant) and isinstance(first.value, str):
                    found.setdefault(first.value, f"{path.name}:{node.lineno}")
                else:
                    print(f"WARNING {path.name}:{node.lineno}: tr() with a non-literal text")
    # Front end: t("texto") calls in app/web/*.js (double-quoted literals only)
    for path in sorted((APP / "web").glob("*.js")):
        source = path.read_text(encoding="utf-8")
        for match in re.finditer(r'(?<![\w$.])t\(\s*("(?:[^"\
]|\.)*")', source):
            text = json.loads(match.group(1))
            if text.strip() and text not in (",",):
                found.setdefault(text, f"{path.name}:{source.count(chr(10), 0, match.start()) + 1}")
    return found


def fields(text):
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


def main():
    texts = keys()
    problems = 0
    missing_all = {}
    for language in ("en", "es"):
        path = LOCALES / f"{language}.json"
        table = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        missing = [k for k in texts if not table.get(k)]
        wrong = [k for k in texts if table.get(k) and fields(table[k]) != fields(k)]
        unused = [k for k in table if k not in texts]
        problems += len(missing) + len(wrong)
        missing_all[language] = missing
        print(f"{language}: {len(texts)} texts, {len(missing)} missing, {len(wrong)} with wrong placeholders, "
              f"{len(unused)} unused")
        for k in wrong:
            print(f"  placeholders differ: {k!r} -> {table[k]!r}")
    if "--missing" in sys.argv:
        print(json.dumps(sorted(set(missing_all["en"]) | set(missing_all["es"])), ensure_ascii=False, indent=0))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
