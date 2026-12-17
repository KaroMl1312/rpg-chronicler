// importy - generuje web/static_imports.py (nie poprawiaj ręcznie)
import { api, button, el, openDialog, toast } from "./app.js";
import { removeButton, renderCampaigns } from "./kampanie.js";

// RPG Chronicles - Kampanie → Głosy: profile głosów, z których okno podpowiada mówców nowych sesji.
// Profil = nazwa z mapowania mówców nazwanych sesji, które mają policzone odciski głosu. Zmiana nazwy i pominięcie
// trafiają do kampanie/<K>/glosy.toml - pliki sesji zostają bez zmian.

export const voices = { request: 0 };   // numer ostatniego wczytywania - spóźniona odpowiedź nie nadpisuje nowszej

export function voicesGroup(key) {
  const box = el("div", { class: "group" },
    el("div", { class: "section-head" }, el("h3", {}, "Głosy do podpowiedzi")),
    el("div", { class: "desc" }, "Przy nowej sesji okno porównuje głosy mówców z tymi profilami i podpowiada imiona. Profil "
      + "powstaje z nazwanych mówców wcześniejszych sesji, więc pojawia się tu każde wpisane imię - także imię gracza "
      + "zamiast postaci czy literówka. Zmień nazwę, żeby połączyć profil z właściwą postacią (głosy się sumują), "
      + "albo przestań go podpowiadać."));
  const list = el("div", { class: "rows" }, el("div", { class: "hint" }, "Wczytywanie…"));
  box.append(list);
  const request = ++voices.request;
  api(`/api/voices?key=${encodeURIComponent(key)}`).then((data) => {
    if (request !== voices.request) return;
    list.replaceChildren(...voiceRows(key, data));
  }).catch((e) => list.replaceChildren(el("div", { class: "hint" }, e.message)));
  return box;
}

export function voiceRows(key, data) {
  if (!data.profiles.length) {
    return [el("div", { class: "hint" }, "Brak profili głosów. Powstają, gdy sesja ma nazwanych mówców i policzone odciski "
      + "głosu (po transkrypcji albo przyciskiem w zakładce Mówcy).")];
  }
  const shown = data.profiles.filter((p) => !p.hidden);
  const hidden = data.profiles.filter((p) => p.hidden);
  const rows = shown.map((p) => voiceRow(key, data, p));
  if (hidden.length) {
    rows.push(el("div", { class: "field spaced" }, el("label", {}, "Niepodpowiadane")),
              ...hidden.map((p) => voiceRow(key, data, p)));
  }
  return rows;
}

export function voiceRow(key, data, p) {
  const sessions = p.sessions.length === 1 ? "1 sesja" : `${p.sessions.length} ${p.sessions.length < 5 ? "sesje" : "sesji"}`;
  const minutes = Math.max(1, Math.round(p.seconds / 60));
  const sub = [sessions, `${minutes} min mowy`, p.sources.length ? `z nazw: ${p.sources.join(", ")}` : "",
               p.character ? "" : "nie ma takiej postaci gracza"].filter(Boolean).join(" · ");
  const act = async (action, extra = {}) => {
    try {
      await api("/api/voices", { key, action, name: p.name, ...extra });
      renderCampaigns();
    } catch (e) { toast(e.message); }
  };
  const actions = p.hidden ? [button("Przywróć", () => act("show"), "btn flat")] : [
    p.sources.length ? button("Rozdziel", () => act("restore"), "btn flat", { title: "Cofnij zmiany nazw - wróć do nazw z sesji" }) : null,
    button("Zmień nazwę…", () => renameDialog(data, p, (newName) => act("rename", { new_name: newName })), "btn flat"),
    removeButton("Nie podpowiadaj tego głosu", () => act("hide")),
  ];
  return el("div", { class: "row voice" + (p.hidden ? " muted" : "") },
    el("div", { class: "names grow", title: `Sesje: ${p.sessions.join(", ")}` },
      el("div", { class: "name" }, p.name), el("div", { class: "hint" }, sub)),
    ...actions.filter(Boolean));
}

export function renameDialog(data, p, save) {
  const input = el("input", { type: "text", list: "voice-names", value: p.name });
  const run = () => {
    const value = input.value.trim();
    if (!value || value === p.name) return dialog.close();
    dialog.close();
    save(value);
  };
  input.addEventListener("keydown", (e) => { if (e.key === "Enter") run(); });
  const dialog = openDialog(`Głos „${p.name}”`, [
    el("div", { class: "hint" }, "Nowa nazwa profilu - zwykle postać gracza. Gdy taki profil już jest, głosy się połączą."),
    input,
    el("datalist", { id: "voice-names" }, data.names.filter((n) => n !== p.name).map((n) => el("option", { value: n })))],
    { footer: [button("Anuluj", () => dialog.close()), button("Zmień", run, "btn suggested")] });
  input.focus();
  input.select();
}
