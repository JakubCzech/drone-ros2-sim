# Badania i eksperymenty 1.1.0

25 grudnia 2026 · ROS 2 Lyrical LTS · MuJoCo · CF2X · syntetyczna postać

## Co zmieniło się po próbie 316

W [wersji 1.0.0](../research/flights.csv) minimalny poziomy odstęp w próbie 316 spadł do 2,775 m. Odtworzenie tej próby dało minimum w 8,53 s. Zanim kamera przestała dostarczać obraz, pionowy błąd odometrii rósł podczas zaniku GPS. Sterownik korzystał z przecięcia promienia kamery z płaszczyzną na wysokości tułowia, więc błąd wysokości wpływał na estymowany dystans. W 7,53 s estymata położenia postaci w osi X wynosiła około 6,98 m. Ograniczona pozycja zadana drona wynosiła w tej osi 2 m. Jednocześnie do regulatora dochodziła dodatnia prędkość wyprzedzająca około 0,57 m/s. Próg 3 m został przekroczony jeszcze przed przerwą obrazu w 8. sekundzie.

Wprowadzono dwa ograniczenia w pętli symulowanego CF2X. Pozycja zadana w osi X ma zapas 0,20 m względem granicy toru. Prędkość wyprzedzająca przy krawędzi nie może przesuwać drona dalej do przodu. Drugi stopień ogranicza przyspieszenie w oparciu o bieżącą odometrię przy aktywnym podążaniu XY, także podczas utraty celu. Dla dostępnej drogi d rozwiązuje zależność d = v T + v² / (2 b), gdzie T = 0,25 s i b = 1,2 m/s². Przy hamowaniu w osi X ogranicza składową Y do pozostałego budżetu przyspieszeń. Zapas i stałe są założeniami eksperymentu. To zabezpieczenie dotyczy geometrii tego toru i nie daje gwarancji rzeczywistej separacji w dowolnej scenie. Nie steruje PX4.

W powtórce 316 minimum wzrosło do **3,424 m**, a RMSE odstępu spadł z 0,687 do 0,358 m. RMSE wysokości zmienił się z 0,355 do 0,356 m. Problem dryfu pozostał. Test regresyjny w tests/test_braking.py sprawdza również udział czasu śledzenia, żeby zawis na starcie nie wystarczył do zaliczenia próby.

### Porównanie w tych samych warunkach

Polecenie `make benchmark-replay JOBS=4` odtwarza po 72 przypadki dla każdego regulatora. Zamraża mnożniki P, I i D na 0,85, 0,70 i 1,20. Ziarna 300–371, wiatr, szum, jasność, opóźnienie i wzmocnienia uzgodniono wiersz po wierszu z wersją 1.0.0. Pozycja rzeczywista postaci służy wyłącznie do generowania obrazu i oceny. Każdy lot trwa 12 s. Odstęp poziomy sprawdzany jest przez cały lot, a wysokość od 5. sekundy. Naruszenie oznacza zejście poniżej 3 m odstępu lub wyjście poza otwarty przedział 1,8–3,4 m wysokości.

| Regulator | Naruszenia przed → po | RMSE odstępu przed → po [m] | Najmniejszy odstęp po [m] | Średni RMSE wysokości po [m] |
|---|---:|---:|---:|---:|
| PID | 1 → 0 | 0,270 → 0,259 | 3,246 | 0,071 |
| MPC | 0 → 0 | 0,443 → 0,442 | 3,592 | 0,073 |
| LQR | 0 → 0 | 0,447 → 0,449 | 3,558 | 0,067 |

[Raport HTML](replay/index.html) · [Dane 216 lotów](replay/flights.csv) · [Ranking JSON](replay/ranking.json)

PID zajął pierwsze miejsce w tej serii. Rozrzut jest ważny. Błąd odstępu PID spadł w 9 przypadkach, wzrósł w 2, a w 61 pozostał bez zmian. Dla LQR wzrósł średnio o 1,88 mm. Regulator domyślny pozostał bez zmian. W tej serii detekcja opiera się na pikselach pomarańczowej kamizelki. Wyniki YOLOX poniżej pochodzą z oddzielnego eksperymentu.

### Dodatkowe przypadki

Polecenie `make benchmark-holdout JOBS=3` korzysta z 27 nowych ziaren 400–426 przy tych samych mnożnikach. W 81 lotach nie było naruszeń. Minimalny odstęp wynosił 3,253 m dla PID, 3,559 m dla MPC i 3,472 m dla LQR. Średni RMSE odstępu wynosił odpowiednio 0,297 m, 0,523 m i 0,535 m. To kolejne realizacje tego samego generatora scenariuszy, z tym samym torem ruchu postaci. Po wykorzystaniu tych danych do kolejnych modyfikacji potrzebna będzie nowa seria weryfikacyjna.

