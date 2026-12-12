"""Imiona na poczekaniu (campaign_tools/names.py, /api/names, komenda names)."""
import json
import tomllib

import pytest

from rpg_chronicler import campaigns, config
from rpg_chronicler.campaign_tools import names
from rpg_chronicler.campaigns import Campaign
from rpg_chronicler.cli import main
from rpg_chronicler.web import campaign_api

LOAD_CAMPAIGNS = campaigns.load_campaigns   # fixture workspace podmienia ją na pustą

ANSWER = json.dumps({
    "postacie": [{"nazwa": "Hilda Brenner", "opis": "praczka, plotkarka"}, {"nazwa": "Pan Tomasz", "opis": "duplikat"},
                 {"nazwa": "Witold Zięba", "opis": "przewoźnik"}, {"opis": "bez nazwy"}],
    "miejsca": [{"nazwa": "Wierzbno", "opis": "wieś nad rzeką"}],
    "lokale": [{"nazwa": "Pod Złotym Kłosem", "opis": "karczma \"z cytatem\""}],
    "zle": [{"nazwa": "x"}],
}, ensure_ascii=False)


@pytest.fixture
def zakon(workspace, monkeypatch):
    monkeypatch.setattr(campaigns, "load_campaigns", LOAD_CAMPAIGNS)
    monkeypatch.setattr(config, "TXT_DIR", str(workspace.dirs["txt"]))
    campaigns.update_campaign(Campaign("Zakon", "System", context="Ponure pogranicze.",
                                       glossary={"npc": ("Pan Tomasz",), "miejsca": ("Lublin",)}))
    return workspace


def test_parse_response_tolerates_text_and_bad_items():
    parsed = names.parse_response(f"Oto nazwy:\n```json\n{ANSWER}\n```")
    assert parsed["postacie"][0] == ("Hilda Brenner", "praczka, plotkarka")
    assert len(parsed["postacie"]) == 3 and "zle" not in parsed
    for bad in ("brak", "{zly json}", "[1, 2]"):
        with pytest.raises(names.NamesError):
            names.parse_response(bad)


def test_generate_merge_and_take(zakon):
    zakon.llm.response = ANSWER
    campaign = campaigns.load_campaigns()["Zakon"]
    assert names.generate(zakon.llm, campaign) == 4          # „Pan Tomasz” jest już w słowniku
    prompt = zakon.llm.prompts[-1]
    assert "Ponure pogranicze." in prompt and "Lublin" in prompt and '"postacie": 10' in prompt
    pool, version = names.load("Zakon")
    assert [n for n, _ in pool["postacie"]] == ["Hilda Brenner", "Witold Zięba"] and version
    assert tomllib.loads(names.path("Zakon").read_text(encoding="utf-8"))["lokale"][0][1] == 'karczma "z cytatem"'

    assert names.generate(zakon.llm, campaign) == 0          # drugi raz te same nazwy - bez powtórek
    assert "Hilda Brenner" in zakon.llm.prompts[-1]           # AI wie, czego nie powtarzać

    assert names.take("Zakon", "postacie", "Hilda Brenner") == ("Hilda Brenner", "praczka, plotkarka")
    assert [n for n, _ in names.load("Zakon")[0]["postacie"]] == ["Witold Zięba"]
    with pytest.raises(names.NamesError):
        names.take("Zakon", "postacie", "Hilda Brenner")    # już wzięta (np. na innym komputerze)
    with pytest.raises(names.NamesError):
        names.take("Zakon", "zla", "Wierzbno")


def test_pool_limit_and_broken_file(zakon):
    many = {"postacie": [(f"Osoba {i}", "") for i in range(names.POOL_LIMIT + 5)]}
    assert names.merge("Zakon", many, set()) == names.POOL_LIMIT + 5
    pool = names.load("Zakon")[0]["postacie"]
    assert len(pool) == names.POOL_LIMIT and pool[-1][0] == f"Osoba {names.POOL_LIMIT + 4}"   # najstarsze odpadają
    names.path("Zakon").write_text("postacie = [", encoding="utf-8")
    with pytest.raises(names.NamesError):
        names.load("Zakon")
    assert "uszkodzony" in campaign_api.name_pool("Zakon")["error"]   # zakładka kampanii i tak się otwiera


def test_api(zakon):
    assert campaign_api.name_pool("Zakon")["count"] == 0
    names.merge("Zakon", {"miejsca": [("Wierzbno", "wieś nad rzeką")]}, set())
    view = campaign_api.detail("Zakon")["names"]
    assert view["count"] == 1
    category = next(c for c in view["categories"] if c["key"] == "miejsca")
    assert category["glossary"] == "miejsca" and category["names"] == [{"name": "Wierzbno", "note": "wieś nad rzeką"}]
    taken = campaign_api.take_name("Zakon", "miejsca", "Wierzbno")
    assert taken["name"] == "Wierzbno" and taken["pool"]["count"] == 0
    with pytest.raises(ValueError):
        campaign_api.name_pool("../zla")


def test_cli(zakon, capsys):
    zakon.llm.response = ANSWER
    assert main(["names", "Zakon", "--ile", "3", "--provider", "gemini"]) in (0, None)
    out = capsys.readouterr().out
    assert "Dopisano 4 nazw" in out and "Hilda Brenner - praczka" in out
    assert '"postacie": 3' in zakon.llm.prompts[-1]
