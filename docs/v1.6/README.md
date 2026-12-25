# Powrót do śledzenia po blokadzie wysokości

25 grudnia 2026 · ROS 2 Lyrical LTS · MuJoCo 3.8.1 · Crazyflie 2.x · PID

**Przy sygnale dostarczonym po 10 ms mediana czasu od odblokowania wysokości do stabilnego FOLLOW zmalała z 240 do 180 ms.** W 23 przypadkach wymagających reakcji kamera z trybem `resume` pomogła w 16, nie zmieniła czasu w pięciu i wydłużyła go w dwóch. W 31 pozostałych zestawach nie było takiego zdarzenia i przebieg był zgodny z wersją bazową. Wynik dotyczy eksperymentalnego próbkowania przy 4 Hz.

| Opóźnienie sygnału | Mediana w serii głównej (12) | Mediana w drugiej serii (11) | Mediana łącznie (23) | Dwie nowe ekspozycje i stabilny FOLLOW (23) | Klatki w 54 lotach |
|---|---:|---:|---:|---:|---:|
| Bez sygnału, `feedback` | 225 ms | 410 ms | 240 ms | 560 ms | 2592 |
| 10 ms | 165 ms | 180 ms | 180 ms | 340 ms | 2626 |
| 60 ms | 230 ms | 250 ms | 250 ms | 390 ms | 2622 |
| 100 ms | 225 ms | 410 ms | 240 ms | 560 ms | 2592 |

- **Koszt szybszej reakcji** wyniósł 34 dodatkowe klatki przy 10 ms (+1,31%). W całych 54 lotach udział FOLLOW od 5 s wzrósł z 95,54% do 96,05%, średni RMSE odstępu zmalał z 0,298 do 0,291 m, a średni RMSE wysokości pozostał na poziomie 0,143 m.
- Średnia poprawa w 23 parach z przerwaniem FOLLOW wyniosła 84 ms przy 10 ms i 32 ms przy 60 ms. Orientacyjne przedziały 95% to odpowiednio [47, 128] i [−1, 70] ms. Użyto 10 000 losowań ze zwracaniem po ziarnach z przerwaniem, różnicy `feedback − resume` zaokrąglonej do ms i generatora NumPy z ziarnem 1215. Mała liczba przerwań i rozbieżność serii ograniczają wnioski dla 60 ms.
- Przy 100 ms kamera odrzuciła wszystkie 23 sygnały. Wyniki lotów odpowiadają bazie. Przy 10 i 60 ms sterownik zignorował odpowiednio siedem i trzy spóźnione wyniki detekcji. Opóźnienie sygnału z lotu i opóźnienie przetwarzania obrazu są niezależnymi parametrami.
- We wszystkich **224 lotach** minimalna odległość pozioma wyniosła 3,162 m przy wymaganych 3 m. Od 5 s wysokość modelu pozostawała w otwartym przedziale 1,8–3,4 m. Nie wystąpił FOLLOW przy niespełnionym warunku estymowanej wysokości.

## Dwie próby wyjaśniające wynik

![Przebieg blokad wysokości, ekspozycji i trybów sterownika](resume.svg)

W [próbie 1099](reference.csv) detekcja zajmuje w modelu 120 ms. Kamera wraca w 10 s, a filtr wysokości przełącza się w 10,30 s. Po odblokowaniu w 10,40 s [wersja bazowa](1099-feedback-0.csv) robi zdjęcia w 10,50 i 10,75 s. Wariant [`resume` z sygnałem po 10 ms](1099-resume-1.csv) robi je w 10,41 i 10,51 s. Czas do stabilnego FOLLOW spada **z 470 do 230 ms** od odblokowania i z 870 do 630 ms od powrotu obrazu. Liczba zdjęć wzrasta z 40 do 41. Przy sygnale po 60 ms powrót od odblokowania trwa 280 ms. Po 100 ms sygnał jest już nieważny. W próbie 836 blokada nie wystąpiła i wszystkie cztery warianty odzyskały FOLLOW po 340 ms od powrotu obrazu.

