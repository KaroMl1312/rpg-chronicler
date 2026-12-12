// importy - generuje web/static_imports.py (nie poprawiaj ręcznie)
import { $, api, ask, button, el, openDialog, showSettings, splitWords, state, toast } from "./app.js";
import { groupBox } from "./kampanie.js";
import { flushPlan, iconButtonText, plans, queueSave } from "./plan.js";
import { current } from "./walka.js";

// RPG Chronicles - muzyka: playlisty kampanii (zakładka Kampanie → Muzyka) i odtwarzacz mpv (panel w trybie sesji).

export const musicView = { status: null, timer: null, at: 0, clock: null };

// --- sterowanie odtwarzaczem ---

export async function musicCommand(action, value) {
  try { setMusicStatus(await api("/api/music", { action, value })); } catch (e) { toast(e.message); }
  renderMusicPanels();
}

export async function playPlaylist(key, id, index = 0, scene = null) {
  try {
    const r = await api("/api/music/play", scene ? scene : { key, id, index });
    setMusicStatus(r);
    if (r.missing) toast(`Pominięto ${r.missing} utwór/utwory - brak plików na tym komputerze.`);
  } catch (e) { toast(e.message); }
  renderMusicPanels();
  watchMusic();
}

export function setMusicStatus(s) {
  musicView.status = s;
  musicView.at = performance.now();
}

export function musicClock(seconds) {
  const t = Math.max(0, Math.floor(seconds));
  const h = Math.floor(t / 3600), m = Math.floor(t / 60) % 60, sec = String(t % 60).padStart(2, "0");
  return h ? `${h}:${String(m).padStart(2, "0")}:${sec}` : `${m}:${sec}`;
}

// Czas utworu odświeżany co sekundę bez pytania serwera (serwer co 2 s): od ostatniego odczytu doliczamy upływ czasu
export function updateMusicTimes() {
  const s = musicView.status;
  if (!s || !s.running || s.idle) return;
  let position = s.position + (s.paused ? 0 : (performance.now() - musicView.at) / 1000);
  if (s.duration) position = Math.min(position, s.duration);
  for (const box of document.querySelectorAll(".music-time")) {
    box.querySelector(".music-clock").textContent = s.duration ? `${musicClock(position)} / ${musicClock(s.duration)}` : musicClock(position);
    box.querySelector(".music-progress span").style.width = s.duration ? `${(100 * position / s.duration).toFixed(2)}%` : "0";
  }
}

export function watchMusic() {
  clearTimeout(musicView.timer);
  const tick = async () => {
    const s = await api("/api/music").catch(() => null);
    if (s) {
      const error = s.error && (!musicView.status || musicView.status.error !== s.error);
      setMusicStatus(s);
      renderMusicPanels();
      if (error) toast(`Muzyka: ${s.error}`);
    }
    if (s && s.running && (plans.mode || state.main === "kampanie")) musicView.timer = setTimeout(tick, 2000);
  };
  tick();
}

// Panel odtwarzacza: w trybie sesji i nad playlistami kampanii (każde miejsce ma swój węzeł .music-panel)
export function musicPanel(key, playlists) {
  const panel = el("div", { class: "music-panel", "data-key": key || "" });
  panel.playlists = playlists || [];
  fillMusicPanel(panel);
  return panel;
}

export function renderMusicPanels() {
  for (const panel of document.querySelectorAll(".music-panel")) fillMusicPanel(panel);
}

