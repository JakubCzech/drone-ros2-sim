# Porównanie regulatorów i estymacja stanu

## Uruchomienie

Z katalogu głównego zbuduj obraz i uruchom serię 15 lotów. Aktywny serwer ROS ani fizyczny dron nie są potrzebne. Opcjonalny serwis generuje własne klatki RGB, integruje ten sam model MuJoCo i wywołuje te same klasy sterowania i nawigacji co węzły ROS.

```bash
docker compose build simulator
docker compose --profile report run --rm experiment
```

Otwórz lokalny plik `reports/index.html`. Przyciski zmieniają scenariusz, a pola wyboru ukrywają wybrane krzywe. Obok powstają `summary.csv`, `summary.json` i pliki CSV z przebiegami w 100 Hz. Kolejny przebieg nadpisuje pliki o tych samych nazwach. Dla oddzielnego eksperymentu wybierz osobny katalog.

```bash
docker compose --profile report run --rm experiment \
  ros2 run drone_lab experiment --scenario combined --duration 24 \
  --seed 123 --estimator truth --out /reports/truth-123
```

Można pobrać [przykładowy raport HTML](results/index.html) oraz [dane JSON](results/summary.json). Każdy punkt poniżej pochodzi z jednego lotu. Warto powtórzyć serię z kilkoma ziarnami, zanim wybierzesz nastawy.

![Wyniki scenariusza łączonego](results/combined.png)

### Jak czytać wyniki

Jeden lot trwa domyślnie 16 s. Od 5. sekundy do końca liczymy pierwiastek średniej kwadratów błędu (RMSE). Próbki obejmują też chwile po utracie detekcji. Obraz w raporcie jest renderowany przy 5 Hz, pomiar z kamizelki dociera po 100 ms czasu symulacji. Regulator dostaje dwie kolejne obserwacje przed przejściem do FOLLOW. Pozycja postaci ze sceny służy wyłącznie do generowania obrazu i oceny wyników.

- Wysokość jest mierzona względem 2,6 m. Odległość XY to poziomy dystans od postaci względem 4 m. Oś Y mierzy różnicę położeń wzdłuż pasa.
- Nawigacja 3D mierzy normę różnicy między estymatą pozycji a pozycją rzeczywistą w symulatorze. W wariancie `truth` wynosi zero z definicji.
- Czas FOLLOW to odsetek próbek z aktywnym podążaniem. Nie jest miarą poprawności detekcji.
- Ruch w osi Y może być opóźniony nawet przy małym błędzie dystansu. W próbie łączonej dla PID te dwie miary wynoszą odpowiednio ok. 1,48 m i 0,29 m. Porównuj je razem.

### Scenariusze

| SCENARIO | Co zmienia się w symulacji |
|---|---|
| legacy | Domyślny podmuch z wcześniejszej wersji przez 0,4 s od 6. sekundy każdego cyklu 12 s |
| nominal | Brak wiatru, standardowe odchylenia pomiarów |
| wind | Zmienna siła boczna od 5 s i przeciwne podmuchy od 6 i 11 s w cyklu 12 s |
| sensors | Potrójny szum od 5 do 11 s i brak GPS od 6 do 7,5 s w cyklu 18 s |
| blackout | Przerwa w publikacji obrazu od 8 do 10 s w cyklu 18 s |
| combined | Łączy wind, sensors i blackout |
| wind_gps, wind_noise, wind_blackout, wind_sensors | Wiatr oraz kolejno przerwa GPS, potrójny szum, przerwa obrazu lub oba zakłócenia czujników |
| baro_loss, baro_step | Warianty combined dla `ekf_baro` i `ekf_guard`. Pierwszy wyłącza barometr równocześnie z GPS, drugi dodaje 0,40 m do wskazania od 6 do 11 s |
| baro_early_up, baro_mid_up, baro_late_up | Wariant combined z dodaniem 0,40 m od 5,5, 6,5 lub 8 s do 11 s |
| baro_early_down, baro_mid_down, baro_late_down | Te same chwile, przesunięcie −0,40 m |

W raporcie `all` obejmuje pięć scenariuszy od nominal do combined. Przebiegi używają tego samego ziarna oraz harmonogramu zakłóceń. Klatki różnią się, bo obraz zależy od położenia drona. Siłę przykładamy do środka bryły, bez modelu turbulencji śmigieł. Przy `ESTIMATOR=truth` szum i zanik GPS widać w tematach sensorów, ale sterownik nadal używa idealnej pozy.

## Tryb na żywo

```bash
FOLLOW_XY=true ESTIMATOR=ekf CONTROLLER=mpc SCENARIO=combined SEED=42 \
  docker compose -f compose.compact.yaml up -d --build
./lab --compact ros2 topic echo --once /drone/gps
./lab --compact ros2 topic echo --once /drone/odom
./lab --compact ros2 topic echo --once /sim/truth
docker compose -f compose.compact.yaml down
```

Parametry startowe można też ustawić w `.env`. Po zmianie scenariusza uruchom ponownie całość od początku, aby zsynchronizować kamerę i fizykę. Wykres dystansu w panelu jest estymatą z obrazu. Do oceny użyj plików z raportu. W trybie na żywo opóźnienia i częstość obrazów zależą od CPU i DDS. Wyniki nie muszą pokrywać się z deterministycznym przebiegiem.

### Filtr EKF

[Moduł nawigacji](../drone_lab/navigation.py) generuje syntetyczne pomiary 100 Hz z akcelerometru, żyroskopu i orientacji jak w IMU z AHRS. GPS daje lokalną pozycję ENU w 10 Hz. Ten sam pomiar jest przeliczany na NavSatFix względem umownego początku 52°N, 16°E, 0 m. Lokalne przybliżenie jest przeznaczone dla krótkich odległości.

