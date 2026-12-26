# Kiedy kamera może zaufać informacji o trybie lotu

26 grudnia 2026 UTC · ROS 2 Lyrical LTS · MuJoCo 3.8.1 · CF2X · syntetyczna postać

**Czas źródłowy przywrócił wynik z lokalnego odczytu sterownika.** W 252 parach lotów 95. percentyl przerwy w FOLLOW spadł z 850 do 700 ms względem odbioru samego tekstu co 100 ms. Dodatkowe publikowanie zmian trybu ograniczyło liczbę przesunięć zdjęć po powrocie do FOLLOW z 78 do 57. Wszystkie zmiany dotyczą symulacji offline. Domyślne węzły ROS pozostały bez zmian.

![P95 czasu poza FOLLOW i różnice decyzji względem odczytu lokalnego](mode.svg)

## Wyniki 828 lotów

| Źródło stanu | Loty | Średnia przerwa | P95 | Najdłuższa | Pominięte przesunięcia | Dodatkowe przesunięcia |
|---|---:|---:|---:|---:|---:|---:|
| Brak | 36 | 584,2 ms | 1100 ms | 1100 ms | — | — |
| Odczyt lokalny z 1.16 | 36 | 525,8 ms | 700 ms | 700 ms | — | — |
| Sam tekst | 252 | 542,5 ms | 850 ms | 1100 ms | 24 | 48 |
| Czas źródłowy | 252 | 525,8 ms | 700 ms | 700 ms | 0 | 78 |
| Czas i zmiana trybu | 252 | 525,8 ms | 700 ms | 700 ms | 0 | 57 |

Porównujemy decyzje z kamerą znającą stan sterownika po poprzednim kroku. **Pominięcie** oznacza pozostawienie zdjęcia w zwykłym terminie, gdy odczyt lokalny wskazuje potrzebę przyspieszenia. **Dodatkowe przesunięcie** oznacza wcześniejsze zdjęcie, chociaż śledzenie już wróciło. Liczba zdjęć w locie pozostaje stała.

- **Stary FOLLOW mógł zablokować potrzebne zdjęcie.** Przy zaniku aktualizacji lub powtórce wiadomości odbiornik tekstu wciąż widział FOLLOW z 11,20 s. W 18 z 24 pominięć powrót trwał dłużej, w 12 o 150 ms i w 6 o 400 ms. W obu metodach z czasem źródłowym wszystkie przerwy miały długość zgodną z lokalnym odczytem.
- **Moment zmiany trybu ma znaczenie.** W przypadku `edge10` sterownik wrócił do FOLLOW w 11,84 s. Przy opóźnieniu 10 ms komunikat dotarł dokładnie przed decyzją w 11,85 s. Zwykła publikacja z 11,80 s nadal wskazywała ACQUIRE. Przy opóźnieniu 30 ms dodatkowa wiadomość była już spóźniona.
- **Brak aktualizacji ma koszt.** W 24 z 36 prób z zanikiem transmisji obie metody z czasem źródłowym przesunęły zdjęcia mimo odzyskania FOLLOW. Łącznie wariant z powiadomieniami o zmianach wykonał 78 przesunięć bez zysku czasowego. Oprócz 57 po powrocie do FOLLOW obejmuje to 21 przypadków, gdy sterownik wciąż czekał, lecz nadeszło wystarczające potwierdzenie z wcześniejszego zdjęcia.

Wyniki są opisowe. Każda z siedmiu sytuacji na kanale trybu ma tę samą wagę. W czterech wariantach z samym opóźnieniem wszystkie metody transmisji miały P95 równe 700 ms. Różnica P95 wynika z włączenia dwóch awarii prowadzących do utrzymania starego stanu.

## Koszt szybszego powrotu

