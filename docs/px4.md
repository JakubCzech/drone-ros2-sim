# PX4 SITL, Gazebo Harmonic i telemetria ROS 2

Ten wariant służy do prób startu, zawisu i lądowania z autopilotem PX4. Do autonomicznego lotu z kamerą, LiDAR-em i planerem A* służy [osobny profil badawczy X500](research.md). Porównanie regulatorów na Crazyflie nie stanowi testu X500.

## Uruchomienie

```bash
docker compose -f compose.px4.yaml up -d --build
docker compose -f compose.px4.yaml logs -f px4
```

Poczekaj na `Ready for takeoff!`. W trakcie inicjalizacji filtra PX4 i połączenia z telemetrią mogą występować ostrzeżenia o braku GCS. Zakończ podgląd logów za pomocą Ctrl+C. W razie braku gotowości najpierw sprawdź logi obu usług.

```bash
./px4/flight.sh status
./px4/flight.sh takeoff
# Poczekaj na przejście z Takeoff do Hold.
./px4/flight.sh status
docker compose -f compose.px4.yaml exec -T telemetry \
  bash /lab/src/drone_lab/entrypoint.sh ros2 topic echo --once /px4/odom nav_msgs/msg/Odometry
./px4/flight.sh land
# Poczekaj na potwierdzenie Disarmed.
./px4/flight.sh status
docker compose -f compose.px4.yaml down
```

Na zimnym starcie inicjalizacja może zająć kilkadziesiąt sekund. Skrypt wywołuje wyłącznie `px4-commander` wewnątrz serwisu `px4`. Start i lądowanie są jawne. Włączenie Compose samo nie uzbraja symulatora.

## Zakres integracji

- [Oficjalny obraz PX4](https://hub.docker.com/r/px4io/px4-sitl-gazebo) w wersji `v1.18.0` dostarcza firmware SITL, Gazebo Harmonic, domyślny świat i model `gz_x500`. Silnik działa bez GUI. Sygnały z czujników symulowanych przez Gazebo trafiają do wbudowanego estymatora PX4.
- Drugi kontener uruchamia węzeł `px4_telemetry` w ROS 2 Lyrical. Współdzieli przestrzeń sieciową symulatora i korzysta z lokalnego gniazda UDP 14540. Odbiera MAVLink z portu 14580, odsyła heartbeat GCS raz na sekundę. Nie przekazuje sterowania zewnętrznemu urządzeniu. Żaden port pojazdu nie jest publikowany na hoście.
- `/px4/odom` ma typ `nav_msgs/Odometry`. Pozycja lokalna jest przeliczana z NED na ENU. Prędkości i osie kadłuba są wyrażone w FLU zamiast FRD. Węzeł łączy LOCAL_POSITION_NED z najnowszym ATTITUDE, pomija pary oddalone o ponad 250 ms, a czas nagłówka odpowiada odbiorowi w ROS. Układ `px4_enu` odnosi się do lokalnego początku PX4.
- `/px4/armed` ma typ `std_msgs/Bool`. Flaga pochodzi z wiadomości HEARTBEAT autopilota.

## Zweryfikowany przebieg

W teście z Gazebo Sim 8.15.0 i X500 autopilot przeszedł do Hold przy wysokości zadanej 2,5 m. Odczyt ROS w tej chwili wynosił 2,456 m. Po komendzie lądowania PX4 zgłosił `Landing detected` i `Disarmed by landing`. Jest to pojedynczy odczyt podczas zawisu, bez statystyki dokładności wysokości. Obrazy w środowisku testowym spłaszczono z powodu ograniczeń dysku VFS. Zwykła instalacja korzysta z podanych wyżej obrazów i pliku Dockerfile.
