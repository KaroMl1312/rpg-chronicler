// RPG Chronicles - okno walki w trybie sesji: inicjatywa i rundy, punkty życia, stany, mapka bitewna, log do notatek.

const fight = { name: null, state: null, party: [], view: null, list: null, board: null, last: null,
                tool: { color: "#e01b24", eraser: false }, history: [] };
const ERASER_RADIUS = 0.022;   // promień gumki (część szerokości mapki)
const HISTORY_LIMIT = 30;      // kroków „Cofnij” (kreski i gumka)
const CONDITIONS = ["powalony", "ogłuszony", "krwawi", "unieruchomiony", "oślepiony", "przestraszony", "w szale",
                    "nieprzytomny", "ukryty", "zatruty"];
const SIDE_LABELS = { gracze: "drużyna", sojusznicy: "sojusznik", wrogowie: "wróg" };
const SIDE_ORDER = ["wrogowie", "sojusznicy", "gracze"];
const CELL = 40;                 // kratka mapki w px (tło „kratka” i krążek 1×1)
const MAX_TOKEN_SIZE = 10;
const PEN_COLORS = ["#e01b24", "#1c71d8", "#26a269", "#f6d32d", "#000000", "#ffffff"];

// Widok walki: jeden węzeł na cały tryb sesji (mapka i przewinięcie listy nie znikają przy przerysowaniu ekranu)
async function combatView(plan) {
  if (fight.view && fight.name === plan.name) return fight.view;
  let data;
  try { data = await api(`/api/combat?name=${encodeURIComponent(plan.name)}`); } catch (e) { toast(e.message); return null; }
  fight.name = plan.name;
  fight.party = data.party;
  delete data.party;
  fight.state = data;
  fight.last = null;
  fight.head = el("div", { class: "cb-head" });
  fight.list = el("div", { class: "cb-list" });
  fight.board = combatBoard(plan);
  fight.view = el("div", { class: "cb" }, fight.head, el("div", { class: "cb-body" }, fight.list, fight.board.node));
  renderCombat();
  return fight.view;
}

function resetCombatView() { fight.view = null; fight.name = null; fight.history = []; hideCombatCard(); }

function saveCombat() {
  const name = fight.name, state = fight.state;
  queueSave(`combat:${name}`, () => api("/api/combat", { name, state }));
}

function current() { return fight.state.active ? fight.state.participants[fight.state.turn] : null; }

function sortParticipants() {
  const s = fight.state, now = current();
  s.participants.sort((a, b) => (b.init || 0) - (a.init || 0));   // sort stabilny: remisy w kolejności dodania
  if (now) s.turn = Math.max(0, s.participants.indexOf(now));
}

function logLine(text) {
  fight.state.log.push(text);
  fight.last = null;
}

// Zmiana PŻ: kolejne zmiany tej samej postaci w tej samej rundzie łączą się w jeden wpis logu
function changeHp(p, delta) {
  if (p.hp === null || p.hp === undefined) p.hp = p.hp_max || 0;
  const before = p.hp;
  p.hp = Math.max(-99, p.hp + delta);
  const s = fight.state;
  const prefix = s.active ? `R${s.round}: ` : "";
  if (!(fight.last && fight.last.id === p.id && fight.last.round === s.round && s.log.length - 1 === fight.last.index)) {
    fight.last = { id: p.id, round: s.round, from: before, index: s.log.length };
    s.log.push("");
  }
  const total = p.hp - fight.last.from;
  s.log[fight.last.index] = `${prefix}${p.name} ${total < 0 ? "−" + -total + " PŻ" : "+" + total + " PŻ"} (${fight.last.from}→${p.hp})`
    + (p.hp <= 0 && fight.last.from > 0 ? " - pada" : "");
  renderCombat();
  saveCombat();
}

