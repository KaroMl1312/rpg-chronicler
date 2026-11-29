"""Plany sesji: pliki, kolejność scen, wersje przy zapisie, tekst dla AI, okno i tryb sesji."""
import pytest

from rpg_chronicler import context, session_plans as sp
from rpg_chronicler.session import list_sessions
from rpg_chronicler.web import plans_api


def test_files_and_order(workspace):
    plan = sp.create("Warhammer_261204", "Zasadzka")
    assert plan.title == "Zasadzka" and plan.scenes == [] and sp.list_plans() == ["Warhammer_261204"]
    folder = sp.plan_dir("Warhammer_261204")
    assert folder.relative_to(workspace.dirs["txt"]).as_posix() == "kampanie/Warhammer/sesje/Warhammer_261204"
    first, second = sp.add_scene("Warhammer_261204", "Karczma"), sp.add_scene("Warhammer_261204", "Las")
    assert (folder / "plan.md").read_text(encoding="utf-8").count("sceny = []") == 1   # nowa scena nie zmienia plan.md
    assert [s.title for s in sp.load("Warhammer_261204").scenes] == ["Karczma", "Las"]
    version = sp.load("Warhammer_261204").version
    sp.reorder("Warhammer_261204", [second.id, first.id], version)
    third = sp.add_scene("Warhammer_261204", "Wieża")   # np. z innego komputera - na końcu
    assert [s.title for s in sp.load("Warhammer_261204").scenes] == ["Las", "Karczma", "Wieża"]
    sp.delete_scene("Warhammer_261204", second.id)
    assert [s.id for s in sp.load("Warhammer_261204").scenes] == [first.id, third.id]
    with pytest.raises(sp.PlanError):
        sp.create("Warhammer_261204")
    for bad in ("Warhammer", "Warhammer_zle", "../x_261204"):
        with pytest.raises(sp.PlanError):
            sp.create(bad)


def test_scene_fields_and_version_check(workspace):
    sp.create("Warhammer_261204")
    scene = sp.add_scene("Warhammer_261204", "Karczma")
    saved = sp.save_scene("Warhammer_261204", scene.id, scene.version, body='Hans mówi: "uważajcie"\n{nie pole}',
                          entries=["Hans", " Hans", "Ubersreik", ""])
    loaded = sp.load("Warhammer_261204").scenes[0]
    assert loaded.body.startswith('Hans mówi: "uważajcie"') and loaded.entries == ["Hans", "Ubersreik"]
    assert loaded.title == "Karczma" and not loaded.played
    with pytest.raises(sp.VersionConflict):
        sp.save_scene("Warhammer_261204", scene.id, scene.version, played=True)   # stara wersja
    sp.save_scene("Warhammer_261204", scene.id, saved.version, played=True)
    assert sp.load("Warhammer_261204").scenes[0].played


def test_plan_reaches_chronicle_prompt(workspace):
    sp.create("Warhammer_261204", "Zasadzka")
    plan = sp.load("Warhammer_261204")
    sp.save_plan("Warhammer_261204", "Zasadzka", "Gracze mają dotrzeć do Altdorfu.", plan.version)
    scene = sp.add_scene("Warhammer_261204", "Most")
    sp.save_scene("Warhammer_261204", scene.id, scene.version, body="Trolle pod mostem.", entries=["Hans"])
    text = sp.prompt_text("Warhammer_261204")
    assert "Tytuł: Zasadzka" in text and "Scena 1: Most (przypięte: Hans)\nTrolle pod mostem." in text
    workspace.add_transcript("Warhammer_261204", "[SPEAKER_00] [0.00s -> 2.00s] Idziemy przez most.")
    session = list_sessions(["Warhammer_261204"])[0]
    ctx = context.campaign_context(session)
    assert "<plan_sesji>" in ctx and "zamierzenia, nie przebieg" in ctx
    assert sp.prompt_text("Warhammer_261205") == ""


def test_window_api_and_session_mode(workspace):
    workspace.add_audio("Warhammer_261120")
    created = plans_api.create("Warhammer", "2026-12-04", "Zasadzka")
    assert created["name"] == "Warhammer_261204" and created["recorded"] is False
    assert plans_api.suggest_name("Warhammer", "2026-12-04")["error"]
    items = plans_api.planned_items({"Warhammer_261120"})
    assert items == [{"name": "Warhammer_261204", "campaign": "Warhammer", "title": "Zasadzka", "stage": "plan · 0 scen"}]
    scene = plans_api.add_scene("Warhammer_261204", "Most")
    saved = plans_api.save_scene("Warhammer_261204", scene["id"], scene["version"],
                                 {"body": "**Trolle**", "entries": ["Hans"], "name": "pomijane"})
    assert "<strong>Trolle</strong>" in saved["html"] and saved["entries"][0]["name"] == "Hans"
    stale = plans_api.save_scene("Warhammer_261204", scene["id"], scene["version"], {"played": True})
    assert stale["conflict"] and stale["plan"]["scenes"][0]["body"] == "**Trolle**"
    assert plans_api.scenes_label(1) == "1 scena" and plans_api.scenes_label(3) == "3 sceny"
    assert plans_api.scenes_label(12) == "12 scen" and plans_api.scenes_label(22) == "22 sceny"

    assert not plans_api.blocked(["summarize"])
    plans_api.set_session_mode("Warhammer_261204")
    try:
        assert plans_api.blocked(["summarize", "X"]) and plans_api.blocked(["transcribe"])
        assert not plans_api.blocked(["record", "X", "--dokoncz"]) and not plans_api.blocked(["sync"])
    finally:
        plans_api.set_session_mode(None)
    plans_api.delete_plan("Warhammer_261204")
    assert sp.list_plans() == []
