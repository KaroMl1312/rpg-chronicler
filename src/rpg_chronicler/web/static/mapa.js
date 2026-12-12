// importy - generuje web/static_imports.py (nie poprawiaj ręcznie)
import { $, TOKEN, api, ask, button, el, openDialog, popover, toast } from "./app.js";
import { fileBase64 } from "./kampanie.js";
import { entryCard, newEntryDialog } from "./plan.js";

// Mapa kampanii: obraz, drużyna z przebytą trasą, punkty z opisem i przypiętymi hasłami słownika.
// Zakładka Kampanie → Mapa i „🗺 Mapa” w trybie sesji. Jeden węzeł widoku na kampanię (przerysowanie zakładki
// nie gubi powiększenia). Współrzędne punktów to ułamki szerokości/wysokości obrazu (0–1).

export const atlas = { key: null, compact: false, view: null, list: null, mapId: null, data: null, board: null, zoom: null,
                mode: null, selected: null, filter: "", showTrail: true, focus: null };
export const MAP_ZOOM_MAX = 8;
export const MAP_TOLERANCE = 6;           // px ruchu, po których kliknięcie staje się przeciąganiem
export const BLANK_MAP = { w: 1600, h: 1000 };

export function mapImageSrc(m) {
  return `/api/map/image?${new URLSearchParams({ key: m.key, id: m.id, file: m.image, t: TOKEN })}`;
}

export function mapStoreKey(key) { return `mapa-${key}`; }

// Widok mapy kampanii (compact = w trybie sesji, węższy panel boczny)
export function campaignMapView(key, { compact = false } = {}) {
  if (atlas.view && atlas.key === key && atlas.compact === compact) {
    if (atlas.focus) loadMapList();          // „Na mapie” ze strony hasła - pokaż punkt
    return atlas.view;
  }
  Object.assign(atlas, { key, compact, list: null, mapId: null, data: null, board: null, zoom: null, mode: null,
                         selected: null, filter: "" });
  atlas.view = el("div", { class: `map-screen${compact ? " compact" : ""}` }, el("div", { class: "hint" }, "Wczytywanie mapy…"));
  loadMapList();
  return atlas.view;
}

export async function loadMapList(selectId = null) {
  const key = atlas.key;
  let list;
  try { list = await api(`/api/maps?key=${encodeURIComponent(key)}`); } catch (e) { return toast(e.message); }
  if (key !== atlas.key) return;
  atlas.list = list;
  let stored = null;
  try { stored = localStorage.getItem(mapStoreKey(key)); } catch (e) { /* bez pamięci przeglądarki */ }
  const wanted = selectId || (atlas.focus && atlas.focus.map) || atlas.mapId || stored;
  const chosen = list.maps.find((m) => m.id === wanted) || list.maps[0];
  if (chosen) await openMap(chosen.id);
  else { atlas.data = null; atlas.board = null; renderMapScreen(); }
}

export async function openMap(id, data = null) {
  if (!data) {
    try { data = await api(`/api/map?${new URLSearchParams({ key: atlas.key, id })}`); } catch (e) { return toast(e.message); }
  }
  if (atlas.mapId !== id || !atlas.data || atlas.data.image !== data.image) { atlas.zoom = null; atlas.board = null; }
  atlas.mapId = id;
  atlas.data = data;
  if (atlas.focus && atlas.focus.map === id) {
    atlas.selected = atlas.focus.pin;
    atlas.focus = null;
    atlas.centerOn = atlas.selected;
  } else if (!data.pins.some((p) => p.id === atlas.selected)) atlas.selected = null;
  try { localStorage.setItem(mapStoreKey(atlas.key), id); } catch (e) { /* bez pamięci przeglądarki */ }
  renderMapScreen();
}

