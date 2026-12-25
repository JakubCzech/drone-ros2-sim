# Odzyskiwanie śledzenia po przerwie obrazu

25 grudnia 2026 · ROS 2 Lyrical LTS · MuJoCo 3.8.1 · CF2X · PID · jedna syntetyczna postać

**Gdy postać jest widoczna od razu, przesunięcie drugiej klatki przyspiesza powrót do FOLLOW o 150 ms bez dodatkowego renderowania.** Przy 200 ms niewidoczności ta sama zmiana opóźnia powrót o 250 ms. Porównanie dotyczy trybów eksperymentalnych przy 4 Hz. Domyślny tryb ROS 2 pozostaje przy 10 Hz.

![Mediana czasu odzyskania śledzenia po powrocie obrazu](recovery.svg)

## Co powodowało długą przerwę w próbach 714 i 728

Odłączenie barometru obniżyło estymatę wysokości poniżej 2,21 m. Sterownik przeszedł do HOLD. Ponowne sprawdzenie chwil ekspozycji i odbioru pokazało, że brakowało drugiego niezależnego pomiaru. Ponowne użycie tej samej klatki nie spełnia tego warunku.

| Ziarno | Przełączenie EKF | Wysokość znów powyżej progu | Powrót FOLLOW bez przerwy obrazu | Z przerwą 8–10 s przy `fixed` | Z przerwą przy `pair` |
|---|---:|---:|---:|---:|---:|
| 714 | 7,60 s | 7,90 s | 8,04 s | 10,29 s | 10,14 s |
| 728 | 7,80 s | 8,30 s | 8,49 s | 10,49 s | 10,34 s |

W próbie 714 klatka z 7,75 s dotarła o 7,79 s. W próbie 728 ta sama chwila ekspozycji poprzedzała zmianę filtru, a odczyt dotarł o 7,99 s. W obu lotach sterownik przeszedł do ACQUIRE po odzyskaniu wysokości, po czym pomiar utracił ważność o 8,55 s. Zachowaliśmy próg wysokości, maksymalny wiek obserwacji 0,8 s i wymaganie dwóch odrębnych detekcji. Zmieniliśmy wyłącznie rozkład ekspozycji. [Wybrane kroki próby 714](events-714.csv).

## Porównanie z równomiernym próbkowaniem

Po co najmniej 800 ms między klatkami `fixed` robi kolejne zdjęcie po 250 ms. `pair` przesuwa je na 100 ms, po czym wraca do pierwotnego harmonogramu od 500 ms. `burst` dodaje zdjęcie po 100 ms i zachowuje ekspozycję po 250 ms. W kolejnych 54 zestawach po trzy loty wszystkie warianty odzyskały stabilne śledzenie.

| Tryb | Klatek na lot | Mediana powrotu | Udział FOLLOW | Średni RMSE odstępu | Średni RMSE wysokości |
|---|---:|---:|---:|---:|---:|
| `fixed` | 40 | 470 ms | 71,62% | 0,357 m | 10,721 cm |
| `pair` | 40 | 320 ms | 73,76% | 0,350 m | 10,726 cm |
| `burst` | 41 | 320 ms | 73,63% | 0,350 m | 10,726 cm |

- Wariant `pair` przyspieszył powrót w 54/54 parach. Czas od pierwszej użytecznej klatki do stabilnego FOLLOW spadł z 250 do 100 ms. Różnica wynika wprost z harmonogramu w tych warunkach. Nie oznacza przyspieszenia inferencji ani mniejszego opóźnienia transmisji.
- RMSE odstępu dla `pair` spadł średnio o 7,1 mm, z orientacyjnym przedziałem 95% od 3,0 do 11,3 mm poprawy. W 15 parach wzrósł. RMSE wysokości wzrósł średnio o 0,053 mm. Najmniejszy odstęp wyniósł 3,159 m we wszystkich trzech grupach.
- Wariant `burst` był szybszy w 53/54 parach. W [próbie 836](events-836.csv) przy skoku barometru wrócił do FOLLOW o 10,34 s. Po przełączeniu filtru o 10,40 s [odchylenie pomiaru XY od prognozy](innovation836.csv) osiągnęło 1,318 m przy progu 1,263 m. Sterownik odrzucił pomiar o 10,74 s. Warunek stabilności spełnił dopiero od 11,24 s. W tym samym kroku `pair` miał odchylenie 1,042 m przy progu 1,510 m. Próg zależy od czasu między ekspozycjami.

