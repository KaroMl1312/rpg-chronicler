// importy - generuje web/static_imports.py (nie poprawiaj ręcznie)
import { $, ICONS, TOKEN, api, ask, button, el, iconButton, openDialog, popover, refresh,
  renderList, state, toast } from "./app.js";
import { nameDialog } from "./imiona.js";
import { fileBase64, showCampaign } from "./kampanie.js";
import { attachCardTip, cardDetails, hasCardDetails, hideCardTips } from "./karty.js";
import { campaignMapView } from "./mapa.js";
import { musicCommand, musicPanel, musicSearchDialog, musicView, sceneMusic, sceneTracks,
  trackLabel, watchMusic } from "./muzyka.js";
import { capture, finishRecording, formatClock, levelMeter, watchRecording } from "./nagrywanie.js";
import { pdfChips, pdfMenu, scenePdfEditor } from "./pdf.js";
import { autosaveSpeakers, stopPlayback } from "./sesja.js";
import { startSync } from "./synchronizacja.js";
import { combatView, fight, resetCombatView, step } from "./walka.js";

// RPG Chronicles - plany sesji (przygotowanie: cel, notatki, sceny z przypiętymi hasłami) i tryb sesji przy stole.

export const plans = { data: null, pending: new Map(), inflight: new Map(), status: null, mode: null, scene: null, notesPanel: null,
                notesOpen: (() => { try { return localStorage.getItem("sm-notes-open") !== "0"; } catch (e) { return true; } })() };
export const SAVE_DELAY = 1200;   // ms bez pisania, po których zmiany zapisują się same

export function scenesLabel(count) {
  if (count === 1) return "1 scena";
  const few = count % 10 >= 2 && count % 10 <= 4 && !(count % 100 >= 12 && count % 100 <= 14);
  return `${count} ${few ? "sceny" : "scen"}`;
}

// Liczba scen i tytuł na liście „Zaplanowane” bez czekania na odświeżenie listy
export function updatePlannedItem(data) {
  const item = state.data && (state.data.planned || []).find((p) => p.name === data.name);
  if (!item) return;
  item.title = data.title;
  item.stage = `plan · ${scenesLabel(data.scenes.length)}`;
  renderList();
}

export function isPlanned(name) { return !!(state.data && (state.data.planned || []).some((p) => p.name === name)); }

export function planEditing() {
  return plans.pending.size > 0 || plans.inflight.size > 0 || !!(document.activeElement && document.activeElement.closest && document.activeElement.closest(".plan-editor"));
}

export function imageSrc(campaign, name, version) {
  return `/api/image?${new URLSearchParams({ key: campaign, name, v: version, t: TOKEN })}`;
}

export function sceneImageSrc(plan, file) {
  return `/api/plan/image?${new URLSearchParams({ name: plan, file, t: TOKEN })}`;
}

// --- nowy plan ---

