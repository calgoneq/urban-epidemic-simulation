**Stan projektu**

Działają silnik godzinowy, miasto z rytmem dobowym (L-01), polityka stała i okresowa
(K-01) oraz obserwacje W-04. Przykład opieki można uruchomić przez
`python main.py --config configs/health_demo.json`. Wyniki zawierają dane do
reguł Karola i wykresów Mishy. Scenariusz `configs/households_demo.json` uruchamia izolację,
kwarantannę domowników i pomiar opuszczonych godzin pracy lub szkoły. Zmęczenie restrykcjami, panel oraz porównanie
strategii pozostają w planie zespołu.

Kontrolny wynik domyślnego przebiegu dla zapisanych zależności i seed=42:
S=66, E=0, I=0, R=434; 429 nowych zakażeń poza 5 początkowymi I.
To wynik testowy modelu demonstracyjnego, nie obserwacja medyczna.

Workflow `Tests` sprawdza PR-y i zmiany na main: Python 3.11/3.12/3.13 na Linux oraz
Python 3.12 na Windows. Obejmuje instalację zależności, testy i krótki przebieg z wykresem.
Zbiorczy status `CI` przechodzi tylko wtedy, gdy wszystkie środowiska zakończą się sukcesem.
Wyniki sprawdzeń są dostępne w zakładce
[Actions](https://github.com/calgoneq/urban-epidemic-simulation/actions).