W wariancie `ekf` symulator wewnętrznie przetwarza dokładnie te próbki, które publikuje. Nie subskrybuje zewnętrznych sensorów. Model propaguje pozycję, prędkość, kwaternion i bias akcelerometru. Filtr operuje na 12-wymiarowym błędzie z prawostronną perturbacją orientacji. Używa jakobianu obrotu przyspieszenia, korekcji orientacji i GPS, bramki innowacji 25 oraz aktualizacji kowariancji Josepha. Orientacja jest osobnym zaszumionym pomiarem. Sam akcelerometr i żyroskop bez odniesienia do kursu nie wystarczą do odtworzenia tego eksperymentu.

Bazowe odchylenia standardowe wynoszą 0,12 m/s², 0,005 rad/s, 0,006 rad i 5,5/5,5/9 cm dla GPS. To model precyzyjnego pozycjonowania według założeń eksperymentu. Nie odwzorowuje typowego konsumenckiego GPS. Zakładamy znaną pozę początkową. Odtworzenie tej samej komendy w trybie lockstep nie generuje drugiego pomiaru ani drugiej korekcji.

### Opcjonalne warianty EKF

`ESTIMATOR=ekf_imu` wyznacza szum procesu ze znanych odchyleń próbek IMU. `ESTIMATOR=ekf_baro` zachowuje bazowy szum procesu i rozszerza filtr o dryf nowego czujnika. Publikuje `sensor_msgs/msg/FluidPressure` na `/drone/baro` przy 20 Hz. Lokalny model liniowy ma ciśnienie 101325 Pa na poziomie podłoża. Żeby uzyskać odczyt wysokości w metrach, użyj `(101325 - fluid_pressure) / (1.225 * 9.81)`. Pole `variance` opisuje biały szum w Pa². Dryf jest osobnym stanem. Pomiar jest syntetyczny, a PX4 SITL pozostaje osobnym profilem.

Raport CSV dla wariantów EKF zawiera błąd estymaty Z, odchylenie standardowe, innowacje GPS i barometru oraz decyzje o przyjęciu pomiarów. [Porównanie i definicje miar](v1.2/README.md) obejmują dodatkowe próby z utratą pomiarów oraz skokiem odczytu.

### Wykrywanie przesunięcia barometru

`ESTIMATOR=ekf_guard` dodaje do `ekf_baro` test sekwencji innowacji. Po alarmie nawigacja przełącza się na drugi EKF, prowadzony od startu bez barometru. Powrót prawidłowego wskazania nie cofa tej decyzji w trwającym locie. Uruchomienie nowej symulacji zeruje monitor.

```bash
ESTIMATOR=ekf_guard SCENARIO=baro_step SEED=605 CONTROLLER=pid FOLLOW_XY=true \
  PID_SCALES=0.85,0.70,1.20 docker compose -f compose.compact.yaml up --build -d
./lab --compact ros2 topic echo --once /drone/baro_status
docker compose -f compose.compact.yaml down
```

Na `/drone/baro_status` publikowany jest `diagnostic_msgs/msg/DiagnosticArray` z czasem symulacji. Stan `monitoring` oznacza aktywny test, `isolated` oznacza przełączenie. `step_score` i `step_estimate_m` po przełączeniu zachowują wartości z chwili alarmu. Surowe odczyty pozostają dostępne na `/drone/baro`. Sam brak odczytu usuwa historię testu i nie wyzwala alarmu przesunięcia. [Opis algorytmu i pomiary](v1.3/README.md).

### Odzyskanie śledzenia po przerwie obrazu

W MuJoCo parametr `CAMERA_CADENCE` wybiera sposób pobierania klatek. Domyślny tryb ROS 2 to `standard` z odstępem 100 ms. Tryby eksperymentalne pracują przy 4 Hz. Po przerwie między klatkami trwającej co najmniej 800 ms działają według tabeli. Czasy są liczone względem pierwszej dostępnej klatki, w czasie symulacji.

| Tryb | Chwile ekspozycji po przerwie [ms] |
|---|---|
| `fixed` | 0, 250, 500, 750 |
| `pair` | 0, 100, 500, 750 |
| `burst` | 0, 100, 250, 500, 750 |
| `feedback` | 0, 100, opcjonalnie 250, 500, 750 |
| `resume` | Jak `feedback`, dodatkowo reaguje na odblokowanie wysokości |

W trybie `feedback` kamera odbiera z `/vision/target` wyniki dla dwóch pierwszych ekspozycji. Pomija klatkę po 250 ms, jeśli pierwsza detekcja jest dodatnia i nie odebrano ujemnego wyniku drugiej. Gdy brakuje pierwszej odpowiedzi, wykonuje zdjęcie. W dzienniku kamery pole `capture` pokazuje decyzję podjętą w terminie. Sterownik nadal niezależnie wymaga dwóch obserwacji i prawidłowej wysokości. Wariant jest eksperymentalny. Jeśli postać znika na drugiej klatce, powrót może trwać dłużej niż przy równych odstępach.

```bash
CAMERA_CADENCE=feedback SCENARIO=baro_mid_up ESTIMATOR=ekf_guard SEED=836 \
  FOLLOW_XY=true CONTROLLER=pid PID_SCALES=0.85,0.70,1.20 \
  docker compose -f compose.compact.yaml up --build -d
./lab --compact ros2 topic echo /camera/image_raw --field header.stamp
# Po zakończeniu podglądu przez Ctrl+C
docker compose -f compose.compact.yaml down
```