[Raport HTML](holdout/index.html) · [Dane 81 lotów](holdout/flights.csv) · [Ranking JSON](holdout/ranking.json)

## Ruch kamery i śledzenie obiektu

Test obejmuje trzy sekwencje po 45 klatek 480 × 320 przy symulowanych 10 Hz. Kamera jest nieruchoma, obraca się w osi yaw albo obraca się podczas zniknięcia modelu na pięć klatek. Użyto powtarzalnej, zadanej pozy kamery. Nie jest to lot ze sprzężeniem zwrotnym. Zniknięcie symuluje brak widoczności. Nie modeluje częściowego zasłonięcia.

YOLOX wykonano raz dla wszystkich 135 renderów. Ramki referencyjne pochodzą z osobnego renderu segmentacji MuJoCo. Algorytm dostaje detekcje i orientację, bez masek referencyjnych. Uproszczony ByteTrack z wersji 1.0.0 jest punktem odniesienia. Nowy wariant oblicza homografię obrotową na podstawie orientacji z dwóch klatek. Przesuwa przewidywane środki ramek przed dopasowaniem IoU. Nie kompensuje paralaksy, zmiany skali ani translacji drona.

| Wariant | Zmiany numeru śladu przy obrocie | Klatki z pomiarem śladu 1 przy obrocie | Zmiany numeru podczas sekwencji ze zniknięciem |
|---|---:|---:|---:|
| Bazowy | 11 | 2/45 | 8 |
| Dokładna orientacja | 0 | 44/45 | 0 |
| Szum yaw o odchyleniu 0,006 rad | 0 | 44/45 | 0 |
| Ten sam szum i opóźnienie o 100 ms | 7 | 7/45 | 7 |
| Próbkowanie adaptacyjne z szumem | 0 | 23/45 | 0 |

Pierwsza klatka inicjuje ślad. Dopasowanie wymaga IoU co najmniej 0,5 względem prostokąta widocznej sylwetki. Liczba zmian oznacza zmianę numeru między kolejnymi poprawnymi dopasowaniami z pomiarem. Liczymy także utrzymanie śladu 1 na wszystkich widocznych klatkach. To mały test jednej postaci, a nie pomiar HOTA lub IDF1 na zbiorze wieloobiektowym.

Wariant adaptacyjny może pominąć jedną inferencję przy co najmniej czterech trafieniach pojedynczego śladu i małym ruchu resztkowym. W odtworzeniu wykorzystał 75 ze 135 detekcji klatkowych. W sekwencji z obrotem zachował ślad 1 w 43 z 45 klatek po wliczeniu predykcji, lecz tylko 23 miały potwierdzony pomiar. To symulacja selekcji na zapisanych wynikach. Nie zmierzono oszczędności czasu GPU. Wyjście przewidywane nie uruchamia sterowania.

[Wyniki 15 wariantów](tracking/tracking.csv) · [Detekcje i etykiety oceny](tracking/detections.json)

### Uruchomienie

```bash
make benchmark-tracking
# Alternatywnie ponowna ocena zapisanych detekcji po zbudowaniu obrazu
docker compose --profile report run --rm --no-deps -v "$PWD/docs/v1.1/tracking:/input:ro" experiment ros2 run drone_lab tracking_eval --detections /input/detections.json --out /reports/check-tracking
```

Obserwator jest dodatkowym procesem ROS 2 dla MuJoCo. Działa na tematach /camera/image_raw oraz /drone/odom. Dopasowuje identyczne znaczniki symulacji, odrzuca zbyt stare dane i publikuje wyłącznie /research/tracks. Zwraca czas obrazu, czas inferencji w ms, numery i współrzędne ramek oraz pole measured. Wartość false oznacza predykcję. Nie ma połączenia z wyjściem silników.

```bash
FOLLOW_XY=true ESTIMATOR=ekf docker compose -f compose.compact.yaml up --build -d
./lab --compact ros2 run drone_lab tracking_shadow
# W osobnym terminalu
./lab --compact ros2 topic echo /research/tracks
```

Opcję adaptacyjną włącza się przez `--ros-args -p adaptive:=true` przy uruchomieniu obserwatora. Zakończ próbę przez Ctrl+C i `docker compose -f compose.compact.yaml down`. Przy dużym obciążeniu CPU inferencja może trwać dłużej niż odstęp między klatkami. Zestawienie offline nie mierzy zdolności pracy w czasie rzeczywistym. W Gazebo znaczniki czasu odometrii i ekspozycji mają obecnie inne podstawy czasu, dlatego ten obserwator jest przeznaczony dla profilu MuJoCo.

