"""Kontekst kampanii dla AI: imiona mówców, opis kampanii ze słownikiem, stan kampanii i poprzednia kronika."""
from . import session_plans
from .campaign_tools import memory
from .campaigns import campaign_key, session_date
from .session import Session, list_sessions


def speaker_mapping_info(mapping: dict[str, str]) -> str:
    if not mapping:
        return ""
    mapping_list = [f"- Kod {spk} to: {name}" for spk, name in mapping.items()]
    return ("\n\nOto oficjalna lista mapowania mówców w tej sesji:\n" + "\n".join(mapping_list)
            + "\nUżywaj tych imion i ról przy opisywaniu akcji konkretnych bohaterów!")


PREVIOUS_CHRONICLE_LIMIT = 20000  # znaków - dłuższą poprzednią kronikę przycinamy


def previous_session(session: Session) -> Session | None:
    """Ostatnia wcześniejsza sesja tej samej kampanii, która ma już kronikę (wg daty w nazwie)."""
    key, date = campaign_key(session.name), session_date(session.name)
    if key is None or date is None:
        return None
    candidates = [(d, s) for s in list_sessions() if s.name != session.name and s.has_summary
                  and campaign_key(s.name) == key and (d := session_date(s.name)) is not None and d < date]
    return max(candidates, key=lambda item: item[0])[1] if candidates else None


def campaign_context(session: Session, include_previous: bool = True, material: str = "transkrypcji") -> str:
    """Opis kampanii, słownik nazw, stan kampanii sprzed sesji i poprzednia kronika - ciągłość i pisownia."""
    parts = []
    info = session.campaign.prompt_info()
    if info:
        parts.append(f"Informacje o kampanii (użyj ich, by poprawnie zapisywać imiona i nazwy):\n{info}")
    state = memory.state_for_prompt(session.campaign.key, session.name)
    if state is not None:
        after = f" po sesji {state.session}" if state.session else ""
        parts.append(f"Stan kampanii{after} (pamięć kampanii: drużyna, zasoby, otwarte wątki, BN-i) - "
                     f"tło dla ciągłości; opisuj wyłącznie wydarzenia z nowej sesji:\n"
                     f"<stan_kampanii>\n{state.text}\n</stan_kampanii>")
    plan = session_plans.prompt_text(session.name)
    if plan:
        parts.append("Plan sesji przygotowany przez Mistrza Gry PRZED sesją - zamierzenia, nie przebieg: gracze mogli "
                     "zrobić inaczej, sceny mogły się nie odbyć. Opisuj wyłącznie to, co wydarzyło się według "
                     f"{material}; plan pomaga zrozumieć zamiary MG i poprawnie zapisać imiona i nazwy:\n"
                     f"<plan_sesji>\n{plan}\n</plan_sesji>")
    notes = session_plans.notes_prompt_text(session.name)
    if notes:
        parts.append("Notatki robocze Mistrza Gry pisane W TRAKCIE tej sesji ([g:mm:ss] = czas nagrania): krótkie zapiski "
                     "tego, co się wydarzyło lub zostało ustalone (imiona wymyślone na poczekaniu, obietnice, łupy). "
                     f"Użyj ich, by uzupełnić i poprawnie zapisać fakty z {material}; nie opisuj tego, co dotyczy "
                     f"przygotowań MG, a nie gry:\n<notatki_z_sesji>\n{notes}\n</notatki_z_sesji>")
    previous = previous_session(session) if include_previous else None
    if previous is not None:
        try:
            with open(previous.summary_path, encoding="utf-8") as f:
                text = f.read().strip()[:PREVIOUS_CHRONICLE_LIMIT]
        except OSError:
            text = ""
        if text:
            parts.append(f"Kronika poprzedniej sesji ({previous.name}) - tylko dla ciągłości fabuły, wątków i imion; "
                         f"nie streszczaj jej ponownie, opisuj wyłącznie wydarzenia z nowej {material}:\n"
                         f"<poprzednia_kronika>\n{text}\n</poprzednia_kronika>")
    return "".join(f"\n\n{part}" for part in parts)