function renderCombat() {
  if (!fight.view) return;
  const s = fight.state;
  const turn = current();
  // replaceChildren wypisałby null jako tekst „null” - puste elementy odpadają
  fight.head.replaceChildren(...[
    s.active ? el("b", { class: "cb-round" }, `Runda ${s.round}`) : el("b", { class: "cb-round" }, "Walka"),
    s.active ? el("span", { class: "hint" }, turn ? `Tura: ${turn.name}` : "") : null,
    el("span", { class: "grow" }),
    s.active ? button("◀", () => step(-1), "btn", { title: "Poprzednia tura" }) : null,
    s.active ? button("Następny ▶", () => step(1), "btn suggested", { title: "Następna tura (po ostatnim - nowa runda)" })
             : button("Rozpocznij walkę", startCombat, "btn suggested", { disabled: !s.participants.length }),
    button("+ Uczestnicy", (e) => addParticipants(e.currentTarget), "btn"),
    s.participants.length || s.log.length ? button("Zakończ walkę", endCombat, "btn destructive") : null].filter(Boolean));
  fight.list.replaceChildren(...[
    ...s.participants.map((p) => participantRow(p, p === turn)),
    s.participants.length ? null : el("p", { class: "hint" }, "Dodaj uczestników: drużynę, przeciwników i BN-ów ze sceny albo "
      + "dowolne nazwy. Punkty życia i inicjatywa przychodzą z kart haseł."),
    s.log.length ? el("details", { class: "cb-log", open: fight.logOpen, ontoggle: (e) => { fight.logOpen = e.target.open; } },
      el("summary", {}, `Log walki (${s.log.length})`),
      el("ol", {}, ...s.log.slice().reverse().map((line) => el("li", {}, line)))) : null].filter(Boolean));
  if (fight.board) fight.board.renderTokens();
}

function participantRow(p, active) {
  const down = p.hp !== null && p.hp !== undefined && p.hp <= 0;
  const init = el("input", { type: "number", class: "cb-init", value: p.init, title: "Inicjatywa",
    onchange: (e) => { p.init = Number(e.target.value) || 0; sortParticipants(); renderCombat(); saveCombat(); } });
  const hp = p.hp === null || p.hp === undefined
    ? button("PŻ?", () => setHp(p), "btn flat cb-hp", { title: "Ustaw punkty życia" })
    : button(p.hp_max ? `${p.hp}/${p.hp_max}` : String(p.hp), () => setHp(p), "btn flat cb-hp", { title: "Ustaw punkty życia" });
  return el("div", { class: `cb-row side-${p.side}${active ? " active" : ""}${down ? " down" : ""}` },
    el("div", { class: "cb-line" },
      el("button", { class: "cb-side", title: `${SIDE_LABELS[p.side]} - dotknij, żeby zmienić`, onclick: () => {
        p.side = SIDE_ORDER[(SIDE_ORDER.indexOf(p.side) + 1) % SIDE_ORDER.length];
        renderCombat(); saveCombat();
      } }),
      init,
      el("span", { class: "cb-name" }, p.name),
      p.entry ? cardButton(p) : null,
      button(tokenSize(p).join("×"), (e) => { e.stopPropagation(); setTokenSize(e.currentTarget, p); }, "btn flat cb-size",
             { title: "Wielkość krążka na mapce (w kratkach)" }),
      iconButtonText("✕", "Usuń z walki", () => removeParticipant(p))),
    (p.weapons || []).length || (p.info || []).length || (p.attacks || []).length || turnsCount(p) > 1 ? el("div", { class: "cb-info" },
      (p.attacks || []).length ? button("🎲 Atak", (e) => { e.stopPropagation(); attackMenu(e.currentTarget, p); }, "btn cb-attack",
                                        { title: "Losuj atak z tabeli albo wybierz" }) : null,
      turnPips(p),
      ...(p.weapons || []).map((w) => el("span", { class: "cb-weapon" }, `⚔ ${w}`)),
      ...(p.info || []).map((i) => el("span", {}, i))) : null,
    el("div", { class: "cb-line" },
      button("−5", () => changeHp(p, -5), "btn cb-pm"), button("−1", () => changeHp(p, -1), "btn cb-pm"), hp,
      button("+1", () => changeHp(p, 1), "btn cb-pm"), button("+5", () => changeHp(p, 5), "btn cb-pm"),
      el("span", { class: "grow" }),
      ...p.conditions.map((c) => el("span", { class: "chip cb-cond", title: "Dotknij, żeby zdjąć", onclick: () => {
        p.conditions = p.conditions.filter((x) => x !== c);
        logLine(`${fight.state.active ? `R${fight.state.round}: ` : ""}${p.name} - już nie: ${c}`);
        renderCombat(); saveCombat();
      } }, c)),
      button("+ stan", (e) => { e.stopPropagation(); addCondition(e.currentTarget, p); }, "btn flat")));
}

async function setHp(p) {
  const value = el("input", { type: "number", value: p.hp ?? "" });
  const max = el("input", { type: "number", value: p.hp_max ?? "" });
  const dialog = openDialog(`Punkty życia: ${p.name}`, [
    el("div", { class: "field" }, el("label", {}, "Teraz"), value),
    el("div", { class: "field" }, el("label", {}, "Maksimum"), max),
  ], { footer: [button("Anuluj", () => dialog.close()), button("Zapisz", () => {
    const now = value.value === "" ? null : Number(value.value);
    if (now !== null && p.hp !== null && p.hp !== undefined && now !== p.hp) {
      p.hp_max = max.value === "" ? null : Number(max.value);
      changeHp(p, now - p.hp);
    } else {
      p.hp = now;
      p.hp_max = max.value === "" ? null : Number(max.value);
      renderCombat(); saveCombat();
    }
    dialog.close();
  }, "btn suggested")] });
  value.focus();
  value.select();
}