export function fillMusicPanel(panel) {
  const s = musicView.status || { available: true, playing: false, volume: 60 };
  if (!s.available) {
    panel.replaceChildren(el("span", { class: "hint" }, "Muzyka: zainstaluj mpv (Fedora: sudo dnf install mpv yt-dlp)"));
    return;
  }
  const key = panel.dataset.key;
  const current = s.playlist ? s.playlist.id : "";
  const picker = panel.playlists.length ? el("select", { class: "music-pick", title: "Playlista", onchange: (e) => {
    if (e.target.value) playPlaylist(key, e.target.value); else musicCommand("stop");
  } }, el("option", { value: "" }, s.playlist ? "■ zatrzymaj" : "♪ muzyka…"),
     ...panel.playlists.map((p) => el("option", { value: p.id, selected: p.id === current },
       p.tags && p.tags.length ? `${p.name} (${p.tags.join(", ")})` : p.name))) : null;
  const volume = el("input", { type: "range", min: 0, max: 100, value: s.volume, class: "music-volume", title: `Głośność ${s.volume}%`,
                               onchange: (e) => musicCommand("volume", Number(e.target.value)) });
  const playing = s.running && !s.idle;
  // Nad przyciskami czas (ile gra / długość utworu) z paskiem postępu; „🔁” zapętla bieżący utwór
  const transport = playing ? el("div", { class: "music-transport" },
    el("div", { class: "music-time" }, el("span", { class: "music-clock" }), el("span", { class: "music-progress" }, el("span"))),
    el("div", { class: "music-buttons" },
      el("button", { class: "btn flat icon", title: "Poprzedni", onclick: () => musicCommand("prev") }, "⏮"),
      el("button", { class: "btn flat icon", title: s.paused ? "Graj" : "Pauza", onclick: () => musicCommand("toggle") },
         s.paused ? "▶" : "⏸"),
      el("button", { class: "btn flat icon", title: "Następny", onclick: () => musicCommand("next") }, "⏭"),
      el("button", { class: `btn flat icon music-loop${s.loop_track ? " active" : ""}`, "aria-pressed": s.loop_track ? "true" : "false",
                     title: s.loop_track ? "Zapętlony utwór - kliknij, żeby wyłączyć" : "Zapętl ten utwór",
                     onclick: () => musicCommand("loop", !s.loop_track) }, "🔁"),
      el("span", { class: "music-title", title: s.title }, s.title))) : null;
  panel.replaceChildren(...[picker, transport, volume].filter(Boolean));   // replaceChildren wypisałby null jako tekst
  if (playing) {
    updateMusicTimes();
    musicView.clock = musicView.clock || setInterval(updateMusicTimes, 1000);
  }
}

// Własne utwory sceny z wpisanym źródłem
export function sceneTracks(scene) { return (scene.tracks || []).filter((t) => t.source && t.source.trim()); }

