// importy - generuje web/static_imports.py (nie poprawiaj ręcznie)
import { api, ask, button, el, openDialog, toast, unsavedTexts } from "./app.js";
import { flushPlan } from "./plan.js";
import { speakersEdited } from "./sesja.js";

// RPG Chronicles - kopie zapasowe danych kampanii (lokalne repozytorium git): lista, nowa kopia, przywracanie.

export function backupDate(iso) {
  return new Date(iso).toLocaleString("pl-PL", { weekday: "short", day: "numeric", month: "long", year: "numeric",
                                                 hour: "2-digit", minute: "2-digit" });
}

// Po starcie okna: nieudana kopia dzienna nie może przejść niezauważona (np. odłączony dysk)
export async function checkBackups() {
  const s = await api("/api/backups").catch(() => null);
  if (s && s.enabled && s.git && s.error) toast(`Kopia zapasowa kampanii nie udała się: ${s.error}`, "Pokaż", backupsDialog);
}

export async function backupsDialog() {
  let s;
  try { s = await api("/api/backups"); } catch (e) { return toast(e.message); }
  const warning = !s.git ? "Kopie zapasowe wymagają programu git - zainstaluj go i uruchom okno ponownie."
    : s.error ? `Ostatnia kopia nie udała się: ${s.error}`
    : !s.enabled ? "Codzienne kopie są wyłączone (Ustawienia → Kopie zapasowe kampanii)." : "";
  const rows = s.backups.map((b) => el("div", { class: "row" },
    el("div", { class: "label" }, backupDate(b.created), el("div", { class: "hint" }, `${b.label} · ${b.name.slice(0, 8)}`)),
    button("Przywróć…", () => { dialog.close(); restoreDialog(b); })));
  const create = button("Zrób kopię teraz", async () => {
    create.disabled = true;
    try {
      await flushPlan();
      const r = await api("/api/backups", {});
      toast(r.created ? "Kopia zapisana" : "Bez zmian od ostatniej kopii");
      dialog.close();
      backupsDialog();
    } catch (e) { toast(e.message); create.disabled = false; }
  }, "btn suggested");
  create.disabled = !s.git;
  const dialog = openDialog("Kopie zapasowe kampanii", [
    warning ? el("div", { class: "notice warn" }, warning) : null,
    el("p", { class: "hint" }, "Słownik, plany, karty, mapy, muzyka i zdjęcia wszystkich kampanii. Kopia robi się raz dziennie, "
       + `gdy coś się zmieniło, i zostaje na tym komputerze: ${s.folder}`),
    rows.length ? el("div", { class: "rows folder-list" }, rows) : el("p", {}, "Nie ma jeszcze żadnej kopii."),
  ].filter(Boolean), { footer: [create] });
}

export async function restoreDialog(backup) {
  let plan;
  try { await flushPlan(); plan = await api(`/api/backup?name=${encodeURIComponent(backup.name)}`); }
  catch (e) { return toast(e.message); }
  const options = [{ label: "Wszystkie kampanie", files: plan.all, key: null },
                   ...plan.campaigns.map((c) => ({ label: c.key, files: c.files, key: c.key }))];
  const select = el("select", { onchange: () => show() },
    options.map((o, i) => el("option", { value: i }, `${o.label} (${o.files.length ? `zmian: ${o.files.length}` : "bez zmian"})`)));
  const files = el("div", { class: "folder-list hint" });
  const run = button("Przywróć", async () => {
    const chosen = options[select.value];
    // przywrócenie kończy się wczytaniem okna od nowa - niezapisany tekst by przepadł
    if (unsavedTexts() || speakersEdited()) return toast("Najpierw zapisz otwarte zmiany w oknie.");
    run.disabled = true;
    try {
      const r = await api("/api/backup/restore", { name: backup.name, campaign: chosen.key });
      dialog.close();
      await ask("Przywrócono kopię", `Odtworzone elementy: ${r.files.length}. Stan sprzed przywrócenia jest na liście kopii jako `
                + "najnowszy. Okno wczyta się teraz od nowa.", [["ok", "Dobrze", "suggested"]]);
      location.reload();
    } catch (e) { toast(e.message); run.disabled = false; }
  }, "btn suggested");
  const show = () => {
    const chosen = options[select.value];
    files.replaceChildren(...chosen.files.map((f) => el("div", {}, f)));
    run.disabled = !chosen.files.length;
  };
  const dialog = openDialog(`Przywróć kopię: ${backupDate(backup.created)}`, [
    el("div", { class: "rows" }, el("div", { class: "row" }, el("div", { class: "label" }, "Co przywrócić"), select)),
    el("p", { class: "hint" }, "Poniższe pliki wrócą do wersji z kopii. To, co dodano później, zostaje. Obecny stan zapisze się "
       + "najpierw jako nowa kopia, więc przywrócenie można cofnąć. Przy następnej synchronizacji zmiany trafią na Drive."),
    files,
  ], { footer: [button("Wróć", () => { dialog.close(); backupsDialog(); }), run] });
  show();
}