function addCondition(anchor, p) {
  const custom = { label: "Inny…", onclick: async () => {
    const input = el("input", { type: "text", placeholder: "np. płonie" });
    const dialog = openDialog(`Stan: ${p.name}`, [input], { footer: [button("Dodaj", () => { apply(input.value.trim()); dialog.close(); }, "btn suggested")] });
    input.addEventListener("keydown", (e) => { if (e.key === "Enter") { apply(input.value.trim()); dialog.close(); } });
    input.focus();
  } };
  const apply = (c) => {
    if (!c || p.conditions.includes(c)) return;
    p.conditions.push(c);
    logLine(`${fight.state.active ? `R${fight.state.round}: ` : ""}${p.name}: ${c}`);
    renderCombat(); saveCombat();
  };
  popover(anchor, [...CONDITIONS.filter((c) => !p.conditions.includes(c)).map((c) => ({ label: c, onclick: () => apply(c) })), "-", custom]);
}

// Wielkość znacznika w kratkach: [szerokość, wysokość]; kwadrat = koło, inne (np. 1×4) = prostokąt
function tokenSize(p) {
  const w = p.w || p.size || 1;
  return [w, p.h || w];
}

// Ikonka karty przy uczestniku: najechanie myszą pokazuje całą kartę, dotknięcie (Surface) ją otwiera/zamyka
const cardCache = new Map();

async function combatCard(p) {
  const key = `${fight.name}|${p.entry}`;
  let card = cardCache.get(key);
  if (!card) {
    try { card = await api(`/api/combat/card?name=${encodeURIComponent(fight.name)}&entry=${encodeURIComponent(p.entry)}`); }
    catch (e) { toast(e.message); return null; }
    cardCache.set(key, card);
    setTimeout(() => cardCache.delete(key), 60000);   // karta mogła się zmienić - po minucie wczytaj od nowa
  }
  return card;
}

// Tury potwora w rundzie: liczba albo „PG-1 (min. 1)” (PG = postacie graczy w walce)
function turnsCount(p) {
  const rule = String(p.turns_rule || "").trim();
  if (!rule) return 1;
  let n = /^\d+$/.test(rule) ? Number(rule) : NaN;
  const pg = rule.match(/PG\s*(?:([+\-−–])\s*(\d+))?/i);
  if (Number.isNaN(n) && pg) {
    const players = fight.state.participants.filter((x) => x.side === "gracze").length;
    n = players + (pg[1] ? (pg[1] === "+" ? 1 : -1) * Number(pg[2]) : 0);
  }
  if (Number.isNaN(n)) n = Number((rule.match(/\d+/) || [1])[0]);
  const min = rule.match(/min\.?\s*(\d+)/i);
  return Math.max(min ? Number(min[1]) : 1, Math.min(10, n));
}

function turnPips(p) {
  const n = turnsCount(p);
  if (n <= 1) return null;
  const used = Math.min(p.turns_used || 0, n);
  return el("span", { class: "cb-pips", title: `Tury w tej rundzie: ${used}/${n} - dotknij, żeby odhaczyć` },
    ...Array.from({ length: n }, (_, i) => el("button", { class: `cb-pip${i < used ? " used" : ""}`, onclick: () => {
      p.turns_used = i < used ? i : i + 1;
      renderCombat(); saveCombat();
    } })));
}

// Atak potwora z tabeli: losowanie (bez powtórzenia ostatniego ataku) albo wybór; opis w okienku, wpis w logu
function attackMenu(anchor, p) {
  const n = p.attacks.length;
  popover(anchor, [
    { label: `🎲 Losuj (k${n})`, onclick: () => attackMenuRoll(p) },
    "-",
    ...p.attacks.map((a, i) => ({ label: `${i + 1}. ${a}`, checked: p.last_attack === i + 1, onclick: () => showAttack(p, i + 1, false) })),
  ]);
}

async function showAttack(p, number, rolled) {
  p.last_attack = number;
  const name = p.attacks[number - 1] || `Atak ${number}`;
  logLine(`${fight.state.active ? `R${fight.state.round}: ` : ""}${p.name} - atak ${number}: ${name}`);
  renderCombat(); saveCombat();
  const card = await combatCard(p);
  const attack = card && (card.attacks || []).find((a) => a.n === number);
  const dialog = openDialog(`${p.name}: ${rolled ? `🎲 ${number} - ` : ""}${name}`, [
    attack && attack.html ? el("div", { class: "chronicle cb-attack-text", html: attack.html }) : el("div", { class: "hint" }, "Atak bez opisu."),
  ], { footer: [button("Losuj jeszcze raz", () => { dialog.close(); attackMenuRoll(p); }, "btn"), button("Zamknij", () => dialog.close(), "btn suggested")] });
}

