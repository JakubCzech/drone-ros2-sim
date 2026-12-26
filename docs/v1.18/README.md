# Co kamera traci podczas pauzy odbiornika

26 grudnia 2026 UTC · ROS 2 Lyrical LTS · MuJoCo 3.8.1 · CF2X · syntetyczna postać

**Po pauzie liczy się to, ile wiadomości odbiornik odczyta przed decyzją.** W modelu kolejki zwiększenie pojemności z jednego do czterech miejsc przy jednym odczycie pogorszyło P95 wieku stanu z 250 do 350 ms. Odczyt do czterech wiadomości na krok obniżył P95 do 50 ms. Dodanie czasu ostatniego wejścia w HOLD pozwoliło rozpoznać także trzy przerwy, po których wszystkie wiadomości HOLD wypadły z kolejki. Ten czas służy wyłącznie diagnostyce.

![Wiek stanu i utrata informacji o HOLD w symulacji i przy odtworzeniu w ROS 2](backlog.svg)

## 360 lotów w pętli zamkniętej

Każdy wariant obsłużył te same 90 sekwencji. Wiek mierzymy od chwili utworzenia ostatniego zaakceptowanego stanu do decyzji o czwartym zdjęciu. Brak śladu oznacza, że do tego czasu odbiornik nie mógł potwierdzić wejścia w HOLD po konflikcie. Dodatkowe przesunięcie oznacza przyspieszenie zdjęcia mimo lokalnego powrotu do FOLLOW. P95 to obserwacja na pozycji ⌈0,95 × liczebność⌉ w uporządkowanej próbie.

| Odbiornik | Pojemność / limit na krok | Wiek średni | P95 wieku | Nadpisane wiadomości | Brak śladu HOLD | Dodatkowe przesunięcia |
|---|---:|---:|---:|---:|---:|---:|
| `latest` | 1 / 1 | 76,7 ms | 250 ms | 222 | 21 | 9 |
| `single` | 4 / 1 | 139,7 ms | 350 ms | 63 | 3 | 24 |
| `drain` | 4 / 4 | 43,3 ms | 50 ms | 63 | 3 | 0 |
| `history` | 4 / 4 i czas HOLD | 43,3 ms | 50 ms | 63 | 0 | 0 |

Wszystkie warianty wykonały 44 zdjęcia na lot i zachowały potrzebne przesunięcia. **Czas poza FOLLOW w każdej parze pozostał identyczny**, średnio 500 ms, P95 700 ms. Najmniejszy poziomy odstęp wyniósł 3,697 m przy granicy 3 m. Od 5 s wysokość pozostawała między 1,8 i 3,4 m. Nie stwierdziliśmy użycia wycofanej ani przeterminowanej detekcji w FOLLOW.

W [parach](pairs.csv) punktem odniesienia jest `open/latest` dla tej samej sceny i ziarna. To wariant z [1.17](../v1.17/README.md) z powiadamianiem o zmianie FOLLOW, opóźnieniem 10 ms i odbiorem bez pauz. Różnice liczymy jako wynik wariantu minus odniesienie. Po dodatkowym przesunięciu minimalny odstęp od chwili decyzji zmieniał się od −1,02 do +12,56 cm, a maksymalny skok zadanego przyspieszenia XY od −0,162 do +0,055 m/s². Przy odczycie do czterech wiadomości oba wyniki w każdej parze były takie jak w odniesieniu.

## Kiedy znika informacja

Zachowaliśmy regulator PID, estymator `ekf_guard`, cykl 10 ms, ograniczenie wieku pomiaru 800 ms i limit między zdjęciami 330 ms. W scenariuszu `combined` powtarzamy sześć sekwencji dostaw detekcji RGB dla trzech ziaren (1975, 1986, 1997). Po sprzecznych wynikach w 11,25 s wymagamy dwóch nowych potwierdzeń. Kamera decyduje w 11,84 s (`quick`) lub 11,85 s. Do pozostawienia zwykłego terminu zdjęcia potrzeba FOLLOW z chwili konfliktu lub później, o wieku do 200 ms. Odrzucamy powtórzone, starsze i przyszłe stany. Sterownik wysyła tryb co 100 ms i przy wejściu do lub wyjściu z FOLLOW.

