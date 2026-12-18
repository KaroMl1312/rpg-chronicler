// importy - generuje web/static_imports.py (nie poprawiaj ręcznie)
import { api, button, el, openDialog, popover, showSettings, toast } from "./app.js";
import { groupBox } from "./kampanie.js";
import { flushPlan, iconButtonText, queueSave } from "./plan.js";
import { current } from "./walka.js";

// RPG Chronicles - zakładki PDF: strony podręcznika albo przygody przy scenach planu i w kampanii (Kampanie → Dokumenty),
// otwierane w Okularze na właściwej stronie. PDF-y zostają w folderze PDF-ów kampanii (ustawienie lokalne, wybierane
// w Kampanie → Dokumenty; bez niego ogólny pdf.folder) - program ich nie kopiuje. `key` = kampania (jej folder).

// --- otwieranie ---

export async function openBookmark(b, key) {
  if (!(b.file || "").trim()) return toast("Najpierw wybierz plik PDF.");
  try {
    const r = await api("/api/pdf/open", { file: b.file, page: b.page || 1, key });
    if (!r.page) toast("Otwarto PDF bez przejścia na stronę - zainstaluj Okular, żeby otwierał się od razu na stronie.");
  } catch (e) { toast(e.message); }
}

export function bookmarkText(b) {
  const name = (b.label || "").trim() || (b.file || "").split("/").pop().replace(/\.pdf$/i, "");
  return `${name}, s. ${b.page || 1}`;
}

// Przyciski zakładek w trybie sesji (duże cele pod dotyk)
export function pdfChips(bookmarks, key) {
  return bookmarks.map((b) => el("button", {
    class: `btn pdf-chip${b.missing ? " missing" : ""}`, onclick: () => openBookmark(b, key),
    title: b.missing ? `Nie ma pliku ${b.file} na tym komputerze` : `Otwórz ${b.file} na stronie ${b.page}` }, `📖 ${bookmarkText(b)}`));
}

// Menu „📖 PDF” na pasku trybu sesji: zakładki bieżącej sceny, potem kampanii
export function pdfMenu(e, key, sceneBookmarks, campaignBookmarks) {
  e.stopPropagation();   // kliknięcie zamknęłoby menu od razu
  const item = (b) => ({ label: `${b.missing ? "⚠ " : ""}${bookmarkText(b)}`, onclick: () => openBookmark(b, key) });
  popover(e.currentTarget, [
    sceneBookmarks.length ? { section: "Ta scena" } : null, ...sceneBookmarks.map(item),
    campaignBookmarks.length ? { section: "Kampania" } : null, ...campaignBookmarks.map(item)]);
}

// --- szukanie PDF-a w folderze kampanii ---

export function pdfSearchDialog(onPick, query = "", key = "") {
  const phrase = el("input", { type: "text", value: query, placeholder: "np. podręcznik bestiariusz przygoda" });
  const results = el("div", { class: "ms-results" });
  const search = async () => {
    results.replaceChildren(el("div", { class: "hint" }, "Szukanie…"));
    let r;
    try { r = await api(`/api/pdf/files?q=${encodeURIComponent(phrase.value.trim())}&key=${encodeURIComponent(key)}`); }
    catch (e) { return results.replaceChildren(el("div", { class: "error-text" }, e.message)); }
    results.replaceChildren(...(r.files.length ? r.files.map((f) => el("div", { class: "ms-row" },
      el("span", { class: "ms-file", title: f }, f),
      button("Wybierz", () => { dialog.close(); onPick(f); }, "btn")))
      : [el("div", { class: "hint" }, `Nic nie znaleziono w ${r.folder}.`)]));
  };
  phrase.addEventListener("keydown", (e) => { if (e.key === "Enter") search(); });
  const dialog = openDialog("Wybierz PDF", [
    el("div", { class: "pl-row" }, phrase, button("Szukaj", search, "btn suggested")),
    results,
    el("div", { class: "pl-row" }, el("span", { class: "hint grow" }, "Szukane w folderze PDF-ów kampanii (podfoldery też)."),
       key ? button("📁 Folder kampanii…", () => chooseCampaignFolder(key, search), "btn flat")
           : button("⚙ Folder PDF-ów…", () => { dialog.close(); showSettings({ focus: "pdf.folder" }); }, "btn flat"))],
    { footer: [button("Anuluj", () => dialog.close(), "btn")] });
  search();
  phrase.focus();
}