Panel i węzły na żywo zależą od obciążenia procesora i DDS. Znaczniki kolejnych obrazów pokazują odstępy lepiej niż średnia częstotliwość. Jeśli węzeł przegapi termin decyzji, pobiera spóźnioną klatkę bez próby odtwarzania pominiętych ekspozycji. Przerwa w dostawie obrazu uruchamia zmianę harmonogramu. Sam brak postaci na kolejnych klatkach jej nie uruchamia.

Wariant na żywo nie narzuca sztucznego opóźnienia detektora. Powtarzalne warunki z [porównania czterech harmonogramów](v1.5/README.md) odtwarza `make benchmark-feedback JOBS=4`, a [wcześniejsze trzy harmonogramy](v1.4/README.md) odtwarza `make benchmark-recovery JOBS=4`. Standardowa seria `experiment` nadal pracuje przy 5 Hz.

### Reakcja kamery na odblokowanie wysokości

Gdy blokada wysokości przerywa FOLLOW, węzeł lotu czeka na `RESUME_CONFIRM_TICKS` kolejnych poprawnych estymat wysokości. Domyślna wartość 1 zachowuje działanie wersji 1.6. Przy 4 i kroku 10 ms potwierdzenie następuje najwcześniej 30 ms po pierwszym odblokowaniu. Dopuszczalne są liczby całkowite 1–79. Powtórne zejście poniżej progu lub luka w próbkach zeruje licznik, a duplikat go nie zwiększa. Wcześniejszy powrót FOLLOW albo upływ 800 ms od pierwotnego przerwania kończy oczekiwanie. Parametr dotyczy powiadomienia kamery. Sterownik lotu może odzyskać FOLLOW niezależnie.

Temat `/flight/height_recovered` (`builtin_interfaces/msg/Time`) zawiera czas ostatniego odczytu wymaganego do potwierdzenia. Eksperymentalny tryb `CAMERA_CADENCE=resume` wykorzystuje sygnał młodszy niż 100 ms. Kamera przyspiesza dwa zdjęcia, a gdy od potwierdzenia już wykonała pierwsze, przyspiesza tylko drugie. Zachowuje co najmniej 100 ms odstępu. Potem wraca do 4 Hz od nowej chwili ekspozycji. Brak obrazu i trwająca już sekwencja odzyskiwania po awarii kamery mają pierwszeństwo.

```bash
CAMERA_CADENCE=resume RESUME_CONFIRM_TICKS=4 SCENARIO=baro_mid_up \
  ESTIMATOR=ekf_guard SEED=714 GUST_N=0.028 \
  FOLLOW_XY=true CONTROLLER=pid PID_SCALES=0.85,0.70,1.20 \
  docker compose -f compose.compact.yaml up --build -d
./lab --compact ros2 topic echo /flight/height_recovered
# Po zakończeniu podglądu przez Ctrl+C
docker compose -f compose.compact.yaml down
```

Sygnał jest jednorazowy. Jeśli subskrypcja zacznie się za późno lub w danym locie nie dojdzie do przerwania FOLLOW przez blokadę, temat może pozostać pusty. W pełnym Compose profil `record` rejestruje także ten temat. [Porównanie z wersją 1.5 i instrukcja odtwarzania](v1.6/README.md) obejmują opóźnione wiadomości i wyniki detekcji docierające w zmienionej kolejności.

Polecenie `make benchmark-confirmation JOBS=4` odtwarza [porównanie 1, 4 i 8 odczytów](v1.7/README.md). Parametr `resume_confirm_ticks` węzła `flight` jest odczytywany przy uruchomieniu, zarówno w pełnym, jak i kompaktowym Compose.

### Korekta pozycji po przełączeniu EKF

W symulacji z `ekf_guard` część zdjęć zrobionych przed wykryciem awarii barometru trafia do sterownika już po przełączeniu na zapasowy filtr IMU/GPS. Eksperyment [porównuje cztery sposoby obsługi historii zdjęć](v1.8/README.md). Działa wyłącznie w procesie badawczym z syntetycznym obrazem RGB. Nie zmienia zachowania węzła `flight`.

```bash
make benchmark-switch JOBS=4
# Po zbudowaniu obrazu można odtworzyć tylko 16 lotów referencyjnych
docker compose --profile report run --rm --no-deps experiment \
  ros2 run drone_lab switch_eval --series reference --out /reports/switch --jobs 2
```

Wyniki trafiają do `reports/switch/`. Opcja `--series` przyjmuje także `flights`, `validation`, `down` i `control`. Pełna seria zapisuje dodatkowo zbiorczy raport `up.json` dla dodatniego błędu barometru. Każdy wiersz CSV opisuje jeden lot. Pliki o nazwach zaczynających się od ziarna symulacji zawierają zdarzenia filtra pozycji.

### Prędkość postaci po korekcie pozycji

Eksperyment porównuje cztery warianty pamięci prędkości w filtrze pozycji syntetycznej postaci. Po przełączeniu EKF wszystkie warianty stosują tę samą korektę warunkową z wersji 1.8. Różnią się tylko wtedy, gdy filtr przyjmie skorygowany pomiar. Węzeł ROS 2 `flight` zachowuje dotychczasowe zachowanie.

```bash
make benchmark-velocity JOBS=4
# Po zbudowaniu obrazu można powtórzyć trzy znane przypadki
docker compose --profile report run --rm --no-deps experiment \
  ros2 run drone_lab velocity_eval --series reference --out /reports/velocity --jobs 2
```