| Profil | Co dzieje się na wejściu kamery |
|---|---|
| `open` | Bez pauzy wszystkie decyzje zgadzają się ze stanem lokalnym. |
| `early` | Pauza od 11,25 do 11,44 s. W `quick` FOLLOW wraca już w 11,41 s. Jedno miejsce wystarcza do odczytu nowego stanu, ale ślad HOLD ginie. |
| `tail` | Pauza przez 160 ms przed decyzją. W `edge90` pojedynczy odczyt z czterech miejsc daje ACQUIRE sprzed 150 ms. Dwa kolejne odczyty ujawniają powrót do FOLLOW. |
| `long` | Pauza od konfliktu do decyzji trwa 590 lub 600 ms. Dla `quick` nawet cztery miejsca nie zachowują wiadomości HOLD. Kolejny stan nadal zawiera czas wejścia w HOLD. |
| `replay` | Podczas pauzy jak w `tail` w 11,82 s wraca kopia FOLLOW z 11,20 s. W kolejce z jednym miejscem wypiera nowszy stan, zanim odbiornik odrzuci kopię. Stąd wszystkie 9 dodatkowych przesunięć w `latest`. |

[Model odbiornika](../../drone_lab/mode_backlog.py) udostępnia publikację w następnym kroku. Pauza kończy się przed obsługą ostatniego kroku. [Eksperyment](../../drone_lab/backlog_eval.py) sprawdza zgodność strumieni między wariantami. `saw_hold` oznacza bezpośredni odczyt HOLD, a `knows_hold` uwzględnia też zachowany czas wejścia, jeśli odbiornik korzysta z tego pola. Znacznik pochodzi z wiadomości zaakceptowanej w bieżącym przebiegu. Przy kilku przerwach mówi tylko o ostatniej.

## Odtwarzanie przez DDS bez czekania na potwierdzenie

W [próbie ROS 2](pace.py) oddzielny proces wysyła zapisane [stany symulacji](streams.csv) według zegara monotonicznego. Po rozpoczęciu sekwencji nie czeka na funkcje odbioru. Używamy dwóch procesów w jednym kontenerze Lyrical bez sieci zewnętrznej, Fast DDS przez UDPv4 na hoście lokalnym i trzech subskrypcji `DiagnosticArray` z `KEEP_LAST`. Każdą subskrypcję obsługuje osobny jednowątkowy wykonawca. Odbiorniki współdzielą proces i pracują kolejno. Kolejność zmienia się między sekwencjami. Warianty `drain` i `history` interpretują dokładnie te same wywołania trzeciego odbiornika. Wszyscy otrzymują to samo pole czasu HOLD.

Odbiór zaczyna się planowo 3 ms przed końcem kroku. Rejestrujemy czas tuż przed publikacją i na wejściu do funkcji odbioru. Jeśli odbiornik zaczyna krok po terminie, pomija go (`skipped`). Wiadomość odebrana po terminie kroku nie wchodzi do obliczeń (`late`). Decyzje odtwarzamy z danych odebranych na czas. Wiek stanu jest wyrażony w czasie symulacji. Opóźnienie funkcji odbioru obejmuje również zadaną pauzę. Próba nie mierzy czasu wykonania całego sterownika ani trajektorii przy sprzężeniu przez DDS.

### Dlaczego pierwszy odczyt nie wystarczył

W [pierwszym pełnym przebiegu](initial/dds.csv) odbiornik z budżetem czterech wywołań ani razu nie odebrał dwóch wiadomości w jednym kroku. Kończył obsługę po pierwszym pustym `spin_once(timeout_sec=0)`. Po zmianie dopuszczamy jedno ponowienie po pustym wywołaniu przed każdym kolejnym odbiorem. Wciąż obowiązuje ten sam termin, do ośmiu prób i maksymalnie cztery odebrane wiadomości łącznie ze spóźnionymi. W [powtórce](dds.csv) zarejestrowaliśmy **71 kroków z co najmniej dwiema wiadomościami**, maksymalnie cztery w kroku.

