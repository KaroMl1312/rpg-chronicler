---
paths:
  - "windows/**/*"
  - "instaluj-windows.bat"
  - ".github/workflows/*.yml"
  - "pyproject.toml"
  - "sprawdz-srodowisko"
  - "src/rpg_chronicler/doctor.py"
  - "src/rpg_chronicler/desktop.py"
  - "tests/test_windows_install.py"
  - "tests/test_doctor.py"
  - "tests/test_desktop.py"
---

# Windows, środowisko i CI

- **Windows** (okno przez pywebview i CLI): `instaluj-windows.bat` → `windows/instaluj.ps1` (można uruchamiać ponownie). `.bat` muszą być ASCII z CRLF, `.ps1` w UTF-8 z BOM i CRLF (Windows PowerShell 5.1), `.gitattributes` ma `-text` - pilnuje `tests/test_windows_install.py`. ffmpeg w wersji *shared* (biblioteki DLL dla torchcodec, który szuka ich obok `ffmpeg.exe` z PATH) leży w `<program>/ffmpeg/`, a `config.use_bundled_ffmpeg` dopisuje `ffmpeg/bin` na początek PATH. Polecenia natywne z przekierowanym stderr w PS 5.1 przy `$ErrorActionPreference = "Stop"` przerywają skrypt - tam lokalnie `Continue`.
- **CI** (`.github/workflows/testy.yml`): GitHub Actions przy każdym pushu, Linux (Ubuntu 26.04, ffmpeg 8.0) i Windows, Python 3.11 i najnowszy 3.x, bez modeli (`pip install pytest markdown weasyprint` + `pip install --no-deps -e .`; na Windowsie Pango z MSYS2 dla WeasyPrint i ffmpeg z choco). **Windows:** każdy `open`/`read_text`/`write_text` i `subprocess` z `text=True` musi mieć `encoding="utf-8"` (domyślne cp1250 nie zmieści „…” ani emoji), CLI przestawia stdout/stderr na UTF-8; testy izolują też `USERPROFILE` (tam `expanduser` nie czyta `HOME`); kod tylko dla Linuksa (`doctor`, prawa 600) - `skipif(sys.platform == "win32")`. Test, który potrzebuje torcha/pyannote, oznacza błąd w leniwych importach - napraw import, a nie test.
- `.venv`: torch, torchaudio i **torchcodec** w wersji **CPU** z indeksu PyTorch - zwykły `pip install` ściąga wersje z CUDA (~4 GB więcej), a torchcodec z PyPI wymaga bibliotek CUDA (`libnvrtc`) i bez nich pyannote nie odczyta plików. `./sprawdz-srodowisko --napraw` odtwarza całość: python3.11, torch CPU, potem `-e .[dev,anthropic,gemini]`.
- `doctor.py` i `desktop.py` działają na systemowym Pythonie (muszą działać przy zepsutym `.venv`) - tylko stdlib.