function attackMenuRoll(p) {
  const n = p.attacks.length;
  const options = Array.from({ length: n }, (_, i) => i + 1).filter((i) => n < 2 || i !== p.last_attack);
  showAttack(p, options[Math.floor(Math.random() * options.length)], true);
}

function cardButton(p) {
  const node = el("button", { class: "cb-card-btn", title: "Karta", "aria-label": `Karta: ${p.entry}` });
  let pinned = false;
  const show = async () => {
    hideCombatCard();
    const card = await combatCard(p);
    if (!card || !node.isConnected) return;
    const tip = el("div", { class: "tip cb-card" }, el("b", { class: "cb-card-name" }, card.name),
      card.description ? el("div", { class: "hint" }, card.description) : null,
      hasCardDetails(card) || (card.stats || []).length ? cardDetails(card) : el("div", { class: "hint" }, "Karta jest pusta."));
    document.body.append(tip);
    const r = node.getBoundingClientRect();
    tip.style.left = `${Math.min(r.right + 8, window.innerWidth - tip.offsetWidth - 8)}px`;
    tip.style.top = `${Math.max(8, Math.min(r.top, window.innerHeight - tip.offsetHeight - 8))}px`;
  };
  node.addEventListener("pointerenter", (e) => { if (e.pointerType === "mouse" && !pinned) show(); });
  node.addEventListener("pointerleave", (e) => { if (e.pointerType === "mouse" && !pinned) hideCombatCard(); });
  node.addEventListener("click", (e) => {     // dotknięcie / kliknięcie: karta zostaje, aż dotkniesz gdzie indziej
    e.stopPropagation();
    if (pinned) { pinned = false; hideCombatCard(); return; }
    pinned = true;
    show();
    const outside = (ev) => {
      if (ev.target.closest(".cb-card")) return document.addEventListener("click", outside, { once: true });   // w karcie - zostaje
      pinned = false;
      hideCombatCard();
    };
    document.addEventListener("click", outside, { once: true });
  });
  return node;
}

function hideCombatCard() { for (const tip of document.querySelectorAll(".cb-card")) tip.remove(); }

function setTokenSize(anchor, p) {
  const apply = (w, h) => {
    w = Math.round(Number(w)); h = Math.round(Number(h));
    const ok = (n) => n >= 1 && n <= MAX_TOKEN_SIZE;
    if (!ok(w) || !ok(h)) return false;
    p.w = w; p.h = h;
    delete p.size;
    renderCombat(); saveCombat();
    return true;
  };
  const [cw, ch] = tokenSize(p);
  const other = { label: "Inne…", onclick: () => {
    const width = el("input", { type: "number", min: 1, max: MAX_TOKEN_SIZE, value: cw, class: "cb-dim" });
    const height = el("input", { type: "number", min: 1, max: MAX_TOKEN_SIZE, value: ch, class: "cb-dim" });
    const error = el("div", { class: "error-text" });
    const done = () => {
      if (apply(width.value, height.value)) dialog.close();
      else error.textContent = `Szerokość i wysokość od 1 do ${MAX_TOKEN_SIZE} kratek.`;
    };
    const dialog = openDialog(`Wielkość znacznika: ${p.name}`, [
      el("div", { class: "field" }, el("label", {}, "Kratek: szerokość × wysokość"),
         el("div", { class: "pl-row" }, width, el("span", {}, "×"), height)),
      el("div", { class: "hint" }, "Takie same liczby = koło (np. 4×4), różne = prostokąt (np. 1×4 - wąż, wóz, ściana)."),
      error,
    ], { footer: [button("Anuluj", () => dialog.close()), button("Ustaw", done, "btn suggested")] });
    for (const input of [width, height]) input.addEventListener("keydown", (e) => { if (e.key === "Enter") done(); });
    width.focus(); width.select();
  } };
  popover(anchor, [1, 2, 3].map((n) => ({ label: `${n}×${n}`, checked: cw === n && ch === n, onclick: () => apply(n, n) }))
    .concat(["-", other]));
}

function removeParticipant(p) {
  const s = fight.state, now = current();
  s.participants = s.participants.filter((x) => x !== p);
  s.map.tokens = s.map.tokens.filter((t) => t.id !== p.id);
  if (now === p) s.turn = Math.min(s.turn, Math.max(0, s.participants.length - 1));
  else if (now) s.turn = s.participants.indexOf(now);
  renderCombat(); saveCombat();
}