| Seria | Odbiornik | Dostępny stan | P95 wieku | Brak śladu HOLD | Dodatkowe przesunięcia | Różne decyzje względem własnego modelu |
|---|---|---:|---:|---:|---:|---:|
| Pierwsza | `latest` | 90 | 250 ms | 21 | 12 | 3 |
| Pierwsza | `single` | 90 | 350 ms | 3 | 26 | 2 |
| Pierwsza | `drain` | 90 | 350 ms | 3 | 27 | 27 |
| Pierwsza | `history` | 90 | 350 ms | 1 | 27 | 27 |
| Po zmianie | `latest` | 89 | 640 ms | 21 | 14 | 5 |
| Po zmianie | `single` | 89 | 640 ms | 8 | 25 | 1 |
| Po zmianie | `drain` | 90 | 640 ms | 6 | 7 | 7 |
| Po zmianie | `history` | 90 | 640 ms | 5 | 7 | 7 |

P95 obejmuje dostępne stany. Brak stanu zawsze powoduje przyspieszenie zdjęcia. Żadna metoda nie pominęła potrzebnego przesunięcia. W drugiej serii przy tej samej pojemności czterech miejsc `drain` uniknął 19 dodatkowych przesunięć z `single` i dodał jedno. **W 49 z 89 par z dostępnym stanem** informacja była świeższa, w 38 miała ten sam wiek, a w dwóch starsza. W pięciu przypadkach po długiej pauzie `history` miał tylko FOLLOW sprzed konfliktu. Bez nowej wiadomości nie mógł odtworzyć wejścia w HOLD.

Obie pełne próby obejmują po 783 publikacje. W pierwszej odnotowaliśmy 1734 terminowe wywołania odbioru, 133 pominięte kroki odbiorników i 19 spóźnionych wywołań. W drugiej odpowiednio 1759, 610 i 73. Liczymy trzy subskrypcje, a każdą wiadomość w danej subskrypcji najwyżej raz. Obciążenie i czasy wykonania zmieniały się, więc porównanie w obrębie jednej serii jest bardziej miarodajne niż między seriami. Wyniku 50 ms z modelu nie potwierdziliśmy w DDS.

W [próbie wstępnej](pilot/dds.csv) dla ziarna 1975 równolegle działały symulacje i testy. Przy 261 publikacjach i 544 terminowych odczytach `history` różnił się od modelu w 10 z 30 sekwencji, P95 wieku wyniósł 650 ms. Dla tych samych 30 sekwencji w pierwszej pełnej serii bez ponowienia było 9 różnic i 350 ms. Warunki te nie pozwalają przypisać zmian wyłącznie obciążeniu.

W [czasach publikacji](published.csv) i [odbioru](received.csv) pole `elapsed_ns` liczymy od zaplanowanego początku danej sekwencji. Klucz `i/j` oznacza numer sekwencji i indeks wiadomości od zera. [Metadane](dds.json), dane z [pierwszej serii](initial/) oraz [próby wstępnej](pilot/) pozwalają odtworzyć kolejność każdego odczytu.

## Kontrola wyników i granice wniosków

