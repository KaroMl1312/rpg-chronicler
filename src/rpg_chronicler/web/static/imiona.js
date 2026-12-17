// importy - generuje web/static_imports.py (nie poprawiaj ręcznie)
import { AI_OFF_TEXT, aiOn, api, button, el, openDialog, providerArgs, startTask, state, toast } from "./app.js";
import { campaignTask, removeButton, renderCampaigns } from "./kampanie.js";
import { newEntryDialog } from "./plan.js";

// RPG Chronicles - imiona na poczekaniu: pula nazw postaci i miejsc (Kampanie → Przed sesją) i wybór w trybie sesji.

// --- Kampanie → Przed sesją ----------------------------------------------------------------------------------------

export function namePoolStatus(pool) {
  if (pool.error) return pool.error;
  if (!pool.count) return aiOn() ? "Pula jest pusta - AI przygotuje nazwy w stylu kampanii, a w trakcie gry weźmiesz je jednym dotknięciem."
                                 : `Pula jest pusta. ${AI_OFF_TEXT}`;
  return "W puli: " + pool.categories.filter((c) => c.names.length).map((c) => `${c.label.toLowerCase()} ${c.names.length}`).join(" · ");
}

export function namePoolButton(c) {
  return campaignTask(c.names.count ? "Dobierz więcej" : "Przygotuj", `Imiona na poczekaniu ${c.key}`, ["names", c.key],
                      c.names.count ? "btn flat" : "btn suggested", "AI wymyśli po 10 nazw w każdej kategorii, w stylu kampanii");
}

// Lista puli z usuwaniem pojedynczych nazw (nie pasuje do świata, już niepotrzebna)
export function namePoolList(c) {
  if (!c.names.count) return null;
  return el("div", { class: "name-pool" }, c.names.categories.filter((cat) => cat.names.length).map((cat) =>
    el("div", { class: "name-group" }, el("b", {}, cat.label),
      el("ul", {}, cat.names.map((n) => el("li", {}, el("span", {}, el("b", {}, n.name), n.note ? el("span", { class: "hint" }, ` - ${n.note}`) : null),
        removeButton("Usuń z puli", async () => {
          try { await api("/api/names/take", { key: c.key, category: cat.key, name: n.name }); renderCampaigns(); }
          catch (e) { toast(e.message); }
        })))))));
}

// --- tryb sesji: „🎲 Imię” w panelu notatek -------------------------------------------------------------------------

// Wstawia „Nazwa (opis)” do notatek z sesji w miejscu kursora; nazwa znika z puli. „📖” dodatkowo dodaje ją do słownika.
export async function nameDialog(plan, area) {
  let pool;
  try { pool = await api(`/api/names?key=${encodeURIComponent(plan.campaign)}`); } catch (e) { return toast(e.message); }
  const cats = (pool.categories || []).filter((c) => c.names.length);
  if (!cats.length) {
    const dialog = openDialog("Imię na poczekaniu", el("div", { class: "hint" }, pool.error
      || "Pula imion tej kampanii jest pusta. Najlepiej przygotować ją przed sesją: Kampanie → Przed sesją → Imiona na poczekaniu."),
      { footer: [button("Zamknij", () => dialog.close()),
                 aiOn() && button("Przygotuj teraz (AI)", () => { dialog.close(); startTask(`Imiona na poczekaniu ${plan.campaign}`,
                   ["names", plan.campaign, ...providerArgs()]); }, "btn suggested", { disabled: state.running })] });
    return;
  }
  let shown = cats[0];
  let picked = null;
  const list = el("div", { class: "name-list" });
  const tabs = el("div", { class: "switcher" });
  const use = async (n, glossary) => {
    let taken;
    try { taken = await api("/api/names/take", { key: plan.campaign, category: shown.key, name: n.name }); }
    catch (e) { return toast(e.message); }
    dialog.close();
    insertIntoNotes(area, taken.note ? `${taken.name} (${taken.note})` : taken.name);
    if (glossary) await newEntryDialog(plan, taken.name, { category: shown.glossary, description: taken.note, noPin: true });
  };
  const render = () => {
    tabs.replaceChildren(...cats.map((c) => el("button", { class: c === shown ? "active" : "",
      onclick: () => { shown = c; picked = null; render(); } }, `${c.label} (${c.names.length})`)));
    list.replaceChildren(...shown.names.map((n) => el("div", { class: `name-row${n === picked ? " picked" : ""}` },
      el("button", { class: "name-use", title: "Wstaw do notatek", onclick: () => use(n, false) },
         el("b", {}, n.name), n.note ? el("span", { class: "hint" }, n.note) : null),
      el("button", { class: "btn flat icon", title: "Wstaw do notatek i dodaj do słownika kampanii", onclick: () => use(n, true) }, "📖"))));
    list.querySelector(".picked")?.scrollIntoView({ block: "center" });
  };
  const roll = button("🎲 Losuj", () => {
    const rest = shown.names.filter((n) => n !== picked);
    picked = rest[Math.floor(Math.random() * rest.length)] || picked;
    render();
  }, "btn", { title: "Zaznacz losową nazwę z tej kategorii" });
  const dialog = openDialog("Imię na poczekaniu", [
    el("div", { class: "hint" }, "Dotknij nazwy - trafi do notatek z sesji i zniknie z puli. 📖 dodaje ją też do słownika kampanii."),
    tabs, list], { cls: "name-dialog", footer: [roll, button("Zamknij", () => dialog.close())] });
  render();
}

export function insertIntoNotes(area, text) {
  const at = area.selectionStart, before = area.value.slice(0, at);
  const glue = before && before.trimEnd() === before ? " " : "";
  area.setRangeText(glue + text, at, area.selectionEnd, "end");
  area.dispatchEvent(new Event("input"));   // autozapis notatek
  toast(`Wstawiono do notatek: ${text}`);
}