## Publikacje i decyzje badawcze

Przegląd z 25 grudnia 2026 obejmuje wybrane materiały RSS i preprinty arXiv. Wyniki w tabelach wyżej pochodzą z naszego symulatora. Dla każdej pracy rozróżniamy pomysł z publikacji, zakres własnej implementacji i możliwy kolejny test.

| Źródło | Wniosek dla projektu |
|---|---|
| [Liu i Wang, Recovery-Aware Energy-Limiting Control Barrier Functions, arXiv v4, 6 grudnia 2026](https://arxiv.org/abs/2612.00945v4) | Silne hamowanie poziome może ograniczyć rezerwę ciągu pionowego. Z tego powodu sprawdzamy jednocześnie odstęp i wysokość. Własny filtr wykorzystuje prosty model drogi hamowania. Nie implementuje dwustopniowego QP z Budget-CBLF i nie dziedziczy jego gwarancji. |
| [Shan i in., JitTrack, arXiv v1, 11 sierpnia 2026](https://arxiv.org/abs/2608.10485v1) | Ruch kamery utrudnia dopasowanie kolejnych ramek. Przetestowaliśmy korektę geometryczną przed dopasowaniem. JitTrack stosuje model transformerowy i uczenie z zaburzeniami ruchu. |
| [Tang i in., FlexTrack, arXiv v1, 16 grudnia 2026](https://arxiv.org/abs/2612.26504v1) | Decyzję o analizie klatki można oprzeć na stanie śledzenia. Zaimplementowaliśmy własną prostą regułę, bez trenowania kontrolera Mamba. Wskaźniki liczymy na wszystkich widocznych klatkach, osobno z predykcją i bez niej. |
| [Jocher i in., Ultralytics Tracker, arXiv v2, 17 grudnia 2026](https://arxiv.org/abs/2612.14102v2) | Autorzy wykorzystują niepewność ruchu i reprezentacji z detektora. Kolejne porównanie wymaga scen z kilkoma przecinającymi się sylwetkami, miar HOTA i IDF1 oraz analizy licencji przed włączeniem zewnętrznych wag. |
| [HumanFlow, RSS 2026, DOI 10.15607/RSS.2026.XXII.071](https://www.roboticsproceedings.org/rss22/p071.html) | Powiązanie prognozy ruchu z geometrią otoczenia ma znaczenie podczas zasłonięć. Kolejny test powinien uwzględnić rzeczywistą przeszkodę między kamerą a modelem i osobno ocenić brak obrazu oraz częściową widoczność. |
| [Galilean State Estimation for Inertial Navigation Systems with Unknown Time Delay, RSS 2026, DOI 10.15607/RSS.2026.XXII.130](https://www.roboticsproceedings.org/rss22/p130.html) | Opóźnienie czujnika można modelować jako część stanu filtru. Wcześniej trzeba zmierzyć różnicę między chwilą pomiaru a odbiorem i rozdzielić opóźnienie od braku pomiarów. |
| [Mu i in., UniIO, arXiv v1, 9 grudnia 2026](https://arxiv.org/abs/2612.15125v1) | Sieć przewiduje prędkość i niepewność z danych IMU. Przed eksperymentem z uczeniem trzeba porównać spójność kowariancji EKF podczas zaniku GPS i po jego powrocie. |
| [Liu i in., H2-DETR, arXiv v1, 9 grudnia 2026](https://arxiv.org/abs/2612.14489v1) | Wieloskalowe cechy obrazu mogą pomóc przy małych obiektach. Kryterium ewentualnej zmiany YOLOX to skuteczność na niewielkich sylwetkach oraz opóźnienie na tym samym CPU przy identycznej rozdzielczości wejściowej. |

## Kontynuacja

Największy pozostający błąd wysokości PID w serii 300–371 występuje w próbie 316. W następnym eksperymencie należy rejestrować innowację GPS, odchylenie standardowe wysokości z EKF i faktyczny błąd Z. Warto osobno porównać utratę GPS, wzrost szumu i brak obrazu. Kryterium przyjęcia zmiany to mniejszy błąd wysokości przy zachowaniu odstępu i czasu śledzenia, także na kolejnych niewykorzystanych ziarnach. Osobnym zadaniem pozostaje diagnoza powtórzonych znaczników IMU w Gazebo.
