"""„AI OFF”: przełącznik wyłączający funkcje, które wysyłają dane do zewnętrznych usług AI."""
import sys
import types

import pytest

from rpg_chronicler import cli, config, llm, settings, summary
from rpg_chronicler.campaign_tools import images
from rpg_chronicler.cli import parser
from rpg_chronicler.maintenance import backfill
from rpg_chronicler.session import list_sessions
from rpg_chronicler.transcript import load_speaker_mapping
from rpg_chronicler.web import api


@pytest.fixture
def ai_off(monkeypatch):
    monkeypatch.setattr(config, "AI_ENABLED", False)


def _args(*argv):
    return parser.build_parser().parse_args(list(argv))


def test_setting_reads_file(tmp_path):
    path = tmp_path / "ustawienia.toml"
    assert settings.ai_enabled(path)
    settings.save({"ai.wylaczone": True}, path)
    assert not settings.ai_enabled(path)


def test_needs_ai():
    assert cli.needs_ai(_args("summarize"))
    assert cli.needs_ai(_args("image", "Warhammer", "Jan"))
    assert cli.needs_ai(_args("revise", "Warhammer_261015", "popraw"))
    assert not cli.needs_ai(_args("revise", "Warhammer_261015", "--undo"))
    assert cli.needs_ai(_args("memory", "Warhammer", "--rebuild"))
    assert not cli.needs_ai(_args("memory", "Warhammer", "--accept"))
    assert not cli.needs_ai(_args("recap", "Warhammer", "--discord"))   # gotowy tekst
    assert cli.needs_ai(_args("recap", "Warhammer", "--discord", "--force"))
    for argv in (["transcribe"], ["status"], ["pdf", "X_1"], ["encyclopedia", "Warhammer"], ["run"], ["backfill"]):
        assert not cli.needs_ai(_args(*argv))


def test_ai_command_refused(workspace, ai_off, capsys):
    assert cli.main(["summarize"]) == 1
    assert "AI jest wyłączone" in capsys.readouterr().err
    assert workspace.llm.prompts == []


def test_clients_refuse(ai_off):
    with pytest.raises(llm.LLMError) as e:
        llm.get_client("claude-code")
    assert not e.value.retryable
    with pytest.raises(images.ImageError):
        images.get_image_client()


def test_run_skips_chronicles(workspace, ai_off, monkeypatch, capsys):
    import rpg_chronicler.summary as summary_module
    # bez importu prawdziwego runnera - w CI nie ma faster-whisper
    runner = types.ModuleType("rpg_chronicler.transcription.runner")
    runner.transcribe_sessions = lambda *a, **k: None
    monkeypatch.setitem(sys.modules, runner.__name__, runner)
    called = []
    monkeypatch.setattr(summary_module, "summarize_sessions", lambda *a, **k: called.append(1))
    assert cli.main(["run", "--offline", "--no-interactive"]) == 0
    assert not called
    assert "[POMINIĘTO] Kroniki" in capsys.readouterr().out


def test_speakers_without_suggestion(workspace, ai_off, monkeypatch):
    workspace.add_transcript("Warhammer_261015", "[SPEAKER_00] [0.00s -> 2.00s] Witajcie.\n"
                                                 "[SPEAKER_01] [2.00s -> 4.00s] Cześć.\n")
    monkeypatch.setattr(summary, "suggest_speakers", lambda *a: pytest.fail("bez AI nie ma sugestii"))
    answers = iter(["MG", "Jan"])
    monkeypatch.setattr("builtins.input", lambda prompt: next(answers))
    summary.name_speakers(list_sessions())
    assert load_speaker_mapping(list_sessions()[0].txt_path) == {"SPEAKER_00": "MG", "SPEAKER_01": "Jan"}
    summary.name_speakers(list_sessions(), suggest_only=True)   # okno: sugestia pominięta, bez błędu


def test_backfill_only_pdfs(workspace):
    summary_dir = workspace.dirs["summary"]
    workspace.add_transcript("Fallout_261014", "[0.00s -> 1.00s] Witajcie.\n")
    (summary_dir / "Fallout_261014_podsumowanie.txt").write_text("# Kronika\n\nTekst.", encoding="utf-8")
    steps = backfill.plan(list_sessions(), ai=False)
    assert [s.label for s in steps] == ["PDF Fallout_261014"]
    assert backfill.ai_requests(steps) == 0


def test_web_state_and_settings_field(workspace, monkeypatch, tmp_path):
    path = tmp_path / "ustawienia.toml"
    monkeypatch.setenv(settings.ENV_VAR, str(path))
    assert api.state()["ai"] is True
    settings.save({"ai.wylaczone": True}, path)
    assert api.state()["ai"] is False
    fields = [f["key"] for g in api.settings_payload()["groups"] for f in g["fields"]]
    assert "ai.wylaczone" in fields
