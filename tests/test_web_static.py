"""Skrypty okna (static/*.js) dzielą jedną przestrzeń nazw: funkcja o tej samej nazwie w dwóch plikach
po cichu zastępuje wcześniejszą (tak zniknął przycisk „Transkrybuj” - pasek nagrywania nadpisał panel nagrania)."""
import re
from collections import defaultdict
from pathlib import Path

STATIC = Path(__file__).resolve().parents[1] / "src" / "rpg_chronicler" / "web" / "static"
TOP_FUNCTION = re.compile(r"^(?:async\s+)?function\s*\*?\s*([A-Za-z_$][\w$]*)", re.MULTILINE)


def test_brak_zdublowanych_funkcji_globalnych():
    where = defaultdict(list)
    for path in sorted(STATIC.glob("*.js")):
        for name in TOP_FUNCTION.findall(path.read_text(encoding="utf-8")):
            where[name].append(path.name)
    duplicates = {name: files for name, files in where.items() if len(files) > 1}
    assert not duplicates, f"Ta sama nazwa funkcji w kilku miejscach: {duplicates}"