export async function planDialog() {
  let form;
  try { form = await api("/api/rec/devices"); } catch (e) { return toast(e.message); }   // lista kampanii
  const today = new Date();
  const iso = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}-${String(today.getDate()).padStart(2, "0")}`;
  const campaign = el("input", { type: "text", list: "plan-campaigns", placeholder: "np. Warhammer",
                                 value: state.filter || (state.detail ? state.detail.campaign || "" : "") });
  const date = el("input", { type: "date", value: iso });
  const title = el("input", { type: "text", placeholder: "np. Zasadzka na trakcie (opcjonalnie)" });
  const info = el("div", { class: "hint" });
  const error = el("div", { class: "error-text" });
  const update = async () => {
    const r = await api(`/api/plan/name?campaign=${encodeURIComponent(campaign.value)}&date=${date.value}`).catch(() => null);
    if (!r) return;
    info.textContent = r.name ? `Nazwa sesji: ${r.name} - tak nazwie się też nagranie z tej sesji.` : "";
    error.textContent = r.error;
  };
  campaign.addEventListener("input", update);
  date.addEventListener("change", update);
  const create = button("Utwórz plan", async () => {
    let plan;
    try { plan = await api("/api/plan/create", { campaign: campaign.value, date: date.value, title: title.value }); }
    catch (e) { error.textContent = e.message; return; }
    dialog.close();
    await refresh();
    openPlan(plan.name, plan);
  }, "btn suggested");
  const dialog = openDialog("Zaplanuj sesję", [
    el("div", { class: "field" }, el("label", {}, "Kampania"), campaign,
       el("datalist", { id: "plan-campaigns" }, form.campaigns.map((c) => el("option", { value: c })))),
    el("div", { class: "field" }, el("label", {}, "Data sesji"), date, info, error),
    el("div", { class: "field" }, el("label", {}, "Tytuł"), title),
  ], { footer: [button("Anuluj", () => dialog.close()), create] });
  update();
}

// --- edytor planu ---

export async function openPlan(name, data = null) {
  if (state.current !== name) {
    if (!(await autosaveSpeakers())) return;
    stopPlayback();
  }
  await flushPlan();
  state.current = name;
  renderList();
  if (!data) {
    try { data = await api(`/api/plan?name=${encodeURIComponent(name)}`); } catch (e) { return toast(e.message); }
  }
  if (state.current !== name) return;
  plans.data = data;
  state.detail = { name, campaign: data.campaign, planned: true };
  $("#session-name").textContent = data.title ? `${name} · ${data.title}` : name;
  $("#session-tabs").hidden = true;
  $("#campaign-tabs").hidden = true;
  $("#toolbar").hidden = true;
  $("#header-right").replaceChildren(
    data.campaign ? button(`Kampania ${data.campaign}`, () => showCampaign(data.campaign), "btn flat") : "",
    button("Rozpocznij sesję", () => startSessionMode(name), "btn suggested"),
    iconButton("more", "Plan sesji", (e) => planMenu(e, name)));
  $("#view").replaceChildren(planEditor(data));
}

export function planMenu(e, name) {
  e.stopPropagation();
  popover(e.currentTarget, [
    { label: "Usuń plan", onclick: async () => {
      const answer = await ask("Usunąć plan sesji?", `Plan ${name} ze wszystkimi scenami zostanie usunięty (na innych `
                               + "komputerach też, przy synchronizacji).", [["no", "Anuluj"], ["yes", "Usuń plan", "destructive"]]);
      if (answer !== "yes") return;
      plans.pending.clear();
      try { await api("/api/plan/delete", { name }); } catch (err) { return toast(err.message); }
      state.current = null;
      await refresh();
      startSync();
    } },
  ]);
}

export function planEditor(data) {
  plans.status = el("span", { class: "hint plan-status" }, "Zmiany zapisują się same.");
  const title = el("input", { type: "text", class: "plan-title", value: data.title, placeholder: "Tytuł sesji" });
  const body = el("textarea", { class: "plan-body", placeholder: "Cel sesji, ogólne notatki, co przygotować…" }, data.body);
  title.addEventListener("input", () => { data.title = title.value; savePlanFile(data); });
  body.addEventListener("input", () => { data.body = body.value; savePlanFile(data); });
  const scenes = el("div", { class: "scene-list" });
  const render = () => scenes.replaceChildren(...data.scenes.map((s, i) => sceneCard(data, s, i, render)));
  data.rerender = render;
  render();
  const add = button("Dodaj scenę", async () => {
    try { data.scenes.push(await api("/api/scene/add", { name: data.name })); } catch (e) { return toast(e.message); }
    render();
    updatePlannedItem(data);
    scenes.lastElementChild.querySelector("input").focus();
  }, "btn");
  return el("div", { class: "page plan-editor" },
    el("div", { class: "plan-head" }, title, plans.status),
    el("div", { class: "field" }, el("label", {}, "Cel i notatki ogólne"), body),
    el("h3", {}, "Sceny"),
    el("div", { class: "hint" }, "Kolejne sytuacje, które chcesz rozegrać. Przypnij do sceny BN-ów, miejsca i przedmioty "
       + "ze słownika kampanii - w trybie sesji zobaczysz ich opisy i zdjęcia. Plan trafi też do AI przy kronice."),
    scenes, el("div", { class: "actions start" }, add),
    data.notes ? el("div", { class: "field" }, el("h3", {}, "Notatki z sesji"),
      el("div", { class: "hint" }, "Notatki robocze pisane w trybie sesji. Trafiają do AI przy kronice, poza liniami zaczętymi od „!”."),
      notesArea(data, "plan-body")) : null);
}

// Notatki robocze (notatki.md planu): pole tekstowe z autozapisem
export function notesArea(data, cls) {
  const area = el("textarea", { class: cls, placeholder: "Pisz w trakcie gry: kto co obiecał, imiona wymyślone na poczekaniu, "
                                + "co zmienić w następnej scenie… ⏱ wstawia czas nagrania. Notatki trafią do AI przy kronice - linię zaczętą od „!” AI nie dostanie." }, data.notes || "");
  area.addEventListener("input", () => { data.notes = area.value; saveNotesFile(data, area); });
  return area;
}

export function saveNotesFile(data, area) {
  queueSave(`notes:${data.name}`, async () => {
    const r = await api("/api/plan/notes", { name: data.name, text: data.notes || "", version: data.notes_version || "" });
    if (r.conflict) {
      const answer = await ask("Notatki zmieniły się na innym komputerze", "Zapisać Twoją wersję (zastąpi tamtą) czy wczytać tamtą?",
                               [["theirs", "Wczytaj tamtą"], ["mine", "Zapisz moją", "suggested"]]);
      data.notes_version = r.plan.notes_version;
      if (answer === "mine") saveNotesFile(data, area);
      else { data.notes = r.plan.notes; area.value = data.notes; }
      return;
    }
    data.notes_version = r.version;
  });
}

// Panel notatek w trybie sesji - jeden węzeł na cały tryb (przerysowanie ekranu nie gubi kursora ani tekstu)
export function sessionNotesPanel(data) {
  const area = notesArea(data, "sm-notes-text");
  const stamp = button("⏱ Czas nagrania", () => {
    const s = capture.status;
    if (!(s && s.recording)) return toast("Nagrywanie nie trwa - czas wstawia się tylko w trakcie nagrania.");
    const at = area.selectionStart, before = area.value.slice(0, at);
    const text = `${before && !before.endsWith("\n") ? "\n" : ""}[${formatClock(s.elapsed)}] `;
    area.setRangeText(text, at, area.selectionEnd, "end");
    area.focus();
    area.dispatchEvent(new Event("input"));
  }, "btn flat", { title: "Wstaw czas nagrania - łatwiej potem znaleźć ten moment w nagraniu" });
  const nameButton = button("🎲 Imię", () => nameDialog(data, area), "btn flat",
                            { title: "Imię albo nazwa miejsca z puli przygotowanej przed sesją - trafi do notatek" });
  return el("aside", { class: "sm-notes" },
    el("div", { class: "sm-notes-head" }, el("b", {}, "Notatki"), el("span", { class: "grow" }), nameButton, stamp), area);
}

export function sceneCard(data, scene, index, rerender) {
  const title = el("input", { type: "text", class: "scene-title", value: scene.title, placeholder: `Scena ${index + 1}` });
  const body = el("textarea", { class: "scene-body", placeholder: "Co się dzieje, kto tu jest, co gracze mogą odkryć…" }, scene.body);
  const save = () => saveSceneFile(data, scene);
  title.addEventListener("input", () => { scene.title = title.value; save(); });
  body.addEventListener("input", () => { scene.body = body.value; save(); });

  const chips = el("div", { class: "entry-chips" });
  const renderChips = () => chips.replaceChildren(...scene.entries.map((entry) => el("span", { class: `chip${entry.known ? "" : " unknown"}`,
    title: entry.known ? entry.description || "bez opisu" : "Tej nazwy nie ma w słowniku kampanii - kliknij, żeby ją dodać",
    onclick: entry.known ? null : async (e) => {
      if (e.target.closest(".chip-x")) return;
      const added = await newEntryDialog(data, entry.name);
      if (added) { Object.assign(entry, added); renderChips(); save(); }
    } },
    entry.name, el("button", { class: "chip-x", title: "Odepnij", onclick: () => {
      scene.entries = scene.entries.filter((e) => e !== entry);
      renderChips();
      save();
    } }, "×"))));
  renderChips();
  const listId = `names-${scene.id}`;
  const entryInput = el("input", { type: "text", list: listId, placeholder: "Przypnij hasło: BN, miejsce, przedmiot…" });
  const addEntry = async () => {
    const value = entryInput.value.trim();
    if (!value || scene.entries.some((e) => e.name.toLowerCase() === value.toLowerCase())) { entryInput.value = ""; return; }
    const known = data.names.find((n) => n.name.toLowerCase() === value.toLowerCase());
    entryInput.value = "";
    let entry = { name: known ? known.name : value, known: !!known, description: "", image: "" };
    if (!known) {
      const added = await newEntryDialog(data, value);   // nowa nazwa: od razu do słownika z opisem i zdjęciem
      if (added === undefined) return;                     // anulowano
      if (added) entry = added;
      if (scene.entries.some((e) => e.name.toLowerCase() === entry.name.toLowerCase())) return;
    }
    scene.entries.push(entry);
    renderChips();
    save();
  };
  entryInput.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); addEntry(); } });
  entryInput.addEventListener("change", () => { if (data.names.some((n) => n.name === entryInput.value)) addEntry(); });

  const move = (delta) => {
    const target = index + delta;
    if (target < 0 || target >= data.scenes.length) return;
    data.scenes.splice(target, 0, data.scenes.splice(index, 1)[0]);
    rerender();
    data.orderChanged = true;
    savePlanFile(data);
  };
  const remove = async () => {
    const answer = await ask("Usunąć scenę?", `„${scene.title || `Scena ${index + 1}`}” zostanie usunięta z planu.`,
                             [["no", "Anuluj"], ["yes", "Usuń", "destructive"]]);
    if (answer !== "yes") return;
    plans.pending.delete(`scene:${scene.id}`);
    try { await api("/api/scene/delete", { name: data.name, id: scene.id }); } catch (e) { return toast(e.message); }
    data.scenes = data.scenes.filter((s) => s !== scene);
    rerender();
    updatePlannedItem(data);
  };
  return el("div", { class: "scene-card" },
    el("div", { class: "scene-head" }, el("span", { class: "scene-number" }, index + 1), title,
       iconButtonText("↑", "Wyżej", () => move(-1), index === 0),
       iconButtonText("↓", "Niżej", () => move(1), index === data.scenes.length - 1),
       iconButtonText("✕", "Usuń scenę", remove)),
    body,
    el("div", { class: "scene-entries" }, chips, entryInput,
       el("datalist", { id: listId }, data.names.map((n) => el("option", { value: n.name }, n.group)))),
    sceneImagesEditor(data, scene, save),
    scenePdfEditor(scene, save, data.campaign),
    sceneMusicEditor(data, scene, save));
}

// Muzyka sceny: własne linki/pliki (domyślnie jedno pole, „+” dodaje kolejne) albo playlista kampanii
export function sceneMusicEditor(data, scene, save) {
  scene.tracks = scene.tracks || [];
  const rows = el("div", { class: "scene-tracks" });
  const blank = () => ({ title: "", source: "" });
  const render = () => {
    if (!scene.tracks.length) scene.tracks.push(blank());   // zawsze jedno pole (puste nie trafia do pliku)
    rows.replaceChildren(...scene.tracks.map((t, i) => el("div", { class: "scene-track" },
      el("input", { type: "text", class: "pl-track-source", value: t.source, placeholder: "Link (np. YouTube) albo plik z folderu muzyki",
                    oninput: (e) => { t.source = e.target.value; save(); } }),
      el("input", { type: "text", class: "scene-track-title", value: t.title, placeholder: "tytuł (opcjonalnie)",
                    oninput: (e) => { t.title = e.target.value; save(); } }),
      i > 0 || t.source ? iconButtonText("✕", "Usuń utwór", () => { scene.tracks.splice(i, 1); render(); save(); }) : null)));
  };
  render();
  const more = iconButtonText("+", "Kolejny utwór sceny", () => {
    scene.tracks.push(blank());
    render();
    rows.lastElementChild.querySelector("input").focus();
  });
  const playlists = data.playlists || [];
  const picker = playlists.length || scene.music ? el("label", { class: "scene-music" }, "albo playlista kampanii ",
    el("select", { onchange: (e) => { scene.music = e.target.value; save(); } },
      el("option", { value: "" }, "(bez playlisty)"),
      ...playlists.map((p) => el("option", { value: p.id, selected: p.id === scene.music }, p.name)),
      scene.music && !playlists.some((p) => p.id === scene.music)
        ? el("option", { value: scene.music, selected: true }, "(usunięta playlista)") : null)) : null;
  return el("div", { class: "scene-music-box" },
    el("div", { class: "scene-music-head" }, el("span", {}, "♪ Muzyka sceny"), more,
       button("🔍 Szukaj", () => musicSearchDialog((src, name) => {
         scene.tracks = scene.tracks.filter((t) => t.source.trim());
         scene.tracks.push({ title: name || "", source: src });
         render(); save();
       }, scene.title || ""), "btn flat", { title: "Szukaj pliku w folderze muzyki albo linku w przeglądarce" }),
       el("span", { class: "hint" }, "gra w pętli po wejściu do sceny w trybie sesji")),
    rows, picker);
}

// Obrazki sceny (mapy, listy, ilustracje do pokazania graczom)
export function sceneImagesEditor(data, scene, save) {
  scene.images = scene.images || [];
  const box = el("div", { class: "scene-images" });
  const pick = el("input", { type: "file", accept: ".jpg,.jpeg,.png,.webp,.gif", multiple: true, hidden: true, onchange: async (e) => {
    for (const file of [...e.target.files]) {
      try {
        scene.images.push(await api("/api/plan/image", { name: data.name, filename: file.name, data: await fileBase64(file) }));
      } catch (err) { toast(`${file.name}: ${err.message}`); }
    }
    e.target.value = "";
    render();
    save();
  } });
  const render = () => box.replaceChildren(...scene.images.map((img, i) => el("figure", { class: "scene-image" },
      el("img", { src: sceneImageSrc(data.name, img.file), alt: img.caption, loading: "lazy",
                  onclick: () => showFullImage(sceneImageSrc(data.name, img.file), img.caption, document.body) }),
      el("figcaption", {}, img.caption || "obrazek"),
      el("button", { class: "chip-x", title: "Usuń obrazek", onclick: () => { scene.images.splice(i, 1); render(); save(); } }, "×"))),
    pick, button("🖼 Dodaj obrazek…", () => pick.click(), "btn flat"));
  render();
  return box;
}

// Okienko nowego hasła: nazwy nie ma w słowniku kampanii - opis, kategoria i zdjęcie od razu.
// Zwraca hasło (dodane), null (przypnij bez dodawania) albo undefined (anulowano).
// preset: {category, description, noPin} - wypełnione pola (imię na poczekaniu); noPin chowa „Przypnij bez dodawania”
export function newEntryDialog(data, value, preset = {}) {
  return new Promise((resolve) => {
    let done = false;
    const finish = (result) => { if (!done) { done = true; resolve(result); } };
    const name = el("input", { type: "text", value });
    const category = el("select", {}, ...(data.categories || []).map((c) => el("option", { value: c.key }, c.label)));
    const description = el("textarea", { class: "card-notes", placeholder: "Kim jest, jak wygląda, co wie… (opcjonalnie)" },
                           preset.description || "");
    if (preset.category) category.value = preset.category;
    let photo = null;
    const preview = el("div", { class: "new-entry-photo" });
    const pick = el("input", { type: "file", accept: ".jpg,.jpeg,.png,.webp", hidden: true, onchange: (e) => {
      photo = e.target.files[0] || null;
      preview.replaceChildren(photo ? el("img", { src: URL.createObjectURL(photo), alt: "" }) : "");
    } });
    const error = el("div", { class: "error-text" });
    const add = button("Dodaj do słownika", async () => {
      let entry;
      try {
        // plan sesji: kampania z nazwy planu; mapa kampanii: data.entryUrl + data.key
        entry = await api(data.entryUrl || "/api/plan/entry", { ...(data.entryUrl ? { key: data.key } : { name: data.name }),
                                                               entry: name.value, category: category.value,
                                                               description: description.value });
      } catch (e) { error.textContent = e.message; return; }
      if (photo) {
        try {
          await api("/api/entry/upload", { key: entry.key, name: entry.name, filename: photo.name, data: await fileBase64(photo) });
          entry.image = String(Date.now());
        } catch (e) { toast(`Zdjęcie nie zapisało się: ${e.message}`); }
      }
      const group = (data.categories || []).find((c) => c.key === category.value);
      data.names.push({ name: entry.name, group: group ? group.label : "" });
      dialog.close();
      finish(entry);
    }, "btn suggested");
    const dialog = openDialog(`Nowe hasło: ${value}`, [
      el("div", { class: "hint" }, "Tej nazwy nie ma w słowniku kampanii. Dodaj ją z opisem i zdjęciem - zobaczysz je w trybie sesji, "
         + "a AI użyje nazwy przy kronikach."),
      el("div", { class: "field" }, el("label", {}, "Nazwa"), name),
      el("div", { class: "field" }, el("label", {}, "Kategoria"), category),
      el("div", { class: "field" }, el("label", {}, "Opis"), description),
      el("div", { class: "field" }, el("label", {}, "Zdjęcie"), preview, pick,
         button("Wybierz zdjęcie…", () => pick.click(), "btn")),
      error,
    ], { footer: [button("Anuluj", () => { dialog.close(); finish(undefined); }),
                  preset.noPin ? null : button("Przypnij bez dodawania", () => { dialog.close(); finish(null); }), add],
         onclose: () => finish(undefined) });
    name.focus();
  });
}

export function iconButtonText(text, title, onclick, disabled = false) {
  return el("button", { class: "btn flat icon", title, onclick, disabled }, text);
}

// plan.md: tytuł, notatki i kolejność scen - zawsze aktualny stan modelu
export function savePlanFile(data) {
  queueSave(`plan:${data.name}`, async () => {
    const r = await api("/api/plan", { name: data.name, title: data.title, body: data.body, version: data.version,
                                       scenes: data.orderChanged ? data.scenes.map((s) => s.id) : null });
    if (r.conflict) return resolvePlanConflict(r, () => { data.version = r.plan.version; savePlanFile(data); });
    data.version = r.version;
    data.orderChanged = false;
    updatePlannedItem(data);
    if (state.current === data.name && isPlanned(data.name)) {
      $("#session-name").textContent = data.title ? `${data.name} · ${data.title}` : data.name;
    }
  });
}

// Plik sceny: wszystkie pola z modelu (zmiany tytułu, treści i haseł nie zastępują się nawzajem)
export function saveSceneFile(data, scene) {
  queueSave(`scene:${data.name}:${scene.id}`, async () => {
    const names = scene.entries.map((e) => e.name);
    const r = await api("/api/scene", { name: data.name, id: scene.id, version: scene.version, title: scene.title,
                                        body: scene.body, entries: names, played: scene.played, music: scene.music || "",
                                        tracks: scene.tracks || [], images: scene.images || [],
                                        pdfs: (scene.pdfs || []).filter((b) => b.file.trim()) });
    if (r.conflict) {
      const fresh = r.plan.scenes.find((s) => s.id === scene.id);
      return resolvePlanConflict(r, () => { if (fresh) { scene.version = fresh.version; saveSceneFile(data, scene); } });
    }
    scene.version = r.version;   // treść zostaje z modelu - mogła się zmienić w trakcie zapisu
    scene.html = r.html;
    if (JSON.stringify(r.entries.map((e) => e.name)) === JSON.stringify(scene.entries.map((e) => e.name))) scene.entries = r.entries;
  });
}

// Zapis po chwili bez pisania; zapisy tego samego pliku idą po kolei (każdy z wersją po poprzednim)
export function queueSave(key, run) {
  const old = plans.pending.get(key);
  if (old) clearTimeout(old.timer);
  const entry = { run, timer: setTimeout(() => runSave(key), SAVE_DELAY) };
  plans.pending.set(key, entry);
  setPlanStatus("Niezapisane zmiany…");
}

export async function runSave(key) {
  const entry = plans.pending.get(key);
  if (!entry) return;
  clearTimeout(entry.timer);
  plans.pending.delete(key);
  setPlanStatus("Zapisywanie…");
  const previous = plans.inflight.get(key) || Promise.resolve();
  const job = previous.catch(() => {}).then(() => entry.run());
  plans.inflight.set(key, job);
  try {
    await job;
    if (!plans.pending.size) setPlanStatus("Zapisano.");
  } catch (e) {
    setPlanStatus(`Nie zapisano: ${e.message}`, true);
    toast(`Plan sesji nie zapisał się: ${e.message}`);
  } finally {
    if (plans.inflight.get(key) === job) plans.inflight.delete(key);
  }
}

export async function flushPlan() {
  for (const key of [...plans.pending.keys()]) await runSave(key);
  await Promise.allSettled([...plans.inflight.values()]);
}

export function setPlanStatus(text, error = false) {
  if (!plans.status) return;
  plans.status.textContent = text;
  plans.status.classList.toggle("error-text", error);
}

// Plik zmienił się pod edytorem (synchronizacja z innego komputera)
export async function resolvePlanConflict(r, keepMine) {
  const answer = await ask("Plan zmienił się na innym komputerze",
    "Ten fragment planu zsynchronizował się z innego komputera, gdy go edytowałeś. Zapisać Twoją wersję (zastąpi tamtą) "
    + "czy wczytać tamtą (Twoja ostatnia zmiana przepadnie)?",
    [["theirs", "Wczytaj tamtą"], ["mine", "Zapisz moją", "suggested"]]);
  if (answer === "mine") keepMine();
  else openPlan(r.plan.name, r.plan);
}

// --- tryb sesji ---

export async function startSessionMode(name) {
  await flushPlan();
  let data;
  try { data = await api(`/api/plan?name=${encodeURIComponent(name)}`); } catch (e) { return toast(e.message); }
  try { await api("/api/session-mode", { name }); } catch (e) { return toast(e.message); }
  plans.mode = data;
  plans.notesPanel = sessionNotesPanel(data);
  plans.scene = plans.scene && data.scenes.some((s) => s.id === plans.scene) ? plans.scene
    : (data.scenes.find((s) => !s.played) || data.scenes[0] || {}).id || null;
  const overlay = $("#session-mode");
  overlay.hidden = false;
  document.body.classList.add("in-session");
  renderSessionMode();
  watchMusic();
}

export function renderSessionMode() {
  const data = plans.mode;
  if (!data) return;
  const overlay = $("#session-mode");
  const list = el("nav", { class: "sm-scenes" },
    el("button", { class: `sm-scene${plans.scene === null ? " active" : ""}`, onclick: () => { plans.scene = null; renderSessionMode(); } },
       el("span", { class: "sm-scene-title" }, "Cel i notatki")),
    ...data.scenes.map((s, i) => el("button", { class: `sm-scene${s.id === plans.scene ? " active" : ""}${s.played ? " played" : ""}`,
      onclick: () => { plans.scene = s.id; renderSessionMode(); sceneMusic(data, s); } },
      el("span", { class: "scene-number" }, i + 1), el("span", { class: "sm-scene-title" }, s.title || `Scena ${i + 1}`),
      s.played ? el("span", { class: "sm-check", html: ICONS.check }) : null)),
    el("button", { class: "sm-scene sm-add", title: "Gracze poszli gdzie indziej? Dodaj scenę zaraz za bieżącą",
                   onclick: () => improviseScene(data) }, "+ Scena w locie"));
  const scene = data.scenes.find((s) => s.id === plans.scene);
  let main;
  if (!scene) {
    main = el("article", { class: "sm-main" }, el("h2", {}, data.title || data.name),
      data.html ? el("div", { class: "chronicle", html: data.html }) : el("p", { class: "hint" }, "Plan nie ma ogólnych notatek."),
      (data.campaign_pdfs || []).length ? el("div", { class: "sm-pdfs" }, ...pdfChips(data.campaign_pdfs, data.campaign)) : null);
  } else {
    const played = button(scene.played ? "Rozegrana ✓" : "Oznacz jako rozegraną", async () => {
      try {
        const r = await api("/api/scene", { name: data.name, id: scene.id, version: scene.version, played: !scene.played });
        if (r.conflict) { plans.mode = r.plan; toast("Scena zmieniła się na innym komputerze - wczytano nową wersję."); return renderSessionMode(); }
        scene.version = r.version;
        scene.played = r.played;
        if (r.played) {
          const next = data.scenes[data.scenes.indexOf(scene) + 1];
          if (next) { plans.scene = next.id; sceneMusic(data, next); }
        }
        renderSessionMode();
      } catch (e) { toast(e.message); }
    }, scene.played ? "btn" : "btn suggested");
    const hasMusic = sceneTracks(scene).length || scene.music;
    main = el("article", { class: "sm-main" },
      el("div", { class: "sm-scene-head" }, el("h2", {}, scene.title || `Scena ${data.scenes.indexOf(scene) + 1}`),
         button("✎", () => improviseScene(data, scene), "btn", { title: "Popraw tytuł i opis sceny" }),
         hasMusic ? button("♪ Muzyka sceny", (e) => sceneMusicMenu(e, data, scene), "btn",
                           { title: sceneTracks(scene).length > 1 ? "Wybierz utwór sceny" : "Włącz muzykę tej sceny od początku" }) : null,
         button("🔍", () => searchSceneMusic(data, scene), "btn", { title: "Szukaj nowego utworu do tej sceny (plik albo link)" }),
         played),
      scene.html ? el("div", { class: "chronicle", html: scene.html }) : el("p", { class: "hint" }, "Scena bez opisu."),
      (scene.pdfs || []).length ? el("div", { class: "sm-pdfs" }, ...pdfChips(scene.pdfs, data.campaign)) : null,
      (scene.images || []).length ? el("div", { class: "sm-images" }, ...scene.images.map((img) => el("figure", { class: "scene-image" },
        el("img", { src: sceneImageSrc(data.name, img.file), alt: img.caption, loading: "lazy",
                    onclick: () => showFullImage(sceneImageSrc(data.name, img.file), img.caption) }),
        el("figcaption", {}, img.caption)))) : null,
      scene.entries.length ? el("div", { class: "sm-entries" }, ...scene.entries.map((e) => entryCard(data.campaign, e))) : null);
  }
  const name = data.title ? `${data.name} · ${data.title}` : data.name;
  const bar = el("header", { class: "sm-bar" },
      button("← Wyjdź", exitSessionMode, "btn flat", { title: "Wyjdź z trybu sesji (nagrywanie trwa dalej)" }),
      el("b", { class: "sm-name", title: name }, name),
      musicPanel(data.campaign, data.playlists),
      pdfBarButton(data),
      barButton("🗺", "Mapa", () => { plans.view = plans.view === "map" ? "scene" : "map"; renderSessionMode(); },
                plans.view === "map", "Mapa kampanii: gdzie jest drużyna, miejsca i ich hasła"),
      barButton("⚔", "Walka", () => { plans.view = plans.view === "combat" ? "scene" : "combat"; renderSessionMode(); },
                plans.view === "combat", "Okno walki: inicjatywa, punkty życia, mapka"),
      barButton("📝", "Notatki", () => { plans.notesOpen = !plans.notesOpen; saveNotesOpen(); renderSessionMode(); },
                plans.notesOpen, "Pokaż lub ukryj notatki robocze"),
      el("span", { id: "sm-rec-slot" }, sessionRecordingControl(data.name)),
      button("Zakończ sesję", () => endSession(data.name), "btn destructive"));
  overlay.replaceChildren(bar,
    el("div", { class: "sm-body" }, ...(plans.view === "combat" || plans.view === "map" ? [] : [sizedScenes(list), scenesSplitter(list)]),
       el("div", { class: `sm-center${plans.view === "combat" ? " combat" : ""}${plans.view === "map" ? " map" : ""}` },
          plans.view === "combat" ? combatMain(data) : plans.view === "map" ? sessionMap(data) : main,
          plans.notesOpen ? notesSplitter() : null, plans.notesOpen ? sizedNotes() : null)));
  watchSessionBar(bar);
}

// „📖 PDF” na pasku: zakładki bieżącej sceny i kampanii (bez zakładek - bez przycisku)
export function pdfBarButton(data) {
  const scene = data.scenes.find((s) => s.id === plans.scene);   // także w walce i na mapie: zasady do sceny
  const own = scene ? (scene.pdfs || []).filter((b) => b.file) : [];
  const shared = data.campaign_pdfs || [];
  if (!own.length && !shared.length) return null;
  return barButton("📖", "PDF", (e) => pdfMenu(e, data.campaign, own, shared), false, "Otwórz podręcznik lub przygodę na stronie (Okular)");
}

// Przycisk paska trybu sesji: ikona + podpis (podpis znika, gdy pasek się nie mieści - fitSessionBar)
export function barButton(icon, label, onclick, active, title) {
  return el("button", { class: `btn${active ? " active" : ""}`, title, onclick, "aria-label": label },
    icon, el("span", { class: "sm-label" }, ` ${label}`));
}

// Pasek trybu sesji w jednym rzędzie: gdy się nie mieści, najpierw chowa podpisy przycisków (zostają ikony), potem
// tytuł utworu, a dopiero na końcu zawija się do drugiego rzędu. Zawartość zmienia się sama (muzyka, nagrywanie),
// więc sprawdzamy po każdej zmianie dzieci i zmianie rozmiaru okna.
export const BAR_STEPS = ["compact", "no-title", "wrap"];

export function fitSessionBar(bar) {
  if (!bar.isConnected) return;
  bar.classList.remove(...BAR_STEPS);
  for (const step of BAR_STEPS) {
    if (bar.scrollWidth <= bar.clientWidth) break;
    bar.classList.add(step);
  }
}

export function watchSessionBar(bar) {
  let pending = false;
  const fit = () => {
    if (pending) return;
    pending = true;
    requestAnimationFrame(() => { pending = false; fitSessionBar(bar); });
  };
  new MutationObserver(fit).observe(bar, { childList: true, subtree: true, characterData: true });
  new ResizeObserver(fit).observe(bar);
  fit();
}

// Ruchomy podział lista scen ↔ scena (szerokość listy w pikselach, pamiętana w przeglądarce)
export const SCENES_WIDTH = { min: 140, default: 260 };

export function scenesMax() { return Math.max(SCENES_WIDTH.min, Math.min(600, window.innerWidth * 0.6)); }

export function scenesWidth() {
  let value = NaN;
  try { value = parseFloat(localStorage.getItem("sm-scenes-w")); } catch (e) { /* bez pamięci przeglądarki */ }
  return value >= SCENES_WIDTH.min ? Math.min(value, scenesMax()) : SCENES_WIDTH.default;
}

export function sizedScenes(list) {
  list.style.width = `${scenesWidth()}px`;
  return list;
}

export function scenesSplitter(list) {
  const handle = el("div", { class: "sm-vsplit", title: "Przeciągnij, żeby zmienić szerokość listy scen" });
  handle.addEventListener("pointerdown", (e) => {
    e.preventDefault();
    handle.setPointerCapture(e.pointerId);
    handle.classList.add("dragging");
    const left = list.getBoundingClientRect().left;
    let width = scenesWidth();
    const move = (ev) => {
      width = Math.round(Math.min(scenesMax(), Math.max(SCENES_WIDTH.min, ev.clientX - left)));
      list.style.width = `${width}px`;
    };
    const up = () => {
      handle.removeEventListener("pointermove", move);
      handle.removeEventListener("pointerup", up);
      handle.removeEventListener("pointercancel", up);
      handle.classList.remove("dragging");
      try { localStorage.setItem("sm-scenes-w", String(width)); } catch (err) { /* jw. */ }
    };
    handle.addEventListener("pointermove", move);
    handle.addEventListener("pointerup", up);
    handle.addEventListener("pointercancel", up);
  });
  return handle;
}

// Ruchomy podział scena/walka ↔ notatki (osobno dla sceny i walki, pamiętany w przeglądarce)
export function notesKey() { return plans.view === "combat" || plans.view === "map" ? "sm-notes-h-walka" : "sm-notes-h"; }

export function notesShare() {
  let value = NaN;
  try { value = parseFloat(localStorage.getItem(notesKey())); } catch (e) { /* bez pamięci przeglądarki */ }
  return value >= 0.1 && value <= 0.9 ? value : (plans.view === "combat" || plans.view === "map" ? 0.22 : 0.4);
}

export function sizedNotes() {
  plans.notesPanel.style.height = `${notesShare() * 100}%`;
  return plans.notesPanel;
}

export function notesSplitter() {
  const handle = el("div", { class: "sm-split", title: "Przeciągnij, żeby zmienić wysokość notatek" });
  handle.addEventListener("pointerdown", (e) => {
    e.preventDefault();
    handle.setPointerCapture(e.pointerId);
    handle.classList.add("dragging");
    const box = handle.parentElement.getBoundingClientRect();
    let share = notesShare();
    const move = (ev) => {
      share = Math.min(0.9, Math.max(0.1, (box.bottom - ev.clientY) / box.height));
      plans.notesPanel.style.height = `${share * 100}%`;
    };
    const up = () => {
      handle.removeEventListener("pointermove", move);
      handle.removeEventListener("pointerup", up);
      handle.removeEventListener("pointercancel", up);
      handle.classList.remove("dragging");
      try { localStorage.setItem(notesKey(), String(Math.round(share * 1000) / 1000)); } catch (err) { /* jw. */ }
    };
    handle.addEventListener("pointermove", move);
    handle.addEventListener("pointerup", up);
    handle.addEventListener("pointercancel", up);
  });
  return handle;
}

// Okno walki zamiast sceny (pierwsze wejście wczytuje stan walki z planu)
export function combatMain(data) {
  if (fight.view && fight.name === data.name) return fight.view;
  combatView(data).then((view) => { if (view && plans.view === "combat") renderSessionMode(); });
  return el("div", { class: "sm-main hint" }, "Wczytywanie walki…");
}

// Mapa kampanii w trybie sesji (ten sam widok co w zakładce Kampanie → Mapa, z węższym panelem)
export function sessionMap(data) {
  if (!data.campaign) return el("div", { class: "sm-main hint" }, "Plan nie ma kampanii.");
  return el("div", { class: "sm-map" }, campaignMapView(data.campaign, { compact: true }));
}

export function saveNotesOpen() {
  try { localStorage.setItem("sm-notes-open", plans.notesOpen ? "1" : "0"); } catch (e) { /* bez pamięci przeglądarki */ }
}

// Muzyka sceny w trakcie gry: przy kilku utworach wybór, który puścić, i szukanie nowego
export function sceneMusicMenu(e, data, scene) {
  const tracks = sceneTracks(scene);
  if (tracks.length <= 1) return sceneMusic(data, scene, true);
  e.stopPropagation();
  popover(e.currentTarget, [
    { label: "▶ Wszystkie od początku", onclick: () => sceneMusic(data, scene, true) },
    "-",
    ...tracks.map((t, i) => ({ label: `${i + 1}. ${trackLabel(t)}`, onclick: () => sceneMusic(data, scene, true, i) })),
    "-",
    { label: "🔍 Szukaj nowego…", onclick: () => searchSceneMusic(data, scene) },
  ]);
}

export function searchSceneMusic(data, scene) {
  musicSearchDialog(async (source, title) => {
    const list = [...sceneTracks(scene), { title: title || "", source }];
    try {
      const r = await api("/api/scene", { name: data.name, id: scene.id, version: scene.version, tracks: list });
      if (r.conflict) { plans.mode = r.plan; toast("Scena zmieniła się na innym komputerze - wczytano nową wersję."); return renderSessionMode(); }
      Object.assign(scene, { tracks: r.tracks, version: r.version });
    } catch (err) { return toast(err.message); }
    renderSessionMode();
    sceneMusic(data, scene, true, scene.tracks.length - 1);   // nowy utwór od razu gra
  }, scene.title || "");
}

// Scena dodana albo poprawiona w trakcie gry (gracze poszli gdzie indziej niż w planie)
export function improviseScene(data, scene = null) {
  const title = el("input", { type: "text", value: scene ? scene.title : "", placeholder: "np. Nieplanowana wizyta w świątyni" });
  const body = el("textarea", { class: "card-notes", placeholder: "Co tu jest, kto, co gracze mogą znaleźć… (opcjonalnie)" },
                  scene ? scene.body : "");
  const error = el("div", { class: "error-text" });
  const save = button(scene ? "Zapisz" : "Dodaj i otwórz", async () => {
    try {
      let target = scene;
      if (!target) {
        target = await api("/api/scene/add", { name: data.name, title: title.value });
        const at = data.scenes.findIndex((x) => x.id === plans.scene);
        data.scenes.splice(at + 1, 0, target);     // zaraz za bieżącą sceną (przy „Cel i notatki” - na początku)
        const r = await api("/api/plan/order", { name: data.name, scenes: data.scenes.map((x) => x.id), version: data.version });
        if (r.conflict) toast("Kolejność scen zmieniła się na innym komputerze - nowa scena jest na końcu.");
        else data.version = r.version;
      }
      if (scene || body.value.trim()) {
        const r = await api("/api/scene", { name: data.name, id: target.id, version: target.version, title: title.value, body: body.value });
        if (r.conflict) { error.textContent = "Scena zmieniła się na innym komputerze - spróbuj ponownie."; plans.mode = r.plan; renderSessionMode(); return; }
        Object.assign(target, { title: r.title, body: r.body, html: r.html, version: r.version });
      }
      plans.scene = target.id;
    } catch (e) { error.textContent = e.message; return; }
    dialog.close();
    renderSessionMode();
  }, "btn suggested");
  const dialog = openDialog(scene ? "Popraw scenę" : "Nowa scena w trakcie gry", [
    el("div", { class: "field" }, el("label", {}, "Tytuł"), title),
    el("div", { class: "field" }, el("label", {}, "Opis"), body), error,
  ], { footer: [button("Anuluj", () => dialog.close()), save] });
  title.focus();
}

// Hasło sceny: sama nazwa; opis, zdjęcie i karta w dymku (najechanie myszą albo dotknięcie)
export function entryCard(campaign, entry) {
  const chip = el("button", { class: `sm-entry${entry.category === "przeciwnicy" ? " enemy" : ""}${entry.known ? "" : " unknown"}` },
    entry.name);
  return attachCardTip(chip, () => {
    const image = entry.image ? el("img", { class: "sm-tip-image", src: imageSrc(campaign, entry.name, entry.image), alt: entry.name,
      title: "Pokaż na cały ekran", onclick: () => { hideCardTips(); showImage(campaign, entry); } }) : null;
    return el("div", {}, image, el("b", { class: "cb-card-name" }, entry.name),
      entry.description || !entry.notes_html ? el("div", { class: "hint" }, entry.description || (entry.known ? "bez opisu" : "nie ma w słowniku")) : null,
      hasCardDetails(entry) || (entry.stats || []).length ? cardDetails(entry) : null);
  }, { below: true });
}

export function showImage(campaign, entry) {
  showFullImage(imageSrc(campaign, entry.name, entry.image), entry.name);
}

export function showFullImage(src, caption, parent = $("#session-mode")) {
  const view = el("div", { class: "image-full", onclick: () => view.remove() },
    el("img", { src, alt: caption || "" }), caption ? el("div", { class: "image-caption" }, caption) : null);
  parent.append(view);
}

export function sessionRecordingControl(name) {
  const s = capture.status;
  if (s && s.recording) {
    if (!plans.meter) plans.meter = levelMeter();
    plans.meter.update(s.level);
    return el("span", { class: "sm-rec" }, el("span", { class: "rec-dot" }),
      el("span", { class: "rec-time" }, formatClock(s.elapsed)), plans.meter,
      s.name !== name ? el("span", { class: "hint" }, s.name) : null);
  }
  plans.meter = null;
  return button("● Nagrywaj", () => recordPlannedSession(name), "btn", { title: "Nagrywaj tę sesję pod nazwą z planu" });
}

export async function recordPlannedSession(name) {
  let form;
  try { form = await api("/api/rec/devices"); } catch (e) { return toast(e.message); }
  if (!form.device) return toast("Nie znaleziono mikrofonu - podłącz go i spróbuj ponownie.");
  try { capture.status = await api("/api/rec/start", { name, device: form.device, upload: form.upload }); }
  catch (e) { return toast(e.message); }
  toast(`Nagrywanie ${name}: ${form.devices.find((d) => d.id === form.device)?.label || form.device}`);
  watchRecording();
  renderSessionMode();
}

export async function exitSessionMode() {
  await flushPlan();
  await api("/api/session-mode", { name: null }).catch(() => {});
  clearTimeout(musicView.timer);
  if (musicView.status && musicView.status.running) await musicCommand("stop");   // muzyka nie gra po wyjściu z sesji
  plans.mode = null;
  plans.notesPanel = null;
  plans.view = "scene";
  resetCombatView();
  $("#session-mode").hidden = true;
  document.body.classList.remove("in-session");
  refresh();
}

export async function endSession(name) {
  const recording = capture.status && capture.status.recording;
  const answer = await ask("Zakończyć sesję?", recording
    ? "Nagrywanie zostanie zatrzymane i przetworzone, a plan zsynchronizuje się z Google Drive."
    : "Plan zsynchronizuje się z Google Drive.", [["no", "Wróć do sesji"], ["end", "Zakończ sesję", "destructive"]]);
  if (answer !== "end") return;
  if (recording) {
    let r;
    try { r = await api("/api/rec/stop", {}); } catch (e) { return toast(e.message); }
    capture.status = r;
    if (r.stopped) await finishRecording(r.stopped);
  }
  await exitSessionMode();
  startSync();
}

// Licznik nagrywania w trybie sesji bez przerysowania całego ekranu (zachowuje przewinięcie sceny)
export function updateSessionRecording() {
  const slot = document.getElementById("sm-rec-slot");
  if (plans.mode && slot) slot.replaceChildren(sessionRecordingControl(plans.mode.name));
}

// Zakładka „Plan” nagranej sesji
export async function renderPlanTab(d) {
  let data;
  try { data = await api(`/api/plan?name=${encodeURIComponent(d.name)}`); } catch (e) { return toast(e.message); }
  if (state.current !== d.name || state.tab !== "plan") return;
  plans.data = data;
  $("#toolbar").hidden = true;
  $("#view").replaceChildren(planEditor(data));
}