W próbie 1235 wysokość przekracza próg w 9,67 s, ale filtr wskazuje ponowne zejście poniżej progu po 30 i 130 ms. [Wcześniejsze zdjęcie](1235-resume-1.csv) z 9,68 s dociera w 9,72 s przed wynikiem zdjęcia z 9,50 s, który sterownik ignoruje. Dopiero od 9,92 s warunek wysokości jest stale spełniony. Nowy rozkład ekspozycji opóźnia stabilny FOLLOW z [10,04 s](1235-feedback-0.csv) do 10,13 s. Kolejność odbioru i powtórna blokada zmieniły się względem idealnego przypadku 1099. Samo odwrócenie kolejności nie wyjaśnia całej różnicy.

## Jak działa próba

- [Sterownik](../../drone_lab/flight.py) wysyła znacznik czasu, gdy po utracie FOLLOW z powodu wysokości znów spełnia warunek powyżej 2,21 m. Blokada musi trwać krócej niż 800 ms. [Kamera](../../drone_lab/cadence.py) używa sygnału młodszego niż 100 ms. Zmienia terminy dwóch kolejnych ekspozycji lub jednej, jeśli pierwsza już nastąpiła. Minimalny odstęp wynosi 100 ms. Po parze kamera znów pracuje co 250 ms. Progi, obserwator XY, regulator PID i filtr `ekf_guard` pozostają bez zmian. Domyślna kamera ROS 2 nadal pracuje przy 10 Hz.
- [Seria główna](flights.csv) obejmuje ziarna 1215–1241. Po jej rozpoczęciu dodaliśmy [drugą serię](validation.csv) na kolejnych 27 ziarnach 1242–1268, zachowując te same parametry. Każde ziarno daje cztery loty po 12 s. W scenariuszu `baro_mid_up` występują podmuchy, szum czujników, utrata GPS i odchylenie barometru +40 cm. Kamera działa przez cały lot, aby wyodrębnić wpływ wysokości. Tylko osiem lotów referencyjnych 1099 i 836 powtarza przerwę obrazu od 8 do 10 s i stałe opóźnienia z wersji 1.5.
- W obu seriach opóźnienie obrazu jest losowane równomiernie od 40 do 280 ms w krokach po 10 ms. Dla danego ziarna ten sam moment zdjęcia ma identyczne opóźnienie we wszystkich wariantach. Kamera nie zna przyszłych opóźnień. Kolejka wydaje wyniki w kolejności dostarczenia. Sterownik zachowuje najnowszy znacznik ekspozycji. Pole `stale_results` liczy wyniki starsze od już odebranego. Sygnał z węzła lotu ma osobne opóźnienie 10, 60 lub 100 ms i jest przetwarzany przed decyzją o zdjęciu w danym kroku.
- `stable_s` mierzy czas od pierwszego odblokowania do początku co najmniej 500 ms ciągłego FOLLOW. Uwzględnia detekcje będące już w drodze. Dodatkowa miara `fresh_pair_s` wymaga także dwóch różnych widocznych ekspozycji od chwili odblokowania. W lotach bez sygnału pola pozostają puste. Udział FOLLOW i błędy lotu liczymy od 5 s, klatki i minimalny odstęp za cały lot. Symulujemy jedną postać z kamizelką, jeden tor i detekcję `vest` na pikselach RGB. Nie trenowaliśmy sieci.

## Odtwarzanie

```bash
make benchmark-resume JOBS=4
# Po zbudowaniu obrazu, tylko powtórki 1099 i 836
docker compose --profile report run --rm --no-deps experiment \
  ros2 run drone_lab resume_eval --reference-only --jobs 2 --out /reports/resume
# Szczegóły wybranego ziarna z zakresu 1215–1268
docker compose --profile report run --rm --no-deps experiment \
  ros2 run drone_lab resume_eval --replay 1235 --jobs 2 --out /reports/resume
```

