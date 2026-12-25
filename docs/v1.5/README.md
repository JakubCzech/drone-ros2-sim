# Wybór trzeciej klatki po powrocie obrazu

25 grudnia 2026 · ROS 2 Lyrical LTS · MuJoCo 3.8.1 · Crazyflie 2.x · jedna syntetyczna postać

**W 108 porównaniach po dwusekundowej przerwie kamera z trybem `feedback` skróciła medianę czasu do stabilnego FOLLOW z 620 do 540 ms względem równomiernych 4 Hz.** Potrzebowała 81 dodatkowych zdjęć. Tryb `burst` osiągnął tę samą medianę przy 108 dodatkowych zdjęciach. Gdy postać znikała tylko na drugim zdjęciu, wygrywały równomierne odstępy. Domyślny tryb ROS 2 pozostaje przy 10 Hz.

## Kiedy warto zachować zdjęcie po 250 ms

W tabeli podano mediany czasu od powrotu obrazu do stabilnego FOLLOW w ms. Każda komórka obejmuje 27 lotów. Dla każdego wariantu te same ziarna obejmują cztery długości niewidoczności.

| Niewidoczność od wznowienia kamery | `fixed` | `pair` | `burst` | `feedback` | Klatek na lot przy `feedback` |
|---|---:|---:|---:|---:|---:|
| 0 ms | 370 | 220 | 220 | **220** | 40 |
| 80 ms | 620 | 620 | 370 | **370** | 41 |
| 200 ms | 620 | 870 | 620 | **620** | 41 |
| 360 ms | 870 | 870 | 870 | **870** | 41 |

Przy 80 ms niewidoczności klatki ze 100 i 250 ms potwierdzają powrót postaci. Przy 200 ms ekspozycja po 250 ms jest pierwszą szansą na wykrycie. Przy 360 ms obie wczesne ekspozycje są puste i dodatkowa praca nie przyspiesza powrotu.

| Tryb | Liczba klatek w 108 lotach | Średni czas powrotu | Udział FOLLOW | Średni RMSE odstępu | Średni RMSE wysokości |
|---|---:|---:|---:|---:|---:|
| `fixed` | 4320 | 635,6 ms | 65,35% | 0,408 m | 16,073 cm |
| `pair` | 4320 | 666,7 ms | 64,92% | 0,408 m | 16,071 cm |
| `burst` | 4428 | 539,4 ms | 66,74% | 0,400 m | 16,070 cm |
| `feedback` | 4401 | 541,7 ms | 66,71% | 0,401 m | 16,070 cm |

- Wobec `fixed` nowy wariant był szybszy w 52 parach, równy w 55 i wolniejszy w jednej. Średnia różnica wyniosła 94 ms na korzyść `feedback`. W 10 parach RMSE odstępu wzrósł.
- Wobec `pair` powrót był szybszy w 54 parach, w pozostałych równy. Wobec `burst` był równy w 107 parach i wolniejszy w jednej. Oszczędność 27 klatek to 0,61% wszystkich zdjęć z `burst`. Jeśli liczy się wyłącznie czas powrotu w tej serii, `burst` ma niewielką przewagę.
- W 18 decyzjach przed terminem dotarły dwa wyniki dodatnie, w dziewięciu tylko pierwszy dodatni, w 81 pierwszy wynik był ujemny. Wszystkie 432 loty zakończyły się stabilnym powrotem. Czasy z [wersji 1.4](../v1.4/README.md) uwzględniały także oczekiwanie na pierwszą ekspozycję. Tutaj termin pierwszego zdjęcia pokrywa się z powrotem kamery.

### Przypadek 1099

W [zapisie zdarzeń dla 1099](events-1099.csv) przy widocznej od razu postaci `feedback` uzyskał dwie dodatnie detekcje i rozpoczął FOLLOW o 10,22 s. Pominął klatkę w 10,25 s. Po przełączeniu filtru o 10,30 s estymowana wysokość spadła do 2,183 m przy rzeczywistej wysokości modelu 2,309 m. Zadziałała blokada poniżej 2,21 m. Po ponownym spełnieniu warunku w 10,40 s potrzebne były dwie kolejne obserwacje. Pierwsze 80 ms FOLLOW nie spełniało kryterium stabilności.

