# Drone ROS 2 Sim

Laboratorium stabilizacji lotu i śledzenia jednej osoby w symulacji 3D. Dron startuje, osiąga 2,6 m i utrzymuje pozycję. Obraca się wokół osi pionowej, żeby utrzymać idącą postać w środku kadru. Co 12 s boczny podmuch sprawdza reakcję regulatora.

**ROS 2 Lyrical Luth LTS • MuJoCo 3.8.1 • Crazyflie 2.x • OpenCV DNN • Docker Compose**

![Panel lotu i detekcja z kamery w symulacji](docs/dashboard.png)

## Pierwszy lot

Wymagany jest Docker z BuildKit i Compose v2 na kontenerach Linux. Weryfikowano architekturę x86-64. Renderowanie używa Mesa EGL na CPU. Host nie potrzebuje ROS, serwera X ani karty NVIDIA. Pierwsza budowa pobiera obraz ROS, biblioteki i wagi YOLOX z kontrolą SHA-256.

```bash
git clone https://github.com/JakubCzech/drone-ros2-sim.git
cd drone-ros2-sim
docker compose build simulator
docker compose up -d
docker compose ps
```

Otwórz **[panel lotu](http://127.0.0.1:8080)**. Po rozruchu zobaczysz obraz RGB z ramką detekcji, błąd poziomy, wysokość, orientację, obroty i wykres odległości od punktu startu. Port jest dostępny tylko lokalnie. Podczas startu cel może być poza kadrem. Zegar symulacji rusza po połączeniu symulatora ze sterownikiem.

```bash
./lab ros2 node list
./lab ros2 run drone_lab smoke
docker compose logs -f flight tracker
# Ctrl+C kończy podgląd logów
docker compose --profile record down
```

### Wariant w jednym kontenerze

Przy ograniczonym miejscu na dysku lub problemach z multicastem DDS uruchom pięć procesów przez ROS Launch. Zatrzymaj wcześniej drugi wariant. Oba używają tego samego portu i domeny ROS.

```bash
docker compose -f compose.compact.yaml up -d --build
./lab --compact ros2 run drone_lab smoke
docker compose -f compose.compact.yaml down
```

Do kolejnych poleceń `./lab` dodaj `--compact` w tym wariancie. Przy poleceniach Compose używaj wtedy `-f compose.compact.yaml` i zmieniaj konfigurację całego serwisu `compact`.

## Eksperymenty

1. **Dwa detektory.** Domyślny `vest` wykrywa pomarańczową kamizelkę w kontrolowanej scenie. Polecenie `DETECTOR=yolox docker compose up -d tracker` przełącza na YOLOX-S, klasę COCO `person` z progiem 0,35. Model wybiera najlepszą ramkę w każdej klatce, bez identyfikacji i bez utrzymywania tożsamości wielu osób. Na wolnym CPU częstotliwość detekcji może spaść. Przy opóźnieniu ≥0,8 s sterownik odrzuca pomiar.
2. **Utrata celu.** Wykonaj `./lab ros2 param set /camera hidden true`. Postać znika, a kontroler utrzymuje bieżący kurs i pozycję. Przywróć ją przez `./lab ros2 param set /camera hidden false`. Możesz też zatrzymać proces przez `docker compose stop tracker` i wznowić go przez `docker compose start tracker`. Po powrocie detekcji cel musi być w polu widzenia.
3. **Zawis bez śledzenia.** Uruchom od początku przez `docker compose down`, następnie `TRACKING=false docker compose up -d`. Porównaj błąd poziomy i wykres XY. W czasie 6,0–6,4 s każdego cyklu działa siła 0,032 N w kierunku +Y świata. Ustaw `GUST_N=0.0`, aby ją wyłączyć.
4. **Rejestracja ROS 2.** W wariancie wielokontenerowym wykonaj `docker compose --profile record up -d recorder`, następnie `docker compose --profile record stop recorder`. Katalog `bags/` zawiera nagranie MCAP wraz z metadanymi. Surowe RGB przy 10 Hz zajmuje około 276 MB/min. Zatrzymaj nagrywanie po eksperymencie.

Aby zachować ustawienia, skopiuj `.env.example` do `.env`. Po zmianie wykonaj `docker compose up -d`. Dla `HEIGHT_M` i `GUST_N` używaj liczb z kropką. Parametry dobrano dla wysokości 2,6 m i stałego pochylenia kamery −15°. Zmiana wysokości może usunąć cel z kadru.

## Architektura

| Serwis | Zadanie | Główne wyjścia |
|---|---|---|
| simulator | Fizyka 6 DoF, model CF2X, dynamika napędów, podmuch | /clock, /drone/odom, /drone/imu |
| flight | Kaskadowy regulator PD pozycji i orientacji, rozdział ciągu | /drone/motors |
| camera | Renderowanie z pozycji drona, ruch postaci, parametry kamery | /camera/image_raw, /camera/camera_info |
| tracker | Detekcja w RGB, błąd kątowy, obraz z ramką | /vision/target, /vision/overlay/compressed |
| dashboard | Lokalny podgląd HTTP tylko do odczytu | /state, /frame.jpg |
| recorder | Opcjonalny zapis ośmiu tematów, profil record | bags/ |

Model drona jest częścią fizyki MuJoCo w [cf2x.xml](drone_lab/models/cf2x.xml). Kamera odtwarza tę samą scenę dla pozy z odometrii. Detektor dostaje wyłącznie piksele. Własny detektor można dodać w [vision.py](drone_lab/vision.py) lub zastąpić cały serwis `tracker`. Opis sygnałów i założeń znajduje się w [dokumentacji modelu](docs/model.md).

### Testy i diagnostyka

```bash
./lab python -m unittest discover -s src/drone_lab/tests -v
./lab ros2 run drone_lab smoke
./lab ros2 topic hz /camera/image_raw
./lab ros2 topic echo /vision/target --once
```

Testy lokalne sprawdzają dynamikę, alokację ciągu, utratę celu, niepoprawne komendy oraz oba detektory na renderach. Test integracyjny wymaga działającej symulacji z ustawieniami domyślnymi i widoczną postacią. Po zmianie kodu przebuduj obraz i odtwórz usługi przez `docker compose build simulator && docker compose up -d --force-recreate`.

Jeśli czas nie płynie, sprawdź `docker compose logs simulator flight` oraz `./lab ros2 topic info /drone/motors -v`. W przypadku braku obrazu sprawdź `docker compose logs camera tracker`. Wariant kompaktowy omija transport między kontenerami.

**Zakres** — eksperymenty w symulacji. Sterownik ma idealną odometrię, nie realizuje estymacji z IMU, omijania przeszkód ani lotu za osobą w osi XY. Nie podłączaj go do fizycznych napędów.