[Uruchomienie w ROS 2](../experiments.md#reakcja-kamery-na-odblokowanie-wysokości) · [Kod eksperymentu](../../drone_lab/resume_eval.py) · [Testy](../../tests/test_resume.py) · [Test połączenia węzłów](../../tests/test_resume_ros.py) · [Wyniki pierwszej serii](summary.json) · [Wyniki drugiej serii](validation.json)

## Dziennik badań

Daty i abstrakty autorów sprawdzono 25 grudnia 2026 na stronach wskazanych wersji v1 preprintów arXiv. Wnioski z lektury posłużyły do zaplanowania testów. Wszystkie podane czasy lotu pochodzą z naszych symulacji.

| Praca | Zastosowanie w eksperymencie |
|---|---|
| [Mitsuhashi i Sasahara, Monotonicity in Sensor Scheduling, 24.12.2026](https://arxiv.org/abs/2612.40096v1) | Autorzy wiążą koszt pomiaru z czasem od ostatniej udanej transmisji i potwierdzeniami. U nas liczymy koszt dodatkowych ekspozycji i sprawdzamy ważność informacji zwrotnej. Próg 100 ms jest hipotezą projektową. |
| [Zhu i Zhang, SEER, 05.12.2026](https://arxiv.org/abs/2612.09158v1) | Zmiana estymowanego stanu uruchamia ponowne planowanie w modelach robotycznych. Przenosimy tę zasadę na planowanie ekspozycji. Zdarzenie nie upoważnia sterownika do pominięcia potwierdzenia detekcji. |
| [Mecham i van Breugel, Leveraging Overlapping State Estimates, 09.12.2026](https://arxiv.org/abs/2612.15287v1) | Ocena awarii czujnika zależy od niepewności estymaty. Oddzielamy alarm barometru od faktycznego przerwania śledzenia. W danych zachowujemy błąd estymacji i pokrycie przedziału ±2σ. |
| [Tang i in., LatentTrack, 22.12.2026](https://arxiv.org/abs/2612.37273v1) | Model rozróżnia historię celu i postęp śledzenia. Sprawdzamy oddzielnie dostępność nowych obserwacji oraz stan pętli sterowania. Nie badamy rozpoznawania tożsamości. |
| [Ye i in., Follow-Bench 2.0, 24.11.2026](https://arxiv.org/abs/2611.32579v1) | Testowanie percepcji i planowania w zamkniętej pętli uzasadnia równoczesny pomiar czasu powrotu, odstępu i jakości ruchu. |
| [Singh, Simulator-to-Simulator Gap of Learned Quadrotor Swarms, 21.12.2026](https://arxiv.org/abs/2612.34739v1) | Model napędu i ograniczenia regulatora mogą zmieniać porównania między symulatorami. Utrzymujemy wspólny model CF2X i nie przenosimy wyniku na X500. |
| [Sah i Keshavan, Exact Input Coupling with Bounded Drift Residuals, 17.12.2026](https://arxiv.org/abs/2612.28474v1) | Błędy modelu dynamiki zależą od warunków ruchu. Do porównania stabilizacji zachowaliśmy ten sam regulator i mierzymy również błąd wysokości. |

## Weryfikacja i następny eksperyment

W izolowanym kontenerze ROS 2 Lyrical przeszło 86 testów, w tym komunikacja sterownika z kamerą przez DDS. Poza ROS przeszły 84 testy, dwa wymagające ROS pominięto. Sprawdziliśmy cztery konfiguracje Compose. Loty referencyjne w kontenerze odtworzyły czasy z serii lokalnej. Dla obu prób bazowych 23 wspólne pola i czas odzyskania FOLLOW po powrocie obrazu zgadzają się z wersją 1.5. Powtórka 1235 odtworzyła wszystkie cztery wiersze wyników.

W dwóch uruchomieniach pięciu węzłów na żywo dla ziarna 714 sterownik zgłosił odblokowanie w 7,90 s. Podczas równoległych obliczeń kamera rozpatrzyła sygnał w 8,02 s i odrzuciła go jako spóźniony. W drugim uruchomieniu podjęła decyzję i zrobiła zdjęcie w 7,91 s. Symulowana przerwa obrazu od 8 do 10 s uniemożliwiła wykonanie drugiego zdjęcia w 8,01 s. Są to czasy symulacji. Z dwóch uruchomień nie można wyznaczyć częstości opóźnień.

**Kolejny eksperyment** porówna natychmiastowy sygnał z wymaganiem kilku kolejnych poprawnych estymat wysokości przed przyspieszeniem kamery. Warto osobno zmierzyć powtórne blokady jak w 1235, spóźnione komunikaty i nieukończone pary zdjęć jak w 714. Próg wysokości i warunki FOLLOW pozostają wspólne.
