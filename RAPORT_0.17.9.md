# Vidsumly 0.17.9

- Aktualizator yt-dlp sprawdza `requires_python` z PyPI i nie instaluje wersji, której wbudowany Python (3.12) nie uruchomi. Wydania yt-dlp nowsze niż 2026.10.21 wymagają Pythona 3.11+.
- Test: `tests/test_0178.py::test_skips_version_needing_newer_python`.
