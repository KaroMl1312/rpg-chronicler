"""Skrypty okna (static/*.js) to moduły ES z importami generowanymi przez web/static_imports.py.

Nazwa użyta w pliku, a zadeklarowana w innym, musi być zaimportowana - inaczej błąd wychodzi dopiero po kliknięciu
(ReferenceError). Dawniej pliki dzieliły jedną przestrzeń nazw i funkcja o tej samej nazwie w dwóch plikach po cichu
zastępowała wcześniejszą (tak zniknął przycisk „Transkrybuj”).
"""
import re
from collections import defaultdict

from rpg_chronicler.web import static_imports

FIX = "uruchom: .venv/bin/python -m rpg_chronicler.web.static_imports"


def test_importy_sa_aktualne():
    stale = [p.name for p, text in static_imports.generate().items() if p.read_text(encoding="utf-8") != text]
    assert not stale, f"Nieaktualne importy w {stale} - {FIX}"


def test_kazda_deklaracja_ma_export():
    missing = {p.name: static_imports.not_exported(p.read_text(encoding="utf-8")) for p in static_imports.modules()}
    missing = {name: names for name, names in missing.items() if names}
    assert not missing, f"Deklaracje bez export (inne pliki ich nie zobaczą): {missing}"


def test_brak_zdublowanych_nazw():
    where = defaultdict(list)
    for path in static_imports.modules():
        for name in static_imports.exports(path.read_text(encoding="utf-8")):
            where[name].append(path.name)
    duplicates = {name: files for name, files in where.items() if len(files) > 1}
    assert not duplicates, f"Ta sama nazwa w kilku plikach (import byłby niejednoznaczny): {duplicates}"


def test_index_laduje_wszystkie_moduly():
    index = (static_imports.STATIC / "index.html").read_text(encoding="utf-8")
    loaded = set(re.findall(r'<script type="module" src="/static/([\w-]+\.js)"></script>', index))
    assert loaded == {p.name for p in static_imports.modules()}


def test_generator_pomija_napisy_komentarze_i_pola():
    used = static_imports.used_names('a.foo; b?.bar; f(...baz); // qux\n"quux"; `${corge} grault`; /* garply */')
    assert "$" not in used and "$" in static_imports.used_names("$('#x')")
    assert {"a", "b", "f", "baz", "corge", "grault"} <= used
    assert not {"foo", "bar", "qux", "quux", "garply"} & used
