import os

import pytest

from rpg_chronicler import campaigns, cli
from rpg_chronicler.campaign_tools import diary
from rpg_chronicler.campaigns import Campaign
from rpg_chronicler.session import list_sessions
from rpg_chronicler.transcript import Segment, Transcript, save_speaker_mapping

CAMPAIGN = Campaign(key="Warhammer", system="Warhammer Fantasy", context="Mazowsze, rok 1890.",
                    player_characters={"Jan Kowalski": "", "Krzysztof": "Ania", "Pan Tomasz": ""})


@pytest.fixture
def chronicles(workspace, monkeypatch):
    monkeypatch.setattr(campaigns, "load_campaigns", lambda: {"Warhammer": CAMPAIGN})
    summary = workspace.dirs["summary"]
    (summary / "Warhammer_261015_podsumowanie.txt").write_text(
        "📜 Kronika Sesji [Warhammer]: Most\n\nJan przekradł się przez most.", encoding="utf-8")
    (summary / "Warhammer_260918_podsumowanie.txt").write_text(
        "📜 Kronika Sesji [Warhammer]: Karczma\n\nDrużyna piła w karczmie.", encoding="utf-8")
    (summary / "Warhammer_261105_podsumowanie.txt").write_text(
        "Kronika Sesji: Wieża\n\nKrzysztof sam wspiął się na wieżę.", encoding="utf-8")
    (summary / "Fallout_261014_podsumowanie.txt").write_text("Jan w Toruniu.", encoding="utf-8")
    (summary / "Warhammer_261015_cytaty.txt").write_text("„Cicho!” — Jan\n„Ja nie” — MG\n", encoding="utf-8")
    (summary / "Warhammer_261015_wydarzenia.md").write_text("## Część 1\n- most nad Wisłą\n", encoding="utf-8")
    # Na sesji z karczmą Jan mówił (gracz → postać przez mapowanie), choć kronika go nie wymienia
    for name in ("Warhammer_261015", "Warhammer_261105", "Fallout_261014"):
        workspace.add_transcript(name, Transcript([Segment(0, 2, "Hej.", "SPEAKER_00")]).to_txt())
    workspace.add_transcript("Warhammer_260918", Transcript([Segment(0, 2, "Piwo!", "SPEAKER_01")]).to_txt())
    save_speaker_mapping(str(workspace.dirs["txt"] / "Warhammer_260918.txt"), {"SPEAKER_01": "jan"})
    return workspace


def test_diary_sessions_presence_and_prompt(chronicles):
    selected = diary.diary_sessions(CAMPAIGN, "Jan Kowalski", list_sessions())
    assert [s.name for s, _ in selected] == ["Warhammer_260918", "Warhammer_261015"]   # bez wieży i Fallouta
    session, chronicle = selected[1]
    prefix, prompt = diary.entry_prompt(session, CAMPAIGN, "Jan Kowalski", chronicle, previous="Wczoraj padało.")
    assert prefix.startswith('<kronika sesja="Warhammer_261015">') and "most nad Wisłą" in prefix
    assert "dziennika postaci Jan Kowalski (w materiale także: Jan, Kowalski)" in prompt
    assert "- „Cicho!”" in prompt and "Ja nie" not in prompt          # cytat „— Jan” to ta postać
    assert "<poprzedni_wpis>\nWczoraj padało.\n</poprzedni_wpis>" in prompt
    assert "Mazowsze, rok 1890." in prompt and "{" not in prompt
    assert "poprzedni_wpis" not in diary.entry_prompt(session, CAMPAIGN, "Jan Kowalski", chronicle)[1]
    assert diary.aliases("Pan Tomasz") == ["Pan Tomasz", "Tomasz"] and diary.aliases("Jan") == ["Jan"]
    assert diary.canonical_character(CAMPAIGN, "jan") == "Jan Kowalski"
    assert diary.canonical_character(CAMPAIGN, "krzysztof") == "Krzysztof"
    assert diary.canonical_character(CAMPAIGN, "Hans") == "Hans"
    assert diary.pdf_path("Warhammer", "Pan Tomasz").endswith("dziennik-Warhammer-Pan_Tomasz.pdf")


def test_build_uses_cache_and_skips_absent(chronicles):
    fake = chronicles.llm
    fake.response = "Piłem z towarzyszami."
    text = diary.build(lambda: fake, CAMPAIGN, "Jan Kowalski", list_sessions())
    assert text.startswith("# Dziennik: Jan Kowalski\n") and "wpisy: 2" in text
    assert "## 18.09.2026 — Karczma\n\nPiłem z towarzyszami." in text and "## 15.10.2026 — Most" in text
    assert len(fake.prompts) == 2
    assert "poprzedni_wpis" not in fake.prompts[0] and "Piłem z towarzyszami." in fake.prompts[1]
    diary.build(lambda: fake, CAMPAIGN, "Jan Kowalski", list_sessions())
    assert len(fake.prompts) == 2                     # wpisy z cache
    diary.build(lambda: fake, CAMPAIGN, "Jan Kowalski", list_sessions(), force=True)
    assert len(fake.prompts) == 4

    fake.response = "BRAK."
    with pytest.raises(diary.DiaryError):
        diary.build(lambda: fake, CAMPAIGN, "Krzysztof", list_sessions())
    with pytest.raises(diary.DiaryError):
        diary.build(lambda: fake, CAMPAIGN, "Nikt", list_sessions())


def test_diary_command_writes_markdown_and_pdf(chronicles, monkeypatch, capsys):
    from rpg_chronicler import chronicle_pdf
    written = {}
    monkeypatch.setattr(chronicle_pdf, "write_markdown_pdf", lambda text, path, line: written.update(path=path))
    chronicles.llm.response = "Wpis."
    assert cli.main(["diary", "Warhammer", "jan"]) == 0
    md = diary.markdown_path("Warhammer", "Jan Kowalski")
    assert os.path.exists(md) and written["path"] == diary.pdf_path("Warhammer", "Jan Kowalski")
    assert "[SUKCES] Dziennik postaci Jan Kowalski" in capsys.readouterr().out