export function renderMapScreen() {
  if (!atlas.view) return;
  const m = atlas.data;
  if (!atlas.list) return;
  if (!m) {
    atlas.view.replaceChildren(el("div", { class: "empty map-empty" }, el("h2", {}, "Mapa kampanii"),
      el("div", { class: "narrow" }, "Wgraj obraz mapy świata albo okolicy. Zaznaczysz na niej, gdzie jest drużyna, i dodasz punkty "
        + "(miasta, lasy, lochy) z opisem i hasłami ze słownika."),
      button("Dodaj mapę…", newMapDialog, "btn suggested")));
    return;
  }
  if (!atlas.board) atlas.board = mapBoard();
  atlas.view.replaceChildren(mapToolbar(), el("div", { class: "map-body" }, atlas.board.node, mapSide()));
  atlas.board.update();
}

// --- pasek narzędzi -------------------------------------------------------------------------------------------

export function mapToolbar() {
  const m = atlas.data;
  const select = el("select", { class: "map-select", title: "Mapa", onchange: () => openMap(select.value) },
    ...atlas.list.maps.map((x) => el("option", { value: x.id, selected: x.id === m.id }, x.name)));
  const modeButton = (mode, label, title) => button(label, () => {
    atlas.mode = atlas.mode === mode ? null : mode;
    renderMapScreen();
  }, `btn${atlas.mode === mode ? " active" : ""}`, { title, disabled: !m.image });
  const hint = atlas.mode === "pin" ? "Kliknij na mapie miejsce nowego punktu"
    : atlas.mode === "party" ? "Kliknij na mapie, gdzie jest teraz drużyna" : "";
  return el("div", { class: "map-toolbar" }, select,
    button("⋯", (e) => mapMenu(e), "btn flat", { title: "Mapa: nowa, obraz, nazwa, usuwanie" }),
    el("span", { class: "map-sep" }),
    modeButton("pin", "+ Punkt", "Dodaj punkt: miasto, las, loch…"),
    modeButton("party", "⚑ Drużyna", "Zaznacz, gdzie jest drużyna (znacznik da się też przeciągnąć)"),
    button("Trasa", () => { atlas.showTrail = !atlas.showTrail; renderMapScreen(); }, `btn${atlas.showTrail ? " active" : ""}`,
           { title: "Pokaż drogę, którą przeszła drużyna", disabled: !m.trail.length }),
    hint ? el("span", { class: "map-hint" }, hint) : el("span", { class: "grow" }),
    button("−", () => atlas.board && atlas.board.zoomBy(1 / 1.4), "btn flat icon", { title: "Pomniejsz" }),
    button("+", () => atlas.board && atlas.board.zoomBy(1.4), "btn flat icon", { title: "Powiększ" }),
    button("⤢", () => atlas.board && atlas.board.fit(), "btn flat icon", { title: "Cała mapa" }));
}

export function mapMenu(e) {
  e.stopPropagation();
  const m = atlas.data;
  popover(e.currentTarget, [
    { label: "Nowa mapa…", onclick: newMapDialog },
    "-",
    { label: m.image ? "Zmień obraz mapy…" : "Wgraj obraz mapy…", onclick: () => pickMapImage(m) },
    { label: "Zmień nazwę…", onclick: renameMapDialog },
    { label: "Usuń znacznik drużyny", disabled: !m.party, onclick: () => saveMapFields({ party: null }) },
    { label: "Wyczyść trasę drużyny", disabled: !m.trail.length, onclick: () => saveMapFields({ trail: [] }) },
    "-",
    { label: "Usuń mapę…", onclick: deleteMapDialog },
  ]);
}