W całej serii najmniejszy odstęp poziomy wyniósł 3,459 m przy granicy 3 m. Od 5 s wysokość pozostawała między 1,8 a 3,4 m. Nie zaobserwowaliśmy użycia wycofanego lub przeterminowanego pomiaru w FOLLOW, naruszenia blokady wysokości ani kolejnej utraty śledzenia po powrocie.

W porównaniu z samym tekstem wariant z czasem i zmianą trybu zmniejszył minimalny odstęp w 14 z 252 par, maksymalnie o 9,7 cm. W parach największa zmiana zadanego przyspieszenia XY liczona od 11,24 s była jednakowa. Gdy mierzyliśmy ją od decyzji kamery, wzrosła w 48 parach, maksymalnie o 1,66 m/s². W pliku lotów `after_min_m` i `after_peak_mps2` opisują właśnie ten późniejszy okres. Taki sam czas powrotu jak przy lokalnym odczycie nie gwarantuje takiego samego ruchu.

Powiadamianie o zmianach trybu zwiększyło liczbę nadanych wiadomości ze 32 760 do 33 915 w 252 lotach (o 3,5%). Liczymy wiadomości przed stratami. Koszt w bajtach zależy także od formatu.

## Jak działa próba

Każdy lot CF2X trwa 13 s. Tak jak w [wersji 1.16](../v1.16/README.md) pracują PID, `ekf_guard` i detektor kamizelki na jednej syntetycznej postaci. Scenariusz `combined` zawiera podmuchy, szum, przerwę GPS i zanik obrazu od 8 do 10 s. Nowe ziarna 1934, 1945 i 1956 różnicują oświetlenie, wiatr i szum. Trzy próby z tymi samymi czasami dostaw są zależne.

Kamera pracuje nominalnie z częstotliwością 4 Hz. Dwa sprzeczne wyniki zdjęcia z 11,00 s docierają w 11,24 i 11,25 s. Pierwsze nowsze zdjęcie jest wtedy już wykonane. Sterownik czeka na dwa różne potwierdzenia. Ważność pomiaru pozostaje ograniczona do 800 ms od ekspozycji. Drugie nowsze zdjęcie może czekać do 330 ms na pierwsze. Po trzecim zdjęciu kamera decyduje, czy przyspieszyć czwarte i piąte. Szóste wraca na pierwotny harmonogram. Każdy lot ma 44 zdjęcia.

Zachowaliśmy środkowy profil wcześniejszych dostaw i dziewięć sekwencji RGB z poprzedniej iteracji. Dodaliśmy trzy, w których sterownik wraca do FOLLOW 90, 20 albo 10 ms przed decyzją. W ośmiu sekwencjach docierają wszystkie trzy wyniki, w dwóch ginie jeden, a w dwóch giną dwa. W każdej z 36 grup mamy dwa odniesienia i 21 wariantów transmisji. Czasy mierzymy w krokach 10 ms. P95 to obserwacja na pozycji zaokrąglonej w górę z 0,95 × liczebność.

- **Bez informacji zwrotnej** (`off`) kamera nie przesuwa czwartego zdjęcia. **Odczyt lokalny** (`local`) korzysta ze stanu po poprzednim kroku, jak w wariancie `fixed_mode` z 1.16.
- **Tekst** (`plain`) modeluje prosty odbiór komunikatów takich jak [obecne wiadomości sterownika](../../drone_lab/flight.py) co 100 ms. Kamera kieruje się ostatnio odebranym trybem. Czas źródłowy pozostaje dostępny wyłącznie dla oceny.
- **Czas źródłowy** (`stamped`) pozwala odrzucić nieaktualną kolejność, duplikaty i wiadomości z bieżącego lub przyszłego kroku. Tylko FOLLOW od pierwszej nowszej ekspozycji, w wieku do 200 ms włącznie, może powstrzymać wcześniejsze zdjęcie. Dwukrotność okresu publikacji to przyjęta granica dla stanu trybu. Brak świeżej informacji pozwala przesunąć zdjęcie, lecz nie wznawia FOLLOW.
- **Czas i zmiana trybu** (`event`) dodatkowo wysyła stan przy wejściu do FOLLOW lub wyjściu z niego. Przy zbiegu ze zwykłym terminem nadaje tylko raz.

