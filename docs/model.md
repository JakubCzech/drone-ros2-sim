# Model i interfejsy

## Założenia

- [ROS 2 Lyrical Luth](https://docs.ros.org/en/lyrical/Releases.html), Ubuntu 26.04, Python 3.14. Obraz bazowy `ros:lyrical-ros-base`.
- Model inspirowany [Bitcraze Crazyflie 2.x](https://www.bitcraze.io/products/crazyflie-2-1/) z parametrami [CF2X](https://github.com/utiasDSL/gym-pybullet-drones/blob/main/gym_pybullet_drones/assets/cf2x.urdf). Geometria MJCF jest uproszczona. Nie uwzględnia masy kamery, baterii rozładowującej się w czasie, turbulencji od śmigieł ani deformacji ramy.
- Masa 27 g, odległość środka od wirnika 39,7 mm, bezwładność diagonalna [1,4, 1,4, 2,17] × 10⁻⁵ kg·m². Ciąg pojedynczego wirnika F = 3,16 × 10⁻¹⁰ × RPM² N. Limit 0,149 N. Moment reakcyjny ±0,02512658 × F N·m. Przyjęta stała czasowa obrotów 18 ms.
- [MuJoCo](https://mujoco.readthedocs.io/) integruje ruch bryły metodą RK4 z krokiem 2 ms. Co pięć kroków wysyłany jest stan. Symulator czeka na komendę z identycznym znacznikiem czasu i ponawia stan po 50 ms bez odpowiedzi. Pauza sterownika zamraża czas fizyki. Dla drona fizycznego wymagany jest odrębny mechanizm awaryjny.
- [Sterownik](../drone_lab/control.py) działa w czasie symulacji z częstotliwością 100 Hz. Regulator pozycji wyznacza ciąg i pochylenia, a regulator orientacji wyznacza momenty. Odwrotna macierz alokacji wylicza cztery ciągi. Model wykorzystuje prędkości wirników w rad/s. Przy obciążeniu CPU czas symulacji może płynąć wolniej niż rzeczywisty.
- Kamera otworkowa ma rozdzielczość 480 × 320, pionowe pole widzenia 55°, pochylenie −15° i nominalnie 10 klatek/s. Postać jest kinematyczna i nie oddziałuje z dronem. Kamera korzysta z rzeczywistej pozy symulatora. W scenariuszach blackout i combined przez 2 s nie publikuje klatek.
- Wagi [YOLOX-S z OpenCV Zoo](https://github.com/opencv/opencv_zoo/tree/main/models/object_detection_yolox) są pobierane podczas budowy, weryfikowane i przechowywane w obrazie. Wnioskowanie jest lokalne. Patrz [licencja modelu](https://github.com/opencv/opencv_zoo/blob/main/models/object_detection_yolox/LICENSE).

[Opis regulatorów, szumów i EKF](experiments.md) zawiera parametry wariantów. Interfejsy odrębnego symulatora opisano w [instrukcji PX4](px4.md).

## Konwencje ROS

Układ świata ma oś Z w górę. Dron startuje wzdłuż +X. Układ bryły ma osie X do przodu, Y w lewo i Z w górę. W kamerze X wskazuje w prawo, Y w dół, Z do przodu. Wszystkie dane mają znaczniki w czasie symulacji. Węzły używają czasu z nagłówków. Węzeł zewnętrzny może użyć parametru `use_sim_time:=true`.

| Temat | Typ | Znaczenie |
|---|---|---|
| /clock | rosgraph_msgs/Clock | Czas symulacji |
| /drone/odom | nav_msgs/Odometry | Poza w world, prędkości w base_link, źródło truth lub ekf |
| /sim/truth | nav_msgs/Odometry | Rzeczywisty stan symulatora do renderowania i oceny |
| /drone/gps | sensor_msgs/NavSatFix | Syntetyczny pomiar GPS 10 Hz, może zanikać |
| /drone/imu | sensor_msgs/Imu | Zaszumiona orientacja, żyroskop i akcelerometr w środku bryły |
| /drone/motors | sensor_msgs/JointState | Pole velocity w rad/s, kolejność fl, rl, rr, fr. Dodatnie wartości oznaczają moduły prędkości |
| /camera/image_raw | sensor_msgs/Image | rgb8, reliable, kolejka 2 |
| /camera/camera_info | sensor_msgs/CameraInfo | Parametry wewnętrzne, bez dystorsji, best effort |
| /vision/target | geometry_msgs/Vector3Stamped | x i y to kąty w radianach do punktu na tułowiu względem środka kadru. z = 1 dla detekcji lub 0 przy braku celu |
| /flight/mode | std_msgs/String | HOLD, YAW, ACQUIRE lub FOLLOW |
| /flight/estimate | geometry_msgs/PointStamped | Szacowane położenie w world, tylko w FOLLOW |
| /flight/distance | std_msgs/Float64 | Zadany odstęp w metrach |
| /vision/overlay/compressed | sensor_msgs/CompressedImage | JPEG z ramką detekcji, best effort |

## Własny tracker

Zatrzymaj poprzedni serwis `docker compose stop tracker`. Dodaj swój węzeł do tej samej sieci Compose i domeny DDS. Dla każdej klatki opublikuj `/vision/target` z oryginalnym nagłówkiem obrazu. Oblicz kąty jako `atan2(u-cx, fx)` i `atan2(v-cy, fy)` dla punktu na tułowiu (u, v). Dla samej kamizelki jest to środek ramki, a dla pełnej sylwetki środek szerokości na wysokości 35% ramki od góry. W razie braku detekcji wyślij wektor zerowy. Do prezentacji w panelu publikuj również JPEG na `/vision/overlay/compressed`.

## Tryby lotu

- `HOLD` utrzymuje pozycję i kurs. Gdy dron traci cel podczas lotu, punkt zawisu znajduje się 0,32 s ruchu przed nim przy dotychczasowej prędkości. Taki wybór umożliwia hamowanie bez gwałtownego powrotu do punktu startu.
- `YAW` działa przy `tracking=true` i `follow_xy=false`. Kąt poziomy i kurs w chwili ekspozycji wyznaczają zmianę kursu.
- `ACQUIRE` oznacza oczekiwanie na drugą zgodną obserwację. Dron może obracać się w kierunku celu.
- `FOLLOW` wymaga `tracking=true` i `follow_xy=true`. Dla pozycji i orientacji drona z chwili ekspozycji [algorytm](../drone_lab/follow.py) przecina promień kamery z poziomą płaszczyzną na wysokości 1,16 m. Odrzuca promienie skierowane w górę, prawie poziome oraz pomiary poza zakresem 1,8–9 m. Filtr alfa-beta szacuje pozycję i prędkość postaci, a następnie przewiduje jej położenie do 0,45 s naprzód.

Dla oszacowanej pozycji (x, y) sterownik celuje w (x − distance, y). Oznacza to lot równoległy wzdłuż pasa. Odległość euklidesowa XY podczas zakrętu może przekraczać zadany odstęp. Ograniczenia punktu zadanego to X od −1,5 do 2,0 m i Y od −3,8 do 3,8 m. W FOLLOW zadana prędkość XY jest ograniczona do 1,65 m/s, a zadane przyspieszenie do 1,45 m/s². Są to ograniczenia regulatora. Podmuch lub bezwładność mogą spowodować przekroczenie ich przez rzeczywisty stan.

Brak detekcji kończy podążanie od razu. Przy braku wiadomości ważność pomiaru wygasa po 0,8 s czasu symulacji od ekspozycji. Dron nie przeszukuje otoczenia po utracie celu. Przy zbyt wolnej inferencji wybierz `DETECTOR=vest`. Po zmianie rozdzielczości lub pozycji kamery zaktualizuj jej model w kodzie i przetestuj projekcję.