export function newMapDialog() {
  const name = el("input", { type: "text", placeholder: "np. Księstwo, Okolice Lublina" });
  const error = el("div", { class: "error-text" });
  const run = async () => {
    let r;
    try { r = await api("/api/map/create", { key: atlas.key, name: name.value }); } catch (e) { error.textContent = e.message; return; }
    dialog.close();
    atlas.list.maps.push({ id: r.id, name: r.name });
    atlas.list.maps.sort((a, b) => a.name.localeCompare(b.name, "pl"));
    await openMap(r.id, r);
    pickMapImage(r);
  };
  name.addEventListener("keydown", (e) => { if (e.key === "Enter") run(); });
  const dialog = openDialog("Nowa mapa", [el("div", { class: "field" }, el("label", {}, "Nazwa mapy"), name),
    el("div", { class: "hint" }, "Po dodaniu wybierz obraz mapy (JPG, PNG, WebP albo PDF)."), error],
    { footer: [button("Anuluj", () => dialog.close()), button("Dodaj", run, "btn suggested")] });
  name.focus();
}

export function pickMapImage(m) {
  const input = el("input", { type: "file", accept: ".jpg,.jpeg,.png,.webp,.gif,.pdf", hidden: true, onchange: async () => {
    const file = input.files[0];
    input.remove();
    if (!file) return;
    toast(file.name.toLowerCase().endsWith(".pdf") ? "Zamiana PDF-a na obraz mapy…" : "Wczytywanie obrazu mapy…");
    try {
      const data = await fileBase64(file);
      let r = await api("/api/map/image", { key: m.key, id: m.id, filename: file.name, data });
      if (r.pages) {                       // PDF z kilkoma stronami - która to mapa?
        const page = await pdfPageDialog(r.pages);
        if (!page) return;
        toast(`Zamiana strony ${page} na obraz mapy…`);
        r = await api("/api/map/image", { key: m.key, id: m.id, filename: file.name, data, page });
      }
      await openMap(r.id, r);
    } catch (e) { toast(e.message); }
  } });
  document.body.append(input);
  input.click();
}

export function pagesWord(n) {
  return n % 10 >= 2 && n % 10 <= 4 && !(n % 100 >= 12 && n % 100 <= 14) ? "strony" : "stron";
}

export function pdfPageDialog(pages) {
  return new Promise((resolve) => {
    let result = null;
    const page = el("input", { type: "number", min: 1, max: pages, value: 1 });
    const run = () => {
      const value = Number(page.value);
      if (!Number.isInteger(value) || value < 1 || value > pages) return;
      result = value;
      dialog.close();
    };
    page.addEventListener("keydown", (e) => { if (e.key === "Enter") run(); });
    const dialog = openDialog("Która strona?", [el("div", { class: "field" },
      el("label", {}, `PDF ma ${pages} ${pagesWord(pages)} - na której jest mapa?`), page)],
      { footer: [button("Anuluj", () => dialog.close()), button("Użyj strony", run, "btn suggested")],
        onclose: () => resolve(result) });
    page.select();
  });
}

export function renameMapDialog() {
  const name = el("input", { type: "text", value: atlas.data.name });
  const run = async () => { dialog.close(); await saveMapFields({ name: name.value }); loadMapList(atlas.mapId); };
  name.addEventListener("keydown", (e) => { if (e.key === "Enter") run(); });
  const dialog = openDialog("Nazwa mapy", [el("div", { class: "field" }, name)],
    { footer: [button("Anuluj", () => dialog.close()), button("Zapisz", run, "btn suggested")] });
  name.focus();
}

export async function deleteMapDialog() {
  const m = atlas.data;
  const answer = await ask(`Usunąć mapę „${m.name}”?`, `Obraz mapy i ${m.pins.length} punktów zostaną usunięte (także z Google Drive przy `
    + "synchronizacji). Hasła słownika zostają.", [["no", "Anuluj"], ["yes", "Usuń mapę", "destructive"]]);
  if (answer !== "yes") return;
  try { await api("/api/map/delete", { key: m.key, id: m.id }); } catch (e) { return toast(e.message); }
  atlas.mapId = null; atlas.data = null; atlas.board = null;
  loadMapList();
}

