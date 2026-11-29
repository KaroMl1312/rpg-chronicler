"""Karty haseł: szablony per system, zapis z wersją, przeciwnicy, karty w trybie sesji."""
import pytest

from rpg_chronicler import campaigns, cards, config, session_plans
from rpg_chronicler.campaigns import Campaign
from rpg_chronicler.web import campaign_api, plans_api

load_campaigns = campaigns.load_campaigns   # fixture workspace podmienia ją na pustą


@pytest.fixture
def wfrp(workspace, monkeypatch):
    monkeypatch.setattr(campaigns, "load_campaigns", load_campaigns)
    monkeypatch.setattr(config, "TXT_DIR", str(workspace.dirs["txt"]))
    campaigns.update_campaign(Campaign("Zakon", "Warhammer 4ed", player_characters={"Fen": ""},
                                       glossary={"npc": ("Hans",), "przeciwnicy": ("Goblin", "Herszt bandytów"),
                                                 "miejsca": ("Ubersreik",)}))
    return workspace


def test_default_templates_follow_system():
    assert cards.default_template("Warhammer Fantasy Roleplay").life == "Żyw"
    assert cards.default_template("Fallout 2d20").fields[0] == ("S", "Siła")
    assert cards.default_template("Dragonbane").life == "PŻ"
    assert cards.default_template("Zew Cthulhu").fields == cards.GENERIC[0]


def test_enemies_are_a_glossary_category(wfrp):
    zakon = load_campaigns()["Zakon"]
    assert zakon.names("przeciwnicy") == ("Goblin", "Herszt bandytów") and zakon.category_of("goblin") == "przeciwnicy"
    assert "przeciwnicy" in open(campaigns.campaigns_file(), encoding="utf-8").read()


def test_card_save_load_order_and_versions(wfrp):
    card = cards.load_card("Zakon", "Goblin")
    assert card.stats == {} and card.version == ""
    version = cards.save_card("Zakon", "Goblin", {"WW": "25", "Żyw": "8", "Ugryzienie": "+2", "S": ""},
                              "Ucieka, gdy straci połowę życia.", card.version)
    path = cards.card_path("Zakon", "Goblin")
    assert path.relative_to(wfrp.dirs["txt"]).as_posix() == "kampanie/Zakon/karty/goblin.md"
    loaded = cards.load_card("Zakon", "Goblin")
    assert loaded.stats == {"WW": "25", "Żyw": "8", "Ugryzienie": "+2"} and loaded.notes.startswith("Ucieka")
    with pytest.raises(session_plans.VersionConflict):
        cards.save_card("Zakon", "Goblin", {"WW": "30"}, "", "")
    template = cards.load_template("Zakon", "Warhammer 4ed")
    summary = cards.summary(loaded, template)
    assert [s["key"] for s in summary] == ["WW", "Żyw", "Ugryzienie"] and summary[1]["life"]
    cards.save_card("Zakon", "Goblin", {}, "  ", version)   # pusta karta = brak pliku
    assert not path.exists()


def test_template_editing(wfrp):
    assert cards.parse_template_text("PŻ - Punkty życia\nAtak\n\nPŻ = duplikat\nObr=Obrona") == [
        ("PŻ", "Punkty życia"), ("Atak", "Atak"), ("Obr", "Obrona")]
    data = campaign_api.card_template("Zakon")
    assert not data["custom"] and data["life"] == "Żyw" and data["text"].startswith("WW - Walka Wręcz")
    saved = campaign_api.save_card_template("Zakon", "PŻ - Punkty życia\nAtak", "PŻ", None)
    assert saved["custom"] and saved["life"] == "PŻ" and [f["key"] for f in saved["fields"]] == ["PŻ", "Atak"]
    with pytest.raises(ValueError):
        campaign_api.save_card_template("Zakon", "Atak", "PŻ", saved["version"])   # pole życia spoza szablonu
    with pytest.raises(ValueError):
        campaign_api.save_card_template("Zakon", "", "", saved["version"])


def test_window_card_and_session_mode(wfrp):
    assert campaign_api.card("Zakon", "goblin")["has_card"] and campaign_api.card("Zakon", "Fen")["has_card"]
    assert not campaign_api.card("Zakon", "Ubersreik")["has_card"]
    data = campaign_api.card("Zakon", "Goblin")
    assert [f["key"] for f in data["fields"]][:2] == ["WW", "US"] and data["version"] == ""
    saved = campaign_api.save_card("Zakon", "Goblin", {"WW": "25", "Żyw": "8"}, "**Tchórzliwy**", "")
    stale = campaign_api.save_card("Zakon", "Goblin", {"WW": "30"}, "", "")
    assert stale["conflict"] and stale["card"]["version"] == saved["version"]

    session_plans.create("Zakon_261204")
    scene = session_plans.add_scene("Zakon_261204", "Zasadzka")
    session_plans.save_scene("Zakon_261204", scene.id, scene.version, entries=["goblin", "Hans"])
    entries = plans_api.plan("Zakon_261204")["scenes"][0]["entries"]
    goblin = entries[0]
    assert goblin["name"] == "Goblin" and goblin["category"] == "przeciwnicy"
    assert [s["key"] for s in goblin["stats"]] == ["WW", "Żyw"] and "<strong>Tchórzliwy</strong>" in goblin["notes_html"]
    assert entries[1]["stats"] == [] and entries[1]["notes_html"] == ""
    assert {"name": "Goblin", "group": "Przeciwnicy"} in plans_api.plan("Zakon_261204")["names"]
