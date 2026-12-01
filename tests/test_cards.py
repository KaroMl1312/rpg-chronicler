"""Karty haseł: szablony kampanii, zapis z wersją, przeciwnicy, karty w trybie sesji (nazwy pól zmyślone)."""
import pytest

from rpg_chronicler import campaigns, cards, config, session_plans
from rpg_chronicler.campaigns import Campaign
from rpg_chronicler.web import campaign_api, plans_api

load_campaigns = campaigns.load_campaigns   # fixture workspace podmienia ją na pustą


@pytest.fixture
def wfrp(workspace, monkeypatch):
    monkeypatch.setattr(campaigns, "load_campaigns", load_campaigns)
    monkeypatch.setattr(config, "TXT_DIR", str(workspace.dirs["txt"]))
    campaigns.update_campaign(Campaign("Zakon", "Warhammer 4ed", player_characters={"Jan": ""},
                                       glossary={"npc": ("Hans",), "przeciwnicy": ("Goblin", "Herszt bandytów"),
                                                 "miejsca": ("Radom",)}))
    cards.save_template("Zakon", [("Atak", "Atak"), ("Obr", "Obrona"), ("Zdr", "Zdrowie")], "Zdr", None)
    return workspace


def test_default_template_is_generic():
    """Program nie zawiera pól konkretnych systemów RPG - bez pliku szablonu kampanii karta ma ogólne pola."""
    for system in ("Warhammer Fantasy Roleplay", "Fallout 2d20", "Dragonbane", ""):
        assert cards.default_template(system).fields == cards.GENERIC[0] and cards.default_template(system).life == "PŻ"


def test_enemies_are_a_glossary_category(wfrp):
    zakon = load_campaigns()["Zakon"]
    assert zakon.names("przeciwnicy") == ("Goblin", "Herszt bandytów") and zakon.category_of("goblin") == "przeciwnicy"
    assert "przeciwnicy" in open(campaigns.campaigns_file(), encoding="utf-8").read()


def test_card_save_load_order_and_versions(wfrp):
    card = cards.load_card("Zakon", "Goblin")
    assert card.stats == {} and card.version == ""
    version = cards.save_card("Zakon", "Goblin", {"Atak": "25", "Zdr": "8", "Ugryzienie": "+2", "Obr": ""},
                              "Ucieka, gdy straci połowę życia.", card.version)
    path = cards.card_path("Zakon", "Goblin")
    assert path.relative_to(wfrp.dirs["txt"]).as_posix() == "kampanie/Zakon/karty/goblin.md"
    loaded = cards.load_card("Zakon", "Goblin")
    assert loaded.stats == {"Atak": "25", "Zdr": "8", "Ugryzienie": "+2"} and loaded.notes.startswith("Ucieka")
    with pytest.raises(session_plans.VersionConflict):
        cards.save_card("Zakon", "Goblin", {"Atak": "30"}, "", "")
    template = cards.load_template("Zakon", "Warhammer 4ed")
    summary = cards.summary(loaded, template)
    assert [s["key"] for s in summary] == ["Atak", "Zdr", "Ugryzienie"] and summary[1]["life"]
    cards.save_card("Zakon", "Goblin", {}, "  ", version)   # pusta karta = brak pliku
    assert not path.exists()


def test_template_editing(wfrp):
    assert cards.parse_template_text("PŻ - Punkty życia\nAtak\n\nPŻ = duplikat\nObr=Obrona") == [
        ("PŻ", "Punkty życia"), ("Atak", "Atak"), ("Obr", "Obrona")]
    data = campaign_api.card_template("Zakon")
    assert data["custom"] and data["life"] == "Zdr" and data["text"].startswith("Atak\nObr - Obrona")
    saved = campaign_api.save_card_template("Zakon", "PŻ - Punkty życia\nAtak", "PŻ", data["version"])
    assert saved["custom"] and saved["life"] == "PŻ" and [f["key"] for f in saved["fields"]] == ["PŻ", "Atak"]
    with pytest.raises(ValueError):
        campaign_api.save_card_template("Zakon", "Atak", "PŻ", saved["version"])   # pole życia spoza szablonu
    with pytest.raises(ValueError):
        campaign_api.save_card_template("Zakon", "", "", saved["version"])


