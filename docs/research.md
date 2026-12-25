# Laboratorium X500 i porównanie regulatorów

Projekt służy wyłącznie do symulacji na syntetycznych scenach. Profil X500 automatycznie uzbraja **symulowany** autopilot po pozytywnych testach wstępnych. Nie udostępniaj portów MAVLink i DDS, nie podłączaj sprzętu i nie używaj sieci hosta.

## Lot z kamerą i LiDAR-em

Wymagany jest Docker Compose v2 na Linux/amd64. Pierwsze uruchomienie pobiera obraz PX4 z Gazebo Harmonic przypięty do skrótu obrazu i buduje aplikację ROS 2 Lyrical. Profil badawczy ma osobną nazwę projektu. Jeśli inny panel zajmuje port 8080, ustaw zmienną LAB_PORT.

```bash
DWELL_S=25 make research
docker compose -f compose.research.yaml logs -f sitl lab
# Po zakończeniu obserwacji zamknij podgląd logów przez Ctrl+C.
make research-down
```

[Panel lokalny](http://127.0.0.1:8080) pokazuje kamerę, orientację, odometrię ENU, ślad lotu, punkty LiDAR-u i plan A*. Przeciągnij widok 3D, żeby go obrócić. Kółko myszy zmienia skalę. Przyciski zatrzymują sam widok i zapisują do 600 próbek z ostatniej minuty w CSV. Symbol ramy drona jest powiększony. Plan i chmura wykorzystują ostatnią dostępną pozę, możliwe są przesunięcia przy ruchu.

Jedno uruchomienie obsługuje jeden start. Do kolejnej próby wykonaj `make research-down` i ponownie uruchom profil. Wariant [samej telemetrii](px4.md) pozostaje dostępny.

| Stan | Zachowanie |
|---|---|
| WAIT, PRIME | Kontrola pozycji i łączności, minimum 2 s strumienia setpointów, żądanie Offboard i uzbrojenia |
| ASCEND | Wznoszenie do 2,6 m względem miejsca startu |
| HOVER | Do 18 s na śledzenie, zmienna DWELL_S przyjmuje od 2 do 60 s. Bez świeżego celu planowany jest zawis |
| RETURN | Powrót w okolicę początku lokalnego układu PX4 po ścieżce planera |
| LAND, DONE | Polecenie lądowania w PX4, oczekiwanie na rozbrojenie i koniec lotu |
| ABORT | Przerwanie misji przy błędnej odometrii, utracie Offboard, przekroczeniu granic lub limitu czasu. Gdy dron jest uzbrojony, adapter żąda lądowania. Przy zerwanej komunikacji działają zabezpieczenia PX4 |

### Przepływ danych

* **sitl** uruchamia Gazebo, PX4, Micro XRCE-DDS Agent oraz adaptery w ROS 2 Jazzy z obrazu producenta. Wersje tematów pozycji i statusu wynikają z wbudowanych px4_msgs. Skrypt px4/world.py dołącza sensory do base_link w modelu x500_base i zachowuje wtyczki silników X500. Scena zawiera dwie uproszczone sylwetki, słupek i przesuwającą się przeszkodę.
* **lab** uruchamia w ROS 2 Lyrical telemetrię lokalną, percepcję, planowanie i panel. Obie dystrybucje wymieniają standardowe komunikaty ROS przez Fast DDS UDP w prywatnej sieci. Domena 0 odpowiada ustawieniom klienta PX4. Odometria z lokalnego MAVLink służy do wizualizacji i przeliczeń. Dane stanu i polecenia Offboard trafiają przez DDS.
* **panel** przekazuje wyłącznie port HTTP z sieci symulacji na adres 127.0.0.1. Nie udostępnia portów sterujących.
* **octomap** to opcjonalna osobna mapa 3D. Uruchom ją przez `docker compose -f compose.research.yaml --profile mapping up -d --build`. Serwer używa /lidar/points oraz TF. Do planowania przeszkód ruchomych służy lokalna mapa z wygasaniem obserwacji. OctoMap udostępnia długotrwałą mapę do inspekcji.

| Temat | Zawartość |
|---|---|
| /camera/image_raw, /camera/depth | RGB8 i 32FC1 w metrach, 480 × 320, sparowane według identycznego znacznika Gazebo |
| /vision/optical | Punkt na tułowiu w układzie optycznym z mediany poprawnych głębokości |
| /vision/overlay/compressed | Ramki i numery śladów. Znak zapytania oznacza predykcję bez potwierdzonego pomiaru |
| /px4/odom, /px4/armed | Pozycja, orientacja, prędkość i stan uzbrojenia |
| /tf, /tf_static | px4_enu → x500_base → lidar oraz camera → camera_optical |
| /flight/estimate | Pozycja celu w lokalnym ENU |
| /lidar/points | PointCloud2 z 180 kierunkami i 12 warstwami, zakres 0,45–12 m |
| /lab/path, /lab/waypoint | Ścieżka 3D i najbliższy punkt dla adaptera Offboard |
| /lab/guidance, /flight/mode | FOLLOW, NO_TARGET, BLOCKED lub RETURN oraz faza misji |

Aby zbadać dane w RViz2 bez udostępniania sieci symulatora, nagraj je wewnątrz serwisu podczas lotu, a następnie odtwórz na stacji z ROS 2 i RViz2. Zakończ nagranie przez Ctrl+C przed kopiowaniem. Użyj świeżej nazwy katalogu dla każdej próby.

```bash
docker compose -f compose.research.yaml exec lab bash /lab/src/drone_lab/entrypoint.sh ros2 bag record -o /tmp/x500 --topics /tf /tf_static /px4/odom /lidar/points /camera/image_raw /lab/path
mkdir -p bags
docker compose -f compose.research.yaml cp lab:/tmp/x500 ./bags/x500
# W dwóch terminalach z aktywnym środowiskiem ROS 2
rviz2 -d px4/lab.rviz
ros2 bag play bags/x500
```

### Wybór celu i ograniczenia

W scenie Gazebo domyślny detektor wybiera jedyną pomarańczową kamizelkę. Wariant `DETECTOR=yolox TARGET_ID=1 make research` używa klasy person, NMS i uproszczonego ByteTrack. Najpierw dopasowuje mocne detekcje według IoU, potem słabsze do potwierdzonych śladów. Filtr Kalmana przewiduje narożniki. Dopasowanie obejmuje do ośmiu ramek na klatkę. Po 0,9 s bez dopasowania ślad wygasa. Numer oznacza krótkotrwały ślad w tej sesji. Zasłonięcie lub przecięcie sylwetek może zmienić przypisanie. Sterowanie wymaga świeżego potwierdzenia RGB-D. YOLOX może pominąć uproszczone sylwetki. Numer w działającej sesji zmienisz przez

```bash
docker compose -f compose.research.yaml exec lab bash /lab/src/drone_lab/entrypoint.sh ros2 param set /rgbd_tracker target_id 2
```

Czas ekspozycji RGB i głębi pochodzi z Gazebo. Obserwacja używa czasu odebrania pary przed inferencją, a odometria czasu lokalnego odbioru. Przy przeciążeniu CPU opóźnienie może pogorszyć lokalizację. Pełny test X500 przeprowadzono z kamizelką.

Lokalna siatka ma krok 25 cm. Planer A* używa sześciu sąsiadów, odświeża trasę co 150 ms, rozszerza przeszkody o 75 cm i usuwa pomiary po 1,2 s. Brak skanu przez 650 ms zatrzymuje planowanie. Granice dla punktów trasy wynoszą X od −2 do 2,25 m, Y od −3 do 3 m, Z od 2 do 3,5 m. Zaplanowane punkty omijają aktualnie widoczny cel z zapasem 25 cm ponad 3 m. Nieznane komórki są przejezdne. Reakcja na ruch polega na ponownym planowaniu z bieżących pomiarów. Brak gwarancji odległości przy opóźnieniu, dryfie, utracie detekcji lub hamowaniu. Testy stabilizacji CF2X używają własnej pętli sterowania i oddzielnych kryteriów oceny.

![Kadr RGB z Gazebo z zaznaczoną kamizelką](x500-camera.jpg)

## Powtarzalne porównania w MuJoCo

| Polecenie | Wynik |
|---|---|
| `make config` | Walidacja wszystkich konfiguracji Compose |
| `make test` | Budowa i testy pakietu w ROS 2 Lyrical |
| `make ci` | Dodatkowo 6 lotów na stałych ziarnach 300 i 301, z kontrolą naruszeń i progów błędu |
| `make inference` | Pomiar YOLOX po rozgrzewce na 12 tych samych renderach. Standardowy obraz OpenCV obsługuje CPU. Porównanie CUDA wymaga kompilacji OpenCV DNN z CUDA oraz dostępu do GPU |
| `make tune` | 12 zestawów mnożników PID na dwóch ziarnach i walidacja na czterech innych. Wyniki w reports/tune |
| `make benchmark-full JOBS=3` | Strojenie i 216 porównawczych lotów, CSV, JSON i interaktywny reports/research/index.html |

W serii porównawczej każdy regulator otrzymuje te same 72 przypadki. Ziarna 300–371 określają szum IMU i GPS, jasność renderów, amplitudę wiatru oraz opóźnienie detekcji 40, 120 lub 240 ms. Co drugi przypadek zawiera też zanik GPS i obrazu. Obraz z MuJoCo renderowany jest z częstotliwością 4 Hz, regulator działa przy 100 Hz, a fizyka przy 500 Hz. Każdy lot trwa 12 s czasu symulacji, wskaźniki stabilizacji obejmują ostatnie 7 s. Detektor korzysta z kamizelki. Nie ma podglądu współrzędnych postaci w sterowniku.

Wynik strojenia dotyczy walidacji na czterech ziarnach. Dopiero szersza seria ujawnia część błędów. Wartości w tuning.json nie zmieniają konfiguracji uruchomionego drona. Do odtworzenia wariantu z raportu ustaw `CONTROLLER=pid PID_SCALES=0.85,0.7,1.2 FOLLOW_XY=true` przed poleceniem Compose. Wynik naruszenia oznacza poziomy odstęp poniżej 3 m lub wysokość poza otwartym przedziałem 1,8–3,4 m od 5. sekundy. Każdy przypadek z naruszeniem obniża pozycję w rankingu. O kolejności przy remisie decyduje średnia kara opisana w raporcie.

[Workflow](../.github/workflows/lab.yml) uruchamia make ci dla zmian na main i pull requestów. Opcjonalny pełny test włącza się w Actions przez Run workflow i pole full. Po udanych testach spakowane źródła i raporty są dostępne przez 7 dni w artefaktach prywatnego repozytorium. Do uruchomienia lokalnego GitHub Actions nie jest wymagany.

## Zapis weryfikacji wersji 1.0.0

- [Lot z zasłonięciem celu](research/sitl.csv) przedstawia próbki zapisane w przybliżeniu co sekundę czasu rzeczywistego. Po dwóch próbkach NO_TARGET nastąpił powrót do FOLLOW. Przy lądowaniu PX4 zgłosił przerwę danych akcelerometru i ponownie wykrył kontakt z ziemią. Po rozbrojeniu końcowa pozycja modelu w Gazebo była około 22 cm od miejsca startu w poziomie. Kolumny ENU to estymata, która może różnić się od pozycji fizycznej modelu.
- [Kolejny lot w Compose](research/compose-flight.txt) zakończył się stanem DONE i rozbrojeniem. W trakcie zawisu odnotowano powtórzony znacznik czasu żyroskopu i akcelerometru. Przy teście użyto lokalnie spłaszczonych obrazów na ograniczonym dysku i kompilacji aktualnych źródeł przez colcon wewnątrz kontenera. Wizualizację sprawdzono w Chromium. Opcjonalnych OctoMap i RViz2 nie uruchamiano.
- [Migawka panelu X500](research/x500.png) wykorzystuje zapisane dane i obraz z kamery w trakcie śledzenia. Kamera i odometria działają z różnymi częstotliwościami. Widok pojedynczej próbki nie ma historii trajektorii.
- [Wynik YOLOX](research/inference.json) obejmuje czas modelu i obróbki ramek na CPU z równolegle działającym Gazebo. Środowisko testowe nie udostępniało backendu CUDA.
- [Porównanie regulatorów](research/index.html) pochodzi z 216 lotów z renderowaniem RGB i EKF na CPU. [Dane treningowe](research/train.csv) oraz [walidacyjne](research/validation.csv) są oddzielne. Aby odtworzyć podsumowanie z kompletnych plików CSV i tuning.json, użyj trybu `ros2 run drone_lab research report --out /reports/research` w usłudze experiment z profilem report.
