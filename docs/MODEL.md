**Model bazowy 0.1**

Jeden krok oznacza godzinę, dzień ma 24 kroki. Populacja jest zamknięta: brak narodzin,
zgonów i importu infekcji. Każda osoba ma jeden rozłączny stan S/E/I/R.

| Stan | Znaczenie | Przejście |
| --- | --- | --- |
| S | Podatny na zakażenie | Do E po ekspozycji zakończonej zakażeniem |
| E | Zakażony, jeszcze niezakaźny | Do I po `latent_hours` |
| I | Zakaźny | Do R po `infectious_hours` |
| R | Ozdrowiały, odporny w badanym okresie | Brak dalszego przejścia |

W E modelujemy latencję do zakaźności, niekoniecznie czas do objawów. W początkowej
populacji E i I mają zerowy czas w stanie. Czasy są na razie stałe dla wszystkich.
Początkowe stany są przypisywane losowo; identyfikator osoby nie determinuje zakażenia.

**Kolejność godziny**

1. Na początku dnia aktualizuj reguły polityki na podstawie ostatniego snapshotu.
2. Wylicz decyzje zachowania i lokalizacje na przedział `[t, t+1)`.
3. Oblicz wszystkie ekspozycje z tych samych stanów zdrowia z czasu `t`.
4. Na granicy `t+1` wykonaj należne E → I i I → R dla dotychczasowych chorych.
5. Zastosuj razem nowe S → E z początkiem stanu w `t+1`.
6. Zapisz stan na granicy `t+1` i liczbę nowych zakażeń z zakończonej godziny.

Przykład: osoba zakażona na koniec godziny 1 przy latencji 48 godzin staje się I
na granicy godziny 49 i może zakażać w przedziale `[49,50)`. Nowe E nie zakażają
w godzinie, w której nastąpiła ekspozycja. Początkowe I z czasem zakaźności 120 godzin
zakaża w `[0,120)` i jest R w wierszu `hour=120`.

**Transmisja we wspólnym miejscu**

Kontakty są modelowane jako proces Poissona, bez zapisywania indywidualnych par kontaktów.
Miejsca są rozłączne w danej godzinie. Dla podatnej osoby `i` w grupie `n > 1`:

```text
lambda_i = (contacts_per_day / 24) * policy_contact_multiplier
           * transmission_probability * a_i * m_i
           * sum(a_j * m_j for infectious j in the same place) / (n - 1)
P(S -> E during this hour) = 1 - exp(-lambda_i)
```

`a` to mnożnik kontaktów danej osoby, `m` to mnożnik transmisji. Każdy należy do [0,1].
Ochrona i ograniczenie kontaktów mogą działać po obu stronach: podatnego i źródła.
Wspólny mnożnik polityki stosujemy jeden raz. Samotny agent nie może zakazić się sam.
W pełnej populacji podstawowej `a=m=policy_contact_multiplier=1`.

`transmission_probability` jest prawdopodobieństwem na kontakt, a `contacts_per_day`
średnią liczbą potencjalnych kontaktów na osobę na dobę. Godzinowe prawdopodobieństwo
jest wyprowadzone z intensywności, nie otrzymywane przez powtarzanie dziennej szansy 24 razy.
Agregowanie źródeł w miejscu pozwala uniknąć porównywania każdej pary agentów w całym mieście.

**Parametry demonstracyjne**

| Parametr | Domyślnie | Jednostka / status |
| --- | --- | --- |
| population | 500 | osoby |
| initial_infected | 5 | początkowe osoby I |
| initial_exposed | 0 | początkowe osoby E |
| days | 120 | doby |
| latent_hours | 48 | godziny; założenie demonstracyjne |
| infectious_hours | 120 | godziny; założenie demonstracyjne |
| contacts_per_day | 12 | kontakty/osobę/dobę; założenie demonstracyjne |
| transmission_probability | 0.04 | prawdopodobieństwo na kontakt; założenie demonstracyjne |
| seed | 42 | nieujemne całkowite ziarno generatora |