W `fixed` zdjęcie z 10,25 s dotarło w 10,37 s i było dostępne po odblokowaniu. Potwierdzenie nastąpiło w 10,62 s. W `feedback` dopiero wyniki z 10,50 i 10,75 s dały stabilny powrót o 10,87 s. Dwie dodatnie detekcje nie przewidują przerwy wywołanej zmianą estymaty wysokości.

## Co robi kamera

Po co najmniej 800 ms między dostępnymi klatkami tryb `feedback` wykonuje ekspozycje w chwili powrotu i 100 ms później. W 250 ms podejmuje jedną decyzję. Od 500 ms wraca do regularnych odstępów 250 ms. Pojedyncza dodatnia detekcja może oszczędzić zdjęcie. Sterownik nadal wymaga dwóch odrębnych detekcji i estymowanej wysokości powyżej 2,21 m.

| Stan w chwili decyzji | Wynik w CSV | Ekspozycja po 250 ms |
|---|---|---|
| Brak wyniku pierwszej klatki | `first_missing` | Tak |
| Pierwsza klatka bez postaci | `first_negative` | Tak |
| Pierwsza dodatnia, druga ujemna | `second_negative` | Tak |
| Pierwsza dodatnia, druga jeszcze nieznana | `first_only` | Nie |
| Obie dodatnie | `both_positive` | Nie |

Kamera używa wyłącznie wyników dostarczonych przed decyzją i przypisanych do wykonanych ekspozycji. Ignoruje duplikaty i wyniki spoza bieżącej pary. Nie ma dostępu do pozycji postaci, harmonogramu zasłonięć ani przyszłych odpowiedzi. W ROS 2 otrzymuje `Vector3Stamped` z `/vision/target`. Liczy się kolejność wywołań węzła. Spóźnioną zwykłą klatkę pobiera bez pomijania. W symulacji deterministycznej w każdym kroku ekspozycja poprzedza odbiór oczekujących wyników.

## Kiedy dodatkowa klatka przeszkadza

W [powtórce próby 836](reference.csv) kamera wraca w 10 s. Wynik pierwszej klatki dociera w 10,24 s, drugiej w 10,34 s. W 10,25 s kamera wybiera `first_only` i pomija zdjęcie. Sterownik pozostaje w ACQUIRE do drugiego pomiaru. Stabilny FOLLOW zaczyna się w 10,34 s jak przy `pair`, wobec 10,49 s przy `fixed` i 11,24 s przy `burst`. Wszystkie 32 wspólne pola trzech starszych wariantów zgadzają się z [wersją 1.4](../v1.4/holdout.csv).

W `burst` zdjęcie z 10,25 s zostaje przetworzone po zmianie filtru wysokości w 10,40 s. Kolejna korekcja XY w 10,74 s przekracza [próg odrzucenia](../v1.4/innovation836.csv). Przy `feedback` pominięcie zdjęcia wydłuża odstęp między pomiarami ze 250 do 400 ms. [Wszystkie korekcje po wznowieniu obrazu](innovation836.csv) są zgodne z `pair`. O 10,74 s odchylenie 1,042 m mieści się w progu 1,510 m. Reguła odrzucania pozostała taka sama. To znany przypadek diagnostyczny, poza nową serią.

## Kiedy brakuje wyniku drugiej klatki

![Dostarczenie wyniku przed decyzją i w tym samym kroku](deadline.svg)

W [48 próbach granicznych](boundary.csv) postać znika tylko między 50 a 150 ms po wznowieniu obrazu. Pierwsze zdjęcie zawiera postać. Wczesne zdjęcie po 100 ms przerywa potwierdzanie, a `fixed` w ogóle nie rejestruje krótkiego zniknięcia. W tym scenariuszu `fixed` odzyskuje FOLLOW o 250–500 ms szybciej od `feedback`. Szybszy powrót nie oznacza, że system lepiej rozpoznaje zniknięcia.