// Zapis pól mapy (nazwa, drużyna, trasa) z wersją; konflikt = wczytanie wersji z innego komputera
export async function saveMapFields(fields) {
  const m = atlas.data;
  let r;
  try { r = await api("/api/map", { key: m.key, id: m.id, version: m.version, ...fields }); } catch (e) { toast(e.message); return false; }
  if (r.conflict) {
    toast("Mapa zmieniła się na innym komputerze - wczytano nową wersję. Powtórz zmianę.");
    await openMap(m.id, r.map);
    return false;
  }
  Object.assign(m, r);
  renderMapScreen();
  return true;
}

export async function moveParty(point) {
  const m = atlas.data;
  const trail = [...m.trail];
  if (m.party && Math.hypot(m.party[0] - point[0], m.party[1] - point[1]) > 0.002) trail.push(m.party);
  atlas.mode = null;
  await saveMapFields({ party: point, trail });
}

// --- plansza: obraz, trasa, punkty; przesuwanie i powiększanie ------------------------------------------------

export function mapBoard() {
  const m = atlas.data;
  const svgNS = "http://www.w3.org/2000/svg";
  const img = el("img", { class: "map-img", alt: "", draggable: "false" });
  const trail = document.createElementNS(svgNS, "svg");
  trail.setAttribute("class", "map-trail");
  const line = document.createElementNS(svgNS, "polyline");
  trail.append(line);
  const layer = el("div", { class: "map-layer" });
  const stage = el("div", { class: "map-stage" }, img, trail, layer);
  const area = el("div", { class: "map-area" }, stage,
    m.image ? null : el("div", { class: "map-noimage" }, el("p", {}, "Ta mapa nie ma jeszcze obrazu."),
                        button("Wgraj obraz mapy…", () => pickMapImage(atlas.data), "btn suggested")));
  let size = { ...BLANK_MAP };

  const zoom = () => atlas.zoom || { s: 1, x: 0, y: 0 };
  const apply = () => {
    const z = zoom();
    stage.style.transform = `translate(${z.x}px, ${z.y}px) scale(${z.s})`;
    stage.style.setProperty("--inv", String(1 / z.s));
    line.setAttribute("stroke-width", String(3 / z.s));
    line.setAttribute("stroke-dasharray", `${10 / z.s} ${7 / z.s}`);
  };
  const minScale = () => Math.min(area.clientWidth / size.w, area.clientHeight / size.h) * 0.5;
  const fit = () => {
    const W = area.clientWidth, H = area.clientHeight;
    if (!W || !H) return;
    const s = Math.min(W / size.w, H / size.h) * 0.97;
    atlas.zoom = { s, x: (W - size.w * s) / 2, y: (H - size.h * s) / 2, auto: true };   // auto: dopasuj po zmianie okna
    apply();
  };
  const zoomAt = (factor, cx, cy) => {
    const z = zoom();
    const s = Math.max(minScale(), Math.min(MAP_ZOOM_MAX, z.s * factor));
    atlas.zoom = { s, x: cx - (cx - z.x) * s / z.s, y: cy - (cy - z.y) * s / z.s };
    apply();
  };
  const zoomBy = (factor) => zoomAt(factor, area.clientWidth / 2, area.clientHeight / 2);
  const center = (x, y) => {
    const z = zoom();
    atlas.zoom = { s: z.s, x: area.clientWidth / 2 - x * size.w * z.s, y: area.clientHeight / 2 - y * size.h * z.s };
    apply();
  };
  const toMap = (clientX, clientY) => {
    const r = area.getBoundingClientRect(), z = zoom();
    const x = (clientX - r.left - z.x) / z.s / size.w, y = (clientY - r.top - z.y) / z.s / size.h;
    return [Math.min(1, Math.max(0, Math.round(x * 1e5) / 1e5)), Math.min(1, Math.max(0, Math.round(y * 1e5) / 1e5))];
  };
  const setSize = (w, h) => {
    size = { w, h };
    stage.style.width = `${w}px`;
    stage.style.height = `${h}px`;
    trail.setAttribute("viewBox", `0 0 ${w} ${h}`);
    if (!atlas.zoom) fit();
    if (atlas.centerOn) {
      const pin = atlas.data.pins.find((p) => p.id === atlas.centerOn);
      atlas.centerOn = null;
      if (pin) center(pin.x, pin.y);
    }
    update();
  };

  // Znacznik (punkt albo drużyna): kliknięcie = wybór, przeciągnięcie = przeniesienie
  const marker = (node, x, y, onClick, onMove) => {
    node.style.left = `${x * 100}%`;
    node.style.top = `${y * 100}%`;
    node.addEventListener("pointerdown", (e) => {
      e.stopPropagation();
      if (e.button !== 0) return;
      node.setPointerCapture(e.pointerId);
      const start = { x: e.clientX, y: e.clientY };
      let moved = false;
      const move = (ev) => {
        if (!moved && Math.hypot(ev.clientX - start.x, ev.clientY - start.y) < MAP_TOLERANCE) return;
        moved = true;
        node.classList.add("dragging");
        const [px, py] = toMap(ev.clientX, ev.clientY);
        node.style.left = `${px * 100}%`;
        node.style.top = `${py * 100}%`;
      };
      const up = (ev) => {
        node.removeEventListener("pointermove", move);
        node.removeEventListener("pointerup", up);
        node.removeEventListener("pointercancel", up);
        node.classList.remove("dragging");
        if (moved && ev.type === "pointerup") onMove(toMap(ev.clientX, ev.clientY));
        else if (!moved) onClick();
      };
      node.addEventListener("pointermove", move);
      node.addEventListener("pointerup", up);
      node.addEventListener("pointercancel", up);
    });
    return node;
  };

  function update() {
    const d = atlas.data;
    const points = atlas.showTrail ? [...d.trail, ...(d.party ? [d.party] : [])] : [];
    line.setAttribute("points", points.map(([x, y]) => `${x * size.w},${y * size.h}`).join(" "));
    area.classList.toggle("placing", !!atlas.mode);
    layer.replaceChildren(
      ...d.pins.map((p) => marker(el("div", { class: `map-pin${p.id === atlas.selected ? " selected" : ""}`, title: p.name },
        el("span", { class: "map-dot" }), el("span", { class: "map-label" }, p.name)), p.x, p.y,
        () => selectPin(p.id), (pt) => movePin(p, pt))),
      ...(d.party ? [marker(el("div", { class: "map-party", title: "Drużyna - przeciągnij, żeby przenieść" },
        el("span", { class: "map-flag" }, "⚑")), d.party[0], d.party[1], () => {}, (pt) => moveParty(pt))] : []));
    apply();
  }

  // Przesuwanie (jeden palec / mysz), szczypanie (dwa palce), kółko myszy
  const pointers = new Map();
  let gesture = null;
  const startPan = () => {
    const [p] = pointers.values();
    gesture = { type: "pan", start: { ...p }, origin: { ...zoom() }, moved: gesture ? true : false };
  };
  area.addEventListener("pointerdown", (e) => {
    if (e.target.closest(".map-pin, .map-party, .map-noimage")) return;
    area.setPointerCapture(e.pointerId);
    pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (pointers.size === 1) { gesture = null; startPan(); }
    else if (pointers.size === 2) {
      const [a, b] = pointers.values();
      const r = area.getBoundingClientRect();
      gesture = { type: "pinch", dist: Math.hypot(a.x - b.x, a.y - b.y) || 1, origin: { ...zoom() },
                  mid: { x: (a.x + b.x) / 2 - r.left, y: (a.y + b.y) / 2 - r.top }, moved: true };
    }
  });
  area.addEventListener("pointermove", (e) => {
    if (!pointers.has(e.pointerId) || !gesture) return;
    pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (gesture.type === "pan") {
      const dx = e.clientX - gesture.start.x, dy = e.clientY - gesture.start.y;
      if (!gesture.moved && Math.hypot(dx, dy) < MAP_TOLERANCE) return;
      gesture.moved = true;
      area.classList.add("panning");
      atlas.zoom = { ...gesture.origin, x: gesture.origin.x + dx, y: gesture.origin.y + dy };
      apply();
    } else if (pointers.size >= 2) {
      const [a, b] = pointers.values();
      const r = area.getBoundingClientRect();
      const mid = { x: (a.x + b.x) / 2 - r.left, y: (a.y + b.y) / 2 - r.top };
      const o = gesture.origin;
      const s = Math.max(minScale(), Math.min(MAP_ZOOM_MAX, o.s * Math.hypot(a.x - b.x, a.y - b.y) / gesture.dist));
      atlas.zoom = { s, x: mid.x - (gesture.mid.x - o.x) * s / o.s, y: mid.y - (gesture.mid.y - o.y) * s / o.s };
      apply();
    }
  });
  const end = (e) => {
    if (!pointers.has(e.pointerId)) return;
    pointers.delete(e.pointerId);
    area.classList.remove("panning");
    if (gesture && gesture.type === "pan" && !gesture.moved && e.type === "pointerup" && !pointers.size) {
      const point = toMap(e.clientX, e.clientY);
      if (atlas.mode === "pin") { atlas.mode = null; pinDialog(null, point); }
      else if (atlas.mode === "party") moveParty(point);
      else if (atlas.selected) selectPin(null);
    }
    if (pointers.size === 1) startPan();
    else if (!pointers.size) gesture = null;
  };
  area.addEventListener("pointerup", end);
  area.addEventListener("pointercancel", end);
  area.addEventListener("wheel", (e) => {
    e.preventDefault();
    const r = area.getBoundingClientRect();
    zoomAt(Math.exp(-e.deltaY * 0.0015), e.clientX - r.left, e.clientY - r.top);
  }, { passive: false });

  img.addEventListener("load", () => setSize(img.naturalWidth || BLANK_MAP.w, img.naturalHeight || BLANK_MAP.h));
  new ResizeObserver(() => { if (!atlas.zoom || atlas.zoom.auto) fit(); }).observe(area);
  if (m.image) img.src = mapImageSrc(m); else setSize(BLANK_MAP.w, BLANK_MAP.h);
  return { node: area, update, fit, zoomBy, center };
}

