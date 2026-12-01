"""Okno walki: uczestnicy z kart, zapis stanu, porządki obrazków."""
from rpg_chronicler import campaigns, cards, combat, config, session_plans as sp
from rpg_chronicler.campaigns import Campaign

load_campaigns = campaigns.load_campaigns   # fixture workspace podmienia ją na pustą


def _campaign(workspace, monkeypatch):
    monkeypatch.setattr(campaigns, "load_campaigns", load_campaigns)
    monkeypatch.setattr(config, "TXT_DIR", str(workspace.dirs["txt"]))   # plik kampanii tylko w tym teście
    campaigns.update_campaign(Campaign("Warhammer", "Warhammer 4", player_characters={"Jan Kowalski": "Ola"},
                                       glossary={"przeciwnicy": ("Troll",), "npc": ("Hans",)}))
    cards.save_template("Warhammer", [("Zdr", "Zdrowie"), ("Ini", "Inicjatywa")], "Zdr", None)
    cards.save_card("Warhammer", "Troll", {"Zdr": "18", "Ini": "25"}, "", "")
    cards.save_card("Warhammer", "Jan Kowalski", {"Zdr": "12/14", "Ini": "41"}, "", "")


def test_participants_from_cards(workspace, monkeypatch):
    _campaign(workspace, monkeypatch)
    sp.create("Warhammer_261204")
    trolls = combat.participants("Warhammer_261204", ["troll"], 2)
    assert [(p["name"], p["hp"], p["hp_max"], p["init"], p["side"]) for p in trolls] == \
        [("Troll 1", 18, 18, 25, "wrogowie"), ("Troll 2", 18, 18, 25, "wrogowie")]
    many = combat.participants("Warhammer_261204", ["Jan Kowalski", "Hans"], 3)
    assert [p["name"] for p in many] == ["Jan Kowalski", "Hans 1", "Hans 2", "Hans 3"]   # postać gracza zawsze 1
    jan, hans, other = combat.participants("Warhammer_261204", ["Jan Kowalski", "Hans", "Bandyta"])
    assert (jan["name"], jan["hp"], jan["init"], jan["side"]) == ("Jan Kowalski", 12, 41, "gracze")
    assert (hans["side"], hans["hp"]) == ("sojusznicy", None) and other["name"] == "Bandyta"
    assert combat.party("Warhammer_261204") == ["Jan Kowalski"]


def test_save_and_map_image_kept(workspace, monkeypatch):
    _campaign(workspace, monkeypatch)
    sp.create("Warhammer_261204")
    assert combat.load("Warhammer_261204")["participants"] == []
    mapa = sp.add_image("Warhammer_261204", "most.png", b"png")
    scene = sp.add_scene("Warhammer_261204", "Most")
    saved = sp.save_scene("Warhammer_261204", scene.id, scene.version, images=[mapa])
    state = combat.empty()
    state.update(active=True, round=2, participants=combat.participants("Warhammer_261204", ["Troll"]) + [{"name": "X", "side": "zła"}],
                 map={"image": mapa, "strokes": [{"color": "#000", "width": 0.005, "points": [[0.123456, 0.5]]}],
                      "tokens": [{"id": "a", "x": 0.5, "y": 0.25}]})
    combat.save("Warhammer_261204", state)
    loaded = combat.load("Warhammer_261204")
    assert loaded["round"] == 2 and loaded["participants"][1]["side"] == "wrogowie"
    assert (loaded["participants"][0]["w"], loaded["participants"][0]["h"]) == (1, 1)
    sizes = [{"w": 3}, {"w": 1, "h": 4}, {"w": 0, "h": 50}, {"w": "x"}, {"size": 2}]
    assert [(p["w"], p["h"]) for p in combat.clean({"participants": sizes})["participants"]] == \
        [(3, 3), (1, 4), (1, 10), (1, 1), (2, 2)]
    assert loaded["map"]["strokes"][0]["points"] == [[0.1235, 0.5]]
    sp.save_scene("Warhammer_261204", scene.id, saved.version, images=[])   # scena już nie używa - mapka tak
    assert sp.image_file("Warhammer_261204", mapa).is_file()
    assert combat.first_number("ok. 8") == 8 and combat.first_number("—") is None
