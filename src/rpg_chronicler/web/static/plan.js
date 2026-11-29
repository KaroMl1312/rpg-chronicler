// RPG Chronicles - plany sesji (przygotowanie: cel, notatki, sceny z przypiętymi hasłami) i tryb sesji przy stole.

const plans = { data: null, pending: new Map(), inflight: new Map(), status: null, mode: null, scene: null };
const SAVE_DELAY = 1200;   // ms bez pisania, po których zmiany zapisują się same

function scenesLabel(count) {
  if (count === 1) return "1 scena";
  const few = count % 10 >= 2 && count % 10 <= 4 && !(count % 100 >= 12 && count % 100 <= 14);
  return `${count} ${few ? "sceny" : "scen"}`;
}

// Liczba scen i tytuł na liście „Zaplanowane” bez czekania na odświeżenie listy
function updatePlannedItem(data) {
  const item = state.data && (state.data.planned || []).find((p) => p.name === data.name);
  if (!item) return;
  item.title = data.title;
  item.stage = `plan · ${scenesLabel(data.scenes.length)}`;
  renderList();
}

function isPlanned(name) { return !!(state.data && (state.data.planned || []).some((p) => p.name === name)); }

function planEditing() {
  return plans.pending.size > 0 || plans.inflight.size > 0 || !!(document.activeElement && document.activeElement.closest && document.activeElement.closest(".plan-editor"));
}

function imageSrc(campaign, name, version) {
  return `/api/image?${new URLSearchParams({ key: campaign, name, v: version, t: TOKEN })}`;
}

// --- nowy plan ---