## Gdy pierwsza klatka nie zawiera postaci

W dodatkowych próbach przy 80 ms niewidoczności `pair` i `fixed` uzyskały medianę 620 ms. `burst` uzyskał 370 ms dzięki obserwacjom po 100 i 250 ms. Przy 200 ms niewidoczności oba pierwsze zdjęcia `pair` były puste. Dopiero klatki po 500 i 750 ms umożliwiły potwierdzenie. Mediana wyniosła 870 ms wobec 620 ms dla pozostałych trybów. Porównujemy warianty w ramach każdej grupy. W grupach z niewidoczną postacią są inne ziarna i jedna chwila powrotu obrazu.

We wszystkich 232 lotach nie odnotowaliśmy odstępu poniżej 3 m, wysokości poza otwartym przedziałem 1,8–3,4 m od 5 s ani FOLLOW przy niespełnionym warunku estymowanej wysokości. Wynik dotyczy jednego toru w symulacji.

## Metoda i odtworzenie

1. [Próby 714 i 728](reference.csv) izolują wpływ skoku barometru i przerwy w dostawie obrazu. Dla każdego ziarna są dwa scenariusze, cztery loty ze stałym próbkowaniem z obrazem i bez niego w przedziale [8, 10) s oraz cztery z przyspieszonym potwierdzeniem po przerwie. W czterech powtórkach z przerwą dla `fixed` wszystkie 20 wspólnych pól odpowiada danym z [1.3.0](../v1.3/flights.csv), commit `8c997f0`.
2. [Seria porównawcza](holdout.csv) wykorzystuje 27 nowych ziaren 810–836. Dla każdego powtarzamy trzy harmonogramy i dwa scenariusze. W `combined` są podmuchy, trzykrotnie zwiększony szum od 5 do 11 s, brak GPS od 6 do 7,5 s oraz przerwa obrazu. W `baro_mid_up` dochodzi odchylenie barometru +40 cm od 6,5 do 11 s. Kamera przestaje dostarczać klatki na dwie sekundy od 7,35, 8 lub 8,65 s. Każda kombinacja początku przerwy, mnożnika szumu i opóźnienia obrazu (40, 120, 240 ms) występuje raz na scenariusz i tryb. [Przedziały 95%](summary.json) dla różnic średnich wyznaczamy przez 10 000 losowań bootstrap po ziarnach, zachowując razem obie wersje zakłóceń.
3. W [próbach z niewidoczną postacią](occlusion.csv) kamera wraca o 10 s, a model postaci pozostaje poza obrazem przez 80 lub 200 ms. W tych dodatkowych 54 lotach używamy dziewięciu innych ziaren i `baro_mid_up`. To kontrolowane zniknięcie całej postaci. Nie symulujemy częściowego zasłonięcia.
4. Wszystkie loty trwają 12 s. Filtr `ekf_guard` i sterowanie pracują przy 100 Hz, PID używa mnożników 0,85 / 0,70 / 1,20. Detektor kamizelki dostaje piksele renderu RGB. Harmonogram używa wyłącznie bieżącej dostępności kamery oraz historii czasu. Nie zna chwili zakończenia przerwy, pozycji postaci ani stanu filtru. Nie trenowaliśmy sieci.
5. `ready_s` to pierwszy krok, w którym sterownik ma widoczną postać z nowej ekspozycji i estymowaną wysokość powyżej 2,21 m. `locked_s` oznacza początek co najmniej 50 kolejnych kroków FOLLOW po dwóch różnych ekspozycjach po przerwie. `recovery_s` mierzy czas od końca przerwy do `locked_s`, a `confirmation_s` czas od `ready_s`. Brak powrotu daje puste pole. Mediany obejmują tylko udane powroty, liczebność jest podana osobno. RMSE wysokości względem 2,6 m, RMSE odstępu względem 4 m i udział FOLLOW liczymy od 5 s.

```bash
make benchmark-recovery JOBS=4
# Po zbudowaniu obrazu można powtórzyć tylko próby z ukrytą postacią
docker compose --profile report run --rm --no-deps experiment \
  ros2 run drone_lab recovery_eval --occlusion-only --jobs 2 --out /reports/recovery
# Pełne ślady 100 Hz dla wybranego ziarna
docker compose --profile report run --rm --no-deps experiment \
  ros2 run drone_lab recovery_eval --replay 714 --jobs 3 --out /reports/recovery
```