W każdej metodzie transmisji badamy opóźnienia 10, 30, 50 i 100 ms oraz trzy usterki przy nominalnych 30 ms. Pomijamy wiadomość z 11,80 s (`miss`), blokujemy nadawane aktualizacje od 11,25 s do 11,85 s bez prawego końca (`blackout`) albo ponownie przekazujemy w 11,84 s faktyczny FOLLOW z 11,20 s (`replay`). Usterki wprowadzamy w symulatorze. Wiadomość o trybie docierająca w kroku decyzji jest już dostępna dla kamery. Wynik RGB z tego kroku dociera po decyzji.

[Jak odtworzyć wyniki](../experiments.md#opóźnienia-informacji-o-trybie-lotu) · [kanał](../../drone_lab/mode_channel.py) · [eksperyment](../../drone_lab/mode_eval.py) · [testy](../../tests/test_mode_channel.py) · [loty](flights.csv) · [porównania](pairs.csv) · [statystyki](summary.json) · [kontrola danych](check.py)

## Czy można oszczędzić jedną wiadomość po zmianie trybu

W [odtworzeniu sygnału FOLLOW](budget.py) użyliśmy 24 lotów odniesienia z powrotem przed decyzją, czterech opóźnień, dwóch wariantów strat i trzech harmonogramów. To [576 odtworzeń](budget.csv) samej decyzji. Liczymy publikacje od 11,20 do 11,90 s włącznie, a do decyzji używamy wyłącznie wiadomości dostarczonych na czas. W drugiej próbie usuwamy wiadomość z kroku powrotu, jeśli w tym kroku przewidziano publikację.

| Harmonogram | Publikacje w 96 próbach | Zbędne przesunięcia bez utraty | Po usunięciu wiadomości |
|---|---:|---:|---:|
| Co 100 ms | 768 | 33 | 33 |
| Także przy zmianie | 948 | 21 | 33 |
| Zmiana zastępuje najbliższy termin | 768 | 24 | 63 |

W ostatnim wariancie pominięcie następnej publikacji po przyspieszeniu oszczędza wiadomości. Przy 100 ms opóźnienia nawet bez utraty pakietu stan z 11,62 s miał w chwili decyzji 230 ms, a stan z 11,80 s jeszcze nie dotarł. Między nimi zabrakło aktualizacji z 11,70 s. Po usunięciu komunikatu o powrocie brak kolejnej publikacji częściej prowadził do zbędnego zdjęcia. W metodzie okresowej usunięcie dotyczyło tylko 12 z 96 prób, w pozostałych dwóch metodach dotyczyło wszystkich 96. Ten test dotyczy utraty w określonej chwili i nie zakłada losowych strat.

## Co rzeczywiście zmierzyliśmy przez DDS

[Próba ROS 2](dds_probe.py) przekazuje informacje o trybie między dwoma procesami w jednym kontenerze Lyrical bez sieci zewnętrznej. Proces z symulacją wysyła bodziec do procesu publikującego lokalnym kanałem Pythona. Kamera dostaje odpowiedź wyłącznie w wywołaniu zwrotnym ROS 2. Użyliśmy Fast DDS, osobnych tematów, niezawodnej dostawy i głębokości kolejki 1. Tryb tekstowy korzysta z `String`, a dla drugiego formatu czas źródłowy jest zapisany w nagłówku `DiagnosticArray`.

Symulator nakłada opóźnienie i usterki przed publikacją. Zatrzymuje swój zegar do odbioru pojedynczej wiadomości. To sprawdza przejście przez ROS i dekodowanie przy znanej kolejności. Nie badaliśmy narastania kolejki, równoległych wywołań ani opóźnień radiowych. Czas od wywołania publikacji do rozpoczęcia obsługi wiadomości mierzymy zegarem monotonicznym na obciążonym komputerze. Obejmuje on planowanie procesów i pracę wykonawcy ROS. Różnica między formatami nie izoluje kosztu samego znacznika czasu.

Powtórzyliśmy [21 lotów](dds_flights.csv) w dwóch uruchomieniach próby. W każdym z nich odebraliśmy 903 wiadomości tekstowe i 1838 wiadomości z czasem źródłowym. Wszystkie decyzje, czasy symulacji i liczniki odpowiadały właściwym lotom z głównej serii.

| Odbiór w czasie rzeczywistym | P95 tekst | P95 ze znacznikiem | Maksimum tekst | Maksimum ze znacznikiem |
|---|---:|---:|---:|---:|
| [Pierwsza próba](dds_first.json) | 4,77 ms | 5,56 ms | 29,87 ms | 31,73 ms |
| [Powtórka po zmianach w testach i pomiarach](dds.json) | 1,62 ms | 1,48 ms | 28,61 ms | **155,68 ms** |

W drugim uruchomieniu najdłuższe oczekiwanie przekroczyło okres publikacji. Ponieważ nadawca czekał na odbiorcę, nie wiemy, czy w tym czasie kolejka o głębokości 1 zachowałaby informację o przejściu do HOLD. Z dwóch uruchomień nie można też wnioskować o przewadze któregoś formatu wiadomości.

## Kontrola lotów i ograniczenia

Główna seria powstała lokalnie z Pythonem 3.12.14. Sprawdziliśmy cztery konfiguracje Compose. Po dodaniu testu cofnięcia zegara i pomiarów od chwili decyzji w kontenerze ROS 2 Lyrical z Pythonem 3.14.4 przeszło 229 testów. Wersja przed tą poprawką przeszła 228 testów. W głównej serii zegar w żadnym locie nie cofał się ani nie powtarzał kroku.

W zapisach ruchu sprawdziliśmy 1 076 400 kroków. W obrębie każdej grupy przebiegi położenia, stanu i poleceń były identyczne do chwili decyzji, a przy tym samym wyborze terminów zdjęć także do końca lotu. Ponownie przeliczyliśmy odstępy i zmiany przyspieszenia po decyzji. Niezależny model kolejności wiadomości odtworzył wszystkie decyzje i czasy powrotu. Zakłada on wykrycie kamizelki poza wymuszonymi usterkami i brak blokady wysokości przy powrocie. W każdej próbie powrót rozpoczynał co najmniej 20 kolejnych kroków w FOLLOW.

W kontenerze powtórzyliśmy 23 loty dla ziarna 1934 z odzyskaniem FOLLOW na 10 ms przed decyzją, a po ostatniej poprawce 23 loty dla ziarna 1956 z utratą drugiego i trzeciego wyniku kamery. Czasy i decyzje zgadzały się w obu grupach. W nich i w próbach DDS największa różnica odstępu między środowiskami wyniosła poniżej 0,005 mm, a różnica największej zmiany przyspieszenia po decyzji poniżej 0,00017 m/s². Pozostałych grup w całości nie powtarzaliśmy w kontenerze. Ani z tych prób, ani z pomiarów DDS nie wynika gwarancja czasu działania w rzeczywistym locie.

## Dziennik badań z 26.12.2026

Sprawdziliśmy wykazy arXiv z robotyki, sterowania i sieci z tygodnia kończącego się 25 grudnia. Daty poniżej dotyczą pierwszego zgłoszenia. Zweryfikowaliśmy tytuły, autorów, abstrakty i wersje na stronach preprintów. Prace pomogły wybrać testy. W tej iteracji nie trenowaliśmy sieci ani nie odtwarzaliśmy modeli autorów.

| Źródło pierwotne | Wniosek wykorzystany w eksperymencie |
|---|---|
| [Ping i in., Intent-Aware UAV Communications, 23.12.2026](https://arxiv.org/abs/2612.38678v1) | Wymagania komunikacyjne zmieniają się z fazą zadania. Sprawdzamy, czy informacja była dostępna przed pojedynczą decyzją kamery. |
| [Sharma, Conformal Packet Delay Budget Estimation for TSN-5G Networks, 22.12.2026](https://arxiv.org/abs/2612.37468v1) | Wynik zagregowany może ukrywać błędy przy zmianie warunków. Osobno oceniamy opóźnienie, lukę w transmisji i powtórkę starego stanu. Próg wieku 200 ms jest heurystyką bez gwarancji statystycznej. |
| [Lin i in., Achieving Optimal Age of Information in Discontinuous Reception Devices, 22.12.2026](https://arxiv.org/abs/2612.37621v1) | Wiek informacji zależy także od okresu aktualizacji. Liczymy go od kroku sterownika, w którym powstała wiadomość. |
| [Clement i in., Multi-Domain Scenario Specification and Simulation, 22.12.2026](https://arxiv.org/abs/2612.36544v1) | Oddzielamy opis zdarzeń od wykonania i kontroli lotu. Osobny model wyznacza chwile decyzji i powrotu z samej kolejności wiadomości. |
| [Vijithasena i in., Communication and Control Co-Design, 21.12.2026](https://arxiv.org/abs/2612.34456v1) | Autorzy łączą sterowanie i planowanie komunikacji pod ograniczeniami zasobów. Przy stałym regulatorze liczymy wiadomości oraz koszt zastąpienia okresowej aktualizacji wcześniejszą. |
| [Wang i in., DR-JEPA, 21.12.2026](https://arxiv.org/abs/2612.35193v1) | Model podtrzymuje estymatę stanu przy brakującej wizji. W symulatorze rozdzielamy brak detekcji i brak informacji zwrotnej. Do wznowienia FOLLOW nadal potrzebne są dwie różne obserwacje. |
| [Long i in., Same Policy, Better View, 21.12.2026](https://arxiv.org/abs/2612.34207v1) | Szukanie lepszej obserwacji ma koszt nawet przy stałej polityce. Mierzymy, kiedy wcześniejsze zdjęcie nie skraca przerwy i jak wpływa na późniejszy ruch. |
| [Recalde i in., TI-MPC, 19.12.2026](https://arxiv.org/abs/2612.32671v1) | W pracy o stabilizacji lotu z ładunkiem autorzy analizują skutki zmiany trybu dynamiki. W naszym innym zadaniu mierzymy odstęp i zmianę polecenia XY także w krótkim oknie po decyzji. CF2X nie ma podwieszonego ładunku. |

W dokumentacji Lyrical sprawdziliśmy [zasady QoS](https://docs.ros.org/en/lyrical/ROS-Framework/interfaces/topics/About-Quality-of-Service-Settings.html) oraz [znacznik czasu DiagnosticArray](https://docs.ros.org/en/lyrical/p/diagnostic_msgs/msg/DiagnosticArray.html). `lifespan` odnosi się do czasu od publikacji. Ponowna publikacja starego stanu może dotrzeć szybko, dlatego w eksperymencie osobno sprawdzamy czas źródłowy.

## Następny eksperyment

W osobnej serii odtworzymy ruch z rzeczywistymi odstępami publikacji, pozwalając nadawcy wysłać następny stan przed obsłużeniem poprzedniego. Porównamy kolejki o głębokości 1 i 4 przy kontrolowanych pauzach odbiorcy i krótkich zmianach FOLLOW → HOLD → FOLLOW. Zmierzymy wiek ostatniej wiadomości w chwili decyzji, liczbę pominiętych zmian i zbędnych przesunięć oraz wpływ na odstęp i polecenia XY. Zachowamy symulację, stały regulator i 44 zdjęcia.
