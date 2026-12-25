# Stabilizacja wysokości podczas zaniku GPS

25 grudnia 2026 · ROS 2 Lyrical LTS · MuJoCo 3.8.1 · CF2X · PID · syntetyczna postać

**Wniosek z 147 lotów.** Dodatkowy barometr z estymacją dryfu obniżył średni RMSE wysokości o 29% na 27 nowych ziarnach. Korzyść zależy od wiarygodności odczytu. Po wymuszeniu przesunięcia o +40 cm błąd wzrósł we wszystkich 12 parach osobnej serii. Dlatego `ekf_baro` pozostaje opcją eksperymentalną. Nie zmieniliśmy ustawień domyślnych ani PX4.

## Skąd wziął się błąd w próbie 316

Punktem odniesienia jest [wersja 1.1.0](../v1.1/README.md), commit `95f3bf5`. Odtworzyliśmy wynik bazowego EKF przy tych samych nastawach. Tabela pokazuje RMSE wysokości w metrach. W każdej kolumnie zmienia się zestaw zakłóceń przy tym samym wietrze.

| Zakłócenia poza wiatrem | Bazowy EKF | Szum procesu z IMU | EKF z barometrem |
|---|---:|---:|---:|
| Brak | 0,082 | 0,096 | 0,076 |
| Brak GPS | 0,133 | 0,149 | 0,082 |
| Potrójny szum | 0,218 | 0,276 | 0,145 |
| Brak obrazu | 0,082 | 0,096 | 0,077 |
| Szum i brak GPS | 0,356 | 0,382 | 0,154 |
| Szum, brak GPS i brak obrazu | 0,356 | 0,382 | 0,154 |

![Wysokość i błąd estymacji podczas zaniku GPS i obrazu](comparison.svg)

W tej próbie problem powstał przed utratą obrazu. W 7,49 s bazowy filtr zawyżał pozycję Z o 0,649 m przy odchyleniu standardowym 0,329 m. Dron był 0,606 m poniżej celu. Z barometrem liczby wyniosły odpowiednio 0,127, 0,116 i 0,227 m. W 7,50 s innowacja pionowa GPS wyniosła −0,507 m i +0,018 m. Oba filtry przyjęły pomiar. Minimalny odstęp poziomy wzrósł z 3,424 do 3,505 m, a udział czasu FOLLOW z 71,86% do 74,00%.

[18 lotów](ablation.csv) · [Przebieg bazowy](trace-ekf.csv) · [Szum z IMU](trace-ekf_imu.csv) · [Barometr](trace-ekf_baro.csv)

## Porównanie na nowych ziarnach 500–526

Każdy z 27 przypadków ma wszystkie zakłócenia `combined`. Każdy filtr steruje osobnym lotem. Ziarno, światło, podmuchy, mnożnik szumu i opóźnienie obrazu są wspólne dla trójki. Trajektorie i piksele zależą od sterowania. Tabela podaje średnie po lotach oraz najmniejszy odstęp ze wszystkich lotów w danym wariancie.

| Wariant | RMSE wysokości [m] | RMSE estymaty Z [m] | RMSE odstępu [m] | Minimum XY [m] | FOLLOW | Naruszenia |
|---|---:|---:|---:|---:|---:|---:|
| `ekf` | 0,0941 | 0,0905 | 0,315 | 3,296 | 73,36% | 0/27 |
| `ekf_imu` | 0,0951 | 0,0836 | 0,292 | 3,301 | 73,81% | 0/27 |
| `ekf_baro` | 0,0668 | 0,0577 | 0,303 | 3,502 | 73,81% | 0/27 |

- Z barometrem błąd wysokości spadł w 21 parach, wzrósł w sześciu. Największe pogorszenie wyniosło 2,02 cm w próbie 501. Średnia różnica wynosi −2,73 cm. Orientacyjny przedział 95% od −4,32 do −1,34 cm pochodzi z 10 000 losowań bootstrap całych par ze zwracaniem, ziarno 316. Próbki 100 Hz w locie są skorelowane.
- Czas FOLLOW wzrósł tylko w próbie 522, w pozostałych się nie zmienił. RMSE odstępu wzrósł w 12 parach, w tym o 0,397 m w próbie 512. Przedział różnicy średnich dla odstępu obejmuje zero. Nie ma podstaw do deklarowania ogólnej poprawy śledzenia.
- W oknie bez GPS średni RMSE estymaty Z spadł z 0,092 do 0,055 m. Średnie odchylenie standardowe filtru spadło z 0,162 do 0,084 m. Pokrycie przedziałem ±2σ wyniosło 100% i 99,36%. W wybranej wcześniej trudnej próbie 316 było to tylko 13,33% i 66,67%. Sama średnia nie wystarcza do oceny wiarygodności filtru.