// --- punkty ---------------------------------------------------------------------------------------------------

export function selectPin(id, centerIt = false) {
  atlas.selected = id;
  renderMapScreen();
  const pin = id && atlas.data.pins.find((p) => p.id === id);
  if (pin && centerIt && atlas.board) atlas.board.center(pin.x, pin.y);
}

export async function movePin(pin, [x, y]) {
  const r = await savePin(pin, { x, y });
  if (r) renderMapScreen();
}

// Zapis punktu; przy konflikcie (zmiana na innym komputerze) pyta, czyja wersja zostaje
export async function savePin(pin, fields) {
  const m = atlas.data;
  let r;
  try { r = await api("/api/map/pin", { key: m.key, id: m.id, pin: pin.id, version: pin.version, ...fields }); }
  catch (e) { toast(e.message); return null; }
  if (r.conflict) {
    const fresh = r.map.pins.find((p) => p.id === pin.id);
    const answer = fresh ? await ask("Punkt zmienił się na innym komputerze", `„${fresh.name}” zapisano w międzyczasie gdzie indziej. `
      + "Zostawić twoją zmianę czy tamtą wersję?", [["theirs", "Weź tamtą"], ["mine", "Zapisz moją", "suggested"]]) : "theirs";
    await openMap(m.id, r.map);
    if (answer !== "mine") return null;
    return savePin(fresh, fields);
  }
  const index = m.pins.findIndex((p) => p.id === pin.id);
  if (index >= 0) m.pins[index] = r;
  return r;
}