function startCombat() {
  const s = fight.state;
  s.active = true;
  s.round = 1;
  for (const p of s.participants) p.turns_used = 0;
  sortParticipants();
  s.turn = 0;
  logLine(`— Walka: ${s.participants.map((p) => p.name).join(", ")} —`);
  logLine("— Runda 1 —");
  renderCombat(); saveCombat();
}

function step(delta) {
  const s = fight.state;
  if (!s.participants.length) return;
  s.turn += delta;
  if (s.turn >= s.participants.length) {
    s.turn = 0; s.round += 1; logLine(`— Runda ${s.round} —`);
    for (const p of s.participants) p.turns_used = 0;     // nowa runda - tury potworów od nowa
  }
  if (s.turn < 0) { s.turn = s.participants.length - 1; s.round = Math.max(1, s.round - 1); }
  renderCombat(); saveCombat();
}

function addParticipants(anchor) {
  const plan = plans.mode;
  const scene = plan.scenes.find((x) => x.id === plans.scene);
  const fighters = scene ? scene.entries.filter((e) => ["npc", "przeciwnicy", "postacie_graczy"].includes(e.category)).map((e) => e.name) : [];
  const name = el("input", { type: "text", list: "cb-names", placeholder: "np. Goblin, Hans, Strażnik" });
  const count = el("input", { type: "number", min: 1, max: 20, value: 1, class: "cb-count", title: "Ilu takich samych" });
  const add = async (entries, n = 1) => {
    const taken = new Set(fight.state.participants.map((p) => p.name));
    let r;
    try { r = await api("/api/combat/add", { name: plan.name, entries, count: n }); } catch (e) { return toast(e.message); }
    const fresh = r.participants.filter((p) => !(p.side === "gracze" && taken.has(p.name)));
    for (const p of fresh) {        // „Goblin 1” drugi raz → „Goblin 3”…
      let base = p.name, k = 2;
      while (taken.has(p.name)) p.name = `${base} (${k++})`;
      taken.add(p.name);
    }
    if (!fresh.length) return toast("Ci uczestnicy już są w walce.");
    fight.state.participants.push(...fresh);
    if (fight.state.active) { sortParticipants(); logLine(`R${fight.state.round}: dołącza ${fresh.map((p) => p.name).join(", ")}`); }
    else sortParticipants();
    renderCombat(); saveCombat();
  };
  const dialog = openDialog("Uczestnicy walki", [
    el("div", { class: "actions start" },
      fight.party.length ? button(`Drużyna (${fight.party.length})`, () => { add(fight.party); dialog.close(); }, "btn") : null,
      fighters.length ? button(`Ze sceny (${fighters.length})`, () => { add(fighters); dialog.close(); }, "btn",
                               { title: fighters.join(", ") }) : null),
    el("div", { class: "field" }, el("label", {}, "Dodaj"), el("div", { class: "pl-row" }, name, el("span", {}, "×"), count),
       el("datalist", { id: "cb-names" }, plan.names.map((n) => el("option", { value: n.name }, n.group)))),
    el("div", { class: "hint" }, "Nazwa ze słownika bierze PŻ i inicjatywę z karty; inną nazwę też można dodać (PŻ wpiszesz ręcznie)."),
  ], { footer: [button("Zamknij", () => dialog.close()), button("Dodaj", () => {
    if (name.value.trim()) add([name.value.trim()], Number(count.value) || 1);
    name.value = ""; count.value = 1; name.focus();
  }, "btn suggested")] });
  name.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); dialog.querySelector(".dlg-foot .suggested").click(); } });
  name.focus();
}

async function endCombat() {
  const s = fight.state;
  const answer = await ask("Zakończyć walkę?", "Log walki i stan uczestników trafią do notatek sesji, a okno walki się wyczyści "
                           + "(tło mapki zostaje).", [["no", "Wróć"], ["end", "Zakończ walkę", "destructive"]]);
  if (answer !== "end") return;
  const rec = capture.status && capture.status.recording ? `[${formatClock(capture.status.elapsed)}] ` : "";
  const lines = [`${rec}Walka${s.round ? ` (${s.round} ${s.round === 1 ? "runda" : s.round % 10 >= 2 && s.round % 10 <= 4 && !(s.round % 100 >= 12 && s.round % 100 <= 14) ? "rundy" : "rund"})` : ""}:`,
    ...s.log.filter((l) => !l.startsWith("— ")).map((l) => `- ${l}`),
    `- Po walce: ${s.participants.map((p) => `${p.name}${p.hp !== null && p.hp !== undefined ? ` ${p.hp}${p.hp_max ? "/" + p.hp_max : ""} PŻ` : ""}${p.hp !== null && p.hp <= 0 ? " (padł)" : ""}${p.conditions.length ? ` [${p.conditions.join(", ")}]` : ""}`).join("; ")}`];
  appendSessionNotes(lines.join("\n"));
  fight.state = { active: false, round: 0, turn: 0, participants: [], log: [], map: { image: s.map.image, strokes: [], tokens: [] } };
  fight.last = null;
  fight.history = [];
  fight.board.redraw();
  renderCombat(); saveCombat();
  toast("Log walki dopisany do notatek.");
}

