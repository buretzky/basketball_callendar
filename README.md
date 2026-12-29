# Kalendarz meczów
1. Utwórz publiczne repozytorium na GitHub i wgraj całą zawartość (także ukryty folder .github) na gałąź main.
2. Settings > Pages > Source: GitHub Actions.
3. Actions > Aktualizuj terminarze > Run workflow. W logu sprawdź liczbę meczów w każdym roczniku.
4. Porównaj kilka drużyn z wozkosz.pl, dopiero potem wyślij link rodzicom.

Grupowanie klubów poprawisz w aliases.json:
{"Nazwa z terminarza": {"klub": "Nazwa klubu", "druzyna": "Orange"}}

Test na komputerze: pip install -r requirements.txt, python build.py, python -m http.server -d docs
