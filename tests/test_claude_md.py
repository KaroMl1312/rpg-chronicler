"""CLAUDE.md jest krótki, a opisy modułów są w regułach .claude/rules/ (ładowanych przy pracy z pasującymi plikami)."""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MAIN = ROOT / "CLAUDE.md"
RULES = sorted((ROOT / ".claude" / "rules").glob("*.md"))
MAX_CHARS = 16_000
MAX_LINES = 200
FRONTMATTER_RE = re.compile(r'\A---\npaths:\n((?:  - "[^"\n]+"\n)+)---\n')


def rule_paths(rule: Path) -> list[str]:
    match = FRONTMATTER_RE.match(rule.read_text(encoding="utf-8"))
    assert match, f"{rule.name}: brak nagłówka z listą paths (bez niego reguła ładuje się w każdej sesji)"
    return re.findall(r'"([^"]+)"', match.group(1))


def test_main_file_stays_short():
    text = MAIN.read_text(encoding="utf-8")
    hint = "opis modułu przenieś do .claude/rules/"
    assert len(text) <= MAX_CHARS, hint
    assert len(text.splitlines()) <= MAX_LINES, hint


def test_main_file_lists_every_rule():
    listed = re.findall(r"\(\.claude/rules/([\w-]+)\.md\)", MAIN.read_text(encoding="utf-8"))
    assert sorted(listed) == sorted(rule.stem for rule in RULES)


@pytest.mark.parametrize("rule", RULES, ids=lambda rule: rule.stem)
def test_rule_paths_match_existing_files(rule):
    missing = [p for p in rule_paths(rule) if not any(f.is_file() for f in ROOT.glob(p))]
    assert not missing, f"{rule.name}: ścieżki bez plików: {missing}"
