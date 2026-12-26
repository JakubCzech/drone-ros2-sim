# Kiedy wygasa pomiar kamery?

26 grudnia 2026 UTC · ROS 2 Lyrical LTS · MuJoCo 3.8.1 · Crazyflie 2.x · syntetyczna postać

**W 234 powtórzonych lotach wszystkie 305 wygaśnięć FOLLOW nastąpiło po 800 ms.** W [wersji 1.11](../v1.11/README.md) 41 z nich nastąpiło o 10 ms za późno. Próg pozostał taki sam. Sterownik zaokrągla teraz każdy znacznik symulacji do całkowitych nanosekund przed odjęciem czasów.

![Czas wygaśnięcia w obu wersjach i ostatnie pięć kroków przy granicy w próbie 1747](deadline.svg)

## Co zmieniło się w locie

| Warunki | Loty | Wygaśnięcia FOLLOW | Po 810 ms w 1.11 | Po 810 ms w 1.12 |
|---|---:|---:|---:|---:|
| Seria referencyjna | 18 | 18 | 0 | 0 |
| Pełny zestaw wyników po powrocie kamery | 54 | 54 | 8 | 0 |
| Utrata jednego wyniku | 54 | 79 | 12 | 0 |
| Utrata dwóch wyników | 54 | 100 | 13 | 0 |
| Zasłonięcie postaci na jednej klatce | 54 | 54 | 8 | 0 |
| **Razem** | **234** | **305** | **41** | **0** |

[Każde wygaśnięcie](timeouts.csv) ma w obu wersjach tę samą ostatnią przyjętą ekspozycję. W żadnej parze nie nastąpiło przedwczesne wyjście z FOLLOW. W porównaniu surowych zapisów 362 700 kroków stan FOLLOW i czas przyjętej ekspozycji w tym trybie różniły się tylko w 41 krokach w 32 lotach. Zgadzały się chwile wykonania wszystkich zdjęć i pozostałe przerwy w śledzeniu, w tym 44 z powodu wysokości oraz 46 po otrzymaniu ujemnego wyniku detekcji.

| Miara | 1.11 | 1.12 |
|---|---:|---:|
| Czas w FOLLOW od 5 s do końca lotu | 89,034% | 89,017% |
| Najmniejszy odstęp poziomy w całej serii | 3,1597 m | 3,1613 m |
| Średnia z RMSE odstępu w poszczególnych lotach | 32,118 cm | 32,104 cm |
| Średnia z RMSE wysokości | 12,170 cm | 12,170 cm |
| Loty z naruszeniem badanych granic | 0 | 0 |

**Koszt zmiany.** Sterownik spędził łącznie o 0,41 s mniej w FOLLOW. W 9 lotach RMSE odstępu wzrósł. Największy wzrost wyniósł 6,47 mm w próbie 1764 z kompletem wyników i błędem barometru +40 cm. W tym locie najmniejszy odstęp zmalał z 3,666 do 3,656 m. Korzyścią jest przewidywalny moment reakcji. Zmiany średniego błędu lotu są małe i zależą od scenariusza.

**Dwa loty z identycznym czasem FOLLOW i inną trajektorią.** Powtórzyliśmy próbę 1751 z błędem +40 cm i utratą jednego lub dwóch wyników na kodzie obu wersji. [Zapis sterownika](acquisition.csv) pokazuje pierwszą różnicę w 11,50 s. Pojedynczy pomiar z 10,70 s stracił ważność podczas oczekiwania na potwierdzenie w ACQUIRE. Przejście do HOLD nastąpiło o krok wcześniej i zmieniło zadany kąt obrotu wokół osi pionowej. Te dwa zdarzenia są poza zbiorem 305 wygaśnięć FOLLOW.