async function planDialog() {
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

async function openPlan(name, data = null) {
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

function planMenu(e, name) {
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

function planEditor(data) {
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
    scenes, el("div", { class: "actions start" }, add));
}

function sceneCard(data, scene, index, rerender) {
  const title = el("input", { type: "text", class: "scene-title", value: scene.title, placeholder: `Scena ${index + 1}` });
  const body = el("textarea", { class: "scene-body", placeholder: "Co się dzieje, kto tu jest, co gracze mogą odkryć…" }, scene.body);
  const save = () => saveSceneFile(data, scene);
  title.addEventListener("input", () => { scene.title = title.value; save(); });
  body.addEventListener("input", () => { scene.body = body.value; save(); });

  const chips = el("div", { class: "entry-chips" });
  const renderChips = () => chips.replaceChildren(...scene.entries.map((entry) => el("span", { class: `chip${entry.known ? "" : " unknown"}`,
    title: entry.known ? entry.description || "bez opisu" : "Tej nazwy nie ma w słowniku kampanii" },
    entry.name, el("button", { class: "chip-x", title: "Odepnij", onclick: () => {
      scene.entries = scene.entries.filter((e) => e !== entry);
      renderChips();
      save();
    } }, "×"))));
  renderChips();
  const listId = `names-${scene.id}`;
  const entryInput = el("input", { type: "text", list: listId, placeholder: "Przypnij hasło: BN, miejsce, przedmiot…" });
  const addEntry = () => {
    const value = entryInput.value.trim();
    if (!value || scene.entries.some((e) => e.name.toLowerCase() === value.toLowerCase())) { entryInput.value = ""; return; }
    const known = data.names.find((n) => n.name.toLowerCase() === value.toLowerCase());
    scene.entries.push({ name: known ? known.name : value, known: !!known, description: "", image: "" });
    entryInput.value = "";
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
    (data.playlists || []).length || scene.music ? el("label", { class: "scene-music" }, "♪ Muzyka sceny ",
      el("select", { onchange: (e) => { scene.music = e.target.value; save(); } },
        el("option", { value: "" }, "(bez zmiany muzyki)"),
        ...(data.playlists || []).map((p) => el("option", { value: p.id, selected: p.id === scene.music }, p.name)),
        scene.music && !(data.playlists || []).some((p) => p.id === scene.music)
          ? el("option", { value: scene.music, selected: true }, "(usunięta playlista)") : null)) : null);
}

function iconButtonText(text, title, onclick, disabled = false) {
  return el("button", { class: "btn flat icon", title, onclick, disabled }, text);
}

// plan.md: tytuł, notatki i kolejność scen - zawsze aktualny stan modelu
function savePlanFile(data) {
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
function saveSceneFile(data, scene) {
  queueSave(`scene:${data.name}:${scene.id}`, async () => {
    const names = scene.entries.map((e) => e.name);
    const r = await api("/api/scene", { name: data.name, id: scene.id, version: scene.version, title: scene.title,
                                        body: scene.body, entries: names, played: scene.played, music: scene.music || "" });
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
function queueSave(key, run) {
  const old = plans.pending.get(key);
  if (old) clearTimeout(old.timer);
  const entry = { run, timer: setTimeout(() => runSave(key), SAVE_DELAY) };
  plans.pending.set(key, entry);
  setPlanStatus("Niezapisane zmiany…");
}

async function runSave(key) {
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

async function flushPlan() {
  for (const key of [...plans.pending.keys()]) await runSave(key);
  await Promise.allSettled([...plans.inflight.values()]);
}

function setPlanStatus(text, error = false) {
  if (!plans.status) return;
  plans.status.textContent = text;
  plans.status.classList.toggle("error-text", error);
}

// Plik zmienił się pod edytorem (synchronizacja z innego komputera)
async function resolvePlanConflict(r, keepMine) {
  const answer = await ask("Plan zmienił się na innym komputerze",
    "Ten fragment planu zsynchronizował się z innego komputera, gdy go edytowałeś. Zapisać Twoją wersję (zastąpi tamtą) "
    + "czy wczytać tamtą (Twoja ostatnia zmiana przepadnie)?",
    [["theirs", "Wczytaj tamtą"], ["mine", "Zapisz moją", "suggested"]]);
  if (answer === "mine") keepMine();
  else openPlan(r.plan.name, r.plan);
}

// --- tryb sesji ---

async function startSessionMode(name) {
  await flushPlan();
  let data;
  try { data = await api(`/api/plan?name=${encodeURIComponent(name)}`); } catch (e) { return toast(e.message); }
  try { await api("/api/session-mode", { name }); } catch (e) { return toast(e.message); }
  plans.mode = data;
  plans.scene = plans.scene && data.scenes.some((s) => s.id === plans.scene) ? plans.scene
    : (data.scenes.find((s) => !s.played) || data.scenes[0] || {}).id || null;
  const overlay = $("#session-mode");
  overlay.hidden = false;
  document.body.classList.add("in-session");
  renderSessionMode();
  watchMusic();
}

function renderSessionMode() {
  const data = plans.mode;
  if (!data) return;
  const overlay = $("#session-mode");
  const list = el("nav", { class: "sm-scenes" },
    el("button", { class: `sm-scene${plans.scene === null ? " active" : ""}`, onclick: () => { plans.scene = null; renderSessionMode(); } },
       el("span", { class: "sm-scene-title" }, "Cel i notatki")),
    ...data.scenes.map((s, i) => el("button", { class: `sm-scene${s.id === plans.scene ? " active" : ""}${s.played ? " played" : ""}`,
      onclick: () => { plans.scene = s.id; renderSessionMode(); sceneMusic(data.campaign, s); } },
      el("span", { class: "scene-number" }, i + 1), el("span", { class: "sm-scene-title" }, s.title || `Scena ${i + 1}`),
      s.played ? el("span", { class: "sm-check", html: ICONS.check }) : null)));
  const scene = data.scenes.find((s) => s.id === plans.scene);
  let main;
  if (!scene) {
    main = el("article", { class: "sm-main" }, el("h2", {}, data.title || data.name),
      data.html ? el("div", { class: "chronicle", html: data.html }) : el("p", { class: "hint" }, "Plan nie ma ogólnych notatek."));
  } else {
    const played = button(scene.played ? "Rozegrana ✓" : "Oznacz jako rozegraną", async () => {
      try {
        const r = await api("/api/scene", { name: data.name, id: scene.id, version: scene.version, played: !scene.played });
        if (r.conflict) { plans.mode = r.plan; toast("Scena zmieniła się na innym komputerze - wczytano nową wersję."); return renderSessionMode(); }
        scene.version = r.version;
        scene.played = r.played;
        if (r.played) {
          const next = data.scenes[data.scenes.indexOf(scene) + 1];
          if (next) { plans.scene = next.id; sceneMusic(data.campaign, next); }
        }
        renderSessionMode();
      } catch (e) { toast(e.message); }
    }, scene.played ? "btn" : "btn suggested");
    main = el("article", { class: "sm-main" },
      el("div", { class: "sm-scene-head" }, el("h2", {}, scene.title || `Scena ${data.scenes.indexOf(scene) + 1}`), played),
      scene.html ? el("div", { class: "chronicle", html: scene.html }) : el("p", { class: "hint" }, "Scena bez opisu."),
      scene.entries.length ? el("div", { class: "sm-entries" }, ...scene.entries.map((e) => entryCard(data.campaign, e))) : null);
  }
  overlay.replaceChildren(
    el("header", { class: "sm-bar" },
      button("← Wyjdź", exitSessionMode, "btn flat", { title: "Wyjdź z trybu sesji (nagrywanie trwa dalej)" }),
      el("b", { class: "sm-name" }, data.title ? `${data.name} · ${data.title}` : data.name),
      el("span", { class: "grow" }),
      musicPanel(data.campaign, data.playlists),
      el("span", { id: "sm-rec-slot" }, sessionRecordingControl(data.name)),
      button("Zakończ sesję", () => endSession(data.name), "btn destructive")),
    el("div", { class: "sm-body" }, list, main));
}

function entryCard(campaign, entry) {
  const image = entry.image ? el("img", { src: imageSrc(campaign, entry.name, entry.image), alt: entry.name, loading: "lazy",
                                          onclick: () => showImage(campaign, entry) }) : null;
  const notes = entry.notes_html ? el("div", { class: "chronicle sm-card-notes", html: entry.notes_html, hidden: true }) : null;
  const card = el("div", { class: `sm-entry${entry.category === "przeciwnicy" ? " enemy" : ""}` }, image,
    el("div", { class: "sm-entry-text" }, el("b", {}, entry.name),
       el("div", { class: "hint" }, entry.description || (entry.known ? "bez opisu" : "nie ma w słowniku")),
       statsLine(entry), notes,
       notes ? el("button", { class: "btn flat sm-more", onclick: (e) => {
         notes.hidden = !notes.hidden;
         e.currentTarget.textContent = notes.hidden ? "Notatki karty" : "Zwiń";
       } }, "Notatki karty") : null));
  return card;
}

function showImage(campaign, entry) {
  const view = el("div", { class: "image-full", onclick: () => view.remove() },
    el("img", { src: imageSrc(campaign, entry.name, entry.image), alt: entry.name }), el("div", { class: "image-caption" }, entry.name));
  $("#session-mode").append(view);
}

function sessionRecordingControl(name) {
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

async function recordPlannedSession(name) {
  let form;
  try { form = await api("/api/rec/devices"); } catch (e) { return toast(e.message); }
  if (!form.device) return toast("Nie znaleziono mikrofonu - podłącz go i spróbuj ponownie.");
  try { capture.status = await api("/api/rec/start", { name, device: form.device, upload: form.upload }); }
  catch (e) { return toast(e.message); }
  toast(`Nagrywanie ${name}: ${form.devices.find((d) => d.id === form.device)?.label || form.device}`);
  watchRecording();
  renderSessionMode();
}

async function exitSessionMode() {
  await api("/api/session-mode", { name: null }).catch(() => {});
  plans.mode = null;
  $("#session-mode").hidden = true;
  document.body.classList.remove("in-session");
  refresh();
}

async function endSession(name) {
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
function updateSessionRecording() {
  const slot = document.getElementById("sm-rec-slot");
  if (plans.mode && slot) slot.replaceChildren(sessionRecordingControl(plans.mode.name));
}

// Zakładka „Plan” nagranej sesji
async function renderPlanTab(d) {
  let data;
  try { data = await api(`/api/plan?name=${encodeURIComponent(d.name)}`); } catch (e) { return toast(e.message); }
  if (state.current !== d.name || state.tab !== "plan") return;
  plans.data = data;
  $("#toolbar").hidden = true;
  $("#view").replaceChildren(planEditor(data));
}