Wyniki trafiają do `reports/velocity/`. Opcja `--series` przyjmuje `reference`, `control`, `up` albo `down`. W seriach `up` i `down` program uruchamia dodatkowe loty tylko dla ziaren, w których wystąpiła korekta. W raportach JSON pole `screened` oznacza liczbę lotów bazowych, `corrected` liczbę przypadków porównywanych w czterech wariantach, a `flights` faktyczną liczbę symulacji. [Raport i definicje miar](v1.9/README.md).

### Ostrzeżenia przed utratą FOLLOW

Eksperyment generuje 292 loty MuJoCo. Porównuje wiek pomiaru, prostą prognozę wysokości i cztery modele regresji logistycznej na tych samych przebiegach. Ostrzeżenia powstają przy odtwarzaniu, bez wpływu na sterowanie. Domyślne ustawienia ROS 2 pozostają bez zmian.

```bash
make benchmark-risk JOBS=4
# Po zbudowaniu obrazu można odtworzyć tylko cztery próby z wersji 1.9
docker compose --profile report run --rm --no-deps \
  -v "$PWD/docs/v1.10:/diag:ro" experiment \
  ros2 run drone_lab risk_eval --reference-model /diag/models.json \
  --out /reports/risk-reference --jobs 2
```

Pełny eksperyment zapisuje współczynniki i progi w `reports/risk/models.json`. Dla każdej serii powstaje plik CSV z lotami i JSON z podsumowaniem. W plikach `*-alerts.csv` są alarmy, a w `*-losses.csv` przerwy z wyprzedzeniem w milisekundach. Jednostka pól `*_tick` wynosi 10 ms. Zakres `post` mieści się w `full`, więc nie sumuj tych wierszy. [Raport, ograniczenia i definicje miar](v1.10/README.md).

### Alarm przy opóźnionym wyniku kamery

Porównanie po powrocie obrazu obejmuje 234 loty z syntetyczną postacią. Każdy monitor widzi tylko czas ostatniego przyjętego pomiaru oraz powiadomienia o wykonanych zdjęciach. Przetwarza dane po locie w kolejności ich dostępności. W symulatorze można zgubić wynik przetwarzania mimo wykonanej ekspozycji.

```bash
make benchmark-expiry JOBS=4
# Po zbudowaniu obrazu można uruchomić tylko jedną serię
docker compose --profile report run --rm --no-deps experiment \
  ros2 run drone_lab expiry_eval --series single --out /reports/expiry --jobs 2
```

Opcja `--series` wybiera powtórkę z 1.10 (`reference`), zwykłe dostarczanie wyników (`normal`), utratę jednego wyniku (`single`), dwóch kolejnych (`burst`) albo zasłonięcie postaci na jednej klatce (`hidden`). W `reports/expiry/` znajdziesz loty, alarmy i przerwy w CSV. Jednostka pól `*_tick` to 10 ms. W JSON wyniki z `blackout` i `recovery` są częścią `full`. [Wyniki, źródła i opis progów](v1.11/README.md).

### Ważność pomiaru w FOLLOW

Sterownik CF2X porównuje wiek przyjętej ekspozycji z limitem 800 ms. Wersja 1.12 używa do tego całkowitych nanosekund. Ponowne uruchomienie starszych eksperymentów korzysta z aktualnego sterownika. Wyniki z wersji 1.11 pozostają w repo jako punkt odniesienia.

```bash
make benchmark-deadline JOBS=4
# Po zbudowaniu obrazu można powtórzyć tylko serię z dwiema utratami wyniku
docker compose --profile report run --rm --no-deps \
  -v "$PWD/docs/v1.11:/baseline:ro" experiment \
  ros2 run drone_lab deadline_eval --baseline /baseline --series burst \
  --out /reports/deadline-burst --jobs 2
```

Pełny test odtwarza 234 loty i porównuje je z zapisami w `docs/v1.11/`, zamontowanymi tylko do odczytu. W `reports/deadline/` znajdziesz przypisanie wygaśnięć do ekspozycji (`timeouts.csv`), miary lotu (`flights.csv`), test arytmetyki czasu (`sweep.csv`) i zestawienie (`summary.json`). Krok trwa 10 ms. Program zgłosi błąd m.in. przy braku pary, przekroczeniu limitu wieku w FOLLOW lub naruszeniu kontrolowanych granic lotu. [Wyniki i dziennik badań](v1.12/README.md).

### Kolejność wyników kamery

Test obejmuje 270 lotów CF2X z syntetyczną postacią. Sterownik otrzymuje wynik 10 ms przed wygaśnięciem poprzedniego pomiaru, dokładnie w tej chwili lub 10 ms później. Osobne warianty obejmują duplikat, opóźnioną starszą wiadomość i dwie kolejności sprzecznych wyników. Wersja 1.12 służy za punkt odniesienia w eksperymencie offline.

```bash
make benchmark-delivery JOBS=4
# Po zbudowaniu obrazu można ograniczyć porównanie do 30 lotów
docker compose --profile report run --rm --no-deps experiment \
  ros2 run drone_lab delivery_eval --seed 1800 --out /reports/delivery-1800 --jobs 3
# Oddzielna próba z lokalnymi wiadomościami ROS 2 na izolowanych tematach
docker compose --profile report run --rm --no-deps \
  -v "$PWD/docs/v1.13:/probe:ro" experiment python /probe/queue_probe.py
```

W `reports/delivery/` znajdziesz wyniki pojedynczych lotów (`flights.csv`), porównania kolejności (`orders.csv`), grupy według czasu i rodzaju dostawy (`groups.csv`) oraz podsumowanie (`summary.json`). Pole `recovery_ms` ma wartość 0 przy braku przerwy. Mediana w grupie obejmuje wyłącznie przerwy zakończone powrotem. Test kolejki wypisuje JSON. Pole `both` liczy odebrane pary, a `visible` pary zakończone dodatnim wynikiem. [Metoda, ograniczenia i źródła](v1.13/README.md).