[81 lotów](holdout.csv) · [Średnie i przedziały różnic](summary.json)

## Co się dzieje przy awarii barometru

Osobna seria na ziarnach 600–611 obejmuje 12 czwórek. Do scenariusza `combined` dodaliśmy brak pomiaru barometru w czasie zaniku GPS lub przesunięcie wskazania od 6 do 11 s. Filtr nie otrzymuje informacji o przesunięciu. Losowanie szumu trwa również podczas przerwy.

| Wariant | Średni RMSE wysokości [m] | Pokrycie ±2σ bez GPS | Najmniejszy odstęp [m] |
|---|---:|---:|---:|
| Bazowy EKF | 0,085 | 100,0% | 3,385 |
| Barometr bez dodatkowej awarii | 0,064 | 95,7% | 3,687 |
| `baro_loss` | 0,072 | 98,1% | 3,554 |
| `baro_step`, +0,40 m | 0,244 | 21,6% | 3,355 |

W [48 lotach](stress.csv) nie stwierdzono przekroczeń sprawdzanych granic. Przy przesunięciu filtr odrzucił łącznie tylko dwie korekcje ze wszystkich źródeł w 12 lotach. Próg dla pojedynczej innowacji nie chroni skutecznie przed długotrwałym błędem. To najważniejsze ograniczenie wariantu z barometrem.

## Założenia i odtworzenie

- [Symulacja](../../drone_lab/experiment.py) trwa 12 s, sterowanie i pomiary IMU działają przy 100 Hz, GPS przy 10 Hz. Detekcja kamizelki z renderu RGB działa przy 4 Hz. Mnożniki PID wynoszą 0,85, 0,70 i 1,20. W `combined` szum rośnie trzykrotnie w przedziale [5, 11) s, nie ma GPS w [6, 7,5) s ani obrazu w [8, 10) s. Dane dotyczą jednego toru. Nie trenowano modelu AI.
- [Filtr](../../drone_lab/navigation.py) w trybie `ekf_imu` wyznacza wkłady do kowariancji z odchyleń akcelerometru i żyroskopu na próbkę, uwzględniając wspólny szum pozycji i prędkości. Wariant `ekf_baro` zachowuje bazowy model procesu i dodaje trzynasty stan. Wysokościomierz 20 Hz mierzy z + b + szum. Dryf b to stacjonarny proces Gaussa–Markowa o odchyleniu 0,10 m i stałej czasu 30 s. Biały szum ma bazowe odchylenie 0,08 m, mnożone przez skalę danego lotu i zakłócenia. Barometr ma osobny generator. Filtr zna rozkłady i skalę szumu, początkową wysokość oraz model dryfu. Nie zna realizacji dryfu. To uproszczenia korzystne dla filtru.
- Ocena obejmuje próbki od 5 s do końca lotu. RMSE wysokości dotyczy rzeczywistej wysokości w symulatorze względem 2,6 m. Błąd estymacji to estymata minus rzeczywista wysokość, a pokrycie to udział próbek z błędem bezwzględnym do 2σ po korekcjach. Naruszenie oznacza odstęp XY poniżej 3 m w dowolnym momencie lub wysokość poza otwartym przedziałem 1,8–3,4 m od 5 s. Brak naruszeń w tych lotach nie daje gwarancji bezpieczeństwa.
- Pliki `trace-*.csv` zachowują próbki co 50 ms oraz ostatnią przed powrotem GPS. Innowacja to pomiar minus prognoza przed daną korekcją. `gps_nis` dotyczy wektora XYZ, `baro_nis` pojedynczej wysokości. Odrzucamy kwadrat znormalizowanej innowacji powyżej 25. Puste pola oznaczają brak pomiaru. Kolumny `window_` w tabelach dotyczą przedziału od 6 do 7,5 s bez prawego końca.

```bash
make benchmark-altitude JOBS=4
# Tylko dodatkowe próby z awariami po zbudowaniu obrazu
docker compose --profile report run --rm --no-deps experiment \
  ros2 run drone_lab altitude --stress-only --out /reports/altitude --jobs 4
```

[Program porównawczy](../../drone_lab/altitude.py) zapisuje dane i wykres w `reports/altitude`. Przykład pracy węzłów na żywo poniżej pozwala sprawdzić temat ciśnienia. Harmonogram DDS, parametry obrazu i szum w tej demonstracji mogą różnić się od serii deterministycznej.

```bash
ESTIMATOR=ekf_baro SCENARIO=combined SEED=316 CONTROLLER=pid FOLLOW_XY=true \
  PID_SCALES=0.85,0.70,1.20 docker compose -f compose.compact.yaml up --build -d
./lab --compact ros2 topic echo --once /drone/baro
docker compose -f compose.compact.yaml down
```