export function pinDialog(pin, point = null) {
  const m = atlas.data;
  const entries = pin ? pin.entries.map((e) => e.name) : [];
  const name = el("input", { type: "text", value: pin ? pin.name : "", placeholder: "np. Lublin, Puszcza Sandomierska" });
  const body = el("textarea", { class: "card-notes", placeholder: "Co tu jest, kto tu mieszka, co się tu wydarzyło…" },
                  pin ? pin.body : "");
  const chips = el("div", { class: "entry-chips" });
  const renderChips = () => chips.replaceChildren(...entries.map((entry) => el("span", { class: "chip" }, entry,
    el("button", { class: "chip-x", title: "Odepnij", onclick: () => { entries.splice(entries.indexOf(entry), 1); renderChips(); } }, "×"))));
  renderChips();
  const context = { entryUrl: "/api/map/entry", key: m.key, names: atlas.list.names, categories: atlas.list.categories };
  const listId = "map-entry-names";
  const entryInput = el("input", { type: "text", list: listId, placeholder: "Przypnij hasło ze słownika: BN, miejsce, przedmiot…" });
  const addEntry = async () => {
    const value = entryInput.value.trim();
    entryInput.value = "";
    if (!value || entries.some((e) => e.toLowerCase() === value.toLowerCase())) return;
    const known = context.names.find((n) => n.name.toLowerCase() === value.toLowerCase());
    let entry = known ? known.name : value;
    if (!known) {
      const added = await newEntryDialog(context, value);   // nowa nazwa: od razu do słownika
      if (added === undefined) return;
      if (added) entry = added.name;
    }
    if (!entries.some((e) => e.toLowerCase() === entry.toLowerCase())) entries.push(entry);
    renderChips();
  };
  entryInput.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); addEntry(); } });
  entryInput.addEventListener("change", () => { if (context.names.some((n) => n.name === entryInput.value)) addEntry(); });
  // nazwa punktu ze słownika (np. miejsce) - od razu przypięta
  const error = el("div", { class: "error-text" });
  const save = async () => {
    const fields = { name: name.value, body: body.value, entries };
    if (!pin && !entries.length) {
      const same = context.names.find((n) => n.name.toLowerCase() === name.value.trim().toLowerCase());
      if (same) fields.entries = [same.name];
    }
    if (pin) {
      const r = await savePin(pin, fields);
      if (!r) return;
      dialog.close();
      selectPin(r.id);
    } else {
      let r;
      try { r = await api("/api/map/pin/add", { key: m.key, id: m.id, x: point[0], y: point[1], ...fields }); }
      catch (e) { error.textContent = e.message; return; }
      m.pins.push(r);
      m.pins.sort((a, b) => a.name.localeCompare(b.name, "pl"));
      dialog.close();
      selectPin(r.id);
    }
  };
  const remove = pin ? button("Usuń punkt", async () => {
    const answer = await ask(`Usunąć punkt „${pin.name}”?`, "Punkt zniknie z mapy. Przypięte hasła zostają w słowniku.",
                             [["no", "Anuluj"], ["yes", "Usuń", "destructive"]]);
    if (answer !== "yes") return;
    try { await api("/api/map/pin/delete", { key: m.key, id: m.id, pin: pin.id }); } catch (e) { return toast(e.message); }
    m.pins = m.pins.filter((p) => p.id !== pin.id);
    dialog.close();
    selectPin(null);
  }, "btn destructive") : null;
  const dialog = openDialog(pin ? "Punkt na mapie" : "Nowy punkt", [
    el("div", { class: "field" }, el("label", {}, "Nazwa"), name),
    el("div", { class: "field" }, el("label", {}, "Opis"), body),
    el("div", { class: "field" }, el("label", {}, "Hasła ze słownika"),
       el("div", { class: "hint" }, "BN-i, którzy tu są, przedmioty, frakcje… W trybie sesji pokażą opis, zdjęcie i kartę."),
       chips, entryInput, el("datalist", { id: listId }, context.names.map((n) => el("option", { value: n.name }, n.group)))),
    error,
  ], { footer: [remove, el("span", { class: "grow" }), button("Anuluj", () => dialog.close()),
                button(pin ? "Zapisz" : "Dodaj punkt", save, "btn suggested")].filter(Boolean) });
  name.focus();
}

