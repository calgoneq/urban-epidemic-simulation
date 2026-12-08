**Dashboard Streamlit (M-01)**

Uruchomienie z katalogu projektu:

```bash
python -m streamlit run app.py
```

Windows / PowerShell: `.\.venv\Scripts\python.exe -m streamlit run app.py`.

**Źródła danych** (panel boczny):

| Źródło | Działanie |
| --- | --- |
| Zapisany przebieg | Wybór katalogu z `data/runs/` zawierającego `metrics.csv`; pokazuje też `config.json` i `metadata.json` |
| Wgraj metrics.csv | Odczyt pliku z dowolnego przebiegu |
| Nowa symulacja | Formularz parametrów `SimulationConfig`; symulacja uruchamia się dopiero po kliknięciu przycisku, opcjonalnie zapisuje wynik w `data/runs/` |

Wynik nowej symulacji jest przechowywany w stanie sesji, więc zmiana rozdzielczości,
stanów na wykresie czy zakładki nie uruchamia modelu ponownie. Przycisk **Reset** czyści
stan sesji: wybory kontrolek i wynik bieżącej symulacji. Zapisane pliki nie są usuwane.

**Interpretacja czasu** (zgodnie z [INTERFACES.md](INTERFACES.md)):

- Widok godzinowy: każdy wiersz to granica godziny, oś X to `hour / 24`.
- Widok dzienny: dzień `d` obejmuje godziny `(24(d−1), 24d]`. S/E/I/R i `cumulative_infections`
  to stan na koniec dnia, `new_infections` to suma nowych zakażeń z godzin dnia,
  mnożniki kontaktów to średnia z godzin dnia. Dzień 0 to wiersz początkowy.
  Niepełny ostatni dzień kończy się na ostatnim wierszu (`end_hour`).
- Na wykresie nowych zakażeń pomijamy wiersz 0, bo nie opisuje przedziału czasu.

**Wykresy i metryki**: S/E/I/R, nowe zakażenia, łączna liczba zakażonych, aktywne
mnożniki kontaktów (tylko gdy kolumny są w pliku), populacja, szczyt I i dzień szczytu,
łączne zakażenia oraz odsetek zakażonych. Nie rysujemy danych, których model jeszcze
nie zapisuje (opieka, wykrywanie, kwarantanna) — pojawią się po rozszerzeniu kontraktów w M3.

**Eksport**: PNG każdego wykresu, CSV w wybranej rozdzielczości i podsumowanie JSON.

Logika odczytu, agregacji i wykresów jest w `src/charts.py` (testy: `tests/test_charts.py`);
`app.py` zawiera tylko interfejs. Dashboard uruchamia `EpidemicModel` bez własnej mechaniki epidemii.
