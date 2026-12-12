// importy - generuje web/static_imports.py (nie poprawiaj ręcznie)
import { $, api, ask, button, el, popover, refresh, tagInput, toast } from "./app.js";
import { groupBox } from "./kampanie.js";
import { flushPlan, iconButtonText, queueSave } from "./plan.js";
import { current } from "./walka.js";

// RPG Chronicles - karty haseł (statystyki, sekcje i opis postaci, BN-ów, przeciwników) i szablony kart kampanii.

// Sekcja „Karta” na stronie hasła; dane wczytywane osobno, zapis sam po chwili bez pisania
export function cardSection(key, name) {
  const box = el("div", { class: "card-box" }, el("div", { class: "hint" }, "Wczytywanie karty…"));
  loadCard(box, key, name);
  return box;
}

export async function loadCard(box, key, name, data = null) {
  if (!data) {
    try { data = await api(`/api/card?key=${encodeURIComponent(key)}&name=${encodeURIComponent(name)}`); }
    catch (e) { box.replaceChildren(el("div", { class: "error-text" }, e.message)); return; }
  }
  if (!data.has_card) { box.closest(".group")?.remove(); return; }
  const status = el("span", { class: "hint" }, "Zmiany zapisują się same.");
  const model = { skills: data.skills.map((s) => ({ ...s })), abilities: [...data.abilities],
                  weapons: data.weapons.map((w) => ({ ...w })), attacks: (data.attacks || []).map((a) => ({ ...a })),
                  kind: data.kind || "" };
  const inputs = data.fields.map((f) => {
    const input = el("input", { type: "text", value: f.value, "data-key": f.key, placeholder: "—" });
    const label = el("label", { class: `stat${f.life ? " life" : ""}${f.mod ? " mod" : ""}`,
                                title: f.mod ? `${f.label} - doliczany do obrażeń broni` : f.label }, el("span", {}, f.key), input);
    const widen = () => label.classList.toggle("wide", input.value.length > 7);   // np. „Zbroja płytowa (6)”
    input.addEventListener("input", () => { widen(); save(); if (f.mod) renderWeapons(); });
    widen();
    return label;
  });
  const modValue = () => { const i = inputs.find((l) => l.classList.contains("mod")); return i ? i.querySelector("input").value : ""; };
  const sections = data.sections || [];
  const notes = el("textarea", { class: "card-notes", placeholder: sections.length ? "Opis: kim jest, czego chce, jak się zachowuje…"
                                                                             : "Umiejętności, ataki, ekwipunek, zachowanie w walce…" }, data.notes);
  notes.addEventListener("input", save);
  const equipment = el("textarea", { class: "card-notes short", placeholder: "np. futrzane posłanie, dwie racje żywności, 7 srebrników" }, data.equipment);
  const other = el("textarea", { class: "card-notes short", placeholder: "Wszystko inne: przedmioty fabularne, uwagi dla MG…" }, data.other);
  equipment.addEventListener("input", save);
  other.addEventListener("input", save);

  // Umiejętności: nazwa + wartość, „+” dodaje wiersz
  const skillRows = el("div", { class: "card-rows" });
  const renderSkills = () => skillRows.replaceChildren(...model.skills.map((s, i) => el("div", { class: "card-row" },
    el("input", { type: "text", value: s.name, placeholder: "umiejętność", class: "grow", oninput: (e) => { s.name = e.target.value; save(); } }),
    el("input", { type: "text", value: s.value, placeholder: "wartość", class: "card-num", oninput: (e) => { s.value = e.target.value; save(); } }),
    iconButtonText("✕", "Usuń", () => { model.skills.splice(i, 1); renderSkills(); save(); }))),
    button("+ Umiejętność", () => { model.skills.push({ name: "", value: "" }); renderSkills(); skillRows.querySelector(".card-row:last-of-type input")?.focus(); }, "btn flat"));
  // Broń: nazwa, umiejętność, obrażenia (+ podgląd z modyfikatorem obrażeń)
  const weaponRows = el("div", { class: "card-rows" });
  const renderWeapons = () => weaponRows.replaceChildren(...model.weapons.map((w, i) => {
    const total = el("span", { class: "hint card-total", title: "Obrażenia z doliczonym modyfikatorem" }, damageWithMod(w.damage, modValue()));
    return el("div", { class: "card-row" },
      el("input", { type: "text", value: w.name, placeholder: "broń", class: "grow", oninput: (e) => { w.name = e.target.value; save(); } }),
      el("input", { type: "text", value: w.skill, placeholder: "umiejętność", class: "card-num", oninput: (e) => { w.skill = e.target.value; save(); } }),
      el("input", { type: "text", value: w.damage, placeholder: "obrażenia", class: "card-num", oninput: (e) => {
        w.damage = e.target.value; total.textContent = damageWithMod(w.damage, modValue()); save(); } }),
      total,
      iconButtonText("✕", "Usuń", () => { model.weapons.splice(i, 1); renderWeapons(); save(); }));
  }), button("+ Broń", () => { model.weapons.push({ name: "", skill: "", damage: "" }); renderWeapons(); weaponRows.querySelector(".card-row:last-of-type input")?.focus(); }, "btn flat"));
  // Tabela ataków (potwory): numer = wynik rzutu kością, nazwa i opis (może zawierać podtabelę, np. rzut k4)
  const attackRows = el("div", { class: "card-rows" });
  const renderAttacks = () => attackRows.replaceChildren(
    model.attacks.length ? el("div", { class: "hint" }, `Rzut k${model.attacks.length} - w oknie walki „🎲 Atak” losuje z tej tabeli.`) : null,
    ...model.attacks.map((a, i) => el("div", { class: "card-attack" },
      el("div", { class: "card-row" }, el("b", { class: "card-attack-n" }, i + 1),
        el("input", { type: "text", value: a.name, placeholder: "nazwa ataku", class: "grow", oninput: (e) => { a.name = e.target.value; save(); } }),
        iconButtonText("↑", "Wyżej", () => { if (i) { model.attacks.splice(i - 1, 0, model.attacks.splice(i, 1)[0]); renderAttacks(); save(); } }, i === 0),
        iconButtonText("✕", "Usuń atak", () => { model.attacks.splice(i, 1); renderAttacks(); save(); })),
      el("textarea", { class: "card-notes short", placeholder: "Opis: co się dzieje, obrażenia, ewentualny dodatkowy rzut…",
                       oninput: (e) => { a.description = e.target.value; save(); } }, a.description))),
    button("+ Atak", () => { model.attacks.push({ name: "", description: "" }); renderAttacks(); attackRows.querySelector(".card-attack:last-of-type input")?.focus(); }, "btn flat"));
  renderSkills();
  renderWeapons();
  renderAttacks();
  const abilities = tagInput(model.abilities, save, "zdolność i Enter (np. Sprawność bojowa)", { words: false });

  function collect() {
    return { stats: Object.fromEntries(inputs.map((l) => { const i = l.querySelector("input"); return [i.dataset.key, i.value]; })),
             notes: notes.value, skills: model.skills, abilities: model.abilities, weapons: model.weapons,
             equipment: equipment.value, other: other.value, attacks: model.attacks, kind: model.kind };
  }
  function save() {
    status.textContent = "Niezapisane zmiany…";
    queueSave(`card:${key}:${name}`, async () => {
      const r = await api("/api/card", { key, name, ...collect(), version: data.version });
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

  // „Kopiuj z karty…” - np. druga osoba z tej samej grupy przeciwników ma te same statystyki
  const copy = data.others && data.others.length ? button("Kopiuj z karty…", (e) => {
    e.stopPropagation();
    popover(e.currentTarget, data.others.map((source) => ({ label: source, onclick: async () => {
      const answer = await ask(`Skopiować kartę „${source}”?`, `Statystyki, opis i sekcje karty „${name}” zostaną zastąpione kopią - potem popraw różnice.`,
                               [["no", "Anuluj"], ["yes", "Kopiuj", "suggested"]]);
      if (answer !== "yes") return;
      let src;
      try { src = await api(`/api/card/copy?key=${encodeURIComponent(key)}&name=${encodeURIComponent(name)}&source=${encodeURIComponent(source)}`); }
      catch (err) { return toast(err.message); }
      const values = Object.fromEntries(src.fields.map((f) => [f.key, f.value]));
      const known = new Set(data.fields.map((f) => f.key));
      const fields = [...data.fields.map((f) => ({ ...f, value: values[f.key] || "" })),
                      ...src.fields.filter((f) => !known.has(f.key) && f.value)];
      const copied = { ...data, ...src, fields, sections: [...new Set([...data.sections,
        ...[["umiejetnosci", src.skills.length], ["zdolnosci", src.abilities.length], ["bron", src.weapons.length],
            ["ataki", src.attacks.length], ["wyposazenie", src.equipment.trim()], ["inne", src.other.trim()]]
          .filter(([, filled]) => filled).map(([k]) => k)])] };
      await loadCard(box, key, name, copied);
      box.saveNow();
      toast(`Skopiowano kartę „${source}”.`);
    } })));
  }, "btn flat", { title: "Wczytaj statystyki i sekcje z innej karty" }) : null;

  const labels = data.section_labels || {};
  const part = (title, ...nodes) => el("div", { class: "card-part" }, el("div", { class: "card-part-title" }, title), ...nodes);
  const parts = sections.map((s) => s === "umiejetnosci" ? part(labels[s], skillRows)
    : s === "zdolnosci" ? part(labels[s], abilities)
    : s === "bron" ? part(labels[s], weaponRows)
    : s === "ataki" ? part(labels[s], attackRows)
    : s === "wyposazenie" ? part(labels[s], equipment)
    : s === "inne" ? part(labels[s], other) : null);
  // Rodzaj karty: zwykły BN / przeciwnik albo potwór (inny szablon: tabela ataków, rozmiar, tury) - zmiana od razu
  // zapisuje kartę i przerysowuje ją z polami nowego szablonu
  const kindSwitch = data.can_be_monster ? el("label", { class: "card-kind" }, "Rodzaj karty ",
    el("select", { onchange: async (e) => {
      model.kind = e.target.value;
      await flushPlan();
      try {
        const r = await api("/api/card", { key, name, ...collect(), version: data.version });
        if (r.conflict) { toast("Karta zmieniła się na innym komputerze - wczytano nową wersję."); return loadCard(box, key, name); }
      } catch (err) { return toast(err.message); }
      loadCard(box, key, name);
    } }, el("option", { value: "", selected: !model.kind }, "BN / przeciwnik"),
         el("option", { value: "potwor", selected: model.kind === "potwor" }, "Potwór"))) : null;
  box.saveNow = save;
  box.replaceChildren(...[
    kindSwitch,
    sections.length ? part("Opis", notes) : null,
    el("div", { class: "stats-grid" }, inputs),
    ...parts,
    sections.length ? null : notes,
    el("div", { class: "card-foot" }, status, copy),
  ].filter(Boolean));
}

// Obrażenia z doliczonym modyfikatorem (jak cards.damage_with_mod): „2k8” + „+k4” → „2k8+k4”
export function damageWithMod(damage, mod) {
  damage = (damage || "").trim(); mod = (mod || "").trim();
  if (!damage || !mod || ["—", "-", "–", "0", "+0"].includes(mod)) return damage;
  return damage + ("+-−".includes(mod[0]) ? mod : `+${mod}`);
}

// Szablony kart kampanii (Kampanie → Ogólne): główny i osobny dla BN-ów i przeciwników
export function cardTemplateGroup(key) {
  return el("div", {}, cardTemplateEditor(key, ""), cardTemplateEditor(key, "bn"), cardTemplateEditor(key, "potwor"));
}

export function cardTemplateEditor(key, kind) {
  const body = el("div", {}, el("div", { class: "hint" }, "Wczytywanie…"));
  const load = async () => {
    let t;
    try { t = await api(`/api/card-template?key=${encodeURIComponent(key)}&kind=${kind}`); }
    catch (e) { return body.replaceChildren(el("div", { class: "error-text" }, e.message)); }
    if (kind && !t.custom) {
      return body.replaceChildren(el("div", { class: "actions start" },
        button("Załóż osobny szablon", () => render(t, true), "btn")));
    }
    render(t, false);
  };
  const render = (t, fresh) => {
    const text = el("textarea", { class: "mono", rows: 7 }, t.text);
    const keysOf = () => text.value.split("\n").map((l) => (l.includes(" - ") ? l.split(" - ")[0] : l.split("=")[0]).trim()).filter(Boolean);
    const life = el("select");
    const mod = el("select");
    const size = el("select");     // potwory: pole rozmiaru → kratki znacznika, pole liczby tur w rundzie
    const turns = el("select");
    const sizes = el("textarea", { class: "mono", rows: 3, placeholder: "wartość pola = kratki, np.\nMały = 1\nWielki = 2" }, t.sizes_text || "");
    const combatBox = el("div", { class: "check-list" });
    const chosen = new Set(t.combat || []);
    const refresh = () => {
      const keys = keysOf();
      for (const [select, current] of [[life, life.value || t.life], [mod, mod.value || t.mod], [size, size.value || t.size],
                                       [turns, turns.value || t.turns]]) {
        select.replaceChildren(el("option", { value: "" }, "(brak)"), ...keys.map((k) => el("option", { value: k, selected: k === current }, k)));
      }
      combatBox.replaceChildren(...keys.map((k) => el("label", { class: "check" },
        el("input", { type: "checkbox", checked: chosen.has(k), onchange: (e) => { if (e.target.checked) chosen.add(k); else chosen.delete(k); } }), ` ${k}`)));
    };
    text.addEventListener("input", refresh);
    refresh();
    const sectionBox = el("div", { class: "check-list" }, ...Object.entries(t.section_labels).map(([k, label]) => el("label", { class: "check" },
      el("input", { type: "checkbox", value: k, checked: (t.sections || []).includes(k) }), ` ${label}`)));
    const save = button("Zapisz szablon", async () => {
      try {
        const r = await api("/api/card-template", { key, kind, text: text.value, life: life.value, mod: mod.value,
          combat: [...chosen].filter((k) => keysOf().includes(k)),
          sections: [...sectionBox.querySelectorAll("input:checked")].map((i) => i.value),
          size: size.value, sizes: sizes.value, turns: turns.value,
          version: t.custom ? t.version : null });
        Object.assign(t, r);
        toast("Zapisano szablon karty");
        if (fresh) load();
      } catch (e) { toast(e.message); }
    }, "btn suggested");
    const remove = kind && t.custom ? button("Usuń osobny szablon", async () => {
      const answer = await ask("Usunąć osobny szablon?", kind === "potwor"
        ? "Karty potworów wrócą do szablonu BN-ów i przeciwników (wartości na kartach zostają)."
        : "BN-i i przeciwnicy wrócą do szablonu głównego (wartości na kartach zostają).",
                               [["no", "Anuluj"], ["yes", "Usuń", "destructive"]]);
      if (answer !== "yes") return;
      try { await api("/api/card-template/delete", { key, kind }); } catch (e) { return toast(e.message); }
      load();
    }, "btn flat") : null;
    const row = (label, hint, input) => el("div", { class: "row" }, el("div", { class: "label" }, label, el("div", { class: "hint" }, hint)), input);
    body.replaceChildren(text,
      row("Punkty życia", "Pole, które okno walki zmniejsza przy obrażeniach", life),
      row("Modyfikator obrażeń", "Pole doliczane do obrażeń każdej broni (np. „+k4”)", mod),
      el("div", { class: "card-part-title" }, "Pokazuj w oknie walki"), combatBox,
      ...(kind === "potwor" ? [
        row("Rozmiar", "Pole, z którego okno walki ustawia wielkość znacznika", size),
        row("Rozmiary znacznika", "Wartość pola = liczba kratek (kwadrat), jedna w linii", sizes),
        row("Tury w rundzie", "Pole z liczbą tur potwora w rundzie: liczba albo np. „PG-1 (min. 1)” - PG = postacie graczy w walce", turns),
      ] : []),
      el("div", { class: "card-part-title" }, "Sekcje karty"), sectionBox,
      el("div", { class: "actions" }, remove, save));
  };
  load();
  if (kind === "potwor") {
    return groupBox("Szablon karty potworów", "Szablon dla kart BN-ów i przeciwników przełączonych na „Potwór” (przełącznik "
      + "„Rodzaj karty” na karcie): np. tabela ataków losowana w oknie walki, rozmiar znacznika i liczba tur w rundzie.", body);
  }
  return kind
    ? groupBox("Szablon karty BN-ów i przeciwników", "Osobne pola i sekcje dla BN-ów i przeciwników (np. krótki blok statystyk "
      + "z bronią i zdolnościami). Bez niego używają szablonu głównego; postacie graczy zawsze używają głównego.", body)
    : groupBox("Szablon karty", "Pola statystyk na kartach postaci, BN-ów i przeciwników tej kampanii - jedno w linii: "
      + "„SKRÓT - Pełna nazwa”. Podpowiedź zależy od systemu; popraw nazwy pod swoje wydanie podręcznika.", body);
}

// Karta w trybie sesji: statystyki pod opisem, reszta po dotknięciu
export function statsLine(entry) {
  if (!entry.stats || !entry.stats.length) return null;
  return el("div", { class: "stats-line" }, ...entry.stats.map((s) =>
    el("span", { class: `stat-pill${s.life ? " life" : ""}`, title: s.label }, el("b", {}, s.key), ` ${s.value}`)));
}

// Pełna karta (tylko do odczytu): opis, pola, umiejętności, zdolności, broń, wyposażenie, inne
export function cardDetails(entry, { withNotes = true } = {}) {
  const line = (title, ...nodes) => el("div", { class: "cd-line" }, el("b", {}, `${title}: `), ...nodes);
  return el("div", { class: "card-details" }, ...[
    withNotes && entry.notes_html ? el("div", { class: "chronicle cd-notes", html: entry.notes_html }) : null,
    statsLine(entry),
    entry.skills && entry.skills.length ? line("Umiejętności", entry.skills.map((s) => `${s.name}${s.value ? " " + s.value : ""}`).join(", ")) : null,
    entry.abilities && entry.abilities.length ? line("Zdolności", entry.abilities.join(", ")) : null,
    ...(entry.weapons || []).map((w) => line(w.name || "Broń", [w.skill ? `umiejętność ${w.skill}` : "", w.total ? `obrażenia ${w.total}` : ""].filter(Boolean).join(", "))),
    entry.equipment_html ? line("Wyposażenie", el("span", { class: "cd-inline", html: entry.equipment_html })) : null,
    entry.attacks && entry.attacks.length ? el("div", { class: "cd-attacks" }, el("b", {}, `Ataki (${entry.die}):`),
      el("ol", {}, ...entry.attacks.map((a) => el("li", {}, el("b", {}, a.name || `Atak ${a.n}`),
        a.html ? el("div", { class: "cd-attack-text", html: a.html }) : null)))) : null,
    entry.other_html ? line("Inne", el("span", { class: "cd-inline", html: entry.other_html })) : null,
  ].filter(Boolean));
}

// Dymek z kartą przy elemencie: mysz - po najechaniu, dotyk/kliknięcie - zostaje, aż dotkniesz gdzie indziej.
// `build` (może być async) zwraca zawartość dymka albo null; `below` = pod elementem (inaczej z prawej).
// Dymek stoi obok hasła, nigdy na nim: dymek zasłaniający hasło dostawał wskaźnik myszy, hasło „pointerleave”
// i dymek migał. Najechany (nieprzypięty) dymek i tak przepuszcza mysz (.hover), a przypięty kliknięciem da się przewijać.
export function attachCardTip(node, build, { below = false } = {}) {
  let pinned = false, shown = 0;
  const show = async () => {
    hideCardTips();
    const ticket = ++shown;
    const content = await build();
    if (!content || !node.isConnected || ticket !== shown) return;
    const tip = el("div", { class: `tip cb-card${pinned ? "" : " hover"}` }, content);
    document.body.append(tip);
    placeBeside(tip, node.getBoundingClientRect(), below);
  };
  const hide = () => { shown++; hideCardTips(); };
  node.addEventListener("pointerenter", (e) => { if (e.pointerType === "mouse" && !pinned) show(); });
  node.addEventListener("pointerleave", (e) => { if (e.pointerType === "mouse" && !pinned) hide(); });
  node.addEventListener("click", (e) => {
    e.stopPropagation();
    if (pinned) { pinned = false; hide(); return; }
    pinned = true;
    show();
    const outside = (ev) => {
      if (ev.target.closest(".cb-card")) return document.addEventListener("click", outside, { once: true });   // w dymku - zostaje
      pinned = false;
      hide();
    };
    document.addEventListener("click", outside, { once: true });
  });
  return node;
}

// Pierwsza strona, po której dymek mieści się w oknie (pod/nad hasłem albo z prawej/lewej); gdy żadna - ta z największym
// miejscem, a dymek przycięty do niego (przewija się), więc dalej nie zachodzi na hasło.
export function placeBeside(tip, r, below) {
  const gap = 8, W = window.innerWidth, H = window.innerHeight, w = tip.offsetWidth;
  const room = { below: H - r.bottom - gap * 2, above: r.top - gap * 2, right: W - r.right - gap * 2, left: r.left - gap * 2 };
  const order = below ? ["below", "above", "right", "left"] : ["right", "left", "below", "above"];
  const need = (side) => (side === "below" || side === "above" ? tip.offsetHeight : w);
  const fits = (side) => room[side] >= need(side) && (side === "below" || side === "above" ? W >= w + gap * 2 : true);
  const side = order.find(fits) || order.reduce((a, b) => (room[b] / need(b) > room[a] / need(a) ? b : a));
  const clamp = (v, size, max) => Math.max(gap, Math.min(v, max - size - gap));
  if (side === "below" || side === "above") {
    tip.style.maxHeight = `${Math.max(120, room[side])}px`;
    tip.style.left = `${clamp(r.left, w, W)}px`;
    tip.style.top = side === "below" ? `${r.bottom + gap}px` : `${Math.max(gap, r.top - gap - tip.offsetHeight)}px`;
  } else {
    if (room[side] < w) tip.style.width = `${Math.max(200, room[side])}px`;
    tip.style.left = side === "right" ? `${r.right + gap}px` : `${Math.max(gap, r.left - gap - tip.offsetWidth)}px`;
    tip.style.top = `${clamp(r.top, tip.offsetHeight, H)}px`;
  }
}

export function hideCardTips() { for (const tip of document.querySelectorAll(".cb-card")) tip.remove(); }

export function hasCardDetails(entry) {
  return !!(entry.notes_html || (entry.skills || []).length || (entry.abilities || []).length || (entry.weapons || []).length
            || (entry.attacks || []).length
            || entry.equipment_html || entry.other_html);
}