[Wszystkie pary lotów](flights.csv) · [Podsumowanie według serii](summary.json) · [Uruchomienie w Compose](../experiments.md#ważność-pomiaru-w-follow)

## Reguła czasu

W próbie 1747 poprzednia wersja obliczała `11.60 - 10.80` jako wartość nieco mniejszą niż 0,8. [Wspólna funkcja](../../drone_lab/follow.py) sprawdza teraz przedział od 0 włącznie do 800 000 000 ns wyłącznie. Odrzuca czasy ujemne, nieskończone, NaN i pomiary z przyszłości. Stosują ją [sterownik](../../drone_lab/control.py), filtr śledzenia, [bufor pozycji przy zmianie EKF](../../drone_lab/switch_tracker.py) i klasyfikacja przyczyn przerw.

- Wynik w wieku 800 ms nie może rozpocząć ani odświeżyć śledzenia. Jeśli sterownik pominie krok, kończy śledzenie przy pierwszym sprawdzeniu po terminie.
- Symulator dostarcza wyniki przed krokiem sterowania. Nowsza ważna obserwacja może podtrzymać FOLLOW w chwili wygaśnięcia starej, jeśli kolejne ekspozycje dzieli mniej niż 800 ms i pomiar przejdzie pozostałe kontrole. Tak zdarzyło się dwukrotnie w serii z jedną stratą, w próbach 1751 przy −40 cm i 1752 przy +40 cm.
- Gdy odstęp między ekspozycjami osiąga 800 ms, nowy pomiar rozpoczyna ACQUIRE. Do FOLLOW potrzeba potwierdzenia. Blokada wysokości zachowuje pierwszeństwo.

W [teście zegara](sweep.csv) sprawdziliśmy dla 360 000 chwil startowych w pierwszej godzinie symulacji trzy czasy od zdjęcia (790, 800, 810 ms) i dwa sposoby tworzenia znaczników. Przy 800 ms poprzednia reguła myliła się 193 042 razy dla `tick × 0,01` oraz 193 143 razy dla przeliczenia pól wiadomości ROS na sekundy. Po zmianie nie stwierdziliśmy błędów w 2 160 000 porównań. To test arytmetyki. Osobno [testy](../../tests/test_deadline.py) obejmują ±1 ns wokół granicy, cofnięcie zegara, duplikaty, starsze wyniki oraz obsługę wiadomości przez węzeł Flight.

## Metoda i ograniczenia

[Program porównawczy](../../drone_lab/deadline_eval.py) odtwarza [scenariusze 1.11](../../drone_lab/expiry_eval.py) w zamkniętej pętli. Bazę stanowią pliki CSV z [commitu fdf702a](https://github.com/JakubCzech/drone-ros2-sim/commit/fdf702ad80cdad1e2969299fffbf332f58698c9c). Dla każdej przerwy typu `timeout` łączymy zapis utraty z trafieniem alarmu `age` i odzyskujemy czas ostatniej przyjętej ekspozycji. Klucz pary obejmuje serię, ziarno, scenariusz i ekspozycję. Brak zgodnej pary zatrzymuje porównanie.

Lot trwa 15,5 s przy 100 Hz. Kamera RGB wykrywa kamizelkę syntetycznej postaci. Używamy PID, `ekf_guard`, eksperymentalnej projekcji prędkości i trybu `resume` z nominalnym rytmem 4 Hz. Występują podmuchy, utrata GPS od 6 do 7,5 s, przesunięcie barometru o ±40 cm od 6,5 do 11 s i przerwa w zdjęciach od 9,5 do 10,5 s. Opóźnienia wyników wynoszą 40–280 ms. Referencja obejmuje ziarna 1674–1682, pozostałe cztery serie używają tych samych ziaren 1740–1766 z oboma znakami błędu. Wyniki opisują powtórzone warunki. Część zdarzeń sprzed powrotu kamery powtarza się w kilku seriach.

Przerwy liczymy w przedziale [5 s, 15 s), udział FOLLOW i RMSE od 5 s do końca lotu. Kontrolujemy odstęp co najmniej 3 m w całym locie, wysokość powyżej 1,8 m i poniżej 3,4 m od 5 s oraz zakaz FOLLOW przy zamkniętej blokadzie wysokości. Brak naruszeń dotyczy tylko tych prób. Zegar CF2X zaczyna się od zera. Test nie obejmuje dużych znaczników czasu uniksowego, synchronizacji fizycznych sensorów, opóźnień sieciowych DDS ani ścieżki PX4.

## Powtarzalność w ROS 2 Lyrical

Pełna seria korzystała z Pythona 3.12.14. W izolowanym kontenerze z Pythonem 3.14.4 zbudowaliśmy pakiet przez colcon. Przeszło 157 testów, a po dodaniu przypadku ACQUIRE ponownie wszystkie 15 testów modułu terminów, łącznie 158 różnych testów. Sprawdziliśmy cztery konfiguracje Compose. W obu środowiskach używaliśmy MuJoCo 3.8.1, NumPy 2.3.5 i OpenCV 4.13.0.

W kontenerze odtworzyliśmy 18 lotów referencyjnych oraz 54 z utratą dwóch wyników. Dla wszystkich 118 wygaśnięć zgadzały się czasy ekspozycji i wyjścia z FOLLOW. Zgadzały się też liczby kroków w FOLLOW, liczby zdjęć oraz wyniki testu zegara. Największa bezwzględna różnica RMSE odstępu wyniosła 0,137 mm w serii referencyjnej i 0,736 mm przy dwóch stratach.

**Test zgodności liczbowej z tolerancją 1 mm nie przeszedł.** W dwóch spośród 54 lotów z dwiema stratami różnica minimalnego odstępu przekroczyła próg. [Różnice w metrach](portability.csv) liczymy jako wynik kontenera pomniejszony o wynik serii głównej. W dodatkowej powtórce wszystkich 54 lotów w kontenerze porównaliśmy 83 700 kroków z serią główną. W każdym zgadzały się wykonanie zdjęcia i czas przyjętej ekspozycji w FOLLOW. Zgadzały się również chwile i przyczyny przerw.

| Próba | Pierwsza różnica w detekcji | Różnica minimalnego odstępu |
|---|---|---:|
| 1746, −40 cm | 8,00 s, górna krawędź kamizelki o piksel wyżej | −2,82 mm |
| 1762, +40 cm | 7,50 s, prawa krawędź kamizelki o piksel dalej w prawo | +4,37 mm |

Do [powtórki diagnostycznej](replay.csv) zapisaliśmy [ramki detekcji z kontenera](detections.json) jako pary numeru kroku i współrzędnych w pikselach. W środowisku serii głównej zastąpiliśmy wynik detekcji najpierw tylko na pierwszej różniącej się klatce, a w osobnym przebiegu na wszystkich klatkach. W pierwszym wariancie dalsze obrazy ponownie zależą od toru lotu. W drugim odtwarzamy zapisane obserwacje niezależnie od nowej trajektorii.

**W obu przypadkach wystarczyła zmiana jednej krawędzi o jeden piksel na jednej klatce.** Minimalny odstęp po tej zmianie różnił się od wartości z kontenera o mniej niż 0,001 mm. Taki sam wynik dało odtworzenie całej sekwencji. W powtórkach w tym samym kontenerze oba loty dały identyczne detekcje i miary ruchu. Potwierdziliśmy wpływ ramki detekcji na sterowanie. Przyczyna pierwszej różnicy pikselowej między środowiskami pozostaje otwarta.

Powtórkę można wykonać w środowisku z zależnościami symulatora, z głównego katalogu repozytorium.

```bash
PYTHONPATH=. MUJOCO_GL=egl OPENBLAS_NUM_THREADS=1 LP_NUM_THREADS=1 \
  python3 docs/v1.12/replay_boxes.py --out reports/deadline/replay.csv
```

## Dziennik badań z 26.12.2026

Sprawdziliśmy tytuły, autorów, daty zgłoszeń i abstrakty preprintów na stronach arXiv. Tabela oddziela pomysły autorów od decyzji podjętych w naszym eksperymencie. Wyniki lotów pochodzą z własnej symulacji. W tej iteracji nie trenowaliśmy modelu AI.

| Źródło pierwotne i data pierwszego zgłoszenia | Znaczenie dla projektu |
|---|---|
| [Xu i in., ZeroSync, 23.12.2026](https://arxiv.org/abs/2612.39182v1) | Autorzy uczą sieć dopasowania ruchu przez kontrolowane przesunięcia znaczników. U nas znane przesunięcia o 1 ns i o krok sterownika dają jednoznaczną odpowiedź wzorcową. |
| [Liu i in., Spatiotemporal Synchronisation of an Onboard Multisensor System, 08.12.2026](https://arxiv.org/abs/2612.12579v1) | W percepcji wieloczujnikowej istotne są wspólna podstawa czasu i przypisanie obserwacji. W CF2X wszystkie czujniki korzystają z zegara symulacji, więc można wydzielić błąd samego odejmowania. |
| [Damera i in., Runtime Monitoring of Robot Behavior, 14.12.2026](https://arxiv.org/abs/2612.22822v1) | Autorzy porównują monitor uczony z dokładną regułą logiki temporalnej. Utrzymaliśmy niezależną kontrolę wieku pomiaru w sterowniku. Wcześniejszy alarm predykcyjny nie przedłuża jego ważności. |
| [Zheng i in., DA-PHNO, 17.12.2026](https://arxiv.org/abs/2612.28078v1) | Neuronowy model dynamiki kwadrokoptera uwzględnia historię zakłóceń wiatrowych. Aby wyodrębnić wpływ czasu, w parach zachowaliśmy jednakowe podmuchy i nastawy PID oraz zmierzyliśmy błąd wysokości. |
| [Guan i in., DANCER, 19.12.2026](https://arxiv.org/abs/2612.32090v1) | W uczeniu lotu z obrazu autorzy wykorzystują historię obserwacji i stanu. W naszym teście rozróżniamy wiek zdjęcia, moment dostarczenia i odstęp między zaakceptowanymi obserwacjami. |
| [Sundarsingh i in., Safe Multi-Robot Planning under Motion Uncertainty, 02.12.2026, wersja 2 z 06.12.2026](https://arxiv.org/abs/2612.04167v2) | Planista rozdziela budżet ryzyka pomiędzy rodzaje niepowodzeń. My oddzielnie sprawdzamy wysokość, odstęp i utratę pomiaru. Nie wyznaczamy probabilistycznej gwarancji. |
| [Rahman i in., Deriving communication, navigation, and surveillance requirements, 23.12.2026](https://arxiv.org/abs/2612.39707v1) | Autorzy estymują granicę ryzyka utraty separacji procesem Gaussa dla zmiennych różnych typów. W tym zadaniu granica jest znana, więc sprawdzamy ją bezpośrednio z obu stron. |
| [Ermisch i Kaigom, Benchmarking Deep Reinforcement Learning With Runtime Safety Monitoring, 16.12.2026](https://arxiv.org/abs/2612.27559v1) | W symulacji manipulatora oddzielono ukończenie próby od jakości ruchu. U nas punktualność reakcji, przerwy w śledzeniu oraz błędy ruchu mają osobne miary. |

[Definicja Time w ROS 2 Lyrical](https://github.com/ros2/rcl_interfaces/blob/lyrical/builtin_interfaces/msg/Time.msg) określa pola sekund i nanosekund. [Tully Foote, Clock and Time](https://design.ros2.org/articles/clock_and_time.html) opisuje skoki zegara symulacji, w tym cofnięcie czasu.

## Następny eksperyment

Na nowych ziarnach przesuniemy nadejście ważnego wyniku o −10, 0 lub +10 ms względem wygaśnięcia poprzedniego pomiaru. W każdej grupie sprawdzimy też powtórzenia wiadomości i wyniki dostarczone poza kolejnością. Zmierzymy liczbę przerw, czas powrotu do FOLLOW, największą zmianę zadanego przyspieszenia i minimalny odstęp. Punktem odniesienia będzie obecna kolejność przetwarzania wyników przed krokiem sterowania.
