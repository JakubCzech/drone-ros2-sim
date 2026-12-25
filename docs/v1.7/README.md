# Ile odczytów wysokości powinno uruchamiać kamerę?

25 grudnia 2026 · ROS 2 Lyrical LTS · MuJoCo 3.8.1 · Crazyflie 2.x · PID

**Pozostawiamy jeden odczyt.** Osiem kolejnych odczytów zmniejszyło liczbę przedwczesnych sygnałów z 4 do 1. W 11 z 19 porównań powrót do stabilnego FOLLOW trwał jednak dłużej. Liczba ponownych blokad wysokości wyniosła siedem przy każdym ustawieniu. Dłuższe oczekiwanie zmienia czas wykonania zdjęć, a sterownik przez cały czas sam sprawdza warunki lotu.

| Odczyty | Przedwczesne / wysłane | Mediana I (14) | Mediana II (5) | Mediana łącznie (19) | Mediana z dwiema nowymi klatkami (19) | Klatki w 54 lotach |
|---|---:|---:|---:|---:|---:|---:|
| 1, baza z [wersji 1.6](../v1.6/README.md) | 4 / 19 | 160 ms | 190 ms | 170 ms | 330 ms | 2618 |
| 4 | 3 / 18 | 185 ms | 190 ms | 190 ms | 400 ms | 2618 |
| 8 | 1 / 18 | 260 ms | 210 ms | 240 ms | 400 ms | 2619 |

- W 35 z 54 zestawów nie doszło do odblokowania po utracie FOLLOW. Wyniki tych lotów były jednakowe dla trzech ustawień. W próbie 1372 FOLLOW wrócił już po 20 ms, więc przy 4 i 8 odczytach sterownik anulował oczekujący sygnał.
- Cztery odczyty skróciły czas w 4 parach, wydłużyły w 11 i pozostawiły bez zmian w 4. Przy ośmiu było to odpowiednio 5, 11 i 3. Średnia różnica względem bazy wyniosła +10 i +26 ms. Orientacyjne przedziały 95% wyniosły [−63, 64] i [−57, 103] ms. W obu przypadkach dane dopuszczają poprawę i pogorszenie. Losowano ze zwracaniem 19 różnic zaokrąglonych do ms, 10 000 razy, z generatorem NumPy `default_rng(1350)`, po czym wzięto percentyle 2,5 i 97,5 średnich.
- Udział FOLLOW od 5 s wyniósł kolejno 96,57%, 96,52% i 96,44%. Średni RMSE odstępu wyniósł 0,309, 0,309 i 0,315 m, a wysokości po zaokrągleniu 0,137 m w każdym wariancie. We wszystkich **213 lotach** minimalny odstęp poziomy wyniósł 3,238 m przy wymaganych 3 m. Od 5 s wysokość mieściła się w otwartym przedziale 1,8–3,4 m. Nie wystąpił FOLLOW przy zablokowanej wysokości.

## Dlaczego opóźnienie pomaga tylko czasami?

![Przyjęcie i odrzucenie pomiaru pozycji przy zmianie terminu zdjęcia](innovation.svg)

[Filtr pozycji](../../drone_lab/follow.py) porównuje odległość pomiaru od przewidywanej pozycji XY z progiem `0,85 + 1,65 × Δt` w metrach. Δt to odstęp między ekspozycjami w sekundach. Po przekroczeniu progu filtr usuwa historię i potrzebuje kolejnych zgodnych obserwacji.

- **1350** · Odległość od prognozy pozostaje bliska 1,38 m. Odstęp między zdjęciami rośnie z [310 ms](1350-d1-n1.csv) do [340 ms](1350-d1-n4.csv). Próg rośnie na tyle, że filtr przyjmuje pomiar. Powrót skraca się z 780 do 240 ms, choć wysokość ani razu nie zablokowała się ponownie.
- **1353** · W obu wariantach detekcja z 8,00 s dociera w 8,22 s. Poprzednie zdjęcie pochodzi odpowiednio z [7,90 s](1353-d1-n1.csv) i [7,75 s](1353-d1-n4.csv). W drugim przypadku filtr odrzuca pomiar, a powrót wydłuża się z 330 do 510 ms mimo uniknięcia przedwczesnego sygnału.