| Opóźnienie detekcji | Odbiór wyniku z 100 ms | Decyzja | `fixed` | `pair` | `burst` | `feedback` |
|---:|---:|---|---:|---:|---:|---:|
| 140 ms | 240 ms | `second_negative` | 390 | 890 | 640 | 640 |
| 150 ms | 250 ms | `first_only` | 400 | 900 | 650 | 900 |
| 240 ms | 340 ms | `first_only` | 490 | 990 | 740 | 990 |
| 250 ms | 350 ms | `first_missing` | 500 | 1000 | 750 | 750 |

Wyniki w ms od wznowienia obrazu w 10 s są identyczne dla ziaren 1134, 1147 i 1160. Zmiana opóźnienia z 140 do 150 ms kosztuje 10 ms transmisji i dodatkowe 250 ms oczekiwania na zdjęcie. Przy 250 ms nie zdążyła nawet pierwsza odpowiedź, więc kamera zachowuje ekspozycję. Ten efekt zależy od kolejności zdarzeń w symulatorze.

## Warunki i odtworzenie

- [Seria główna](flights.csv) obejmuje 27 nowych ziaren 1080–1106. Każde powtarzamy z czterema harmonogramami i czterema czasami początkowej niewidoczności. Kamera wraca po przerwie 2 s dokładnie w 9,50, 10 lub 10,25 s. Każda kombinacja chwili powrotu, mnożnika szumu 0,8 / 1 / 1,4 i opóźnienia 40 / 120 / 240 ms występuje raz na wariant i czas niewidoczności. Siła podmuchu i jasność zależą od ziarna. W obrębie zestawu są stałe.
- Wszystkie loty trwają 12 s. Scenariusz `baro_mid_up` zawiera podmuchy, zwiększony szum, zanik GPS i przesunięcie barometru o +40 cm od 6,5 do 11 s. Używamy `ekf_guard`, PID z mnożnikami 0,85 / 0,70 / 1,20 i kroku 10 ms. Detektor `vest` przetwarza renderowane piksele RGB jednej syntetycznej postaci. W czasie ukrycia znika cały model. Nie trenowaliśmy sieci ani nie mierzyliśmy czasu inferencji YOLOX.
- `recovery_s` mierzy czas od wznowienia kamery do początku co najmniej 500 ms ciągłego FOLLOW po dwóch różnych ekspozycjach z postacią. Mediany obejmują udane powroty. [Podsumowanie](summary.json) podaje liczby powrotów i porównuje tylko dopasowane pary. Udział FOLLOW, RMSE poziomej odległości względem 4 m i RMSE wysokości względem 2,6 m liczymy od 5 s. Liczba klatek obejmuje cały lot. To liczba renderów i wywołań detektora, bez pomiaru zużycia energii.

```bash
make benchmark-feedback JOBS=4
# Tylko cztery powtórki próby 836 po zbudowaniu obrazu
docker compose --profile report run --rm --no-deps experiment \
  ros2 run drone_lab feedback_eval --reference-only --jobs 2 --out /reports/feedback
# Tylko próby z pustą drugą klatką
docker compose --profile report run --rm --no-deps experiment \
  ros2 run drone_lab feedback_eval --boundary-only --jobs 2 --out /reports/feedback
```