function appendSessionNotes(text) {
  const area = plans.notesPanel && plans.notesPanel.querySelector("textarea");
  if (!area) return;
  area.value = `${area.value.replace(/\s+$/, "")}${area.value.trim() ? "\n\n" : ""}${text}\n`;
  area.dispatchEvent(new Event("input"));
}

// --- mapka bitewna: tło z obrazków planu, rysowanie palcem/piórem, znaczniki uczestników ---

function combatBoard(plan) {
  const canvas = el("canvas", { class: "cb-canvas" });
  const image = el("img", { class: "cb-bg", alt: "" });
  const tokens = el("div", { class: "cb-tokens" });
  const stage = el("div", { class: "cb-stage" }, image, canvas, tokens);
  const area = el("div", { class: "cb-area" }, stage);
  const ctx = canvas.getContext("2d");
  let drawing = null;

  const layout = () => {    // scena w proporcjach tła (bez tła: cały obszar)
    const W = area.clientWidth, H = area.clientHeight;
    let w = W, h = H;
    if (image.naturalWidth && fight.state.map.image) {
      const r = image.naturalWidth / image.naturalHeight;
      if (W / H > r) w = H * r; else h = W / r;
    }
    stage.style.width = `${w}px`; stage.style.height = `${h}px`;
    const dpr = window.devicePixelRatio || 1;
    canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr);
    redraw();
    renderTokens();
  };
  const drawStroke = (s) => {
    if (!s.points.length) return;
    ctx.strokeStyle = s.color; ctx.lineWidth = s.width * canvas.width; ctx.lineCap = "round"; ctx.lineJoin = "round";
    ctx.beginPath();
    s.points.forEach(([x, y], i) => (i ? ctx.lineTo(x * canvas.width, y * canvas.height) : ctx.moveTo(x * canvas.width, y * canvas.height)));
    if (s.points.length === 1) ctx.lineTo(s.points[0][0] * canvas.width + 0.1, s.points[0][1] * canvas.height);
    ctx.stroke();
  };
  const redraw = () => {
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    for (const s of fight.state.map.strokes) drawStroke(s);
    if (drawing) drawStroke(drawing);
  };
  // Gumka: usuwa punkty kresek w promieniu i dzieli kreski w tym miejscu (wymazany środek = dwie kreski)
  const eraserRadius = () => Math.max(14, ERASER_RADIUS * canvas.clientWidth);
  const densify = (pts) => {     // długie odcinki dostają punkty pośrednie, żeby gumka mogła przeciąć je w środku
    const out = [];
    pts.forEach((pt, i) => {
      if (i) {
        const [x0, y0] = pts[i - 1], steps = Math.floor(Math.hypot(pt[0] - x0, pt[1] - y0) / 0.004);
        for (let k = 1; k < steps; k++) out.push([x0 + (pt[0] - x0) * k / steps, y0 + (pt[1] - y0) * k / steps]);
      }
      out.push(pt);
    });
    return out;
  };
  const eraseAt = ([x, y]) => {
    const w = canvas.clientWidth, h = canvas.clientHeight, r = eraserRadius();
    const near = ([px, py]) => Math.hypot((px - x) * w, (py - y) * h) <= r;
    let changed = false;
    const result = [];
    for (const stroke of fight.state.map.strokes) {
      if (!stroke.points.some(near) && !densify(stroke.points).some(near)) { result.push(stroke); continue; }
      changed = true;
      let part = [];
      for (const pt of densify(stroke.points)) {
        if (near(pt)) { if (part.length) result.push({ ...stroke, points: part }); part = []; }
        else part.push([Math.round(pt[0] * 1e4) / 1e4, Math.round(pt[1] * 1e4) / 1e4]);
      }
      if (part.length) result.push({ ...stroke, points: part });
    }
    if (changed) fight.state.map.strokes = result;
    return changed;
  };
  const showEraser = (p) => {
    redraw();
    if (!p) return;
    const dpr = canvas.width / canvas.clientWidth;
    ctx.beginPath();
    ctx.arc(p[0] * canvas.width, p[1] * canvas.height, eraserRadius() * dpr, 0, Math.PI * 2);
    ctx.lineWidth = 2 * dpr; ctx.strokeStyle = "rgba(0,0,0,0.6)"; ctx.stroke();
    ctx.lineWidth = 1 * dpr; ctx.strokeStyle = "rgba(255,255,255,0.9)"; ctx.stroke();
  };
  const remember = () => {       // stan kresek przed zmianą - do „Cofnij”
    fight.history.push(JSON.stringify(fight.state.map.strokes));
    if (fight.history.length > HISTORY_LIMIT) fight.history.shift();
  };
  let erasing = null;

  const point = (e) => {
    const r = canvas.getBoundingClientRect();
    return [Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)), Math.min(1, Math.max(0, (e.clientY - r.top) / r.height))];
  };
  canvas.addEventListener("pointerdown", (e) => {
    canvas.setPointerCapture(e.pointerId);
    if (fight.tool.eraser) {
      remember();
      erasing = { last: point(e), changed: eraseAt(point(e)) };
      showEraser(point(e));
      return;
    }
    drawing = { color: fight.tool.color, width: 0.005, points: [point(e)] };
    redraw();
  });
  canvas.addEventListener("pointermove", (e) => {
    if (fight.tool.eraser) {
      const p = point(e);
      if (erasing) {          // ścieżka gumki co kilka pikseli - szybki ruch nie przeskakuje kresek
        const [x0, y0] = erasing.last, steps = Math.max(1, Math.ceil(Math.hypot(p[0] - x0, p[1] - y0) / (ERASER_RADIUS / 2)));
        for (let k = 1; k <= steps; k++) erasing.changed = eraseAt([x0 + (p[0] - x0) * k / steps, y0 + (p[1] - y0) * k / steps]) || erasing.changed;
        erasing.last = p;
      }
      showEraser(e.pointerType === "mouse" || erasing ? p : null);
      return;
    }
    if (!drawing) return;
    const p = point(e), last = drawing.points[drawing.points.length - 1];
    if (Math.hypot(p[0] - last[0], p[1] - last[1]) < 0.003) return;   // mniej punktów = mniejszy plik
    drawing.points.push([Math.round(p[0] * 1e4) / 1e4, Math.round(p[1] * 1e4) / 1e4]);
    redraw();
  });
  const finish = () => {
    if (erasing) {
      if (!erasing.changed) fight.history.pop();   // nic nie wymazano - bez kroku „Cofnij”
      else saveCombat();
      erasing = null;
      showEraser(null);
      return;
    }
    if (!drawing) return;
    remember();
    fight.state.map.strokes.push(drawing);
    drawing = null;
    saveCombat();
  };
  canvas.addEventListener("pointerup", finish);
  canvas.addEventListener("pointercancel", finish);
  canvas.addEventListener("pointerleave", () => { if (fight.tool.eraser && !erasing) showEraser(null); });

  const renderTokens = () => {
    const s = fight.state, turn = current();
    const placed = new Map(s.map.tokens.map((t) => [t.id, t]));
    const freeSlot = () => {   // pierwsze wolne miejsce w rzędach u góry mapki (nie na innym znaczniku)
      for (let i = 0; ; i++) {
        const x = Math.min(0.96, 0.05 + 0.07 * (i % 13)), y = 0.06 + 0.08 * Math.floor(i / 13);
        if (!s.map.tokens.some((t) => Math.abs(t.x - x) < 0.03 && Math.abs(t.y - y) < 0.03)) return { x, y };
      }
    };
    tokens.replaceChildren(...s.participants.map((p) => {
      let t = placed.get(p.id);
      if (!t) {     // nowy uczestnik: znacznik w rzędzie u góry mapki
        t = { id: p.id, ...freeSlot() };
        s.map.tokens.push(t);
      }
      const down = p.hp !== null && p.hp !== undefined && p.hp <= 0;
      const node = el("div", { class: `cb-token side-${p.side}${p === turn ? " active" : ""}${down ? " down" : ""}`, title: p.name },
        initials(p.name));
      node.style.left = `${t.x * 100}%`; node.style.top = `${t.y * 100}%`;
      const [w, h] = tokenSize(p);
      if (w > 1 || h > 1) {     // większy przeciwnik: w×h kratek (środek znacznika = punkt na mapce)
        const pw = w * CELL - 4, ph = h * CELL - 4;
        Object.assign(node.style, { width: `${pw}px`, height: `${ph}px`, margin: `${-ph / 2}px 0 0 ${-pw / 2}px`,
                                    borderRadius: w === h ? "50%" : "10px",
                                    fontSize: `${Math.min(40, 14 + 6 * (Math.min(w, h) - 1))}px` });
      }
      node.addEventListener("pointerdown", (e) => {
        e.stopPropagation();
        node.setPointerCapture(e.pointerId);
        const move = (ev) => {
          const r = stage.getBoundingClientRect();
          t.x = Math.round(Math.min(0.98, Math.max(0.02, (ev.clientX - r.left) / r.width)) * 1e4) / 1e4;
          t.y = Math.round(Math.min(0.98, Math.max(0.02, (ev.clientY - r.top) / r.height)) * 1e4) / 1e4;
          node.style.left = `${t.x * 100}%`; node.style.top = `${t.y * 100}%`;
        };
        const up = () => { node.removeEventListener("pointermove", move); node.removeEventListener("pointerup", up); saveCombat(); };
        node.addEventListener("pointermove", move);
        node.addEventListener("pointerup", up);
      });
      return node;
    }));
  };

  const setBackground = () => {
    const file = fight.state.map.image;
    if (file) image.src = sceneImageSrc(plan.name, file); else image.removeAttribute("src");
    image.hidden = !file;
    stage.classList.toggle("grid", !file);
    layout();
  };
  image.addEventListener("load", layout);
  const pickBackground = (anchor) => {
    const images = [...new Map(plan.scenes.flatMap((x) => x.images || []).map((i) => [i.file, i])).values()];
    const upload = el("input", { type: "file", accept: ".jpg,.jpeg,.png,.webp,.gif", hidden: true, onchange: async (e) => {
      const file = e.target.files[0];
      if (!file) return;
      try {
        const r = await api("/api/plan/image", { name: plan.name, filename: file.name, data: await fileBase64(file) });
        fight.state.map.image = r.file; setBackground(); saveCombat();
      } catch (err) { toast(err.message); }
    } });
    document.body.append(upload);
    popover(anchor, [
      ...images.map((i) => ({ label: i.caption || i.file, checked: fight.state.map.image === i.file,
                              onclick: () => { fight.state.map.image = i.file; setBackground(); saveCombat(); } })),
      images.length ? "-" : null,
      { label: "Wczytaj obrazek…", onclick: () => upload.click() },
      { label: "Bez tła (kratka)", onclick: () => { fight.state.map.image = ""; setBackground(); saveCombat(); } },
    ].filter(Boolean));
  };
  const colors = el("span", { class: "cb-colors" });
  const eraser = button("🧽 Gumka", () => { fight.tool.eraser = !fight.tool.eraser; renderColors(); }, "btn flat cb-eraser",
                        { title: "Gumka: przeciągnij po rysunku, żeby go wymazać (tło i znaczniki zostają)" });
  const renderColors = () => {
    colors.replaceChildren(...PEN_COLORS.map((c) => el("button", {
      class: `cb-color${!fight.tool.eraser && fight.tool.color === c ? " active" : ""}`, title: "Kolor pisaka",
      style: `background:${c}`, onclick: () => { fight.tool.color = c; fight.tool.eraser = false; renderColors(); } })));
    eraser.classList.toggle("active", fight.tool.eraser);
    canvas.classList.toggle("erasing", fight.tool.eraser);
  };
  renderColors();
  const tools = el("div", { class: "cb-tools" }, colors, eraser,
    button("↶ Cofnij", () => {
      if (fight.history.length) fight.state.map.strokes = JSON.parse(fight.history.pop());
      else fight.state.map.strokes.pop();
      redraw(); saveCombat();
    }, "btn flat", { title: "Cofnij ostatnią kreskę albo wymazanie" }),
    button("Wyczyść", async () => {
      if (!fight.state.map.strokes.length) return;
      const a = await ask("Wyczyścić rysunki?", "Kreski na mapce znikną (znaczniki i tło zostają).", [["no", "Anuluj"], ["yes", "Wyczyść", "destructive"]]);
      if (a === "yes") { remember(); fight.state.map.strokes = []; redraw(); saveCombat(); }
    }, "btn flat"),
    el("span", { class: "grow" }),
    button("🖼 Tło…", (e) => { e.stopPropagation(); pickBackground(e.currentTarget); }, "btn flat"));
  new ResizeObserver(() => layout()).observe(area);
  setTimeout(setBackground, 0);
  return { node: el("div", { class: "cb-board" }, tools, area), renderTokens, redraw: () => { redraw(); renderTokens(); } };
}

function initials(name) {
  const number = name.match(/(\d+)\)?$/);
  const letters = name.replace(/\s*\(?\d+\)?$/, "").split(/\s+/).filter(Boolean).map((w) => w[0]).join("").slice(0, 2).toUpperCase();
  return number ? `${letters.slice(0, 1)}${number[1]}` : letters;
}