[Uruchomienie kamery w ROS 2](../experiments.md#odzyskanie-śledzenia-po-przerwie-obrazu) · [Program eksperymentu](../../drone_lab/recovery_eval.py) · [Harmonogram](../../drone_lab/cadence.py) · [Testy](../../tests/test_recovery.py)

## Przegląd badań

Daty dotyczą wskazanych wersji preprintów arXiv, sprawdzonych 25 grudnia 2026. Wyniki liczbowe w raporcie pochodzą z naszego symulatora.

| Źródło | Wniosek dla projektu |
|---|---|
| [Tang i in., FlexTrack, v1, 16.12.2026](https://arxiv.org/abs/2612.26504v1) | Autorzy sterują próbkowaniem u źródła ze sprzężeniem zwrotnym z trackera. Wcześniej [ocenialiśmy pomijanie detekcji offline](../v1.1/README.md). Tu zmieniamy moment renderowania podczas lotu i liczymy faktyczne klatki. Reguła jest deterministyczna, bez kontrolera Mamba. |
| [J. Xiao i in., Continuous Ground-Truth Construction and a Recovery Policy…, v3, 04.12.2026](https://arxiv.org/abs/2610.11096v3) | Autorzy mierzą odzyskanie śledzenia przy utracie widoczności na granicy wody i powietrza. W naszej scenie oddzielamy brak klatek od braku postaci i mierzymy opóźnienie na osi czasu symulacji. |
| [Jacinto i in., PF-MPPI, v1, 20.12.2026](https://arxiv.org/abs/2612.33497v1) | Planer uwzględnia niepewność ruchu, widoczność i bezpieczeństwo. Sprawdzamy odstęp razem z odzyskaniem śledzenia. Nie używamy planera MPPI ani prognoz do zastąpienia brakującej detekcji. |
| [Li i in., UAV-CinePilot, v1, 29.11.2026](https://arxiv.org/abs/2611.39384v1) | Testy modeli sterujących kamerą w pętli zamkniętej rozdzielają utrzymanie obiektu w obrazie i jakość ruchu. U nas czas FOLLOW nie mierzy poprawności kadru ani tożsamości postaci. |
| [Lei i in., Quadrotor External-Wrench Estimation via Physically Structured Residual Learning, v2, 12.12.2026](https://arxiv.org/abs/2612.03394v2) | Błąd modelu napędu może być mylony z zewnętrznym obciążeniem. Zachowujemy tę samą dynamikę napędów i przebieg podmuchów w porównywanych lotach. Nie przenosimy wniosków na inne modele dronów. |

## Weryfikacja i następny eksperyment

Lokalnie oraz w izolowanym kontenerze ROS 2 Lyrical przeszło 66 testów. Sprawdzono cztery konfiguracje Compose. W kontenerze odtworzyliśmy też osiem lotów dla 714. Przy skoku barometru i przerwie obrazu czas powrotu wyniósł 290 ms dla `fixed` i 140 ms dla `pair`. W dwóch uruchomieniach pięciu węzłów ROS 2 na żywo dla 605 odstęp między pierwszymi ekspozycjami po wznowieniu przy `pair` wyniósł 160 i 110 ms czasu symulacji. Zaplanowane 100 ms jest celem. Wykonanie zależy od czasu renderowania oraz dostarczenia odometrii przez DDS.

Serię 232 lotów wykonaliśmy lokalnie na CPU z renderowaniem EGL. Powtórki poleceniem `--replay` dla 714 i 836 dały identyczne wiersze wszystkich 14 lotów. Pliki zdarzeń zawierają próbki od 7,30 s co 100 ms oraz chwile ekspozycji, odbioru nowych obserwacji i zmian stanu. Osobny odczyt innowacji z trzech powtórek 836 rejestruje korekcje obserwatora pozycji postaci od 10 s. Brak liczby przy pierwszym pomiarze oznacza inicjalizację.

Następny eksperyment powinien sprawdzić wybór kolejnej chwili ekspozycji na podstawie wyniku detekcji dostępnego przed jej terminem. Przy opóźnieniu 240 ms wynik klatki z 100 ms po wznowieniu jest jeszcze nieznany w 250 ms. Algorytm musi podjąć decyzję bez niego. Warto porównać czas stabilnego powrotu i liczbę klatek dla różnych długości niewidoczności oraz zbadać odrzucenie z próby 836 przy niezmienionych progach. W nowej serii trzeba oddzielić moment powrotu obrazu od chwili pojawienia się postaci i użyć ziaren spoza 714, 728, 810–836 oraz serii 900–926.
