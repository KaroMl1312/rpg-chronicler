"""Nagrywanie sesji: mikrofony, nagrywanie przez ffmpeg (ton testowy zamiast mikrofonu), obróbka, okno."""
import json
import shutil
import subprocess
import sys
import time

import pytest

from rpg_chronicler import recording, settings
from rpg_chronicler.web import record_api
from rpg_chronicler.web.tasks import TaskRunner

needs_ffmpeg = pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="brak ffmpeg")


def tone(device):
    """Ton testowy w czasie rzeczywistym zamiast mikrofonu (cisza dla „cisza”)."""
    source = "anullsrc=r=48000:cl=mono" if device == "cisza" else "sine=f=440:r=48000,volume=0.4"
    return ["-re", "-f", "lavfi", "-i", source]


def wait_for(condition, seconds=10.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if condition():
            return True
        time.sleep(0.1)
    return False


def test_microphones_without_monitors():
    text = json.dumps([
        {"name": "alsa_output.usb-X.analog-stereo.monitor", "description": "Monitor of X", "sample_specification": "s16le"},
        {"name": "alsa_input.usb-EMEET.analog-stereo", "description": "EMEET OfficeCore", "sample_specification": "s16le 2ch 48000Hz"},
    ])
    assert recording.parse_pactl(text) == [
        recording.Device("alsa_input.usb-EMEET.analog-stereo", "EMEET OfficeCore (s16le 2ch 48000Hz)")]
    dshow = ('[in#0 @ 0000] "Integrated Camera" (video)\n'
             '[in#0 @ 0000] "Mikrofon (EMEET M0 Plus)" (audio)\n'
             '[in#0 @ 0000]   Alternative name "@device_cm_{33D9A762}\\wave_{1234}"\n')
    assert recording.parse_dshow(dshow) == [recording.Device("audio=Mikrofon (EMEET M0 Plus)", "Mikrofon (EMEET M0 Plus)")]


def test_capture_command_writes_flac_and_levels():
    command = recording.capture_command(["-f", "pulse", "-i", "mic"], recording.Path("/x/.S_261127.nagrywanie.mka"))
    assert command[:3] == ["ffmpeg", "-hide_banner", "-loglevel"] and "flac" in command and "-cluster_time_limit" in command
    assert any("astats" in part and "direct=1" in part for part in command)
    assert "flac" not in recording.capture_command(["-f", "pulse", "-i", "mic"], None)   # podgląd bez zapisu


def test_names(workspace):
    workspace.add_audio("Warhammer_261120")
    for bad in ("", "Warhammer 261127", "../Warhammer_261127", ".ukryta"):
        with pytest.raises(recording.RecordingError):
            recording.check_name(bad)
    with pytest.raises(recording.RecordingError, match="już istnieje"):
        recording.check_name("Warhammer_261120")
    recording.check_name("Warhammer_261127")
    assert record_api.suggest_name("Warhammer", "2026-11-27") == {"name": "Warhammer_261127", "error": ""}
    assert "już istnieje" in record_api.suggest_name("Warhammer", "2026-11-20")["error"]
    assert record_api.suggest_name("", "2026-11-27") == {"name": "", "error": ""}


@needs_ffmpeg
def test_record_stop_and_finish(workspace):
    recorder = recording.Recorder(source_args=tone)
    raw = recorder.start("Warhammer_261127", "ton")
    assert wait_for(lambda: recorder.status()["level"] > -30 and raw.exists() and raw.stat().st_size > 0)
    status = recorder.status()
    assert status["recording"] and status["name"] == "Warhammer_261127" and status["free_hours"] > 0
    with pytest.raises(recording.RecordingError, match="Trwa już"):
        recorder.start("Warhammer_261128", "ton")
    assert recorder.stop() == "Warhammer_261127" and not recorder.status()["recording"]
    assert recording.unfinished() == ["Warhammer_261127"]

    final = recording.finish("Warhammer_261127")
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,channels", "-of", "csv=p=0",
                            str(final)], capture_output=True, text=True, encoding="utf-8").stdout.strip()
    from rpg_chronicler.audio_trim import filter_applied
    assert filter_applied(str(final))   # „Nałóż filtr” w oknie go pominie
    assert final.name == "Warhammer_261127.flac" and probe == "flac,1"
    assert recording.kept_raw_path("Warhammer_261127").exists() and not raw.exists()
    assert recording.unfinished() == []
    with pytest.raises(recording.RecordingError):
        recording.finish("Warhammer_261127")   # nie ma już surowego pliku


@needs_ffmpeg
def test_crashed_recording_can_be_finished(workspace):
    recorder = recording.Recorder(source_args=tone)
    raw = recorder.start("Warhammer_261127", "ton")
    assert wait_for(lambda: raw.exists() and raw.stat().st_size > 20000)
    # awaria: ffmpeg nie kończy pliku (Windows: ffmpeg z Chocolatey to program pośredniczący - całe drzewo)
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(recorder.process.pid)], capture_output=True)
    else:
        recorder.process.kill()
    recorder.process.wait()
    assert not recorder.status()["recording"] and recording.unfinished() == ["Warhammer_261127"]
    assert recording.duration(recording.finish("Warhammer_261127", "")) > 0.5