[Zapis korekt XY](innovations.csv) obejmuje 7,60–8,70 s. [Skrypt diagnostyczny](diagnose.py) obserwuje sześć powtórek i porównuje ich czasy z serią główną. W [27 dodatkowych lotach](fixed.csv) ustawiono opóźnienia detektora na 40, 120 lub 240 ms dla prób 1235, 1350 i 1353. Przy stałym opóźnieniu 120 ms w próbie 1350 cztery odczyty wydłużyły powrót z 480 do 510 ms. Zmianie uległy również detekcje sprzed odblokowania. Te wybrane po analizie przypadki służą diagnostyce i są wyłączone z tabeli.

## Metoda i kontrola wyników

[Seria I](flights.csv) obejmuje ziarna 1350–1376, a [seria II](validation.csv) ziarna 1377–1403. Każdy zestaw powtórzono trzy razy z różnymi ustawieniami `RESUME_CONFIRM_TICKS`. To 162 loty po 12 s z jedną syntetyczną postacią, detektorem kamizelki na obrazach RGB, kamerą `resume` 4 Hz, PID (0,85 / 0,70 / 1,20) i `ekf_guard`. W scenariuszu `baro_mid_up` działają wiatr i szum, GPS zanika od 6 do 7,5 s, a błąd barometru wynosi +40 cm od 6,5 do 11 s. Obraz jest dostępny przez całą serię. Opóźnienie detekcji losujemy równomiernie od 40 do 280 ms co 10 ms, wspólnie dla identycznego ziarna i czasu ekspozycji. Sygnał z węzła lotu dociera po 10 ms.

- Zegar startuje przy pierwszej estymacie powyżej 2,21 m po przerwaniu FOLLOW przez blokadę wysokości. Każdy wariant ma ten sam punkt startowy. `stable_s` mierzy czas do początku ciągłego FOLLOW przez 0,5 s. `fresh_pair_s` dodatkowo wymaga dwóch różnych detekcji ze zdjęć wykonanych od odblokowania. Puste pole oznacza brak zdarzenia.
- `early_signals` liczymy po locie, jeśli w ciągu 100 ms od wysłania wysokość znów nie spełnia warunku. `relapses` liczy ponowne blokady w ciągu 500 ms od pierwszego odblokowania. Powiadomienie wygasa po 100 ms. Oczekiwanie na potwierdzenie kończy się najpóźniej 800 ms po przerwaniu.
- [24 loty referencyjne](reference.csv) sprawdzają sygnały po 10 i 100 ms. W próbie 1235 przy 10 ms po dwóch ponownych blokadach powrót trwał [460](1235-d1-n1.csv), [410](1235-d1-n4.csv) i [370 ms](1235-d1-n8.csv). W 1099 wyniósł 230, 260 i 300 ms. W próbach 1099, 714 i 836 występuje przerwa obrazu od 8 do 10 s. W [714](714-d1-n4.csv) przy 10 ms każda zamówiona para pozostała niepełna. FOLLOW wrócił po 50–120 ms, ale dwa nowe zdjęcia z detekcjami i stabilny FOLLOW wymagały 2,25–2,32 s. W 836 brak odblokowania, a powrót po przerwie obrazu trwał 340 ms.
- Sześć wierszy bazowych zgadza się w 34 wspólnych polach z wersją 1.6. W kontenerze ROS 2 Lyrical powtórzono 24 loty referencyjne i potwierdzono zgodność 15 pól. W sześciu dodatkowych powtórkach uzyskano zgodność wszystkich 30 wpisów z pomiarami XY. Przeszło 95 testów, w tym komunikacja przez DDS. Poza ROS przeszły 92 testy, trzy pominięto. Sprawdzono cztery konfiguracje Compose.
- W pojedynczym uruchomieniu pięciu węzłów dla 714 z czterema odczytami filtr odizolował barometr w 7,60 s. Kamera zarejestrowała sygnał i zdjęcie w 7,93 s. Po przerwie pierwsze detekcje pochodziły z 10,13 i 10,25 s. Czasy węzłów zależą od obciążenia komputera.

## Odtwarzanie

