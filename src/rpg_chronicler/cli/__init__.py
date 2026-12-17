"""Komendy CLI: rpg-chronicler <komenda> [opcje]. Bez komendy uruchamia pełny przebieg (run).

Komendy są pogrupowane w modułach: sessions (przebieg), audio (nagrania), chronicles (kroniki),
campaigns (kampanie); opcje w parser.py. Ciężkie importy są leniwie wewnątrz cmd_*.
"""
import sys

from ..session import SessionNotFound, list_sessions  # noqa: F401 - list_sessions używane przez testy
from .audio import cmd_filter, cmd_silence, cmd_trim
from .parser import PROVIDERS, build_parser  # noqa: F401
from .sessions import cmd_run  # noqa: F401 - domyślna komenda


def _utf8_output() -> None:
    """Windows: wyjście do potoku (GUI, plik) ma kodowanie cp1250, które nie zmieści „…”, emoji z kronik itp."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


# Komendy, które bez AI nie mają nic do zrobienia (przy „AI OFF” kończą się czytelnym komunikatem)
AI_COMMANDS = {"summarize", "brief", "quotes", "revise", "recap", "ideas", "names", "gm-notes", "ask", "image",
               "describe", "diary", "glossary"}


def needs_ai(args) -> bool:
    """Czy komenda wymaga AI. `revise --undo` i `memory` bez --rebuild działają bez niego."""
    command = getattr(args, "command", None)
    if command == "revise":
        return not args.undo
    if command == "memory":
        return args.rebuild
    if command == "recap":   # wysłanie gotowego tekstu na Discord nie potrzebuje AI (nieaktualny i tak go wymaga)
        return args.force or not args.discord
    return command in AI_COMMANDS


def main(argv: list[str] | None = None) -> int:
    if sys.platform == "win32":
        _utf8_output()
    args = build_parser().parse_args(argv)
    if args.interactive is None:
        args.interactive = sys.stdin.isatty()
    from .. import config
    if not config.AI_ENABLED and needs_ai(args):
        print(f"[POMINIĘTO] {config.AI_OFF_MESSAGE}", file=sys.stderr)
        return 1
    try:
        code = args.func(args)
    except SessionNotFound as e:
        print(f"[BŁĄD] {e}", file=sys.stderr)
        return 1
    except Exception as e:
        from ..audio_trim import TrimError
        if not isinstance(e, (TrimError, ValueError)) or args.func not in (cmd_silence, cmd_trim, cmd_filter):
            raise
        print(f"[BŁĄD] {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nPrzerwano.", file=sys.stderr)
        return 130
    return code or 0