@needs_ffmpeg
def test_preview_shows_level_without_file(workspace):
    recorder = recording.Recorder(source_args=tone)
    recorder.preview("ton")
    assert wait_for(lambda: recorder.status()["level"] > -30)
    assert recorder.status()["preview"] and not recorder.status()["recording"]
    recorder.preview("cisza")
    assert wait_for(lambda: recorder.status()["preview"] and recorder.status()["level"] == recording.SILENT_DB
                    and recorder.level_time > 0)
    assert recorder.stop() is None
    assert not recording.originals_dir().exists() or not list(recording.originals_dir().iterdir())


@needs_ffmpeg
def test_window_api(workspace, tmp_path, monkeypatch):
    monkeypatch.setenv("RPG_CHRONICLER_SETTINGS", str(tmp_path / "ustawienia.toml"))
    monkeypatch.setattr(record_api, "recorder", recording.Recorder(source_args=tone))
    monkeypatch.setattr(recording, "list_devices", lambda: [recording.Device("ton", "Ton")])
    assert record_api.devices()["device"] == "ton"
    assert record_api.start("Warhammer_261127", "ton", True)["recording"]
    assert settings.load()["nagrywanie.wyslij_na_drive"] is True
    assert record_api.stop()["stopped"] == "Warhammer_261127"
    assert record_api.finish_args("Warhammer_261127") == ["record", "Warhammer_261127", "--dokoncz", "--wyslij"]
    assert record_api.status()["unfinished"] == ["Warhammer_261127"]


def test_window_runs_only_post_processing():
    runner = TaskRunner(command=["false"])
    assert "obróbkę" in runner.start("Nagrywanie", ["record", "Warhammer_261127"])


def test_cli_options():
    from rpg_chronicler.cli.parser import build_parser
    args = build_parser().parse_args(["record", "Warhammer_261127", "--dokoncz", "--wyslij"])
    assert (args.session, args.finish, args.upload, args.no_upload) == ("Warhammer_261127", True, True, False)
    assert build_parser().parse_args(["record", "--mikrofony"]).devices


def test_system_default_first_and_marked():
    devices = [recording.Device("alsa_input.pci", "Wbudowany"), recording.Device("alsa_input.usb", "Mikrofon USB")]
    listed = recording.with_system_default(devices, "alsa_input.usb")
    assert listed[0] == recording.Device("default", "Domyślny mikrofon systemu (teraz: Mikrofon USB)")
    assert listed[2].label == "Mikrofon USB - domyślny w systemie" and listed[1] == devices[0]
    assert recording.with_system_default([], "")[0].label == "Domyślny mikrofon systemu"


def test_microphone_setting_options(workspace, tmp_path, monkeypatch):
    monkeypatch.setenv("RPG_CHRONICLER_SETTINGS", str(tmp_path / "ustawienia.toml"))
    found = [recording.Device("default", "Domyślny"), recording.Device("usb", "USB")]
    monkeypatch.setattr(recording, "list_devices", lambda: found)
    assert record_api.device_options() == ([("default", "Domyślny"), ("usb", "USB")], "default")
    settings.update({"nagrywanie.mikrofon": "usb"})
    assert record_api.device_options()[1] == "usb"
    settings.update({"nagrywanie.mikrofon": "odlaczony"})   # odłączony mikrofon nie znika z ustawień
    options, chosen = record_api.device_options()
    assert chosen == "odlaczony" and options[-1] == ("odlaczony", "odlaczony (niepodłączony)")
    from rpg_chronicler.web import api
    fields = {f["key"]: f for g in api.settings_payload()["groups"] for f in g["fields"]}
    assert fields["nagrywanie.mikrofon"]["kind"] == "microphone" and fields["nagrywanie.mikrofon"]["value"] == "odlaczony"


def test_sample_command_stops_by_itself():
    command = recording.sample_command(["-f", "pulse", "-i", "mic"], recording.Path("/x/p.wav"), 8, "highpass=f=80")
    assert command.index("-t") < command.index("-i") and command[command.index("-t") + 1] == "8"
    assert "highpass=f=80" in command and "pcm_s16le" in command and any("astats" in p for p in command)


@needs_ffmpeg
def test_sample_recorded_and_discarded(workspace, tmp_path, monkeypatch):
    monkeypatch.setenv("RPG_CHRONICLER_SETTINGS", str(tmp_path / "ustawienia.toml"))
    monkeypatch.setattr(record_api, "recorder", recording.Recorder(source_args=tone))
    monkeypatch.setattr(recording, "SAMPLE_SECONDS", 1)
    monkeypatch.setattr(recording, "list_devices", lambda: [recording.Device("ton", "Ton")])
    assert record_api.sample("")["sampling"]
    with pytest.raises(ValueError):
        record_api.sample_file()   # w trakcie nagrywania próbki nie ma jeszcze czego odsłuchać
    assert wait_for(lambda: not record_api.status()["sampling"])
    path = recording.Path(record_api.sample_file())
    assert 0.8 < recording.duration(path) < 1.5 and path == recording.sample_path()
    assert record_api.discard_sample() == {"ok": True} and not path.exists()

    record_api.sample("ton")   # zamknięcie ustawień w trakcie próbki: ffmpeg zatrzymany, plik usunięty
    record_api.discard_sample()
    assert not record_api.recorder.active and not recording.sample_path().exists()

    record_api.start("Warhammer_261127", "ton", False)
    with pytest.raises(recording.RecordingError, match="Trwa nagrywanie"):
        record_api.sample("ton")
    record_api.discard_sample()
    assert record_api.status()["recording"]   # wyjście z ustawień nie przerywa nagrywania sesji
    record_api.stop()