// Nazwa utworu na listach: tytuł, a bez niego nazwa pliku albo skrócony link
export function trackLabel(t) {
  if (t.title) return t.title;
  const source = t.source.trim();
  if (!/^[a-z][a-z0-9+.-]*:\/\//i.test(source)) return source.split(/[\\/]/).pop().replace(/\.[^.]+$/, "");
  return source.replace(/^[a-z]+:\/\/(www\.)?/i, "").slice(0, 60);
}

// Wejście do sceny z muzyką włącza ją (chyba że już gra): najpierw własne utwory sceny, potem playlista;
// `index` - od którego utworu sceny
export function sceneMusic(plan, scene, again = false, index = 0) {
  if (!scene) return;
  const own = sceneTracks(scene).length > 0;
  if (!own && !scene.music) return;
  const id = own ? `scena-${scene.id}` : scene.music;
  const s = musicView.status;
  if (!again && s && s.playlist && s.playlist.id === id && !s.idle) return;
  if (own) playPlaylist(plan.campaign, id, index, { plan: plan.name, scene: scene.id, index });
  else playPlaylist(plan.campaign, scene.music);
}

// --- szukanie utworu: plik z folderu muzyki albo link z przeglądarki ---

// onAdd(źródło, tytuł) dodaje utwór; okienko zostaje otwarte, żeby dodać kilka po kolei
export function musicSearchDialog(onAdd, query = "") {
  // Pole szukania jak pole tagów: wpisane słowa (spacja = kafelek) + w zakładce „Link” tagi z ustawień (np. „rpg”,
  // „music”), które można tu usunąć na to jedno szukanie
  const phrase = el("input", { type: "text", class: "tag-text", placeholder: "np. tawerna deszcz bitwa" });
  const words = splitWords(query);
  const tags = [];
  const tagBox = el("span", { class: "ms-tags" });
  const chip = (text, list, title) => el("span", { class: `chip tag${list === tags ? " default" : ""}`, title }, text,
    el("button", { class: "chip-x", title: "Usuń", onclick: (e) => { e.stopPropagation(); list.splice(list.indexOf(text), 1); renderTags(); phrase.focus(); } }, "×"));
  const renderTags = () => tagBox.replaceChildren(
    ...(mode.value === "link" ? tags.map((t) => chip(t, tags, "Tag domyślny - usuń na to jedno szukanie")) : []),
    ...words.map((w) => chip(w, words, "Szukane słowo")));
  const commitWords = () => {
    for (const w of splitWords(phrase.value)) if (!words.some((x) => x.toLowerCase() === w.toLowerCase())) words.push(w);
    phrase.value = "";
    renderTags();
  };
  const loadTags = async () => {
    try { tags.splice(0, tags.length, ...(await api("/api/music/tags")).tags); } catch (e) { /* bez tagów */ }
    renderTags();
  };
  const field = el("div", { class: "tag-input ms-phrase", onclick: () => phrase.focus() }, tagBox, phrase);
  const query_ = () => { commitWords(); return words.join(" "); };
  // Okno programu (GTK, przeglądarka) otwiera adres samo - przeglądarka dostaje wtedy fokus; w oknie pywebview
  // (Windows) otwiera go serwer
  const search = async () => {
    const here = !window.pywebview;
    try {
      const r = await api("/api/music/search", { query: query_(), tags, open: !here });
      if (here) window.open(r.url, "_blank", "noopener");
    } catch (err) { toast(err.message); }
  };
  const results = el("div", { class: "ms-results" });
  const mode = { value: "file" };
  const tabs = el("div", { class: "switcher" });
  const added = (label) => toast(`Dodano: ${label}`);
  const showFiles = async () => {
    results.replaceChildren(el("div", { class: "hint" }, "Szukanie…"));
    let r;
    try { r = await api(`/api/music/files?q=${encodeURIComponent(query_())}`); }
    catch (e) { return results.replaceChildren(el("div", { class: "error-text" }, e.message)); }
    results.replaceChildren(...(r.files.length ? r.files.map((f) => el("div", { class: "ms-row" },
      el("span", { class: "ms-file", title: f }, f),
      button("Dodaj", (e) => { onAdd(f, f.split("/").pop().replace(/\.[^.]+$/, "")); e.currentTarget.disabled = true; added(f); }, "btn")))
      : [el("div", { class: "hint" }, `Nic nie znaleziono w ${r.folder}.`)]));
  };
  const showLink = () => {
    const link = el("input", { type: "text", placeholder: "Wklej skopiowany link" });
    const title = el("input", { type: "text", placeholder: "tytuł (opcjonalnie)" });
    const add = () => {
      if (!/^[a-z][a-z0-9+.-]*:\/\//i.test(link.value.trim())) return toast("To nie wygląda na link (http…).");
      onAdd(link.value.trim(), title.value.trim());
      added(title.value.trim() || link.value.trim());
      link.value = ""; title.value = ""; link.focus();
    };
    link.addEventListener("keydown", (e) => { if (e.key === "Enter") add(); });
    results.replaceChildren(
      el("div", { class: "pl-row" }, button("Otwórz wyszukiwanie w przeglądarce", async () => {
        await search();
        link.focus();
      }, "btn suggested"),
        button("⚙ Tagi domyślne…", () => showSettings({ focus: "muzyka.slowa", onclose: loadTags }), "btn flat",
               { title: "Tagi dopisywane do każdego szukania linków i adres wyszukiwarki (Ustawienia → Muzyka)" })),
      el("div", { class: "hint" }, "Znajdź utwór w przeglądarce, skopiuj jego adres i wklej poniżej. Tagi w polu szukania "
         + "z przerywaną ramką (np. „rpg”, „music”) dopisują się do frazy - „×” usuwa tag na ten raz, a „Tagi domyślne…” zmienia je na stałe."),
      el("div", { class: "pl-row" }, link, title, button("Dodaj", add, "btn")));
  };
  const render = () => {
    tabs.replaceChildren(
      el("button", { class: mode.value === "file" ? "active" : "", onclick: () => { mode.value = "file"; render(); } }, "Plik z folderu muzyki"),
      el("button", { class: mode.value === "link" ? "active" : "", onclick: () => { mode.value = "link"; render(); } }, "Link (przeglądarka)"));
    renderTags();
    if (mode.value === "file") showFiles(); else showLink();
  };
  phrase.addEventListener("keydown", (e) => {
    if ((e.key === " " || e.key === ",") && phrase.value.trim()) { e.preventDefault(); commitWords(); return; }
    if (e.key === "Backspace" && !phrase.value) {    // najpierw szukane słowa, potem tagi domyślne
      if (words.length) words.pop(); else if (mode.value === "link" && tags.length) tags.pop();
      renderTags();
      return;
    }
    if (e.key !== "Enter") return;
    if (mode.value === "file") showFiles(); else search();
  });
  const dialog = openDialog("Szukaj muzyki", [field, tabs, results],
                            { footer: [button("Gotowe", () => dialog.close(), "btn suggested")] });
  render();
  loadTags();
  phrase.focus();
}

// --- playlisty kampanii (Kampanie → Muzyka) ---

export function musicGroup(key) {
  const box = el("div", {}, el("div", { class: "hint" }, "Wczytywanie…"));
  loadPlaylists(box, key);
  return box;
}

export async function loadPlaylists(box, key) {
  let data;
  try { data = await api(`/api/music/playlists?key=${encodeURIComponent(key)}`); } catch (e) { return box.replaceChildren(el("div", { class: "error-text" }, e.message)); }
  const name = el("input", { type: "text", placeholder: "Nazwa nowej playlisty, np. Karczma" });
  const add = async () => {
    if (!name.value.trim()) return;
    try { await api("/api/music/create", { key, name: name.value }); } catch (e) { return toast(e.message); }
    loadPlaylists(box, key);
  };
  name.addEventListener("keydown", (e) => { if (e.key === "Enter") add(); });
  box.replaceChildren(
    groupBox("Odtwarzacz", data.available ? "Muzyka gra w tle przez mpv (bez obrazu, mało pamięci). W trybie sesji panel odtwarzacza "
             + "jest na górze ekranu, a scena z przypiętą playlistą włącza ją sama."
             : "Zainstaluj mpv, żeby odtwarzać muzykę (Fedora: sudo dnf install mpv yt-dlp).",
             musicPanel(key, data.playlists)),
    groupBox("Playlisty", `Utwór to link (np. YouTube - wymaga yt-dlp) albo plik. Ścieżki plików względem folderu muzyki z ustawień `
             + `(${data.folder}) działają na każdym komputerze z takim samym folderem.`,
             el("div", {}, ...data.playlists.map((p) => playlistCard(box, key, p)),
                el("div", { class: "pl-row" }, name, button("Dodaj playlistę", add, "btn")))));
  watchMusic();
}

export function playlistCard(box, key, p) {
  const save = () => queueSave(`music:${key}:${p.id}`, async () => {
    const r = await api("/api/music/playlist", { key, id: p.id, version: p.version, name: p.name, tags: p.tags,
                                                 loop: p.loop, shuffle: p.shuffle, tracks: p.tracks });
    if (r.conflict) {
      const answer = await ask("Playlista zmieniła się na innym komputerze", "Zapisać Twoją wersję czy wczytać tamtą?",
                               [["theirs", "Wczytaj tamtą"], ["mine", "Zapisz moją", "suggested"]]);
      const fresh = r.playlists.find((x) => x.id === p.id);
      if (answer === "mine" && fresh) { p.version = fresh.version; save(); } else loadPlaylists(box, key);
      return;
    }
    p.version = r.version;
  });
  const title = el("input", { type: "text", class: "playlist-name", value: p.name,
                              oninput: (e) => { p.name = e.target.value; if (p.name.trim()) save(); } });
  const tags = el("input", { type: "text", value: p.tags.join(", "), placeholder: "tagi: walka, karczma, napięcie…",
                             oninput: (e) => { p.tags = e.target.value.split(",").map((t) => t.trim()).filter(Boolean); save(); } });
  const option = (label, prop, tip) => el("label", { class: "check", title: tip },
    el("input", { type: "checkbox", checked: p[prop], onchange: (e) => { p[prop] = e.target.checked; save(); } }), ` ${label}`);
  const tracks = el("div", { class: "pl-tracks" });
  const renderTracks = () => tracks.replaceChildren(...p.tracks.map((t, i) => el("div", { class: "pl-track" },
    el("input", { type: "text", class: "pl-track-title", value: t.title, placeholder: "tytuł (opcjonalnie)",
                  oninput: (e) => { t.title = e.target.value; save(); } }),
    el("input", { type: "text", class: "pl-track-source", value: t.source, placeholder: "link albo plik",
                  oninput: (e) => { t.source = e.target.value; save(); } }),
    el("button", { class: "btn flat icon", title: "Odtwórz od tego utworu", onclick: async () => {
      await flushPlan();
      playPlaylist(key, p.id, i);
    } }, "▶"),
    el("button", { class: "btn flat icon", title: "Usuń utwór", onclick: () => { p.tracks.splice(i, 1); renderTracks(); save(); } }, "✕"))));
  renderTracks();
  const source = el("input", { type: "text", class: "grow", placeholder: "Wklej link albo ścieżkę pliku i naciśnij Enter" });
  const addTrack = () => {
    if (!source.value.trim()) return;
    p.tracks.push({ title: "", source: source.value.trim() });
    source.value = "";
    renderTracks();
    save();
  };
  source.addEventListener("keydown", (e) => { if (e.key === "Enter") addTrack(); });
  return el("div", { class: "playlist-card" },
    el("div", { class: "pl-row" }, title, button("▶ Odtwórz", async () => { await flushPlan(); playPlaylist(key, p.id); }, "btn"),
       iconButtonText("✕", "Usuń playlistę", async () => {
         const answer = await ask("Usunąć playlistę?", `„${p.name}” zostanie usunięta (sceny z nią przypiętą zostaną bez muzyki).`,
                                  [["no", "Anuluj"], ["yes", "Usuń", "destructive"]]);
         if (answer !== "yes") return;
         plans.pending.delete(`music:${key}:${p.id}`);
         try { await api("/api/music/delete", { key, id: p.id }); } catch (e) { return toast(e.message); }
         loadPlaylists(box, key);
       })),
    el("div", { class: "pl-row" }, tags, option("zapętlenie", "loop", "Po ostatnim utworze od początku"),
       option("losowo", "shuffle", "Losowa kolejność utworów")),
    tracks, el("div", { class: "pl-row" }, source, button("Dodaj utwór", addTrack, "btn"),
      button("🔍 Szukaj", () => musicSearchDialog((src, name) => { p.tracks.push({ title: name || "", source: src }); renderTracks(); save(); },
                                                 source.value.trim()), "btn", { title: "Szukaj pliku w folderze muzyki albo linku w przeglądarce" })));
}