Te wartości służą sprawdzaniu działania silnika. Nie są dopasowane do wybranego wirusa
ani prawdziwego miasta. Przed eksperymentem interpretowanym epidemiologicznie należy
wybrać patogen i udokumentować źródła lub kalibrację parametrów.

**Miasto syntetyczne (`SyntheticCity`, L-01)**

Implementacja `CityModel` z `src/city.py`; harmonogram jest w `src/mobility.py`. Parametry
`CityConfig` i `ScheduleConfig` to wartości demonstracyjne, nie kalibracja prawdziwego miasta.

- Role: dziecko (szkoła), pracownik (miejsce pracy), osoba bez stałego miejsca w ciągu dnia.
  Rola jest losowana raz na agenta; domyślnie 20% dzieci i 65% pracujących wśród pozostałych.
- Gospodarstwa domowe mają od 1 do 6 osób (wagi w `household_size_weights`). Każde ma co najmniej
  jedną osobę dorosłą, o ile w populacji są dorośli.
- Miejsca pracy i szkoły mają nierówne rozmiary (rozkład log-normalny, średnia
  `mean_workplace_size` / `mean_school_size`). Miejsc rozrywki jest tyle, że przypada
  `people_per_leisure_venue` osób na miejsce; każdy agent wybiera spośród `favorite_venues`.
- Dzień 0 to poniedziałek, dni 5 i 6 tygodnia to weekend. Noc (22–6) wszyscy spędzają w domu.
  W dni robocze pracownik ma blok 8 godzin zaczynający się o 7, 8 lub 9 (losowane raz na osobę),
  dziecko jest w szkole 8–15. Poza tym są w domu, z opcjonalnym wyjściem do miejsca rozrywki
  (2 godziny; wieczorem w dni robocze, w ciągu dnia dla osób bez stałego miejsca, w weekend dla
  wszystkich). Wyjście nigdy nie zastępuje pracy ani szkoły.
- Plan na dobę jest losowany raz na początku doby (z generatora modelu) i potem tylko odczytywany,
  więc każdy agent ma dokładnie jedno miejsce w każdej godzinie. Przypisania powstają przy pierwszym
  `locate`, bo identyfikatory agentów nadaje Mesa. Dla nowego przebiegu twórz nowy obiekt miasta.
- Identyfikatory miejsc: `home-N`, `work-N`, `school-N`, `leisure-N`.

Użycie: `EpidemicModel(config, city=SyntheticCity())`. Szybkie porównanie z miastem bazowym:
`python -m src.city`.

Ograniczenia: brak geografii i dojazdów (przemieszczenie jest natychmiastowe), brak personelu szkół
łączącego dzieci z dorosłymi w szkole, brak zamknięć typów miejsc i reakcji na `rules`/`decisions`
(silnik już stosuje ich mnożniki; zamknięcia wymagają rozszerzonych kontraktów w M3). Silnik
liczy intensywność kontaktów na godzinę niezależnie od liczebności miejsca, więc osoba w małym domu
i w szkole ma tę samą średnią liczbę potencjalnych kontaktów; miasto zmienia tylko to, z kim się
kontaktuje. Czy to założenie wystarcza, należy uzgodnić z właścicielem silnika.

**Metryki i odtwarzalność**

CSV zawiera wiersz początkowy `hour=0`, następnie jeden wiersz na godzinę.
S/E/I/R to stan na końcu przedziału, `new_infections` to liczba nowych S → E
w zakończonej godzinie, a `cumulative_infections` uwzględnia także początkowe E i I.
Mnożniki i nazwa polityki opisują zasady zastosowane w zakończonej godzinie.
W wierszu początkowym dotyczą ustawień początkowych.

Zawsze S + E + I + R = N. Bez początkowych E/I nie ma epidemii. Przy zerowej transmisji
lub kontaktach nie ma nowych zakażeń; obecni chorzy nadal przechodzą do R.
Powtarzalność dotyczy tego samego kodu, konfiguracji, implementacji modułów i środowiska.
Każdy moduł losuje wyłącznie przez przekazany generator.