[Uruchomienie w Compose](../experiments.md#odzyskanie-śledzenia-po-przerwie-obrazu) · [Harmonogram](../../drone_lab/cadence.py) · [Eksperyment](../../drone_lab/feedback_eval.py) · [Testy](../../tests/test_feedback.py) · [Test ROS 2](../../tests/test_feedback_ros.py)

## Dziennik badań

Daty dotyczą wersji v1 preprintów arXiv. Metadane i abstrakty autorów sprawdzono 25 grudnia 2026. Poniższe prace uzasadniają wybór eksperymentu. Wyniki liczbowe w raporcie pochodzą z naszego symulatora.

| Źródło pierwotne | Wniosek do sprawdzenia w projekcie |
|---|---|
| [Huang i in., Perceive What Matters, 13.03.2026](https://arxiv.org/abs/2603.13176v1) | Autorzy używają wyników wcześniejszych klatek do wyboru modułów percepcji. Sprawdzamy prostszą decyzję o jednej ekspozycji na podstawie detekcji odebranych w terminie. |
| [Yu i in., Rethinking Streaming-Perception Evaluation, 04.10.2026](https://arxiv.org/abs/2610.05578v1) | Opóźnione wyniki mogą zmienić ranking metod. Dlatego osobno sprawdzamy chwile tuż przed terminem i dokładnie w terminie. Nie modelujemy obciążenia akceleratora. |
| [Cheng i in., Adaptive Fast-Slow UAV Navigation, 10.12.2026](https://arxiv.org/abs/2612.16456v1) | Autorzy dopasowują budżet wnioskowania modelu wizyjno-językowego do trudności decyzji i oddzielają planowanie od sterowania. U nas zmienny jest koszt percepcji, a częstotliwość PID pozostaje stała. |
| [Maskeliunas i in., THICKET, 09.12.2026](https://arxiv.org/abs/2612.14752v1) | W planowaniu przy ograniczonej widoczności kluczowa jest niepewność istotna dla decyzji. Rozróżniamy brak odpowiedzi od odpowiedzi ujemnej. Nie wnioskujemy o bezpieczeństwie lotu z samej detekcji. |
| [Da-Silva-Gomez i in., Monocular-Inertial Multi-Gate State Estimation, 11.12.2026](https://arxiv.org/abs/2612.19001v1) | Opóźnienia percepcji i skokowe poprawki estymatora wpływają na sterowanie. Porównujemy chwilę ekspozycji, odbioru i przełączenia filtru w próbie 836. |
| [Engelsman i Klein, Estimation-Aware Control, 11.11.2026](https://arxiv.org/abs/2611.15498v1) | Niepewność stanu może wywołać zbędne korekty. Rejestrujemy błąd wysokości i pokrycie przedziału ±2σ, zachowując wspólne nastawy i progi. |
| [Kouvoutsakis i in., Exploration of a New Inter-Limb Coordination Training Paradigm, 21.12.2026](https://arxiv.org/abs/2612.35882v1) | Autorzy oceniają opóźnienie reakcji w pętli z syntetycznym agentem humanoidalnym. U nas zarówno lot, jak i postać są symulowane. Mierzymy czas do stabilnej reakcji całego układu. |

## Weryfikacja i kolejna próba


W 484 lotach (432 w serii głównej, 48 granicznych i 4 referencyjnych) minimalny odstęp wyniósł 3,197 m. Nie odnotowaliśmy odstępu poniżej 3 m, wysokości poza otwartym przedziałem 1,8–3,4 m od 5 s ani FOLLOW poniżej wymaganego progu estymowanej wysokości. We wszystkich lotach `feedback` wyniki odpowiadają wariantowi `pair` lub `burst` zgodnie z decyzją kamery. Wnioski dotyczą jednego toru w symulacji i czterech równolicznych grup widoczności.

Na CPU z EGL sprawdziliśmy pliki CSV i odtworzyliśmy podsumowanie. Lokalnie przeszły 74 testy, a w izolowanym kontenerze ROS 2 Lyrical wszystkie 75, w tym przekazywanie obrazów i detekcji między węzłami przez DDS. Sprawdziliśmy cztery konfiguracje Compose i w kontenerze powtórzyliśmy próbę 836. Dodatkowe odtworzenie zarejestrowało korekcje XY dla 836 oraz zmiany trybu, detekcje i ekspozycje dla 1099.

W dwóch uruchomieniach pięciu węzłów na żywo (`baro_step`, ziarno 605) odstęp pierwszych dwóch klatek po przerwie wyniósł 130 ms. Podczas równoległych obliczeń trzecia ekspozycja nastąpiła po 270 ms, już po terminie. W drugim uruchomieniu po zakończeniu serii kamera znała pierwszy wynik, pominęła zdjęcie po 250 ms i wykonała kolejne po 500 ms. Dwa uruchomienia nie wystarczają do określenia wpływu obciążenia na opóźnienia.

**Następny eksperyment** powinien sprawdzić, czy po przerwaniu FOLLOW przez blokadę wysokości warto przesunąć następną ekspozycję na chwilę po odblokowaniu. Warunek może korzystać tylko z informacji już otrzymanych przez kamerę. Porównamy 1099, 836 i nowe ziarna przy zmiennym opóźnieniu dostarczenia wyników. Zmierzymy liczbę przegapionych terminów, czas stabilnego powrotu i koszt dodatkowych zdjęć bez zmian progów.
