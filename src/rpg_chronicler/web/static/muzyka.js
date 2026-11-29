// RPG Chronicles - muzyka: playlisty kampanii (zakładka Kampanie → Muzyka) i odtwarzacz mpv (panel w trybie sesji).

const musicView = { status: null, timer: null };

// --- sterowanie odtwarzaczem ---

async function musicCommand(action, value) {
  try { musicView.status = await api("/api/music", { action, value }); } catch (e) { toast(e.message); }
  renderMusicPanels();
}

async function playPlaylist(key, id, index = 0, scene = null) {
  try {
    const r = await api("/api/music/play", scene ? scene : { key, id, index });
    musicView.status = r;
    if (r.missing) toast(`Pominięto ${r.missing} utwór/utwory - brak plików na tym komputerze.`);
  } catch (e) { toast(e.message); }
  renderMusicPanels();
  watchMusic();
}

function watchMusic() {
  clearTimeout(musicView.timer);
  const tick = async () => {
    const s = await api("/api/music").catch(() => null);
    if (s) {
      const error = s.error && (!musicView.status || musicView.status.error !== s.error);
      musicView.status = s;
      renderMusicPanels();
      if (error) toast(`Muzyka: ${s.error}`);
    }
    if (s && s.running && (plans.mode || state.main === "kampanie")) musicView.timer = setTimeout(tick, 2000);
  };
  tick();
}

// Panel odtwarzacza: w trybie sesji i nad playlistami kampanii (każde miejsce ma swój węzeł .music-panel)
function musicPanel(key, playlists) {
  const panel = el("div", { class: "music-panel", "data-key": key || "" });
  panel.playlists = playlists || [];
  fillMusicPanel(panel);
  return panel;
}

function renderMusicPanels() {
  for (const panel of document.querySelectorAll(".music-panel")) fillMusicPanel(panel);
}

function fillMusicPanel(panel) {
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
  panel.replaceChildren(...[picker,
    playing ? el("button", { class: "btn flat icon", title: "Poprzedni", onclick: () => musicCommand("prev") }, "⏮") : null,
    playing ? el("button", { class: "btn flat icon", title: s.paused ? "Graj" : "Pauza", onclick: () => musicCommand("toggle") },
                 s.paused ? "▶" : "⏸") : null,
    playing ? el("button", { class: "btn flat icon", title: "Następny", onclick: () => musicCommand("next") }, "⏭") : null,
    playing ? el("span", { class: "music-title", title: s.title }, s.title) : null,
    volume].filter(Boolean));   // replaceChildren wypisałby null jako tekst
}

// Wejście do sceny z muzyką włącza ją (chyba że już gra): najpierw własne utwory sceny, potem playlista
function sceneMusic(plan, scene, again = false) {
  if (!scene) return;
  const own = (scene.tracks || []).some((t) => t.trim());
  if (!own && !scene.music) return;
  const id = own ? `scena-${scene.id}` : scene.music;
  const s = musicView.status;
  if (!again && s && s.playlist && s.playlist.id === id && !s.idle) return;
  if (own) playPlaylist(plan.campaign, id, 0, { plan: plan.name, scene: scene.id });
  else playPlaylist(plan.campaign, scene.music);
}

// --- playlisty kampanii (Kampanie → Muzyka) ---

function musicGroup(key) {
  const box = el("div", {}, el("div", { class: "hint" }, "Wczytywanie…"));
  loadPlaylists(box, key);
  return box;
}

async function loadPlaylists(box, key) {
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

function playlistCard(box, key, p) {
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
    tracks, el("div", { class: "pl-row" }, source, button("Dodaj utwór", addTrack, "btn")));
}