**Model zachowań i zmęczenia restrykcjami (`AdaptiveBehavior`, R-01)**

Implementacja `BehaviorModel` w `src/behavior.py` (`AdaptiveBehavior` z konfiguracją
`BehaviorConfig`). Każdy agent posiada indywidualne cechy losowane raz przy pierwszym
wywołaniu `decide` wyłącznie z przekazanego generatora `rng`:

- `compliance` $\in [0.2, 1.0]$ (bezwymiarowe): bazowa skłonność do przestrzegania zaleceń.
- `risk_sensitivity` $\in [0.1, 1.0]$ (bezwymiarowe): wrażliwość na postrzegane ryzyko.
- `fatigue` $\in [0.0, 1.0]$ (bezwymiarowe): stan zmęczenia restrykcjami przechowywany per agent,
  początkowo `0.0`.

Ewolucja zmęczenia w jednym kroku godzinowym (`enable_fatigue: bool = True`):

- Gdy obowiązują restrykcje (`restriction_strength = 1 - rules.contact_multiplier > 0`),
  zmęczenie rośnie: `fatigue = min(1.0, fatigue + (fatigue_buildup_per_day / 24) * restriction_strength)`.
- Gdy brak restrykcji (`restriction_strength == 0`), zmęczenie maleje:
  `fatigue = max(0.0, fatigue - fatigue_recovery_per_day / 24)`.
- Przy `enable_fatigue=False` zmęczenie pozostaje równe `0.0` (przypadek kontrolny).

Wzór na mnożniki decyzji w godzinie `t`:

```text
effective_compliance = clip(compliance * (1 - fatigue_penalty * fatigue), 0.0, 1.0)
caution = policy_weight * effective_compliance * restriction_strength
        + risk_weight * risk_sensitivity * clip(public_risk, 0.0, 1.0)
contact_multiplier = clip(1.0 - caution, 0.0, 1.0)
transmission_multiplier = clip(1.0 - transmission_caution_scale * caution, 0.0, 1.0)
```

Domyślne parametry `BehaviorConfig` (wartości demonstracyjne): `compliance_range=(0.2, 1.0)`,
`risk_sensitivity_range=(0.1, 1.0)`, `fatigue_buildup_per_day=0.08` (1/doba),
`fatigue_recovery_per_day=0.04` (1/doba), `fatigue_penalty=0.7`, `policy_weight=0.5`,
`risk_weight=0.8`, `transmission_caution_scale=0.5`, `enable_fatigue=True`.

Ograniczenia: `AdaptiveBehavior` nie modyfikuje stanów choroby (S/E/I/R) ani sposobu
wyliczania `public_risk = I / N` w silniku; zwraca wyłącznie mnożniki w `[0.0, 1.0]`.
Dla każdego niezależnego przebiegu należy tworzyć nowy obiekt `AdaptiveBehavior`.

**Ograniczenia i dalsze decyzje**

- `BaselineCity` umieszcza wszystkich w jednym miejscu; służy jako przypadek kontrolny. Plan dnia i
  prostą demografię ma `SyntheticCity` (sekcja poniżej), która nie jest jeszcze domyślnym miastem.
- `NeutralBehavior` nie modeluje ryzyka ani zmęczenia. Argument `public_risk` jest obecnie
  jawnym przybliżeniem z rzeczywistego I/N, ignorowanym przez tę implementację.
  Przed badaniem reakcji na publiczne dane ustalimy mechanizm wykrywania i sygnał obserwowany.
- `NoRestrictions` nie podejmuje interwencji. Podstawowe kontrakty nie zawierają jeszcze
  hospitalizacji, wykrywania, zamknięć ani kwarantanny. Dodajemy je wspólnie w M3.
- Nie szacujemy R_t. Iloraz liczby chorych z kolejnych dni nie zastępuje takiej estymacji.
- Testy weryfikują zgodność kodu z przyjętymi regułami. Walidacja wobec danych rzeczywistych
  i analiza wrażliwości należą do kolejnych etapów.