// --- edytor listy zakładek (scena planu, kampania) ---

// `list` - tablica {label, file, page} zmieniana w miejscu; `save()` po każdej zmianie
export function pdfBookmarksEditor(list, save, key, searchQuery = () => "") {
  const rows = el("div", { class: "pdf-rows" });
  const blank = () => ({ label: "", file: "", page: 1 });
  const render = () => {
    if (!list.length) list.push(blank());   // zawsze jedno pole (zakładka bez pliku nie trafia do pliku)
    rows.replaceChildren(...list.map((b, i) => {
      const file = el("input", { type: "text", class: "pdf-file", value: b.file, placeholder: "Plik PDF (🔍 wybierz z folderu)",
                                 title: b.missing ? "Nie ma tego pliku na tym komputerze" : "",
                                 oninput: (e) => { b.file = e.target.value; save(); } });
      if (b.missing) file.classList.add("missing");
      return el("div", { class: "pdf-row" },
        el("input", { type: "text", class: "pdf-label", value: b.label, placeholder: "opis, np. Zasady walki",
                      oninput: (e) => { b.label = e.target.value; save(); } }),
        file,
        iconButtonText("🔍", "Wybierz PDF z folderu", () => pdfSearchDialog((f) => {
          b.file = f;
          b.missing = false;
          render();
          save();
        }, searchQuery(), key)),
        el("label", { class: "pdf-page" }, "s. ", el("input", { type: "number", min: 1, value: b.page || 1,
          oninput: (e) => { b.page = Math.max(1, parseInt(e.target.value, 10) || 1); save(); } })),
        iconButtonText("▶", "Otwórz na tej stronie (sprawdź, czy to ta strona)", () => openBookmark(b, key)),
        i > 0 || b.file ? iconButtonText("✕", "Usuń zakładkę", () => { list.splice(i, 1); render(); save(); }) : null);
    }));
  };
  render();
  const more = iconButtonText("+", "Kolejna zakładka PDF", () => {
    list.push(blank());
    render();
    rows.lastElementChild.querySelector("input").focus();
  });
  return { rows, more };
}

// Zakładki sceny w edytorze planu
export function scenePdfEditor(scene, save, key) {
  scene.pdfs = scene.pdfs || [];
  const { rows, more } = pdfBookmarksEditor(scene.pdfs, save, key, () => scene.title || "");
  return el("div", { class: "scene-pdf-box" },
    el("div", { class: "scene-music-head" }, el("span", {}, "📖 PDF-y sceny"), more,
       el("span", { class: "hint" }, "strona podręcznika albo przygody - w trybie sesji otwiera ją w Okularze")),
    rows);
}

// --- zakładki kampanii (Kampanie → Dokumenty) ---

export function pdfGroup(key) {
  const box = el("div", {}, el("div", { class: "hint" }, "Wczytywanie…"));
  loadCampaignPdfs(box, key);
  return groupBox("Podręczniki i przygody (PDF)", "Zakładki do stron, które przydają się na każdej sesji: zasady, tabele, bestiariusz. "
    + "W trybie sesji są pod przyciskiem „📖 PDF”, a zakładki konkretnej sceny dodaje się w planie sesji. "
    + "PDF-y zostają w folderze kampanii na tym komputerze - program ich nie kopiuje.", box);
}