```bash
make benchmark-confirmation JOBS=4
# Po zbudowaniu obrazu można powtórzyć pojedyncze ziarno albo pomiary XY
docker compose --profile report run --rm --no-deps experiment \
  ros2 run drone_lab confirmation_eval --replay 1350 --jobs 2 --out /reports/confirmation
docker compose --profile report run --rm --no-deps -v "$PWD/docs/v1.7:/diag:ro" experiment \
  python /diag/diagnose.py --out /reports/confirmation/innovations.csv
```

[Uruchomienie w ROS 2](../experiments.md#reakcja-kamery-na-odblokowanie-wysokości) · [Kod](../../drone_lab/confirmation_eval.py) · [Testy](../../tests/test_confirmation.py) · [DDS](../../tests/test_resume_ros.py) · [Statystyki I](flights.json) · [Statystyki II](validation.json)

## Dziennik badań

25 grudnia 2026 sprawdzono daty pierwszych wersji i abstrakty autorów w arXiv. To preprinty. Poniżej oddzielamy ich temat od decyzji dotyczących naszego eksperymentu. W tej iteracji nie trenowaliśmy modelu AI.

| Źródło pierwotne | Wniosek dla symulacji |
|---|---|
| [D’Angelo i in., Not Losing Your Way, 05.11.2026](https://arxiv.org/abs/2611.07687v1) | Potwierdzenie w czasie i histereza wyzwalają interwencję przy dryfie odometrii wizualno-inercyjnej. Wyodrębniliśmy samo potwierdzenie, aby zmierzyć koszt czekania w przypadku 1235. |
| [Iotti i in., SG-ODOM, 16.11.2026](https://arxiv.org/abs/2611.20710v1) | W odometrii robotów kroczących kontakt może poprzedzać stabilizację. W symulacji sprawdzamy ważność zdarzenia przez kilka kolejnych próbek i ograniczamy czas oczekiwania. |
| [Roberts i in., CalibTrack, 24.11.2026](https://arxiv.org/abs/2611.32500v1) | Autorzy uczą model kowariancji osobno dla każdej detekcji wielokamerowej. Nasz filtr używa uproszczonego progu zależnego od czasu. Zapis odchyleń XY pozwala ocenić, jak reaguje na zmianę zdjęć. |
| [Kang i Yun, Adaptive Sensing, 09.12.2026](https://arxiv.org/abs/2612.14359v1) | W uczeniu wieloagentowym wybór obserwacji jest odrębną decyzją. U nas zmieniamy harmonogram zdjęć przy stałym regulatorze. |
| [Nguyen i in., Encoder-only Efficient UAV Control, 29.11.2026](https://arxiv.org/abs/2611.40010v1) | Planowanie z modelem dynamiki i niepewnością wymaga oceny kosztu obliczeń. Liczymy ekspozycje i mierzymy czas reakcji. Liczba zdjęć jest tylko przybliżeniem obciążenia. |
| [Zhai i in., SkyWard, 22.12.2026](https://arxiv.org/abs/2612.36200v1) | Autorzy badają wpływ obrazu i geometrii na przewidywanie ryzyka oraz zmianę trasy. Osobno badamy efekt decyzji filtra i wynik całej pętli symulacji. |
| [Zheng i in., DA-PHNO, 17.12.2026](https://arxiv.org/abs/2612.28078v1) | Neuronowy model dynamiki uwzględnia zaburzenia od wiatru. W porównywanych lotach wymuszenia wiatru są wspólne dla danego ziarna. |
| [Harandi, Adaptive Interconnection and Damping Assignment, 23.12.2026](https://arxiv.org/abs/2612.40033v1) | Praca o stabilizacji zawisu przy niepewności parametrów uzasadnia osobne badanie dynamiki. Zachowaliśmy stały model drona i mierzyliśmy błąd wysokości. |

**Następny eksperyment** sprawdzi w zapisach z symulacji, czy filtr częściej odrzuca pozycję, gdy dwie ekspozycje przypadają po przeciwnych stronach przełączenia estymatora wysokości. Porównamy błąd XY względem znanej pozycji syntetycznej postaci, odstępy między zdjęciami i odsetek odrzuceń w 1350, 1353 oraz na nowych ziarnach. Progi sterownika pozostaną stałe.
