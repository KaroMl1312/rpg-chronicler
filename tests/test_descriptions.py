"""Opisy i zdjęcia haseł kampanii (postacie, BN-i, miejsca…): kampanie.toml, obrazy/, encyklopedia, `describe`."""
import json

import pytest

from rpg_chronicler import campaigns, cli, config
from rpg_chronicler.campaign_tools import encyclopedia
from rpg_chronicler.campaigns import Campaign, load_campaigns

CAMPAIGN = Campaign("Warhammer", "Warhammer Fantasy", player_characters={"Jan Kowalski": "Ania"},
                    glossary={"npc": ("Ojciec Tadeusz", "Hans"), "miejsca": ("Radom",)},
                    descriptions={"Ojciec Tadeusz": "Proboszcz z Radomia.\nPomógł drużynie."})


def test_descriptions_roundtrip_and_pruning(tmp_path):
    path = str(tmp_path / "kampanie.toml")
    campaign = CAMPAIGN.with_description("jan kowalski", "Tropicielka z Mazowsza.").with_description("Ktoś", "x")
    campaigns.save_campaigns({"Warhammer": campaign}, path)
    content = open(path, encoding="utf-8").read()
    assert "[Warhammer.opisy]" in content and "Ktoś" not in content       # opis nazwy spoza słownika odpada
    assert content.index("[Warhammer.opisy]") < content.index("[Warhammer.postacie_graczy]")
    loaded = load_campaigns(path)["Warhammer"]
    assert loaded.description("ojciec tadeusz") == "Proboszcz z Radomia.\nPomógł drużynie."
    assert loaded.description("Jan Kowalski") == "Tropicielka z Mazowsza."
    assert loaded.player_characters == {"Jan Kowalski": "Ania"} and loaded.description("Hans") == ""
    assert loaded.with_description("Ojciec Tadeusz", "  ").description("Ojciec Tadeusz") == ""   # pusty = usuń


def test_images(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "TXT_DIR", str(tmp_path / "txt"))
    photo = tmp_path / "Tadeusz.JPG"
    photo.write_bytes(b"jpeg")
    assert campaigns.image_path("Warhammer", "Ojciec Tadeusz") is None
    saved = campaigns.set_image("Warhammer", "Ojciec Tadeusz", str(photo))
    assert saved == str(tmp_path / "txt" / "obrazy" / "Warhammer" / "ojciec_tadeusz.jpg")
    png = tmp_path / "nowe.png"
    png.write_bytes(b"png")
    campaigns.set_image("Warhammer", "ojciec tadeusz", str(png))     # zastępuje (inne rozszerzenie)
    assert campaigns.image_path("Warhammer", "Ojciec Tadeusz").endswith("ojciec_tadeusz.png")
    assert sorted(p.name for p in (tmp_path / "txt" / "obrazy" / "Warhammer").iterdir()) == ["ojciec_tadeusz.png"]
    with pytest.raises(ValueError):
        campaigns.set_image("Warhammer", "Hans", str(tmp_path / "plik.gif"))
    campaigns.remove_image("Warhammer", "Ojciec Tadeusz")
    assert campaigns.image_path("Warhammer", "Ojciec Tadeusz") is None


def test_fill_descriptions_keeps_existing():
    from_ai = [encyclopedia.Entry("ojciec tadeusz", "npc", "Opis od AI."), encyclopedia.Entry("Hans", "npc", "Kupiec."),
               encyclopedia.Entry("Nowy BN", "npc", "Spoza słownika.")]
    updated, filled = encyclopedia.fill_descriptions(CAMPAIGN, from_ai)
    assert filled == ["Hans"]
    assert updated.description("Ojciec Tadeusz").startswith("Proboszcz") and updated.description("Hans") == "Kupiec."
    assert updated.description("Nowy BN") == ""
    entries = {e.name: e for e in encyclopedia.merge(encyclopedia.glossary_entries(updated), from_ai)}
    assert entries["Ojciec Tadeusz"].description.startswith("Proboszcz")    # opis z kampanii wygrywa z AI


def test_describe_command(workspace, monkeypatch, capsys):
    saved = {}
    monkeypatch.setattr(campaigns, "load_campaigns", lambda path=None: {"Warhammer": saved.get("c", CAMPAIGN)})
    monkeypatch.setattr(campaigns, "update_campaign", lambda c, path=None: saved.update(c=c))
    workspace.add_transcript("Warhammer_261105", "[0.00s -> 1.00s] Witajcie.\n")
    (workspace.dirs["summary"] / "Warhammer_261105_podsumowanie.txt").write_text("Hans sprzedał linę.", "utf-8")
    workspace.llm.response = json.dumps({"hasla": [{"nazwa": "Hans", "kategoria": "npc", "opis": "Kupiec z mostu.",
                                                    "sesje": ["Warhammer_261105"]}]})
    assert cli.main(["describe", "Warhammer"]) == 0
    out = capsys.readouterr().out
    assert "dodano 1 (Hans)" in out and "Bez opisu (2): Jan Kowalski, Radom" in out
    assert saved["c"].description("Hans") == "Kupiec z mostu."
    assert cli.main(["describe", "Warhammer"]) == 0                     # odpowiedź z cache, nic nowego
    assert len(workspace.llm.prompts) == 1 and "brak nowych opisów" in capsys.readouterr().out
