"""Zakładki PDF: format w scenie i w kampanii, folder PDF-ów, otwieranie na stronie, okno."""
import pytest

from rpg_chronicler import pdf_bookmarks as pb
from rpg_chronicler import session_plans as sp
from rpg_chronicler import settings
from rpg_chronicler.web import pdf_api, plans_api


def test_bookmark_list_formats():
    items = [["Zasady", "podrecznik.pdf", 12], ["bez strony.pdf", "przygoda.pdf"], {"label": " Mapa ", "file": "a/b.pdf",
             "page": "7"}, {"file": "  "}, ["x", "y.pdf", "zła"], ["x", "z.pdf", -3], "śmieć"]
    assert [(b.label, b.file, b.page) for b in pb.bookmark_list(items)] == [
        ("Zasady", "podrecznik.pdf", 12), ("bez strony.pdf", "przygoda.pdf", 1), ("Mapa", "a/b.pdf", 7),
        ("x", "y.pdf", 1), ("x", "z.pdf", 1)]
    assert pb.label_of(pb.Bookmark("", "Podręczniki/Bestiariusz.pdf", 3)) == "Bestiariusz, s. 3"


def test_scene_keeps_bookmarks(workspace):
    sp.create("Warhammer_261204")
    scene = sp.add_scene("Warhammer_261204", "Karczma")
    sp.save_scene("Warhammer_261204", scene.id, scene.version, pdfs=[["Walka", "zasady.pdf", 120]])
    text = sp._scene_path("Warhammer_261204", scene.id).read_text(encoding="utf-8")
    assert 'pdf = [["Walka", "zasady.pdf", 120]]' in text
    loaded = sp.load("Warhammer_261204").scenes[0]
    assert loaded.to_dict()["pdfs"] == [{"label": "Walka", "file": "zasady.pdf", "page": 120}]
    sp.save_scene("Warhammer_261204", scene.id, loaded.version, body="Tekst")   # inne pola nie gubią zakładek
    assert sp.load("Warhammer_261204").scenes[0].pdfs[0].page == 120


def test_campaign_bookmarks_with_version(workspace):
    assert pb.load_campaign("Zakon") == ([], "")
    version = pb.save_campaign("Zakon", pb.bookmark_list([['Tabela "A"', "d\\x.pdf", 5]]), "")
    bookmarks, loaded = pb.load_campaign("Zakon")
    assert loaded == version and (bookmarks[0].label, bookmarks[0].file, bookmarks[0].page) == ('Tabela "A"', "d\\x.pdf", 5)
    with pytest.raises(pb.VersionConflict):
        pb.save_campaign("Zakon", [], "stara")
    assert pb.save_campaign("Zakon", [], version) == "" and not pb.campaign_path("Zakon").exists()


def test_open_on_page(tmp_path):
    folder = tmp_path / "Dokumenty"
    (folder / "Podręczniki").mkdir(parents=True)
    book = folder / "Podręczniki" / "zasady.pdf"
    book.write_bytes(b"%PDF-1.4")
    calls = []
    popen = lambda args, **kw: calls.append(args)
    result = pb.open_bookmark("Podręczniki/zasady.pdf", 42, str(folder), popen=popen,
                              available=lambda p: f"/usr/bin/{p}" if p == "okular" else None)
    assert calls == [["/usr/bin/okular", "--unique", "-p", "42", str(book)]] and result == {"program": "okular", "page": True}
    calls.clear()
    pb.open_bookmark(str(book), 0, "/nie/ma", popen=popen, available=lambda p: p if p == "evince" else None)
    assert calls == [["evince", "-i", "1", str(book)]]           # ścieżka bezwzględna, strona co najmniej 1
    opened = []
    assert pb.open_bookmark("Podręczniki/zasady.pdf", 3, str(folder), popen=popen, available=lambda p: None,
                            fallback=opened.append) == {"program": "", "page": False}
    assert opened == [str(book)]
    with pytest.raises(pb.PdfError, match="Nie ma pliku"):
        pb.open_bookmark("brak.pdf", 1, str(folder), popen=popen)
    assert pb.find_files(str(folder), "zasady") == ["Podręczniki/zasady.pdf"]
    assert pb.relative_to_folder(str(book), str(folder)) == "Podręczniki/zasady.pdf"
    assert pb.relative_to_folder("/inny/plik.pdf", str(folder)) == "/inny/plik.pdf"


