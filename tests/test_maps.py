"""Mapy kampanii: pliki, punkty, drużyna z trasą, wersje przy zapisie, obraz, okno."""
import base64
import shutil

import pytest

from rpg_chronicler import campaigns, config, maps
from rpg_chronicler.web import maps_api

load_campaigns = campaigns.load_campaigns   # fixture workspace podmienia ją na pustą


def test_map_files_pins_and_party(workspace):
    m = maps.create("Lublin", "  Okolice   Lublina ")
    assert m.name == "Okolice Lublina" and [x.name for x in maps.list_maps("Lublin")] == ["Okolice Lublina"]
    folder = maps.map_dir("Lublin", m.id)
    assert folder.relative_to(workspace.dirs["txt"]).as_posix() == f"kampanie/Lublin/mapy/{m.id}"
    pin = maps.add_pin("Lublin", m.id, "Radom", 0.25, 1.7, entries=["Pan Tomasz", " pan tomasz", ""], body="Miasto.\n")
    assert (pin.x, pin.y, pin.entries) == (0.25, 1.0, ["Pan Tomasz"])     # współrzędne przycięte do 0–1
    assert (folder / "punkty" / f"{pin.id}.md").is_file()
    second = maps.add_pin("Lublin", m.id, "Kozienice", 0.5, 0.5)
    loaded = maps.load("Lublin", m.id)
    assert [p.name for p in loaded.pins] == ["Kozienice", "Radom"] and loaded.pins[1].body == "Miasto."

    saved = maps.save("Lublin", m.id, loaded.version, party=[0.1, 0.2], trail=[[0.0, 0.0], ["0.05", "0.1"], "zle"])
    assert saved.party == (0.1, 0.2) and saved.trail == [(0.0, 0.0), (0.05, 0.1)]
    with pytest.raises(maps.VersionConflict):            # stara wersja (np. synchronizacja z innego komputera)
        maps.save("Lublin", m.id, loaded.version, party=None)
    assert maps.save("Lublin", m.id, saved.version, party=None).party is None

    moved = maps.save_pin("Lublin", m.id, pin.id, pin.version, x=0.3, name="Radom Stary")
    assert (moved.x, moved.y, moved.name, moved.entries) == (0.3, 1.0, "Radom Stary", ["Pan Tomasz"])
    with pytest.raises(maps.VersionConflict):
        maps.save_pin("Lublin", m.id, pin.id, pin.version, x=0.4)
    assert [(mm.name, p.name) for mm, p in maps.pins_with_entry("Lublin", "pan tomasz")] == [("Okolice Lublina", "Radom Stary")]
    maps.delete_pin("Lublin", m.id, second.id)
    assert [p.name for p in maps.load("Lublin", m.id).pins] == ["Radom Stary"]
    maps.delete("Lublin", m.id)
    assert maps.list_maps("Lublin") == [] and not folder.exists()


def test_bad_names_rejected(workspace):
    for key, map_id in (("../x", "abcdef12"), ("Lublin", "../../x"), ("Lublin", "ABC")):
        with pytest.raises(maps.MapError):
            maps.map_dir(key, map_id)
    with pytest.raises(maps.MapError):
        maps.load("Lublin", "abcdef12")
    with pytest.raises(maps.MapError):
        maps.image_file("Lublin", "abcdef12", "../kampanie.toml")


def test_image_replaces_previous(workspace):
    m = maps.create("Lublin", "Mapa")
    first = maps.set_image("Lublin", m.id, "Mapa Świata.PNG", b"png1")
    assert first.image.endswith("-mapa_świata.png") and maps.image_file("Lublin", m.id, first.image).read_bytes() == b"png1"
    second = maps.set_image("Lublin", m.id, "inna.jpg", b"jpg")
    assert not maps.image_file("Lublin", m.id, first.image).exists() and maps.load("Lublin", m.id).image == second.image
    with pytest.raises(maps.MapError):
        maps.set_image("Lublin", m.id, "mapa.pdf", b"x")


