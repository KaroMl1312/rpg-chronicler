"""Okno programu w prawdziwej przeglądarce: Chrome bez ekranu sterowany przez DevTools Protocol.

Przechodzi przez widoki (sesja, okna dialogowe, zakładki kampanii, hasło, tryb sesji z mapą i walką) na sztucznych
danych i zbiera błędy JS: wyjątki, console.error, nieudane wczytanie modułu. Skrypty okna to moduły ES - brakujący
import wychodzi dopiero w chwili użycia, a test statyczny łapie tylko część takich błędów.

Bez Chrome/Chromium albo biblioteki websockets test jest pomijany (CI instaluje websockets, Chrome mają obrazy
GitHuba).
"""
import asyncio
import json
import os
import shutil
import struct
import subprocess
import sys
import time
import zlib
from pathlib import Path
from urllib.parse import quote

import pytest

from rpg_chronicler import campaigns, cards, config, maps, music, pdf_bookmarks, session_plans, settings, voices
from rpg_chronicler.campaign_tools import names
from rpg_chronicler.campaigns import Campaign
from rpg_chronicler.session import Session
from rpg_chronicler.transcript import save_speaker_mapping
from rpg_chronicler.web.server import App, start_server

websockets = pytest.importorskip("websockets")

CHROME_NAMES = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome")
WINDOWS_CHROME = (r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                  r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe")
PLAN = "Zakon_261212"
SESSION = "Zakon_261201"


def find_chrome() -> str | None:
    for name in CHROME_NAMES:
        if path := shutil.which(name):
            return path
    return next((p for p in WINDOWS_CHROME if sys.platform == "win32" and os.path.exists(p)), None)


CHROME = find_chrome()
pytestmark = pytest.mark.skipif(CHROME is None, reason="brak Chrome/Chromium")


def png(width: int = 64, height: int = 48) -> bytes:
    """Mały szary PNG (obraz mapy) bez bibliotek do grafiki."""
    raw = b"".join(b"\x00" + b"\x80" * width for _ in range(height))
    chunk = lambda kind, data: (struct.pack(">I", len(data)) + kind + data
                                + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


@pytest.fixture
def data(workspace, monkeypatch):
    monkeypatch.setattr(campaigns, "load_campaigns", LOAD_CAMPAIGNS)
    monkeypatch.setattr(config, "TXT_DIR", str(workspace.dirs["txt"]))
    campaigns.update_campaign(Campaign("Zakon", "System", player_characters={"Jan Kowalski": ""},
                                       glossary={"npc": ("Pan Tomasz",), "miejsca": ("Lublin",),
                                                 "przeciwnicy": ("Bandyta",)},
                                       descriptions={"Pan Tomasz": "Kupiec z Lublina."}))
    workspace.add_transcript(SESSION, "[SPEAKER_00] [0.00s -> 2.00s] Wchodzicie do karczmy.\n"
                                      "[SPEAKER_01] [2.00s -> 3.00s] Zamawiam piwo.\n")
    (workspace.dirs["summary"] / f"{SESSION}_podsumowanie.txt").write_text("# Kronika: Karczma\n\nTekst.",
                                                                           encoding="utf-8")
    session_plans.create(PLAN, "Wyprawa")
    scene = session_plans.add_scene(PLAN, "Brama")
    playlist = music.create("Zakon", "Tło")
    session_plans.save_scene(PLAN, scene.id, scene.version, body="Mury\n\tWcięcie\n- punkt",
                             entries=["Pan Tomasz", "Bandyta"], music=playlist.id,
                             pdfs=[["Zasady walki", "podrecznik.pdf", 12]])
    pdf_bookmarks.save_campaign("Zakon", pdf_bookmarks.bookmark_list([["Bestiariusz", "bestie.pdf", 3]]), "")
    cards.save_card("Zakon", "Bandyta", {"PŻ": "10"}, "Groźny.", "")
    created = maps.create("Zakon", "Okolica")
    maps.set_image("Zakon", created.id, "okolica.png", png())
    maps.add_pin("Zakon", created.id, "Lublin", 0.5, 0.5, ["Lublin"], "Miasto.")
    session = Session(SESSION)
    save_speaker_mapping(session.txt_path, {"SPEAKER_00": "MG", "SPEAKER_01": "Karol"})
    voices.save_voiceprints(voices.voices_path(session), {"SPEAKER_00": voices.Voiceprint((1.0, 0.0), 30),
                                                          "SPEAKER_01": voices.Voiceprint((0.0, 1.0), 20)})
    voices.rename_profile("Zakon", "Karol", "Jan Kowalski")
    names.merge("Zakon", {"postacie": [("Hilda Brenner", "praczka"), ("Witold Zięba", "przewoźnik")]}, set())
    return workspace


LOAD_CAMPAIGNS = campaigns.load_campaigns   # fixture workspace podmienia ją na pustą


class Browser:
    """Jedna karta Chrome przez DevTools Protocol; zbiera błędy strony."""

    def __init__(self, ws):
        self.ws, self.counter, self.errors, self.waiting = ws, 0, [], {}
        self.reader = asyncio.ensure_future(self._read())

    async def _read(self):
        async for raw in self.ws:
            message = json.loads(raw)
            if "id" in message:
                future = self.waiting.pop(message["id"], None)
                if future and not future.done():
                    future.set_result(message)
                continue
            method, params = message.get("method"), message.get("params", {})
            if method == "Runtime.exceptionThrown":
                details = params["exceptionDetails"]
                self.errors.append(details.get("exception", {}).get("description") or details.get("text"))
            elif method == "Runtime.consoleAPICalled" and params["type"] == "error":
                self.errors.append(" ".join(str(a.get("value", a.get("description", ""))) for a in params["args"]))
            elif method == "Log.entryAdded" and params["entry"]["level"] == "error":
                self.errors.append(f'{params["entry"]["text"]} {params["entry"].get("url", "")}')

    async def call(self, method: str, **params) -> dict:
        self.counter += 1
        future = asyncio.get_running_loop().create_future()
        self.waiting[self.counter] = future
        await self.ws.send(json.dumps({"id": self.counter, "method": method, "params": params}))
        message = await asyncio.wait_for(future, 30)
        if "error" in message:
            raise RuntimeError(f"{method}: {message['error']}")
        return message["result"]

    async def run(self, expression: str):
        result = await self.call("Runtime.evaluate", expression=expression, awaitPromise=True, returnByValue=True)
        if "exceptionDetails" in result:
            raise AssertionError(f"{expression}: {result['exceptionDetails']}")
        return result["result"].get("value")

    async def open(self, url: str, ready: str = "#view > *"):
        await self.call("Page.navigate", url=url)
        await self.wait_for(ready)

    async def wait_for(self, selector: str, timeout: float = 10):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if await self.run(f"!!document.querySelector({json.dumps(selector)})"):
                await asyncio.sleep(0.4)   # zapytania wysłane zaraz po narysowaniu widoku
                return
            await asyncio.sleep(0.1)
        raise AssertionError(f"Nie pojawiło się {selector}. Błędy strony: {self.errors or 'brak'}")

    async def click(self, text: str, selector: str = "button"):
        found = await self.run(f"""(() => {{
            const b = [...document.querySelectorAll({json.dumps(selector)})]
              .find((x) => x.offsetParent && x.textContent.includes({json.dumps(text)}));
            if (b) b.click();
            return !!b; }})()""")
        assert found, f"Brak przycisku {text!r}"
        await asyncio.sleep(0.6)


def start_chrome(profile: Path) -> tuple[subprocess.Popen, str]:
    process = subprocess.Popen([CHROME, "--headless=new", "--remote-debugging-port=0", f"--user-data-dir={profile}",
                                "--no-first-run", "--no-default-browser-check", "--disable-gpu", "--no-sandbox",
                                "--window-size=1368,900", "about:blank"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    port_file = profile / "DevToolsActivePort"
    end = time.monotonic() + 30
    while not port_file.exists() or not port_file.read_text(encoding="utf-8").strip():
        if process.poll() is not None or time.monotonic() > end:
            process.kill()
            pytest.skip("Chrome nie wystartował")
        time.sleep(0.1)
    return process, port_file.read_text(encoding="utf-8").split()[0]


async def page_socket(port: str) -> str:
    import urllib.request
    for _ in range(50):
        targets = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/json", timeout=5))
        page = next((t for t in targets if t["type"] == "page"), None)
        if page:
            return page["webSocketDebuggerUrl"]
        await asyncio.sleep(0.1)
    raise AssertionError("Chrome nie ma karty")


async def walk(port: str, url: str):
    async with websockets.connect(await page_socket(port), max_size=None) as ws:
        b = Browser(ws)
        try:
            return await steps(b, url)
        finally:
            b.reader.cancel()


async def steps(b: Browser, url: str) -> list[str]:
    """Przejście przez widoki okna; zwraca zebrane błędy strony."""
    for domain in ("Runtime", "Log", "Page"):
        await b.call(f"{domain}.enable")
    count = 0

    async def visit(fragment: str, ready: str = "#view > *"):
        nonlocal count
        count += 1
        base, token = url.split("#")
        await b.open(f"{base}?krok={count}#{token}{fragment}", ready)

    await visit("")
    await visit(f"&s={SESSION}&tab=kronika", ".chronicle")
    await visit(f"&s={SESSION}&tab=transkrypcja")
    await visit(f"&s={SESSION}&tab=mowcy")
    for dialog in ("szukaj", "notatki", "ustawienia", "nowosci", "statystyki", "uzupelnij", "prompty", "plan", "kopie"):
        await visit(f"&s={SESSION}&okno={dialog}", "dialog[open]")
    for tab in ("ogolne", "slownik", "przed-sesja", "glosy", "mapa", "muzyka", "dokumenty"):
        await visit(f"&kampania=Zakon&ktab={tab}")
    await b.wait_for(".map-board, .map-screen, .side-list", 5)
    await visit("&kampania=Zakon&ktab=dokumenty", ".pdf-folder")   # folder PDF-ów kampanii
    await b.click("Wybierz folder")
    await b.wait_for("dialog[open] .folder-list .folder-item", 5)
    await b.run("document.querySelector('dialog[open]').close()")
    await visit("&okno=kopie", "dialog[open]")                  # kopia zapasowa, zmiana karty, przywrócenie
    await b.click("Zrób kopię teraz")
    await b.wait_for("dialog[open] .folder-list .row", 10)
    card = cards.card_path("Zakon", "Bandyta")
    original = card.read_bytes()
    card.write_text("zepsute", encoding="utf-8")
    await b.click("Przywróć…")
    await b.wait_for("dialog[open] select", 10)
    assert "karty/bandyta.md" in await b.run("document.querySelector('dialog[open] .folder-list').textContent")
    await b.click("Przywróć", "dialog[open] .btn.suggested")
    await b.wait_for("dialog.alert[open]", 10)
    assert card.read_bytes() == original
    await b.click("Dobrze")                                     # okno wczytuje się od nowa
    await visit(f"&kampania=Zakon&ktab=slownik&haslo={quote('Bandyta')}")
    await visit(f"&tryb-sesji={PLAN}", "#session-mode .sm-bar")
    await b.click("Brama", ".sm-scene")
    await b.run("""(() => { const chip = document.querySelector('.sm-entry');
        chip.dispatchEvent(new PointerEvent('pointerenter', {pointerType: 'mouse'})); })()""")
    await b.wait_for(".cb-card", 5)
    await b.click("🔍")
    await b.wait_for("dialog[open]", 5)
    await b.run("document.querySelector('dialog[open]').close()")
    await b.click("PDF")                                        # zakładki PDF sceny i kampanii
    await b.wait_for(".popover", 5)
    await b.run("document.querySelector('.popover').remove()")
    await b.click("🎲 Imię")                                    # imię na poczekaniu → notatki z sesji
    await b.wait_for(".name-dialog .name-use", 5)
    await b.click("Hilda Brenner", ".name-use")
    assert "Hilda Brenner (praczka)" in await b.run("document.querySelector('.sm-notes textarea').value")
    await b.click("Mapa")
    await b.wait_for("#session-mode .map-pin, #session-mode .map-board", 5)
    await b.click("Walka")
    await b.click("Notatki")
    return b.errors


@pytest.mark.parametrize("ai_off", [False, True], ids=["ai", "ai-off"])
def test_window_without_js_errors(data, tmp_path, monkeypatch, ai_off):
    if ai_off:   # „AI OFF”: widoki bez przycisków AI też nie mogą sypać błędami
        path = tmp_path / "ustawienia.toml"
        settings.save({"ai.wylaczone": True}, path)
        monkeypatch.setenv(settings.ENV_VAR, str(path))
    server, url = start_server(App())
    process, port = start_chrome(tmp_path / "chrome")
    try:
        errors = asyncio.run(walk(port, url))
    finally:
        process.kill()
        process.wait(10)
        server.shutdown()
    # 400 z API to obsłużony błąd (komunikat w oknie: pusta playlista, brak folderu muzyki w CI); 404 zostaje -
    # nieznany adres API albo brakujący plik modułu to błąd programu
    errors = [e for e in errors if "favicon" not in e and not ("status of 400" in e and "/api/" in e)]
    assert not errors, "Błędy w oknie:\n" + "\n".join(errors)