### Wycofanie pomiaru po kroku sterowania

W 432 lotach CF2X sprawdzamy, czy sterownik zdąży użyć detekcji, zanim dostanie sprzeczny wynik z tego samego zdjęcia. Między odbiorami wykonuje 0, 1, 2 lub 5 kroków. W każdej grupie porównujemy sterownik z 1.13, oczekiwanie 50 ms na korektę opóźnionej detekcji, wcześniejsze zdjęcie potwierdzające i połączenie obu zmian. Warianty są dostępne wyłącznie w eksperymencie offline.

```bash
make benchmark-retraction JOBS=4
# Po zbudowaniu obrazu można ograniczyć test do 72 lotów
docker compose --profile report run --rm --no-deps experiment \
  ros2 run drone_lab retraction_eval --seed 1836 --out /reports/retraction-1836 --jobs 3
# Osobno 462 próby z nieruchomym modelem i różnymi czasami dostawy
docker compose --profile report run --rm --no-deps \
  -v "$PWD/docs/v1.14:/probe:ro" experiment \
  python /probe/timing.py --out /reports/retraction/timing.csv
# 100 prób statycznych ze zmiennym opóźnieniem dwóch potwierdzeń
docker compose --profile report run --rm --no-deps \
  -v "$PWD/docs/v1.14:/probe:ro" experiment \
  python /probe/jitter.py --out /reports/retraction/jitter.csv
```

W `reports/retraction/` plik `flights.csv` zawiera pomiary z każdego lotu. W `pairs.csv` dodatnie `net_gain_ms` oznacza krótszy czas poza FOLLOW po obu zmianach względem 1.13. Pola `camera_gain_ms` i `camera_gain_after_wait_ms` pokazują zysk z wcześniejszej klatki przy obu sposobach odbioru. Pliki `groups.csv` i `summary.json` podsumowują wyniki. [Raport i ograniczenia](v1.14/README.md).

### Zmienny czas dostawy potwierdzeń

Porównanie offline obejmuje 300 lotów CF2X. Po dwóch sprzecznych odpowiedziach na jedno zdjęcie zmieniamy czasy dostawy dwóch następnych wyników. Cztery warianty korzystają z tego samego obrazu początkowego, modelu dynamiki i budżetu 44 zdjęć na lot. Pełna macierz zawiera trzy ziarna i po 25 par opóźnień na wariant.

```bash
make benchmark-jitter JOBS=4
# Opcjonalnie tylko 100 lotów dla jednego ziarna
docker compose --profile report run --rm --no-deps experiment \
  ros2 run drone_lab jitter_eval --seed 1849 --out /reports/jitter-1849 --jobs 3
# Dodatkowe 820 prób przy stałej pozie, także z utratą wyników
docker compose --profile report run --rm --no-deps \
  -v "$PWD/docs/v1.15:/probe:ro" experiment \
  python /probe/sensitivity.py --out /reports/jitter/sensitivity.csv
# Osobne 160 lotów z zakłóceniami także trzeciej odpowiedzi
docker compose --profile report run --rm --no-deps \
  -v "$PWD/docs/v1.15:/probe:ro" experiment \
  python /probe/transfer.py --out /reports/jitter/transfer.csv --jobs 4
# Kontrola zapisanych tabel bez ROS i MuJoCo, wystarczy Python 3
python3 docs/v1.15/check.py
# Kontrola wyników własnego pełnego powtórzenia
python3 docs/v1.15/check.py --dir reports/jitter
```

W katalogu `reports/jitter/` powstają miary lotów (`flights.csv`), porównania czterech wariantów w identycznych warunkach (`pairs.csv`) oraz statystyki (`summary.json`). Dodatnie `spread_gain_ms` oznacza krótszą przerwę po rozłożeniu przesunięcia, a dodatnie `receipt_gain_ms` dodatkową poprawę po uwzględnieniu odbioru. W obu dodatkowych tabelach puste pole opóźnienia oznacza utratę wyniku. W `transfer.csv` można zestawić czas z próby statycznej (`static_ms`) i z lotu (`outside_ms`). [Wyniki, źródła i ograniczenia](v1.15/README.md).

### Limit oczekiwania na potwierdzenie

W głównej serii po 486 lotach CF2X powstają tabele `reports/latency/flights.csv` i `pairs.csv` oraz `summary.json`. Dla każdej kombinacji zakłóceń porównujemy limity 250, 290 i 330 ms, limit wyznaczony z historii i dwie metody przesunięcia kolejnych zdjęć. Wszystkie warianty są dostępne wyłącznie w symulacji offline.

```bash
make benchmark-latency JOBS=4
# Opcjonalnie 54 loty z jednym ziarnem i profilem historii
docker compose --profile report run --rm --no-deps experiment \
  ros2 run drone_lab latency_eval --seed 1892 --history medium \
  --out /reports/latency-medium --jobs 3
# Stały limit 330 ms z decyzją na podstawie trybu lotu, 81 lotów
docker compose --profile report run --rm --no-deps \
  -v "$PWD/docs/v1.16:/probe:ro" experiment python /probe/fixed_mode.py --jobs 4
# Opóźnienie czwartej odpowiedzi, 408 prób przy stałej pozie i 24 loty
docker compose --profile report run --rm --no-deps \
  -v "$PWD/docs/v1.16:/probe:ro" experiment python /probe/fourth.py
docker compose --profile report run --rm --no-deps \
  -v "$PWD/docs/v1.16:/probe:ro" experiment python /probe/fourth.py --flights --jobs 3
# Kontrola zapisanych tabel lub własnego pełnego powtórzenia, bez ROS i MuJoCo
python3 docs/v1.16/check.py
python3 docs/v1.16/check.py --dir reports/latency
```