### Weryfikacja lokalna

W odizolowanym kontenerze Lyrical zbudowaliśmy pakiet przez colcon. Przeszło 49 testów, w tym [regresja 316 i testy awarii](../../tests/test_altitude.py), oraz sześć dotychczasowych lotów kontrolnych PID, LQR i MPC. W uruchomieniu pięciu węzłów ROS 2 odczytaliśmy 30 próbek ciśnienia w trakcie 1,5 s bez GPS. Po powrocie GPS potwierdziliśmy odbiór pozycji. Zweryfikowaliśmy konfiguracje Compose. Serię 147 lotów wykonaliśmy osobno na CPU z renderowaniem EGL. Powtórzenie całej serii w tym samym środowisku dało identyczne pliki CSV, JSON i SVG.

## Źródła i decyzje badawcze

Sprawdzono 25 grudnia 2026. Daty przy preprintach dotyczą wskazanych wersji arXiv. Wyniki liczbowe powyżej pochodzą z własnych symulacji. Nie odtwarzaliśmy wyników autorów.

| Źródło pierwotne | Zastosowanie lub ograniczenie |
|---|---|
| [PX4, Barometer bias compensation, dokumentacja gałęzi main](https://docs.px4.io/main/en/advanced_config/tuning_the_ecl_ekf.html#barometer-bias-compensation) | EKF2 wykorzystuje wysokość GNSS jako odniesienie przy estymacji dryfu barometru. Stąd osobny stan w naszym filtrze. Stała czasowa i wariancje są założeniami eksperymentu CF2X. |
| [Q. Guo i in., LBDU-VIO, v1, 30.09.2026](https://arxiv.org/abs/2609.39125v1) oraz [Azhari i in., VeloBins, v1, 30.08.2026](https://arxiv.org/abs/2608.29720v1) | Pierwsza praca uczy dynamiki błędów IMU i niepewności, druga wyznacza prędkość i niepewność z rozkładu klas. Przed porównaniem z siecią sprawdziliśmy prosty model fizyczny oraz pokrycie ±2σ w oknie zaniku. |
| [Harandi, Adaptive Interconnection and Damping Assignment for a Class of UAVs, v1, 23.12.2026](https://arxiv.org/abs/2612.40033v1) | Autor bada stabilizację przy nieznanej masie i bezwładności. W tej serii pozostawiliśmy PID i parametry bryły bez zmian. Zmianę obciążenia należy badać osobno od błędów pomiaru. |
| [Z. Guo i in., Peekaboo, v1, 07.12.2026](https://arxiv.org/abs/2612.11224v1) | Autorzy rozdzielają poziomy widoczności oraz odzyskanie śledzenia. U nas przerwa w obrazie ma osobną próbę kontrolną. Brak klatek nie zastępuje testu częściowego zasłonięcia. |
| [Saccani i Fagiano, Multi-Trajectory MPC, v1, 23.11.2026](https://arxiv.org/abs/2611.30463v1) | Oddzielne trajektorie pozwalają rozdzielić planowanie celu i ograniczenia. Przed porównaniem takiego planera potrzebna jest scena z przeszkodami. W tym badaniu mierzymy odstęp i dokładność podążania oddzielnie. |
| [Wang i in., SPARE, v2, 08.12.2026](https://arxiv.org/abs/2612.11025v2) | Autorzy porównują sterowanie wspomagane przez uczenie ze wzmocnieniem z ogranicznikiem prędkości i bez niego. W naszych parach zabezpieczenie hamowania z 1.1.0 pozostaje takie samo, żeby nie przypisać jego działania filtrowi. |
| [Kabaoglu i Sariel, UAV-SEAD, v1, 14.02.2026](https://arxiv.org/abs/2602.13900v1) oraz [Ibrahim i in., Density Flow Matching, v1, 26.03.2026](https://arxiv.org/abs/2603.25982v1) | Pierwsza praca porządkuje anomalie estymacji, druga analizuje zmiany rozkładów w czasie na przykładzie kontroli orientacji statku kosmicznego. Wykorzystaliśmy wyłącznie opis problemu. Dane i awarie w repo są syntetyczne. |

## Następny eksperyment

Porównać bieżącą bramkę z detektorem utrzymującego się przesunięcia, opartym na sekwencji innowacji. Najpierw mierzyć fałszywe alarmy na poprawnych czujnikach, opóźnienie wykrycia oraz pominięte skoki obu znaków. Potem sprawdzić wpływ ewentualnego ograniczenia wagi pomiaru na RMSE wysokości, odstęp i FOLLOW. Weryfikację wykonać na nowych ziarnach i z różnymi momentami awarii względem zaniku GPS. Przypadki 316, 500–526 i 600–611 są już znane.