// --- panel boczny: lista punktów albo wybrany punkt --------------------------------------------------------------

export function mapSide() {
  const m = atlas.data;
  const pin = m.pins.find((p) => p.id === atlas.selected);
  if (pin) {
    return el("aside", { class: "map-side" },
      button("← Wszystkie punkty", () => selectPin(null), "btn flat map-back"),
      el("div", { class: "map-side-head" }, el("h3", {}, pin.name),
         button("✎", () => pinDialog(pin), "btn flat icon", { title: "Edytuj punkt" }),
         button("◎", () => atlas.board.center(pin.x, pin.y), "btn flat icon", { title: "Pokaż na środku mapy" })),
      pin.html ? el("div", { class: "chronicle", html: pin.html }) : el("p", { class: "hint" }, "Bez opisu."),
      pin.entries.length ? el("div", { class: "sm-entries" }, ...pin.entries.map((e) => entryCard(m.key, e))) : null,
      partyIsAt(pin) ? el("div", { class: "map-party-info" }, "⚑ Drużyna jest tutaj") : null);
  }
  const filter = el("input", { type: "search", placeholder: "Szukaj punktu…", value: atlas.filter });
  const list = el("div", { class: "map-pin-list" });
  const fill = () => {
    const words = filter.value.trim().toLowerCase();
    const shown = m.pins.filter((p) => !words || p.name.toLowerCase().includes(words)
                                        || p.entries.some((e) => e.name.toLowerCase().includes(words)));
    list.replaceChildren(...shown.map((p) => el("button", { class: "map-pin-item", onclick: () => selectPin(p.id, true) },
      el("span", { class: "map-pin-item-name" }, p.name),
      p.entries.length ? el("span", { class: "hint" }, p.entries.map((e) => e.name).join(", ")) : null)),
      ...(shown.length ? [] : [el("p", { class: "hint" }, m.pins.length ? "Nic nie pasuje." : "Brak punktów - „+ Punkt” i kliknij na mapie.")]));
  };
  filter.addEventListener("input", () => { atlas.filter = filter.value; fill(); });
  fill();
  const near = nearestPin();
  return el("aside", { class: "map-side" },
    el("div", { class: "map-party-info" }, m.party ? (near ? `⚑ Drużyna: ${near}` : "⚑ Drużyna jest na mapie")
                                                   : "Drużyna nie jest zaznaczona - „⚑ Drużyna” i kliknij na mapie."),
    filter, list);
}

export function nearestPin() {
  const m = atlas.data;
  if (!m.party || !m.pins.length) return "";
  const pin = m.pins.reduce((best, p) => (dist(p) < dist(best) ? p : best));
  function dist(p) { return Math.hypot(p.x - m.party[0], p.y - m.party[1]); }
  return dist(pin) < 0.03 ? `w miejscu „${pin.name}”` : `najbliżej „${pin.name}”`;
}

export function partyIsAt(pin) {
  const m = atlas.data;
  return !!m.party && Math.hypot(pin.x - m.party[0], pin.y - m.party[1]) < 0.03;
}

// „Na mapie” ze strony hasła: przejście do zakładki Mapa z zaznaczonym punktem
export function showOnMap(mapId, pinId) {
  atlas.focus = { map: mapId, pin: pinId };
  atlas.mapId = mapId;
}