def test_window_card_and_session_mode(wfrp):
    assert campaign_api.card("Zakon", "goblin")["has_card"] and campaign_api.card("Zakon", "Jan")["has_card"]
    assert not campaign_api.card("Zakon", "Radom")["has_card"]
    data = campaign_api.card("Zakon", "Goblin")
    assert [f["key"] for f in data["fields"]][:2] == ["Atak", "Obr"] and data["version"] == ""
    saved = campaign_api.save_card("Zakon", "Goblin", {"stats": {"Atak": "25", "Zdr": "8"}, "notes": "**Tchórzliwy**"}, "")
    stale = campaign_api.save_card("Zakon", "Goblin", {"stats": {"Atak": "30"}}, "")
    assert stale["conflict"] and stale["card"]["version"] == saved["version"]

    session_plans.create("Zakon_261204")
    scene = session_plans.add_scene("Zakon_261204", "Zasadzka")
    session_plans.save_scene("Zakon_261204", scene.id, scene.version, entries=["goblin", "Hans"])
    entries = plans_api.plan("Zakon_261204")["scenes"][0]["entries"]
    goblin = entries[0]
    assert goblin["name"] == "Goblin" and goblin["category"] == "przeciwnicy"
    assert [s["key"] for s in goblin["stats"]] == ["Atak", "Zdr"] and "<strong>Tchórzliwy</strong>" in goblin["notes_html"]
    assert entries[1]["stats"] == [] and entries[1]["notes_html"] == ""
    assert {"name": "Goblin", "group": "Przeciwnicy"} in plans_api.plan("Zakon_261204")["names"]


def test_npc_template_sections_and_weapons(wfrp):
    """Osobny szablon BN-ów: sekcje karty, broń z doliczonym modyfikatorem, pola w oknie walki (nazwy zmyślone)."""
    from rpg_chronicler import combat
    assert not campaign_api.card_template("Zakon", "bn")["custom"]        # bez pliku = kopia głównego
    campaign_api.save_card_template("Zakon", "Ruch\nMod - Premia do obrażeń\nZdr - Zdrowie\nOsłona", "Zdr", None,
                                    "bn", "Mod", ["Ruch", "Osłona", "Nieznane"], ["umiejetnosci", "bron", "zle"])
    bn = cards.template_for("Zakon", "Warhammer 4ed", "przeciwnicy")
    assert (bn.kind, bn.life, bn.mod, bn.combat, bn.sections) == ("bn", "Zdr", "Mod", ["Ruch", "Osłona"],
                                                                  ["umiejetnosci", "bron"])
    assert cards.template_for("Zakon", "Warhammer 4ed", "postacie_graczy").life == "Zdr"   # gracze po staremu
    campaign_api.save_card("Zakon", "Herszt bandytów", {
        "stats": {"Ruch": "10", "Mod": "+k4", "Zdr": "15", "Osłona": "Kolczuga (4)"}, "notes": "Chce złota.",
        "skills": [{"name": "Bijatyka", "value": "14"}, {"name": "", "value": ""}],
        "abilities": ["Szarża", " "], "weapons": [{"name": "Topór", "skill": "15", "damage": "2k6"}],
        "equipment": "Sakiewka", "other": ""}, "")
    loaded = cards.load_card("Zakon", "Herszt bandytów")
    assert loaded.skills == [("Bijatyka", "14")] and loaded.abilities == ["Szarża"]
    assert loaded.weapons == [("Topór", "15", "2k6")] and loaded.equipment == "Sakiewka"
    view = cards.view(loaded, bn)
    assert view["weapons"][0]["total"] == "2k6+k4" and [c["key"] for c in view["combat"]] == ["Ruch", "Osłona"]
    window = campaign_api.card("Zakon", "Herszt bandytów")
    assert window["sections"] == ["umiejetnosci", "bron", "zdolnosci", "wyposazenie"] and window["mod"] == "Mod"
    assert "Herszt bandytów" in campaign_api.card("Zakon", "Goblin")["others"]
    assert campaign_api.copy_card("Zakon", "Goblin", "herszt bandytów")["weapons"][0]["damage"] == "2k6"
    assert [cards.damage_with_mod("k10", m) for m in ("—", "", "k6", "+2", "-1")] == ["k10", "k10", "k10+k6", "k10+2", "k10-1"]
    session_plans.create("Zakon_261204")
    herszt = combat.participants("Zakon_261204", ["Herszt bandytów"])[0]
    assert (herszt["hp"], herszt["weapons"], herszt["info"]) == (15, ["Topór · 15 · 2k6+k4"], ["Ruch: 10", "Osłona: Kolczuga (4)"])
    campaign_api.delete_card_template("Zakon", "bn")
    assert cards.template_for("Zakon", "Warhammer 4ed", "przeciwnicy").kind == ""


