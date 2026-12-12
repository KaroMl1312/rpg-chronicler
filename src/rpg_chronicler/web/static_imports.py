"""Importy między skryptami okna (static/*.js to moduły ES).

Każdy plik zaczyna się blokiem importów generowanym z kodu: nazwa wyeksportowana przez inny plik, która pojawia się
w tym pliku, jest importowana. Po zmianie skryptów uruchom:

    .venv/bin/python -m rpg_chronicler.web.static_imports

`tests/test_web_static.py` sprawdza, że bloki są aktualne i że każda deklaracja na najwyższym poziomie ma `export`
(bez niego inne pliki nie widziałyby nazwy, a generator by jej nie zaimportował). Tylko biblioteka standardowa.
"""
import re
import sys
from pathlib import Path

STATIC = Path(__file__).with_name("static")
MARK = "// importy - generuje web/static_imports.py (nie poprawiaj ręcznie)"
WIDTH = 120

EXPORT = re.compile(r"^export\s+(?:async\s+)?(?:function\s*\*?|const|let|class)\s*([A-Za-z_$][\w$]*)", re.MULTILINE)
# deklaracja na najwyższym poziomie bez export (kod w plikach nie ma wcięć na najwyższym poziomie)
NOT_EXPORTED = re.compile(r"^(?:async\s+)?(?:function\s*\*?|const|let|var|class)\s*([A-Za-z_$][\w$]*)", re.MULTILINE)
IDENTIFIER = re.compile(r"[A-Za-z_$][\w$]*")


def modules() -> list[Path]:
    return sorted(STATIC.glob("*.js"))


def split_header(text: str) -> tuple[str, str]:
    """(blok importów, reszta pliku)."""
    if not text.startswith(MARK):
        return "", text
    end = text.find("\n\n")
    return (text, "") if end < 0 else (text[:end + 2], text[end + 2:])


def _code_only(text: str) -> str:
    """Kod bez komentarzy i zwykłych napisów (szablony `…${x}…` zostają - mają w środku kod)."""
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.DOTALL)
    text = re.sub(r'"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'', '""', text)
    text = re.sub(r"(?<![:\\])//[^\n]*", " ", text)
    # „...nazwa” to użycie nazwy, nie dostęp do pola; „${” w szablonie napisu to nie nazwa „$”
    return text.replace("...", " ").replace("${", " {")


def used_names(text: str) -> set[str]:
    """Identyfikatory użyte w kodzie, bez pól obiektów („x.nazwa”, „x?.nazwa”)."""
    code = _code_only(text)
    return {m.group() for m in IDENTIFIER.finditer(code) if m.start() == 0 or code[m.start() - 1] != "."}


def exports(text: str) -> list[str]:
    return EXPORT.findall(text)


def not_exported(text: str) -> list[str]:
    return NOT_EXPORTED.findall(split_header(text)[1])


def header_for(path: Path, exported: dict[str, list[str]]) -> str:
    body = split_header(path.read_text(encoding="utf-8"))[1]
    used = used_names(body) - set(exports(body))
    lines = [MARK]
    for other in sorted(exported):
        if other == path.name:
            continue
        names = sorted(n for n in exported[other] if n in used)
        if not names:
            continue
        line, rows = "import { ", []
        for name in names:
            piece = f"{name}, " if name != names[-1] else name
            if len(line) + len(piece) > WIDTH - len(f' }} from "./{other}";'):
                rows.append(line.rstrip())
                line = "  "
            line += piece
        rows.append(f'{line} }} from "./{other}";')
        lines.extend(rows)
    return "\n".join(lines) + "\n\n"


def generate() -> dict[Path, str]:
    """Nowa treść każdego pliku (z aktualnym blokiem importów)."""
    texts = {p: p.read_text(encoding="utf-8") for p in modules()}
    exported = {p.name: exports(split_header(t)[1]) for p, t in texts.items()}
    return {p: header_for(p, exported) + split_header(t)[1] for p, t in texts.items()}


def main() -> int:
    changed = 0
    for path, text in generate().items():
        if path.read_text(encoding="utf-8") != text:
            path.write_text(text, encoding="utf-8", newline="\n")
            print(f"[INFO] Zaktualizowano importy: {path.name}")
            changed += 1
    missing = {p.name: not_exported(p.read_text(encoding="utf-8")) for p in modules()}
    for name, names in missing.items():
        if names:
            print(f"[OSTRZEŻENIE] {name}: deklaracje bez export: {', '.join(names)}")
    print(f"[SUKCES] Importy aktualne ({changed} plików zmienionych).")
    return 1 if any(missing.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