Sprawdziliśmy cztery konfiguracje Compose, 240 testów pakietu po zbudowaniu w Lyrical i [trzy testy pętli odbioru](check_dispatch.py). W danych z 468 000 kroków porównaliśmy ruch, komendy, obserwacje i tryby do chwili decyzji, a dla identycznych terminów zdjęć także do końca lotu. Przebiegi w tych samych warunkach były zgodne. [Kontrola CSV](check.py) odtwarza kolejkę i decyzje niezależnie od pakietu. Zapis obejmuje [wyniki lotów](flights.csv), [statystyki według profilu](summary.json) i ślady komunikacji. Pełną serię można ponownie uruchomić według [instrukcji](../experiments.md#pauzy-odbiornika-trybu).

W [próbach kontrolnych](controls.csv) uruchomiliśmy kod z [1.17.0](https://github.com/JakubCzech/drone-ros2-sim/tree/b06615d9d88f246d221ef35e108d5d8a7ad3a913) oddzielnie w obu środowiskach. Dla każdej z 18 kombinacji ziarna i detekcji użyliśmy `event/d10`. Dodatkowy lot `event/d100` odtworzył wcześniejsze zdjęcie dla ziarna 1986 i `edge90`. Przy tym samym środowisku oraz harmonogramie zdjęć metryki ruchu dokładnie się zgadzały w 331 porównywalnych lotach serii głównej i we wszystkich 20 lotach powtórzonych przez `ros2 run`. Dla pozostałych 29 lotów nie generowaliśmy dodatkowej kontroli z tym samym terminem zdjęcia.

W tych 20 powtórkach czasy i decyzje zgadzały się między Pythonem 3.12.14 i 3.14.4. Największa różnica minimalnego odstępu po decyzji wyniosła 0,00000142 m po zaokrągleniu w górę. Dla maksymalnego skoku przyspieszenia różnica 0,0000653 m/s² przekroczyła roboczy próg porównania 0,00001 m/s². Tę samą różnicę odtworzyliśmy na starym kodzie przy tym samym harmonogramie. Nie ustaliliśmy, który składnik środowiska odpowiada za rozbieżność.

To kontrolowane przypadki z jednym konfliktem na lot. Równe wagi pięciu profili są umowne. Trzy ziarna zmieniają fizykę i obraz, ale powtarzają harmonogramy wiadomości. Wyniki nie wyznaczają prawdopodobieństwa awarii ani gwarantowanego czasu rzeczywistego. Domyślne węzły i tematy ROS pozostają bez zmian.

## Dziennik badań z 26.12.2026

Przejrzeliśmy wykazy arXiv z 25 grudnia dla robotyki, sterowania, AI, sieci i systemów rozproszonych. W tabeli są daty pierwszego zgłoszenia i odsyłacze do sprawdzonych wersji preprintów. Z prac zaczerpnęliśmy pomysły na pomiary. Eksperyment nie odtwarza wyników autorów ani nie trenuje nowych sieci.

| Źródło pierwotne | Zastosowanie w próbie |
|---|---|
| [Ling i in., Beyond Acyclic Dependencies, 24.12.2026](https://arxiv.org/abs/2612.40188v1) | W kolejkach cyklicznych przesunięcie fazy może dodać cały przedział oczekiwania. Rozdzielamy moment pauzy od pojemności kolejki. |
| [Wu i in., PipeKV, 22.12.2026](https://arxiv.org/abs/2612.37657v1) | Stopniowe odświeżanie kontekstu w modelach sterowania robotem motywuje pomiar wieku informacji dokładnie w chwili decyzji. |
| [Lee i in., Interleaved Dynamic Games, 22.12.2026](https://arxiv.org/abs/2612.36368v1) | Przy asynchronicznych decyzjach ważna jest kolejność aktualizacji. Kamera korzysta wyłącznie ze stanu dostępnego przed jej terminem. |
| [Seychell i in., Towards End-to-End Aerial Robotic Litter Collection, 22.12.2026](https://arxiv.org/abs/2612.38032v1) | Autorzy oddzielają detekcję z powietrza od powodzenia zadania. Osobno mierzymy odzyskanie informacji, decyzję o zdjęciu i powrót do FOLLOW. |
| [Qiu i in., TriNav-UAV, 19.12.2026](https://arxiv.org/abs/2612.32189v1) | Porównujemy warianty z tą samą sceną, początkiem trajektorii i historią wiadomości. |
| [Kushwaha i Biron, Counterfactual Recoverability, 19.12.2026](https://arxiv.org/abs/2612.32650v1) | Opóźnienie może zmienić możliwość zakończenia manewru. Po wspólnym początku lotu sprawdzamy wpływ alternatywnych terminów zdjęcia na ruch. |
| [Li, Gaussian Process-based Robust Model Predictive Control, 18.12.2026](https://arxiv.org/abs/2612.30239v1) | Niepewność modelu przy planowaniu z ograniczeniami i wiek próbki wymagają osobnych miar. Tutaj zachowujemy estymator, limity i regulator PID, zmieniając odbiór stanu. |

W dokumentacji Lyrical sprawdziliśmy [głębokość historii QoS](https://docs.ros.org/en/lyrical/ROS-Framework/interfaces/topics/About-Quality-of-Service-Settings.html) i [opis wykonawców](https://docs.ros.org/en/lyrical/ROS-Framework/client-libraries/About-Executors/About-Executors.html). Opis planowania w `rclcpp` nie przesądza o działaniu użytego tutaj `rclpy`. Stąd pomiar faktycznie wywołanych funkcji odbioru.

## Następny eksperyment

Porównamy 3, 5 i 8 ms czasu na obsługę kolejki w kroku 10 ms przy naprzemiennej kolejności prób. Zmierzymy czas zakończenia obsługi, liczbę utraconych terminów i dodatkowe przesunięcia. Szczególnie ważne są pierwsze kroki po długiej pauzie. Zachowamy 44 zdjęcia i wszystkie blokady sterownika.