def test_monster_template_attacks_size_and_turns(wfrp):
    """Karta przełączona na szablon potworów: tabela ataków, rozmiar → znacznik, tury w rundzie (nazwy zmyślone)."""
    from rpg_chronicler import combat
    assert not campaign_api.card("Zakon", "Goblin")["can_be_monster"]           # bez szablonu potworów - bez przełącznika
    campaign_api.save_card_template("Zakon", "Furia\nWielkość\nZdr - Zdrowie", "Zdr", None, "potwor", "", ["Furia"],
                                    ["ataki", "inne"], "Wielkość", "Mały = 1\nWielki = 2\nzły\nOlbrzymi = 30", "Furia")
    t = cards.load_template("Zakon", "", "potwor")
    assert (t.size, t.sizes, t.turns, t.sections) == ("Wielkość", [("Mały", 1), ("Wielki", 2), ("Olbrzymi", 10)],
                                                       "Furia", ["ataki", "inne"])
    assert campaign_api.card("Zakon", "Goblin")["can_be_monster"] and not campaign_api.card("Zakon", "Jan")["can_be_monster"]
    campaign_api.save_card("Zakon", "Goblin", {"kind": "potwor", "stats": {"Furia": "PG-1 (min. 1)", "Wielkość": "wielki", "Zdr": "30"},
                                               "attacks": [{"name": "Ugryzienie!", "description": "Zadaje **2k6**."},
                                                           {"name": "Ryk!", "description": ""}, {"name": "", "description": ""}]}, "")
    loaded = cards.load_card("Zakon", "Goblin")
    assert loaded.kind == "potwor" and loaded.attacks == [("Ugryzienie!", "Zadaje **2k6**."), ("Ryk!", "")]
    window = campaign_api.card("Zakon", "Goblin")
    assert window["template_kind"] == "potwor" and window["sections"] == ["ataki", "inne"]
    view = cards.view(loaded, cards.template_for("Zakon", "", "przeciwnicy", "potwor"))
    assert (view["die"], view["turns"], view["size"]) == ("k2", "PG-1 (min. 1)", 2)
    session_plans.create("Zakon_261204")
    goblin = combat.participants("Zakon_261204", ["Goblin"])[0]
    assert (goblin["attacks"], goblin["turns_rule"], goblin["w"], goblin["h"], goblin["hp"]) == \
        (["Ugryzienie!", "Ryk!"], "PG-1 (min. 1)", 2, 2, 30)
    entry = plans_api.entry_card("Zakon_261204", "goblin")
    assert "<strong>2k6</strong>" in entry["attacks"][0]["html"] and entry["die"] == "k2"
    campaign_api.save_card("Zakon", "Goblin", {"kind": "", "stats": {"Zdr": "30"}}, cards.load_card("Zakon", "Goblin").version)
    assert campaign_api.card("Zakon", "Goblin")["template_kind"] == ""         # z powrotem zwykły przeciwnik