export async function loadCampaignPdfs(box, key) {
  await flushPlan();   // niezapisane zmiany zakładek, zanim wczytamy plik od nowa
  let data;
  try { data = await api(`/api/pdf/campaign?key=${encodeURIComponent(key)}`); }
  catch (e) { return box.replaceChildren(el("div", { class: "error-text" }, e.message)); }
  const save = () => queueSave(`pdf:${key}`, async () => {
    const r = await api("/api/pdf/campaign", { key, version: data.version, bookmarks: data.bookmarks.filter((b) => b.file.trim()) });
    if (r.conflict) {
      toast("Zakładki PDF zmieniły się na innym komputerze - wczytano nową wersję.");
      return loadCampaignPdfs(box, key);
    }
    data.version = r.version;
  });
  const { rows, more } = pdfBookmarksEditor(data.bookmarks, save, key);
  const reload = () => loadCampaignPdfs(box, key);
  box.replaceChildren(
    el("div", { class: "row pdf-folder" },
       el("div", { class: "label" }, "Folder PDF-ów kampanii",
          el("div", { class: "hint", title: data.folder }, data.own_folder || `${data.default_folder} (ogólny z ustawień)`)),
       button("📁 Wybierz folder…", () => chooseCampaignFolder(key, reload), "btn"),
       data.own_folder ? button("Ogólny", async () => {
         try { await api("/api/pdf/folder", { key, path: "" }); reload(); } catch (e) { toast(e.message); }
       }, "btn flat", { title: `Wróć do ogólnego folderu z ustawień (${data.default_folder})` }) : null),
    el("div", { class: "hint" }, "Folder pamięta ten komputer - na drugim wybierz go osobno. Zakładki zapisują ścieżki "
       + "względem tego folderu, więc przy takim samym układzie podfolderów działają na obu."),
    rows, el("div", { class: "pl-row" }, button("+ Dodaj zakładkę", () => more.click(), "btn flat")));
}

// --- wybór folderu PDF-ów kampanii (przeglądanie folderów na dysku przez serwer) ---

export async function chooseCampaignFolder(key, onChosen) {
  let start;
  try { start = (await api(`/api/pdf/campaign?key=${encodeURIComponent(key)}`)).folder; } catch (e) { return toast(e.message); }
  folderDialog(`Folder PDF-ów kampanii ${key}`, start, async (path) => {
    try { await api("/api/pdf/folder", { key, path }); } catch (e) { toast(e.message); return false; }
    toast(`Folder PDF-ów kampanii ${key}: ${path}`);
    if (onChosen) onChosen();
    return true;
  });
}

// `onPick(path)` zwraca true, gdy folder przyjęto (okienko się zamyka)
export function folderDialog(title, start, onPick) {
  let current = null;
  const path = el("input", { type: "text", class: "grow" });
  const list = el("div", { class: "ms-results folder-list" });
  const count = el("span", { class: "hint grow" });
  const go = async (target) => {
    let r;
    try { r = await api(`/api/pdf/dirs?path=${encodeURIComponent(target)}`); }
    catch (e) { return toast(e.message); }
    current = r;
    path.value = r.path;
    count.textContent = r.pdfs ? `PDF-y w tym folderze: ${r.pdfs}` : "Brak PDF-ów bezpośrednio w tym folderze (przy szukaniu liczą się też podfoldery).";
    list.replaceChildren(
      r.parent ? el("button", { class: "folder-item", onclick: () => go(r.parent) }, "⬆ ..") : null,
      ...r.dirs.map((d) => el("button", { class: "folder-item", onclick: () => go(`${r.path}/${d}`) }, `📁 ${d}`)),
      r.dirs.length ? null : el("div", { class: "hint" }, "Brak podfolderów."));
  };
  path.addEventListener("keydown", (e) => { if (e.key === "Enter") go(path.value.trim()); });
  const dialog = openDialog(title, [el("div", { class: "pl-row" }, path, button("Przejdź", () => go(path.value.trim()), "btn")), list, count],
    { footer: [button("Anuluj", () => dialog.close(), "btn"),
               button("Wybierz ten folder", async () => { if (current && await onPick(current.path)) dialog.close(); }, "btn suggested")] });
  go(start);
}