W `pairs.csv` dodatnie `net_gain_ms` oznacza krótszą przerwę w wariancie `mode` względem limitu 330 ms z wersji 1.15. Zysk rozkłada się na `history_gain_ms`, `reserve_gain_ms` i `mode_gain_ms`. W tabelach `fourth.csv` i `fourth_flights.csv` puste pole `fourth_ms` oznacza utratę czwartej wiadomości. Plik `fixed_mode.csv` zawiera dodatkową serię ze stałym limitem i sygnałem FOLLOW. [Wyniki i dziennik badań](v1.16/README.md).

### Opóźnienia informacji o trybie lotu

W [eksperymencie 1.17](v1.17/README.md) sprawdzamy, jak odczyt trybu sterownika wpływa na moment wykonania zdjęcia po sprzecznych detekcjach. Główna seria obejmuje 828 lotów. Osobna próba używa dwóch procesów ROS 2 w izolowanym kontenerze. Obie korzystają wyłącznie z symulacji i syntetycznej postaci.

```bash
# Kontrola opublikowanych danych standardową biblioteką Pythona
python3 docs/v1.17/check.py --dds
python3 docs/v1.17/budget.py --dir docs/v1.17 --check

# Własne powtórzenie głównej serii w MuJoCo
make benchmark-mode JOBS=4

# Opcjonalnie tylko jedna grupa 23 lotów, w osobnym katalogu
docker compose --profile report run --rm --no-deps experiment \
  ros2 run drone_lab mode_eval --seed 1934 --case edge10 --jobs 2 \
  --out /reports/mode-edge10

# Powtórzenie 21 lotów z lokalnym DDS w obrazie zbudowanym przez make
docker run --rm --init --network none -w /lab \
  -e ROS_DOMAIN_ID=85 -e RMW_IMPLEMENTATION=rmw_fastrtps_cpp \
  -e FASTDDS_BUILTIN_TRANSPORTS=UDPv4 -e ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST \
  -e ROS_STATIC_PEERS=127.0.0.1 -e LP_NUM_THREADS=1 \
  -v "$PWD/docs/v1.17:/probe:ro" -v "$PWD/reports:/reports" \
  drone-lab:lyrical python /probe/dds_probe.py --out /reports/mode

# Odtworzenie decyzji przy mniejszej liczbie wiadomości i kontrola pełnych wyników
docker compose --profile report run --rm --no-deps \
  -v "$PWD/docs/v1.17:/probe:ro" experiment python /probe/budget.py --dir /reports/mode
python3 docs/v1.17/check.py --dir reports/mode --dds
```

W `reports/mode/` główna seria zapisuje `flights.csv`, `pairs.csv` i `summary.json`. W parach dodatnie `gain_ms` oznacza krótszą przerwę względem braku informacji zwrotnej, a dodatnie `delay_vs_local_ms` dłuższą względem odczytu po poprzednim kroku. `extra` oznacza wcześniejsze zdjęcie po powrocie do FOLLOW, zaś `no_gain` obejmuje wszystkie przesunięcia bez skrócenia przerwy. Próba ROS zapisuje `dds_flights.csv` i `dds.json`. Bez niej pomiń flagę `--dds`. Plik `budget.csv` zawiera odtworzone decyzje dla lotów, w których sterownik zdążył wrócić przed decyzją kamery.

### Pauzy odbiornika trybu

[Eksperyment 1.18](v1.18/README.md) rozdziela pojemność kolejki, liczbę odczytów w kroku i pamięć o ostatnim wejściu w HOLD. W 360 lotach MuJoCo czas wyznacza symulator. Druga próba odtwarza te same 90 sekwencji wiadomości w czasie rzeczywistym w dwóch procesach ROS 2 na jednym hoście.

```bash
# Sprawdzenie opublikowanych wyników samym Pythonem 3.10+
python3 docs/v1.18/check.py --dds --initial --pilot

# Budowa i pełna seria w MuJoCo
make benchmark-backlog JOBS=4

# Opcjonalna próba 20 lotów w osobnym katalogu
docker compose --profile report run --rm --no-deps experiment \
  ros2 run drone_lab backlog_eval --seed 1986 --case edge90 --jobs 2 \
  --out /reports/backlog-edge90

# Dodatkowe testy obsługi kolejki w rclpy
docker run --rm --network none -v "$PWD/docs/v1.18:/probe:ro" \
  drone-lab:lyrical python /probe/check_dispatch.py -v

# Odtworzenie strumieni z pełnej serii. Publikujący nie czeka na odczyty.
docker run --rm --init --network none -w /lab \
  -e ROS_DOMAIN_ID=88 -e RMW_IMPLEMENTATION=rmw_fastrtps_cpp \
  -e FASTDDS_BUILTIN_TRANSPORTS=UDPv4 -e ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST \
  -e ROS_STATIC_PEERS=127.0.0.1 -e LP_NUM_THREADS=1 \
  -v "$PWD/docs/v1.18:/probe:ro" -v "$PWD/reports:/reports" \
  drone-lab:lyrical python /probe/pace.py --streams /reports/backlog/streams.csv \
  --out /reports/backlog
python3 docs/v1.18/check.py --dir reports/backlog --dds
```

