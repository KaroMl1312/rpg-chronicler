// RPG Chronicles - karty haseł (statystyki i notatki postaci, BN-ów, przeciwników) i szablon karty kampanii.

// Sekcja „Karta” na stronie hasła; dane wczytywane osobno, zapis sam po chwili bez pisania
function cardSection(key, name) {
  const box = el("div", { class: "card-box" }, el("div", { class: "hint" }, "Wczytywanie karty…"));
  loadCard(box, key, name);
  return box;
}

async function loadCard(box, key, name) {
  let data;
  try { data = await api(`/api/card?key=${encodeURIComponent(key)}&name=${encodeURIComponent(name)}`); }
  catch (e) { box.replaceChildren(el("div", { class: "error-text" }, e.message)); return; }
  if (!data.has_card) { box.closest(".group")?.remove(); return; }
  const status = el("span", { class: "hint" }, "Zmiany zapisują się same.");
  const inputs = data.fields.map((f) => {
    const input = el("input", { type: "text", value: f.value, "data-key": f.key, placeholder: "—" });
    input.addEventListener("input", save);
    return el("label", { class: `stat${f.life ? " life" : ""}`, title: f.label }, el("span", {}, f.key), input);
  });
  const notes = el("textarea", { class: "card-notes", placeholder: "Umiejętności, ataki, ekwipunek, zachowanie w walce…" }, data.notes);
  notes.addEventListener("input", save);
  function save() {
    status.textContent = "Niezapisane zmiany…";
    queueSave(`card:${key}:${name}`, async () => {
      const stats = Object.fromEntries(inputs.map((l) => { const i = l.querySelector("input"); return [i.dataset.key, i.value]; }));
      const r = await api("/api/card", { key, name, stats, notes: notes.value, version: data.version });
      if (r.conflict) {
        const answer = await ask("Karta zmieniła się na innym komputerze", "Zapisać Twoją wersję (zastąpi tamtą) czy wczytać tamtą?",
                                 [["theirs", "Wczytaj tamtą"], ["mine", "Zapisz moją", "suggested"]]);
        data.version = r.card.version;
        if (answer === "mine") save();
        else loadCard(box, key, name);
        return;
      }
      data.version = r.version;
      status.textContent = "Zapisano.";
    });
  }
  box.replaceChildren(el("div", { class: "stats-grid" }, inputs), notes, status);
}

// Szablon karty kampanii (Kampanie → Ogólne)
function cardTemplateGroup(key) {
  const body = el("div", {}, el("div", { class: "hint" }, "Wczytywanie…"));
  (async () => {
    let t;
    try { t = await api(`/api/card-template?key=${encodeURIComponent(key)}`); } catch (e) { return body.replaceChildren(el("div", { class: "error-text" }, e.message)); }
    const text = el("textarea", { class: "mono", rows: 8 }, t.text);
    const life = el("select", {}, el("option", { value: "" }, "(brak)"),
      t.fields.map((f) => el("option", { value: f.key, selected: f.key === t.life }, `${f.key} - ${f.label}`)));
    const refreshLife = () => {
      const keys = text.value.split("\n").map((l) => (l.includes(" - ") ? l.split(" - ")[0] : l.split("=")[0]).trim()).filter(Boolean);
      const current = life.value;
      life.replaceChildren(el("option", { value: "" }, "(brak)"), ...keys.map((k) => el("option", { value: k, selected: k === current }, k)));
    };
    text.addEventListener("input", refreshLife);
    const save = button("Zapisz szablon", async () => {
      try {
        const r = await api("/api/card-template", { key, text: text.value, life: life.value, version: t.custom ? t.version : null });
        Object.assign(t, r);
        toast("Zapisano szablon karty");
      } catch (e) { toast(e.message); }
    }, "btn suggested");
    body.replaceChildren(text, el("div", { class: "row" }, el("div", { class: "label" }, "Punkty życia",
      el("div", { class: "hint" }, "Pole, które okno walki zmniejsza przy obrażeniach")), life),
      el("div", { class: "actions" }, save));
  })();
  return groupBox("Szablon karty", "Pola statystyk na kartach postaci, BN-ów i przeciwników tej kampanii - jedno w linii: "
    + "„SKRÓT - Pełna nazwa”. Podpowiedź zależy od systemu; popraw nazwy pod swoje wydanie podręcznika.", body);
}

// Karta w trybie sesji: statystyki pod opisem, notatki po dotknięciu
function statsLine(entry) {
  if (!entry.stats || !entry.stats.length) return null;
  return el("div", { class: "stats-line" }, ...entry.stats.map((s) =>
    el("span", { class: `stat-pill${s.life ? " life" : ""}`, title: s.label }, el("b", {}, s.key), ` ${s.value}`)));
}