def test_window_api(workspace, tmp_path, monkeypatch):
    folder = tmp_path / "pdf"
    folder.mkdir()
    (folder / "przygoda.pdf").write_bytes(b"%PDF-1.4")
    path = tmp_path / "ustawienia.toml"
    settings.save({"pdf.folder": str(folder)}, path)
    monkeypatch.setenv(settings.ENV_VAR, str(path))
    plans_api.create("Warhammer", "2026-12-04")
    scene = plans_api.add_scene("Warhammer_261204", "Most")
    saved = plans_api.save_scene("Warhammer_261204", scene["id"], scene["version"],
                                 {"pdfs": [{"label": "Most", "file": str(folder / "przygoda.pdf"), "page": 9, "missing": True},
                                           {"label": "", "file": "brak.pdf", "page": 1}]})
    assert saved["pdfs"] == [{"label": "Most", "file": "przygoda.pdf", "page": 9, "text": "Most, s. 9", "missing": False},
                             {"label": "", "file": "brak.pdf", "page": 1, "text": "brak, s. 1", "missing": True}]
    first = pdf_api.save_campaign("Warhammer", [{"label": "", "file": "przygoda.pdf", "page": 2}], "")
    assert first["bookmarks"][0]["text"] == "przygoda, s. 2"
    assert pdf_api.save_campaign("Warhammer", [], "stara")["conflict"]
    assert plans_api.plan("Warhammer_261204")["campaign_pdfs"] == first["bookmarks"]
    assert pdf_api.search_files("przyg") == {"files": ["przygoda.pdf"], "folder": str(folder)}


def test_campaign_folder(workspace, tmp_path, monkeypatch):
    general, own = tmp_path / "ogolny", tmp_path / "Zakon PDF"
    (own / "Przygody").mkdir(parents=True)
    general.mkdir()
    (own / "zasady.pdf").write_bytes(b"%PDF-1.4")
    path = tmp_path / "ustawienia.toml"
    settings.save({"pdf.folder": str(general)}, path)
    monkeypatch.setenv(settings.ENV_VAR, str(path))
    assert pdf_api.folder("Zakon") == str(general) and pdf_api.campaign("Zakon")["own_folder"] == ""
    with pytest.raises(ValueError, match="Nie ma folderu"):
        pdf_api.set_folder("Zakon", str(tmp_path / "brak"))
    data = pdf_api.set_folder("Zakon", str(own))
    assert data["folder"] == data["own_folder"] == str(own) and pdf_api.folder("Radom") == str(general)
    assert settings.load()["pdf_foldery.Zakon"] == str(own)     # ustawienie lokalne, nie w danych kampanii
    assert pdf_api.search_files("zasady", "Zakon")["files"] == ["zasady.pdf"]
    assert pdf_api.search_files("zasady", "Radom")["files"] == []
    saved = pdf_api.save_campaign("Zakon", [{"label": "", "file": str(own / "zasady.pdf"), "page": 4}], "")
    assert saved["bookmarks"][0]["file"] == "zasady.pdf" and not saved["bookmarks"][0]["missing"]
    listing = pdf_api.browse("", "Zakon")
    assert listing == {"path": str(own), "parent": str(tmp_path), "dirs": ["Przygody"], "pdfs": 1}
    assert pb.browse(str(tmp_path / "brak" / "glebiej"))["path"] == str(tmp_path)   # najbliższy istniejący
    assert pdf_api.set_folder("Zakon", "")["own_folder"] == "" and "pdf_foldery.Zakon" not in settings.load()