W `reports/backlog/` symulacja zapisuje loty, różnice względem `open/latest`, dane wejściowe do odtworzenia i podsumowanie. Skrypt kontrolny wymaga pełnej siatki lotów. Pomiń `--dds`, jeśli sprawdzasz samą symulację. Flaga `--pilot` dodatkowo sprawdza zapis wcześniejszej próby dla ziarna 1975 w podkatalogu `pilot/`. Aby odtworzyć pełną próbę przed poprawką, powtórz polecenie z `pace.py`, zmieniając końcówkę na `--out /reports/backlog/initial --stop-on-empty`. Wtedy dodaj `--initial` do wywołania `check.py`. Terminy wywołań ROS zależą od obciążenia komputera. Kontrola odtwarza decyzje z lokalnych znaczników czasu, więc różnice w samych czasach między uruchomieniami są dopuszczalne.

### Budżet obsługi kolejki trybu

[Eksperyment 1.19](v1.19/README.md) porównuje 3, 5 i 8 ms na obsługę kolejki w kroku 10 ms. Odtwarza te same 90 sekwencji co 1.18. Kolejność budżetów zmienia się między sekwencjami.

```bash
# Sprawdzenie opublikowanych wyników samym Pythonem 3.10+
python3 docs/v1.19/check.py

# Testy obsługi kolejki w rclpy
python3 docs/v1.19/check_dispatch.py -v

# Odtworzenie strumieni. Wymaga ROS 2 Lyrical z rclpy. Publikujący nie czeka na odczyty.
python3 docs/v1.19/pace.py --streams docs/v1.18/streams.csv --out reports/budget
python3 docs/v1.19/check.py --dir reports/budget
```

W `reports/budget/` próba zapisuje decyzje, publikacje, odczyty i czasy kroków. Kontrola wymaga pełnej siatki 90 sekwencji i trzech budżetów. Terminy zależą od obciążenia komputera, więc porównuj budżety tylko w obrębie jednego uruchomienia.

### Jeden odbiornik i trzej odbiorcy

[Eksperyment 1.20](v1.20/README.md) porównuje jedną subskrypcję grupową z trzema odbiornikami przy 3 i 8 ms.

```bash
python3 docs/v1.20/check.py
python3 docs/v1.20/check_dispatch.py -v
python3 docs/v1.20/pace.py --streams docs/v1.18/streams.csv --out reports/layout
python3 docs/v1.20/check.py --dir reports/layout
```

`pace.py` wymaga ROS 2 Lyrical z `rclpy`. Kontrola działa w samym Pythonie 3.10+. Porównuj układy tylko w obrębie jednego uruchomienia.

### Budżet 4, 6 i 7 ms

[Eksperyment 1.21](v1.21/README.md) szuka najkrótszego budżetu, który odzyskuje P95 50 ms dla odczytu grupowego.

```bash
python3 docs/v1.21/check.py
python3 docs/v1.21/check_dispatch.py -v
python3 docs/v1.21/pace.py --streams docs/v1.18/streams.csv --out reports/window
python3 docs/v1.21/check.py --dir reports/window
```

### Potwierdzenie budżetu 8 ms

[Eksperyment 1.22](v1.22/README.md) porównuje 6, 7 i 8 ms przy trzech odbiorcach w jednym uruchomieniu.

```bash
python3 docs/v1.22/check.py
python3 docs/v1.22/check_dispatch.py -v
python3 docs/v1.22/pace.py --streams docs/v1.18/streams.csv --out reports/confirm
python3 docs/v1.22/check.py --dir reports/confirm
```

### Powtórzenia budżetu 8 ms

[Eksperyment 1.23](v1.23/README.md) powtarza budżet 8 ms przy trzech odbiorcach w trzech niezależnych uruchomieniach.

```bash
python3 docs/v1.23/check_all.py
python3 docs/v1.23/check_dispatch.py -v
python3 docs/v1.23/pace.py --streams docs/v1.18/streams.csv --out reports/repeat/run1
python3 docs/v1.23/check.py --dir reports/repeat/run1
```

### Obciążenie hosta przy 8 ms

[Eksperyment 1.24](v1.24/README.md) powtarza budżet 8 ms sześć razy i zapisuje obciążenie hosta oraz opóźnienie publikacji.

```bash
python3 docs/v1.24/check_all.py
python3 docs/v1.24/check_dispatch.py -v
python3 docs/v1.24/pace.py --streams docs/v1.18/streams.csv --out reports/load/run1
python3 docs/v1.24/check.py --dir reports/load/run1
```

### Porównanie 8 i 9 ms

[Eksperyment 1.25](v1.25/README.md) porównuje 8 i 9 ms w trzech parach uruchomień przy trzech odbiorcach.

```bash
python3 docs/v1.25/check_all.py
python3 docs/v1.25/check_dispatch.py -v
python3 docs/v1.25/pace.py --streams docs/v1.18/streams.csv --out reports/nine/run1
python3 docs/v1.25/check.py --dir reports/nine/run1
```

### Powtórzenie par 8 i 9 ms

[Eksperyment 1.26](v1.26/README.md) powtarza pary 8 i 9 ms po przerwie.

```bash
python3 docs/v1.26/check_all.py
python3 docs/v1.26/check_dispatch.py -v
python3 docs/v1.26/pace.py --streams docs/v1.18/streams.csv --out reports/again/run1
python3 docs/v1.26/check.py --dir reports/again/run1
```

### Przyczyny dodatkowych przesunięć

[Eksperyment 1.27](v1.27/README.md) klasyfikuje zapisane decyzje z serii 1.23–1.26. Nie wymaga ROS 2.

```bash
python3 docs/v1.27/check.py
python3 docs/v1.27/classify.py --out reports/causes
```

### Zapas czasu kroku decyzji

[Eksperyment 1.28](v1.28/README.md) liczy zapas czasu na starcie kroku decyzji w zapisach 1.25 i 1.26. Nie wymaga ROS 2.