@pytest.mark.skipif(not (shutil.which("pdftoppm") and shutil.which("pdfinfo")), reason="brak poppler-utils")
def test_pdf_map_asks_for_page(workspace, monkeypatch):
    weasyprint = pytest.importorskip("weasyprint")
    pdf = weasyprint.HTML(string='<style>@page { size: 200mm 100mm }</style><p style="page-break-after: always">1</p>'
                                 "<p>2</p>").write_pdf()
    m = maps.create("Lublin", "Mapa")
    with pytest.raises(maps.PdfPageNeeded) as asked:
        maps.set_image("Lublin", m.id, "atlas.pdf", pdf)
    assert asked.value.pages == 2
    assert maps_api.upload_image("Lublin", m.id, "atlas.pdf", base64.b64encode(pdf).decode()) == {"pages": 2}
    monkeypatch.setattr(maps, "PDF_MAX_SIDE", 400)                 # dłuższy bok przycięty (plakaty A0)
    saved = maps.set_image("Lublin", m.id, "atlas.pdf", pdf, page=2)
    png = maps.image_file("Lublin", m.id, saved.image).read_bytes()
    assert saved.image.endswith("-atlas_strona_2.png") and png.startswith(b"\x89PNG")
    width = int.from_bytes(png[16:20], "big")
    assert 300 < width <= 400
    with pytest.raises(maps.MapError):
        maps.set_image("Lublin", m.id, "atlas.pdf", pdf, page=5)


def test_pdf_without_poppler(workspace, monkeypatch):
    monkeypatch.setenv("PATH", "")
    m = maps.create("Lublin", "Mapa")
    with pytest.raises(maps.MapError, match="poppler-utils"):
        maps.set_image("Lublin", m.id, "mapa.pdf", b"%PDF-1.4")


def test_web_api(workspace, monkeypatch):
    monkeypatch.setattr(campaigns, "load_campaigns", load_campaigns)
    monkeypatch.setattr(config, "TXT_DIR", str(workspace.dirs["txt"]))   # plik kampanii tylko w tym teście
    campaigns.update_campaign(campaigns.Campaign("Lublin", "Gra", glossary={"npc": ("Pan Tomasz",)},
                                                 descriptions={"Pan Tomasz": "Kupiec."}))
    with pytest.raises(ValueError):
        maps_api.map_list("Nieznana")
    created = maps_api.create("Lublin", "Świat")
    assert maps_api.map_list("Lublin")["maps"] == [{"id": created["id"], "name": "Świat"}]
    assert {"name": "Pan Tomasz", "group": "BN-i"} in maps_api.map_list("Lublin")["names"]
    with_image = maps_api.upload_image("Lublin", created["id"], "swiat.webp", base64.b64encode(b"webp").decode())
    assert maps_api.image_file("Lublin", created["id"], with_image["image"]).endswith(".webp")

    pin = maps_api.add_pin("Lublin", created["id"], {"name": "Targ", "x": 0.4, "y": 0.6, "entries": ["Pan Tomasz"],
                                                      "body": "**Duży** targ"})
    assert pin["entries"][0]["description"] == "Kupiec." and "<strong>Duży</strong>" in pin["html"]
    conflict = maps_api.save_pin("Lublin", created["id"], pin["id"], "stara", {"x": 0.1})
    assert conflict["conflict"] and conflict["map"]["pins"][0]["x"] == 0.4
    moved = maps_api.save_pin("Lublin", created["id"], pin["id"], pin["version"], {"x": 0.1})
    assert moved["x"] == 0.1

    view = maps_api.map_view("Lublin", created["id"])
    party = maps_api.save("Lublin", created["id"], view["version"], {"party": [0.5, 0.5], "trail": [[0.2, 0.2]]})
    assert party["party"] == [0.5, 0.5] and party["trail"] == [[0.2, 0.2]]
    assert maps_api.save("Lublin", created["id"], view["version"], {"party": None})["conflict"]

    added = maps_api.add_entry("Lublin", "Karczma Pod Lipą", "miejsca", "")
    assert added["known"] and "Karczma Pod Lipą" in load_campaigns()["Lublin"].names("miejsca")
    assert maps_api.entry_places("Lublin", "Pan Tomasz") == [{"map": created["id"], "map_name": "Świat",
                                                              "pin": pin["id"], "name": "Targ"}]
    maps_api.delete_pin("Lublin", created["id"], pin["id"])
    assert maps_api.entry_places("Lublin", "Pan Tomasz") == []