```bash
python3 docs/v1.28/check.py
python3 docs/v1.28/slack.py --out reports/slack
```

### Ostatnia publikacja przed decyzją

[Eksperyment 1.29](v1.29/README.md) sprawdza, czy `drain` przyjął ostatnią publikację sprzed decyzji w zapisach 1.25 i 1.26. Nie wymaga ROS 2.

```bash
python3 docs/v1.29/check.py
python3 docs/v1.29/last.py --out reports/last
```

### Spóźnione odczyty przy dodatkowych przesunięciach

[Eksperyment 1.30](v1.30/README.md) dzieli dodatkowe przesunięcia z 1.25 i 1.26 według spóźnionych odczytów i pominiętych kroków. Nie wymaga ROS 2.

```bash
python3 docs/v1.30/check.py
python3 docs/v1.30/late.py --out reports/late
```

### Treść odczytu odrzuconego po terminie

[Eksperyment 1.31](v1.31/README.md) zapisuje treść odczytów odrzuconych po terminie kroku przy budżecie 8 ms.

```bash
python3 docs/v1.31/check_all.py
python3 docs/v1.31/check_dispatch.py -v
python3 docs/v1.31/pace.py --streams docs/v1.18/streams.csv --out reports/late/run1
python3 docs/v1.31/check.py --dir reports/late/run1
```

### Ostatnia publikacja u sąsiednich odbiorników

[Eksperyment 1.32](v1.32/README.md) sprawdza, który odbiornik zapisał ostatnią publikację pominiętą przez `drain` w serii 1.31. Nie wymaga ROS 2.

```bash
python3 docs/v1.32/check.py
python3 docs/v1.32/peers.py --out reports/peers
```

### Kolejność odbiorników przy ostatniej publikacji

[Eksperyment 1.33](v1.33/README.md) sprawdza kolejność odbiorników w przypadkach, w których `latest` przyjął ostatnią publikację, a `drain` jej nie zapisał. Nie wymaga ROS 2.

```bash
python3 docs/v1.33/check.py
python3 docs/v1.33/order.py --out reports/order
```

### Obsługa drain przed pozostałymi odbiornikami

[Eksperyment 1.34](v1.34/README.md) obsługuje `drain` przed `single` i `latest` przy budżecie 8 ms.

```bash
python3 docs/v1.34/check_all.py
python3 docs/v1.34/check_dispatch.py -v
python3 docs/v1.34/pace.py --streams docs/v1.18/streams.csv --out reports/drain-first/run1
python3 docs/v1.34/check.py --dir reports/drain-first/run1
```

### Porównanie kolejności drain i latest

[Eksperyment 1.35](v1.35/README.md) porównuje w jednej parze kolejność `drain` pierwszy i `latest` pierwszy przy budżecie 8 ms.

```bash
python3 docs/v1.35/check_all.py
python3 docs/v1.35/check_dispatch.py -v
python3 docs/v1.35/pace.py --streams docs/v1.18/streams.csv --out reports/order-pair/run1
python3 docs/v1.35/check.py --dir reports/order-pair/run1
```

### Regulatory translacji

[Implementacja](../drone_lab/regulators.py) porównuje zewnętrzną pętlę pozycji. Dla wszystkich wariantów pozostają wspólne sterowanie orientacją i kursem, alokacja ciągu oraz model silników.

- `pd` zachowuje dotychczasowe sterowanie. Służy jako tryb zgodności.
- `pid` wykorzystuje błąd pozycji, prędkości i ograniczoną całkę z blokowaniem narastania przy nasyceniu.
- `lqr` wylicza wzmocnienia dla dyskretnego podwójnego integratora z krokiem 10 ms przez iteracje równania Riccatiego. Koszt pozycji i prędkości wynosi 25 i 4 w XY oraz 81 i 7 w Z, a koszt sterowania 1.
- `mpc` optymalizuje 16 kroków po 80 ms, stosuje ograniczenia przyspieszenia i koszt zmian komendy. Wykonuje 14 iteracji gradientu z projekcją dla każdej osi. Rozwiązanie z poprzedniej chwili stanowi punkt startowy. To przybliżenie liniowe, bez gwarancji osiągnięcia optimum w każdym kroku.

W trybie FOLLOW nowe regulatory ograniczają prognozowaną na 0,3 s prędkość do 1,65 m/s oraz zadaną normę przyspieszenia do 1,45 m/s². Siły zewnętrzne, opóźnienie napędów i hamowanie po utracie detekcji mogą zwiększyć rzeczywistą prędkość. Ograniczenia nie zastępują unikania przeszkód.

## Kontrola powtarzalności

Wyniki dołączone w katalogu `docs/results` powstały w MuJoCo 3.8.1 przy programowym renderowaniu EGL na CPU. Dla każdej próby zapisano 1600 próbek, z czego 1100 weszło do obliczeń. Osobno powtórzono trzy loty scenariusza łączonego z tym samym ziarnem w kontenerze ROS 2. Różnice RMSE odległości między środowiskami były poniżej 0,001 m dla wszystkich trzech regulatorów. Wersje bibliotek i rasteryzacja mogą wpływać na położenie krawędzi w obrazie. Powtarzalność zakłóceń nie gwarantuje identycznego przebiegu bit po bicie.

W wariancie łączonym śledzenie było aktywne przez 931 z 1100 ocenianych kroków. W 149 krokach sterownik utrzymywał pozycję, a przez 20 kolejnych potwierdzał detekcję. W tych warunkach PID uzyskał najniższy RMSE odległości, a MPC najniższy RMSE wysokości. Rezultat zależy od nastaw i scenariusza.
