# Drone ROS 2 Sim

Laboratorium stabilizacji lotu i śledzenia syntetycznych postaci w symulacji 3D. W domyślnym wariancie MuJoCo dron startuje i osiąga 2,6 m. Domyślnie utrzymuje pozycję i obraca się w kierunku idącej postaci. W trybie **FOLLOW** leci równolegle do niej, utrzymując zadany odstęp w osi X świata. Co 12 s boczny podmuch sprawdza reakcję regulatora.

**ROS 2 Lyrical Luth LTS • MuJoCo 3.8.1 • Crazyflie 2.x • OpenCV DNN • Docker Compose**

![Panel lotu i detekcja z kamery w symulacji](docs/dashboard.png)

## Wersja 1.35.0

W trzech parach przy budżecie 8 ms kolejność **drain pierwszy** dała łącznie 6 dodatkowych przesunięć `drain`, a **latest pierwszy** 21. W każdej parze drain pierwszy miał też niższy P95 wieku. Domyślny sterownik i tematy ROS pozostały bez zmian.

[Raport i dziennik badań](docs/v1.35/README.md) · [Porównanie kolejności](docs/v1.35/pair.svg) · [Odtwarzanie obu kolejności](docs/experiments.md#porownanie-kolejnosci-drain-i-latest)

### Wersja 1.34.0

Gdy `drain` był obsługiwany pierwszy, trzy serie dały **łącznie 8 dodatkowych przesunięć `drain`**. P95 wieku wyniósł 140, 50 i 140 ms. Obciążenie było niższe niż w 1.31, więc ta seria nie oddziela samej kolejności. Domyślny sterownik i tematy ROS pozostały bez zmian.

[Raport i dziennik badań](docs/v1.34/README.md) · [Drain jako pierwszy](docs/v1.34/first.svg) · [Odtwarzanie z kolejnością](docs/experiments.md#obsluga-drain-przed-pozostalymi-odbiornikami)

### Wersja 1.33.0

W **13 przypadkach** `latest` przyjął ostatnią publikację w kroku decyzji, a `drain` jej nie zapisał. We wszystkich tych przypadkach `latest` działał przed `drain`. W 11 z nich `drain` obsłużył ten sam krok. Domyślny sterownik i tematy ROS pozostały bez zmian.

[Raport i dziennik badań](docs/v1.33/README.md) · [Kolejność odbiorników](docs/v1.33/order.svg) · [Porównanie kolejności](docs/experiments.md#kolejnosc-odbiornikow-przy-ostatniej-publikacji)

### Wersja 1.32.0

W 36 dodatkowych przesunięciach `drain` z 1.31 **13 ostatnich publikacji przyjął `latest`, a `drain` ich nie zapisał**. W 12 przypadkach `drain` zdjął tę wiadomość po terminie, a w 11 nie zapisał jej żaden odbiornik. Domyślny sterownik i tematy ROS pozostały bez zmian.

[Raport i dziennik badań](docs/v1.32/README.md) · [Ostatnia publikacja u odbiorników](docs/v1.32/peers.svg) · [Porównanie odbiorników](docs/experiments.md#ostatnia-publikacja-u-sasiednich-odbiornikow)

### Wersja 1.31.0

Przy budżecie 8 ms i obciążeniu około 28 zapisaliśmy **36 dodatkowych przesunięć `drain`**. W 12 z nich ostatnia publikacja była spóźnionym odczytem. W 24 nie było jej ani wśród przyjętych, ani wśród spóźnionych wiadomości. P95 wieku wyniósł 250 ms. Domyślny sterownik i tematy ROS pozostały bez zmian.

[Raport i dziennik badań](docs/v1.31/README.md) · [Spóźniona ostatnia publikacja](docs/v1.31/late.svg) · [Zapis spóźnionych odczytów](docs/experiments.md#tresc-odczytu-odrzuconego-po-terminie)

### Wersja 1.30.0

Z 31 dodatkowych przesunięć `drain` w seriach 1.25 i 1.26 **21 miało spóźniony odczyt**. Osiem miało tylko pominięty krok, a dwa nie miały żadnego z tych śladów. Domyślny sterownik i tematy ROS pozostały bez zmian.

[Raport i dziennik badań](docs/v1.30/README.md) · [Spóźnione odczyty](docs/v1.30/late.svg) · [Klasyfikacja odczytów](docs/experiments.md#spoznione-odczyty-przy-dodatkowych-przesunieciach)

### Wersja 1.29.0

W seriach 1.25 i 1.26 **żadne z 31 dodatkowych przesunięć `drain`** nie przyjęło ostatniej publikacji sprzed decyzji. W pozostałych decyzjach `drain` przyjął ją w 1023 z 1049 przypadków. Domyślny sterownik i tematy ROS pozostały bez zmian.

[Raport i dziennik badań](docs/v1.29/README.md) · [Ostatnia publikacja](docs/v1.29/last.svg) · [Porównanie odbioru](docs/experiments.md#ostatnia-publikacja-przed-decyzja)

### Wersja 1.28.0

Przy dodatkowych przesunięciach `drain` wykonanych na czas mediana zapasu kroku decyzji wyniosła **6,54 ms**. Przy pozostałych decyzjach 7,79 ms. Tylko 2 z 24 takich decyzji miały mniej niż 1 ms zapasu. Domyślny sterownik i tematy ROS pozostały bez zmian.

[Raport i dziennik badań](docs/v1.28/README.md) · [Zapas kroku decyzji](docs/v1.28/slack.svg) · [Pomiar zapasu](docs/experiments.md#zapas-czasu-kroku-decyzji)

### Wersja 1.27.0

W seriach 1.23–1.26 znaleźliśmy **38 dodatkowych przesunięć `drain`** przy lokalnym FOLLOW. Tylko 8 z nich pominęło krok decyzji. Pozostałe 30 wykonało ten krok na czas, ale stan był stary albo wskazywał inny tryb. Domyślny sterownik i tematy ROS pozostały bez zmian.

[Raport i dziennik badań](docs/v1.27/README.md) · [Przyczyny przesunięć](docs/v1.27/causes.svg) · [Klasyfikacja zapisów](docs/experiments.md#przyczyny-dodatkowych-przesuniec)

### Wersja 1.26.0

Po przerwie powtórzone pary 8 i 9 ms dały **po 12 dodatkowych przesunięć `drain`**. P95 wieku 50 ms utrzymał się tylko w pierwszej parze, przy obciążeniu około 1,7. W kolejnych parach obciążenie wzrosło, a zbędne zdjęcia wróciły przy obu budżetach. Domyślny sterownik i tematy ROS pozostały bez zmian.

[Raport i dziennik badań](docs/v1.26/README.md) · [Porównanie par](docs/v1.26/again.svg) · [Odtwarzanie w ROS 2](docs/experiments.md#powtorzenie-par-8-i-9-ms)

### Wersja 1.25.0

W trzech parach uruchomień budżet 9 ms zmniejszył liczbę dodatkowych przesunięć `drain` **z 5 do 2** względem 8 ms, ale ich nie usunął. W najsłabszej parze 9 ms zostawiło jedną sekwencję bez przyjętego stanu. Domyślny sterownik i tematy ROS pozostały bez zmian.

[Raport i dziennik badań](docs/v1.25/README.md) · [Porównanie par](docs/v1.25/nine.svg) · [Odtwarzanie w ROS 2](docs/experiments.md#porownanie-8-i-9-ms)

### Wersja 1.24.0

W sześciu powtórzeniach budżetu 8 ms P95 wieku `drain` pozostał 50 ms. **Dodatkowe przesunięcia `drain` wystąpiły w dwóch seriach z większą liczbą pominiętych kroków, a nie przy wyższym średnim obciążeniu hosta.** Domyślny sterownik i tematy ROS pozostały bez zmian.

[Raport i dziennik badań](docs/v1.24/README.md) · [Porównanie serii](docs/v1.24/load.svg) · [Odtwarzanie w ROS 2](docs/experiments.md#obciazenie-hosta-przy-8-ms)

### Wersja 1.23.0

W trzech powtórzeniach budżetu 8 ms przy trzech odbiorcach P95 wieku `drain` pozostał 50 ms. **Zero dodatkowych przesunięć `drain` wystąpiło w dwóch seriach, a w trzeciej były cztery.** Domyślny sterownik i tematy ROS pozostały bez zmian.

[Raport i dziennik badań](docs/v1.23/README.md) · [Porównanie powtórzeń](docs/v1.23/repeat.svg) · [Odtwarzanie w ROS 2](docs/experiments.md#powtorzenia-budzetu-8-ms)

### Wersja 1.22.0

W jednym uruchomieniu przy trzech odbiorcach budżety 6, 7 i 8 ms dały P95 wieku `drain` 50 ms. **Tylko 8 ms nie wykonało dodatkowego przesunięcia `drain`.** Przy 6 ms były dwa takie przypadki, przy 7 ms jeden. Domyślny sterownik i tematy ROS pozostały bez zmian.

[Raport i dziennik badań](docs/v1.22/README.md) · [Porównanie budżetów](docs/v1.22/confirm.svg) · [Odtwarzanie w ROS 2](docs/experiments.md#potwierdzenie-budzetu-8-ms)

### Wersja 1.21.0

Jeden odbiornik odzyskał wynik modelu już przy 4 ms: **P95 wieku `drain` 50 ms** i zero dodatkowych przesunięć tego odbiornika. Przy trzech odbiorcach 6 ms też dało P95 50 ms dla `drain`, ale raz przyspieszyło zdjęcie po długiej pauzie. Domyślny sterownik i tematy ROS pozostały bez zmian.

[Raport i dziennik badań](docs/v1.21/README.md) · [Porównanie budżetów](docs/v1.21/window.svg) · [Odtwarzanie w ROS 2](docs/experiments.md#budzet-4-6-i-7-ms)

### Wersja 1.20.0

Samo ograniczenie do jednego odbiornika nie zastąpiło budżetu 8 ms. Przy 3 ms odczyt grupowy bez sąsiednich subskrypcji obniżył **95. percentyl wieku z 250 do 150 ms**, ale nie odzyskał 50 ms z modelu. Przy 8 ms jeden i trzej odbiorcy osiągnęli 50 ms dla `drain`. Domyślny sterownik i tematy ROS pozostały bez zmian.

[Raport i dziennik badań](docs/v1.20/README.md) · [Porównanie układów](docs/v1.20/layout.svg) · [Odtwarzanie w ROS 2](docs/experiments.md#jeden-odbiornik-i-trzej-odbiorcy)

### Wersja 1.19.0

Przy 8 ms na obsługę kolejki w kroku 10 ms odczyt do czterech wiadomości odzyskał wynik modelu z 1.18. W 90 sekwencjach ROS 2 **95. percentyl wieku stanu `drain` spadł z 250 do 50 ms** względem budżetu 3 ms. Dodatkowe przesunięcia `drain` zmalały z 9 do 0. Samo wydłużenie okna nie poprawiło odbiornika z jednym miejscem. Domyślny sterownik i tematy ROS pozostały bez zmian.

[Raport i dziennik badań](docs/v1.19/README.md) · [Porównanie budżetów](docs/v1.19/budget.svg) · [Odtwarzanie w ROS 2](docs/experiments.md#budzet-obslugi-kolejki-trybu)

### Wersja 1.18.0

Po pauzie odbiornika kamera może odczytać do czterech wiadomości o trybie lotu w jednym kroku. W 360 lotach MuJoCo **95. percentyl wieku informacji spadł z 250 do 50 ms** względem kolejki na jedną wiadomość. Znacznik wejścia w HOLD pozwolił rozpoznać także krótkie przerwy. Czas powrotu do FOLLOW pozostał taki sam.

W osobnej próbie ROS 2 z kolejką na cztery wiadomości kamera przyspieszyła zdjęcie mimo powrotu do FOLLOW w **7 z 90 przypadków** przy odczycie grupowym i w 25 przy pojedynczym. P95 wieku informacji wyniósł 640 ms w obu wariantach. Domyślny sterownik i tematy ROS pozostały bez zmian.

[Raport i dziennik badań](docs/v1.18/README.md) · [Porównanie odbiorników](docs/v1.18/backlog.svg) · [Odtwarzanie w Compose i ROS 2](docs/experiments.md#pauzy-odbiornika-trybu)

### Wersja 1.17.0

Kamera w eksperymencie sprawdza, kiedy sterownik wysłał informację o trybie lotu. W próbach z opóźnieniami, przerwami w transmisji i powtórkami starych wiadomości **95. percentyl przerwy w FOLLOW spadł z 850 do 700 ms** względem odbioru samego tekstu co 100 ms. To wynik równy lokalnemu odczytowi z 1.16. Dodatkowa wiadomość przy zmianie trybu ograniczyła liczbę przesunięć zdjęć po odzyskaniu FOLLOW. Domyślny sterownik i tematy ROS pozostały bez zmian.

[Raport i dziennik badań](docs/v1.17/README.md) · [Porównanie decyzji](docs/v1.17/mode.svg) · [Odtwarzanie w Compose i ROS 2](docs/experiments.md#opóźnienia-informacji-o-trybie-lotu)

### Wersja 1.16.0

Po sprzecznych detekcjach kamera może przyspieszyć czwarte zdjęcie, jeśli sterownik wciąż czeka na powrót do FOLLOW. W 81 parach lotów przy limicie 330 ms **95. percentyl przerwy spadł z 1100 do 700 ms** względem wariantu z wersji 1.15. W każdym locie kamera wykonała 44 zdjęcia. W pojedynczych parach minimalny odstęp od postaci zmalał nawet o 9,9 cm. Zmiana pozostaje w eksperymencie offline.

[Raport i dziennik badań](docs/v1.16/README.md) · [Wpływ opóźnień](docs/v1.16/latency.svg) · [Odtwarzanie w Compose](docs/experiments.md#limit-oczekiwania-na-potwierdzenie)

### Wersja 1.15.0

Przy zmiennym czasie dostawy dwóch potwierdzeń rozłożenie przesunięcia zdjęcia skróciło **95. percentyl przerwy w FOLLOW z 600 do 520 ms** względem eksperymentu 1.14. Każdy wariant wykonał 44 zdjęcia na lot. Gdy zmieniał się też czas trzeciej odpowiedzi, wśród wariantów z buforem lepiej wypadło czekanie na pierwszy wynik. Jego utrata zmniejsza korzyści z czekania. Domyślny sterownik pozostał bez zmian.

[Raport i dziennik badań](docs/v1.15/README.md) · [Porównanie harmonogramów](docs/v1.15/jitter.svg) · [Odtwarzanie w Compose](docs/experiments.md#zmienny-czas-dostawy-potwierdzeń)

### Wersja 1.14.0

W 432 lotach CF2X porównaliśmy cztery sposoby obsługi sprzecznych wyników z jednego zdjęcia. Przy stałym opóźnieniu potwierdzeń bufor 50 ms i wcześniejsze zdjęcie skróciły średni czas poza FOLLOW **z 325 do 178 ms**. Liczba kroków z później wycofanym pomiarem spadła z 96 do 0. W osobnym teście ze zmiennym opóźnieniem powrót trwał dłużej w 7 z 25 par. Oba rozwiązania pozostają w eksperymencie offline.

[Wyniki i dziennik badań](docs/v1.14/README.md) · [Wpływ opóźnienia kamery](docs/v1.14/retraction.svg) · [Odtwarzanie w Compose](docs/experiments.md#wycofanie-pomiaru-po-kroku-sterowania)

### Wersja 1.13.0

Sterownik CF2X odrzuca sprzeczne wyniki dotyczące tego samego zdjęcia. W 270 lotach sprawdziliśmy opóźnienia, duplikaty i dostawy poza kolejnością. Odwrócenie kolejności sprzecznych wyników zmieniło lot w **27 z 27 par w wersji 1.12 i w 0 z 27 po poprawce**. Przy konflikcie średni czas poza FOLLOW wzrósł ze 160 do 303 ms. W osobnej próbie ROS 2 powiększenie kolejki odbiornika z jednej do dwóch wiadomości pozwoliło odebrać w całości 60 z 60 par.

[Wyniki i dziennik badań](docs/v1.13/README.md) · [Czas poza FOLLOW](docs/v1.13/delivery.svg) · [Odtwarzanie w Compose](docs/experiments.md#kolejność-wyników-kamery)

### Wersja 1.12.0

Sterownik CF2X liczy wiek pomiaru kamery w całkowitych nanosekundach. W 234 powtórzonych lotach **wszystkie 305 wygaśnięć FOLLOW nastąpiło po 800 ms**. Poprzednio 41 z nich spóźniło się o jeden krok sterownika (10 ms). Najmniejszy odstęp w serii wyniósł 3,161 m. W pojedynczych lotach zmalał nawet o 9,4 mm. Próg ważności i nastawy regulatora pozostają bez zmian.

[Porównanie z 1.11 i źródła](docs/v1.12/README.md) · [Przykład z próby 1747](docs/v1.12/deadline.svg) · [Odtwarzanie w Compose](docs/experiments.md#ważność-pomiaru-w-follow)

### Wersja 1.11.0

Po powrocie obrazu monitor może chwilę poczekać na wynik już wykonanego zdjęcia. W 54 lotach z kompletem wyników oczekiwanie do 130 ms zmniejszyło liczbę fałszywych alarmów **z 7 do 0**. Przy zaniku obrazu zachowało 250 ms wyprzedzenia. Po utracie jednego wyniku mediana wyprzedzenia kolejnej przerwy spadła do 120 ms. Po zasłonięciu postaci monitor stracił oba trafienia metody bazowej. Wariant pozostaje w eksperymencie offline.

[Wyniki 234 lotów i dziennik badań](docs/v1.11/README.md) · [Alarmy i czas na reakcję](docs/v1.11/expiry.svg) · [Odtwarzanie w Compose](docs/experiments.md#alarm-przy-opóźnionym-wyniku-kamery)

### Wersja 1.10.0

Monitor offline ostrzega o ryzyku utraty FOLLOW na podstawie pomiarów kamery i nawigacji. W 108 lotach testowych model z zapasowym filtrem IMU/GPS przewidział **12 z 29 przerw** z medianą wyprzedzenia 200 ms. Prosta prognoza wysokości uzyskała tyle samo trafień. Model zmniejszył liczbę fałszywych alarmów **z 18 do 9**. Wszystkie trafienia dotyczyły blokady wysokości. Nadal nie udało się ostrzec przed odrzuceniem pomiaru pozycji postaci. Sterowanie i progi bezpieczeństwa pozostają bez zmian.

[Wyniki 292 lotów i dziennik badań](docs/v1.10/README.md) · [Trafienia i fałszywe alarmy](docs/v1.10/warning.svg) · [Odtwarzanie w Compose](docs/experiments.md#ostrzeżenia-przed-utratą-follow)

### Wersja 1.9.0

Po korekcie pozycji syntetycznej postaci porównaliśmy cztery sposoby aktualizacji jej prędkości w filtrze. Przy błędzie barometru +40 cm usunięcie składowej prędkości w kierunku korekty zmniejszyło średni RMSE odstępu w pierwszej sekundzie **z 27,46 do 24,32 cm** w ośmiu próbach. Przy −40 cm poprawa wyniosła poniżej 1 mm, a w jednej próbie pojawiła się dodatkowa przerwa w śledzeniu trwająca 590 ms. Nowe warianty pozostają w symulacji offline.

[Wyniki 207 lotów i dziennik badań](docs/v1.9/README.md) · [Wpływ czasu pomiaru](docs/v1.9/velocity.svg) · [Odtwarzanie w Compose](docs/experiments.md#prędkość-postaci-po-korekcie-pozycji)

### Wersja 1.8.0

Po przełączeniu estymatora wysokości filtr może przeliczyć ostatnią obserwację z użyciem zapisanej pozycji drona z zapasowego EKF. W 54 porównaniach przy błędzie barometru +40 cm korekta warunkowa zmniejszyła liczbę odrzuceń przy przełączeniu **z 6 do 0**. Udział FOLLOW wzrósł z 96,01% do 96,86% przy tej samej liczbie zdjęć. W trzech próbach wzrósł błąd odstępu, dlatego korekta pozostaje w eksperymencie offline.

[Wyniki i dziennik badań](docs/v1.8/README.md) · [Sześć prób z korektą](docs/v1.8/switch.svg) · [Odtwarzanie w Compose](docs/experiments.md#korekta-pozycji-po-przełączeniu-ekf)

### Wersja 1.7.0

W trybie `CAMERA_CADENCE=resume` można wybrać, ile kolejnych odczytów wysokości ma potwierdzić powrót powyżej progu. W 19 porównaniach osiem odczytów zmniejszyło liczbę przedwczesnych sygnałów dla kamery **z 4 do 1**, ale mediana powrotu do stabilnego FOLLOW wzrosła **ze 170 do 240 ms**. Dlatego pozostają domyślne `RESUME_CONFIRM_TICKS=1` i standardowa kamera 10 Hz.

[Wyniki 213 lotów i dziennik badań](docs/v1.7/README.md) · [Jak czas zdjęcia zmienia ocenę pozycji](docs/v1.7/innovation.svg) · [Ustawienia w Compose](docs/experiments.md#reakcja-kamery-na-odblokowanie-wysokości)

### Wersja 1.6.0

Po przerwaniu FOLLOW przez blokadę wysokości `CAMERA_CADENCE=resume` przyspiesza zdjęcia na sygnał ze sterownika. W 23 przypadkach z takim przerwaniem przy sygnale po 10 ms mediana powrotu do stabilnego śledzenia spadła **z 240 do 180 ms** względem `feedback`. W dwóch próbach powrót trwał dłużej. Tryb działa eksperymentalnie przy 4 Hz. Domyślne 10 Hz pozostaje bez zmian.

[Wyniki 224 lotów i dziennik badań](docs/v1.6/README.md) · [Dwie reakcje na odblokowanie](docs/v1.6/resume.svg) · [Uruchomienie w Compose](docs/experiments.md#reakcja-kamery-na-odblokowanie-wysokości)

### Wersja 1.5.0

Eksperymentalny tryb `CAMERA_CADENCE=feedback` wykorzystuje dostarczone detekcje, żeby zdecydować o trzecim zdjęciu po wznowieniu obrazu. W 108 porównaniach z równomiernym próbkowaniem 4 Hz mediana powrotu do stabilnego FOLLOW spadła **z 620 do 540 ms** przy 81 dodatkowych zdjęciach. Gdy postać znikała tylko na drugiej klatce, nowy tryb wydłużał powrót o 250–500 ms. Domyślne 10 Hz w ROS 2 pozostaje bez zmian.

[Wyniki 484 lotów i źródła](docs/v1.5/README.md) · [Wpływ opóźnienia detekcji](docs/v1.5/deadline.svg) · [Ustawienia kamery w Compose](docs/experiments.md#odzyskanie-śledzenia-po-przerwie-obrazu)

### Wersja 1.4.0

Po przerwie obrazu `CAMERA_CADENCE=pair` przesuwa drugą klatkę na wcześniejszy moment. W 54 porównaniach przy 4 Hz z widoczną postacią mediana powrotu do stabilnego FOLLOW spadła **z 470 do 320 ms** przy 40 klatkach na lot. Gdy postać pozostawała niewidoczna przez 200 ms, ten sam wariant opóźniał powrót o 250 ms. Domyślne 10 Hz w ROS 2 pozostaje bez zmian.

[Badania i wyniki 232 lotów](docs/v1.4/README.md) · [Porównanie czasów](docs/v1.4/recovery.svg) · [Ustawienia kamery w Compose](docs/experiments.md#odzyskanie-śledzenia-po-przerwie-obrazu)

### Wersja 1.3.0

Opcjonalny `ESTIMATOR=ekf_guard` wykrywa przesunięcie wskazania barometru i przełącza symulację na równolegle działający filtr IMU/GPS. Detektor zareagował podczas 53 z 54 awarii. W 27 lotach kontrolnych nie zgłosił fałszywego alarmu. Przy skoku ±40 cm średni RMSE wysokości zmalał z **23,70 do 12,33 cm**, ale udział czasu FOLLOW spadł z 73,68% do 72,03%. Ustawienia domyślne pozostały bez zmian.

[Wyniki 162 lotów i źródła](docs/v1.3/README.md) · [Przełączenie i przerwa w śledzeniu](docs/v1.3/switch.svg) · [Dane CSV](docs/v1.3/flights.csv)

### Wersja 1.2.0

Opcjonalny `ESTIMATOR=ekf_baro` łączy IMU i GPS z symulowanym barometrem. W 27 nowych próbach PID średni RMSE wysokości spadł z **9,41 do 6,68 cm**. Przy wymuszonym przesunięciu odczytu o 40 cm błąd wzrósł do 24,38 cm w osobnej serii. Ustawienia domyślne pozostały bez zmian.

[Wyniki 147 lotów i dziennik badań](docs/v1.2/README.md) · [Próba 316 na wykresie](docs/v1.2/comparison.svg) · [Wyniki na nowych ziarnach](docs/v1.2/holdout.csv)

### Wersja 1.1.0

Filtr hamowania w symulacji CF2X ogranicza prędkość w pobliżu przedniej granicy toru. W próbie 316 minimalny odstęp wzrósł z 2,775 m do 3,424 m. W 216 powtórzonych lotach i 81 dodatkowych próbach nie wystąpiło naruszenie badanych limitów.

[Wyniki, źródła naukowe i ograniczenia](docs/v1.1/README.md) · [Porównanie regulatorów](docs/v1.1/replay/index.html) · [Test na nowych ziarnach](docs/v1.1/holdout/index.html)

| Eksperyment | Polecenie |
|---|---|
| Opóźnione, powtórzone i sprzeczne wyniki kamery | `make benchmark-delivery JOBS=4` |
| Wycofanie pomiaru między krokami sterownika i powrót do FOLLOW | `make benchmark-retraction JOBS=4` |
| Nierówne opóźnienia kamery po sprzecznej detekcji | `make benchmark-jitter JOBS=4` |
| Limit oczekiwania i decyzja o zdjęciu na podstawie trybu lotu | `make benchmark-latency JOBS=4` |
| Opóźnione lub utracone komunikaty o trybie lotu | `make benchmark-mode JOBS=4` |
| Pauzy odbiornika i historia HOLD | `make benchmark-backlog JOBS=4` |
| Budżet 3, 5 i 8 ms na obsługę kolejki trybu | `python3 docs/v1.19/check.py` |
| Jeden odbiornik i trzej odbiorcy przy 3 i 8 ms | `python3 docs/v1.20/check.py` |
| Budżet 4, 6 i 7 ms dla odczytu grupowego | `python3 docs/v1.21/check.py` |
| Potwierdzenie 6, 7 i 8 ms przy trzech odbiorcach | `python3 docs/v1.22/check.py` |
| Trzy powtórzenia budżetu 8 ms | `python3 docs/v1.23/check_all.py` |
| Obciążenie hosta przy sześciu powtórzeniach 8 ms | `python3 docs/v1.24/check_all.py` |
| Porównanie 8 i 9 ms w trzech parach | `python3 docs/v1.25/check_all.py` |
| Powtórzenie par 8 i 9 ms po przerwie | `python3 docs/v1.26/check_all.py` |
| Przyczyny dodatkowych przesunięć w seriach 1.23–1.26 | `python3 docs/v1.27/check.py` |
| Zapas czasu na starcie kroku decyzji | `python3 docs/v1.28/check.py` |
| Ostatnia publikacja przed decyzją kamery | `python3 docs/v1.29/check.py` |
| Spóźnione odczyty przy dodatkowych przesunięciach | `python3 docs/v1.30/check.py` |
| Treść odczytu odrzuconego po terminie kroku | `python3 docs/v1.31/check_all.py` |
| Ostatnia publikacja u sąsiednich odbiorników | `python3 docs/v1.32/check.py` |
| Kolejność odbiorników przy ostatniej publikacji | `python3 docs/v1.33/check.py` |
| Obsługa drain przed pozostałymi odbiornikami | `python3 docs/v1.34/check_all.py` |
| Porównanie kolejności drain pierwszy i latest pierwszy | `python3 docs/v1.35/check_all.py` |
| Dokładność limitu 800 ms i porównanie z 234 lotami z wersji 1.11 | `make benchmark-deadline JOBS=4` |
| Opóźniony wynik kamery, utrata wiadomości i zasłonięcie postaci | `make benchmark-expiry JOBS=4` |
| Ostrzeżenia przed utratą FOLLOW, kalibracja i testy na nowych ziarnach | `make benchmark-risk JOBS=4` |
| Prędkość postaci po korekcie pozycji i reakcja regulatora | `make benchmark-velocity JOBS=4` |
| Korekta pozycji po przełączeniu EKF, 4 warianty | `make benchmark-switch JOBS=4` |
| Potwierdzenie wysokości przez 1, 4 lub 8 odczytów | `make benchmark-confirmation JOBS=4` |
| Synchronizacja kamery z odblokowaniem wysokości, zmienne opóźnienia | `make benchmark-resume JOBS=4` |
| Decyzja kamery na podstawie opóźnionych wyników detekcji | `make benchmark-feedback JOBS=4` |
| Powrót do FOLLOW po utracie obrazu i ukryciu postaci | `make benchmark-recovery JOBS=4` |
| Wykrywanie przesunięcia barometru, błędne alarmy i wpływ na lot | `make benchmark-faults JOBS=4` |
| Porównanie estymatorów wysokości i próby z awarią czujnika | `make benchmark-altitude JOBS=4` |
| Powtórzenie 216 przypadków z nastawami z 1.0.0 | `make benchmark-replay` |
| 81 lotów z innymi ziarnami | `make benchmark-holdout` |
| YOLOX, kompensacja obrotu kamery i adaptacyjne próbkowanie | `make benchmark-tracking` |
| Obserwator ROS 2 bez sterowania w działającym wariancie kompaktowym | `./lab --compact ros2 run drone_lab tracking_shadow` |

### Uruchomienie

Dwa warianty służą do różnych eksperymentów. MuJoCo pozwala porównać regulatory w tych samych warunkach. X500 w Gazebo korzysta z autopilota PX4 SITL, RGB-D i LiDAR-u. [Instrukcja profilu badawczego i opis testów](docs/research.md).

| Cel | Jak uruchomić |
|---|---|
| X500 z automatycznym startem, śledzeniem, powrotem i lądowaniem w symulacji | `DWELL_S=25 make research`, potem [panel](http://127.0.0.1:8080) i `make research-down` |
| Testy i sześć lotów regresyjnych | `make ci` |
| Dobór mnożników PID | `make tune` |
| Pełny eksperyment na CPU | `make benchmark-full JOBS=3` |

### Historyczne wyniki z MuJoCo w wersji 1.0.0

W serii 216 lotów każdy regulator przeszedł te same 72 przypadki. Mniejsza liczba lotów z naruszeniem ma pierwszeństwo przed średnią karą. [Pobierz raport HTML](docs/research/index.html) i otwórz go lokalnie. Dane są też dostępne w [CSV](docs/research/flights.csv) i [JSON](docs/research/ranking.json).

| Regulator | Naruszenia | RMSE wysokości [m] | RMSE odstępu [m] |
|---|---:|---:|---:|
| MPC | 0 | 0,073 | 0,443 |
| LQR | 0 | 0,067 | 0,447 |
| PID po strojeniu | 1 | 0,071 | 0,270 |

W próbie 316 PID zmniejszył odstęp poziomy do 2,775 m przy limicie 3 m. [Strojenie](docs/research/tuning.json) obejmowało wcześniej 24 loty treningowe i 8 walidacyjnych. Wartość accepted odnosi się do walidacji. Mnożniki pozostają eksperymentalne. Nie zmieniono domyślnego regulatora.

### Pozostałe profile

| Cel | Jak uruchomić |
|---|---|
| Podążanie za postacią w MuJoCo | [Pierwszy lot](#pierwszy-lot) |
| MPC z EKF, wiatrem i utratą obrazu | [Konfiguracja prób](docs/experiments.md) |
| Porównanie PID, LQR i MPC | `docker compose build simulator`, potem `docker compose --profile report run --rm experiment` |
| X500 z autopilotem PX4 w Gazebo Harmonic | [Start, zawis, lądowanie i telemetria ROS 2](docs/px4.md) |

Przykładowe wyniki 15 lotów są w [raporcie HTML](docs/results/index.html) i [JSON](docs/results/summary.json). Pobierz plik HTML i otwórz go w przeglądarce. Raport działa offline.

## Pierwszy lot

Wymagany jest Docker z BuildKit i Compose v2 na kontenerach Linux. Weryfikowano architekturę x86-64. Renderowanie używa Mesa EGL na CPU. Host nie potrzebuje ROS, serwera X ani karty NVIDIA. Pierwsza budowa pobiera obraz ROS, biblioteki i wagi YOLOX z kontrolą SHA-256.

```bash
git clone https://github.com/JakubCzech/drone-ros2-sim.git
cd drone-ros2-sim
docker compose build simulator
FOLLOW_XY=true docker compose up -d
docker compose ps
```

Otwórz **[panel lotu](http://127.0.0.1:8080)**. Po rozruchu zobaczysz obraz RGB z ramką detekcji, błąd poziomy, wysokość, orientację, obroty i mapę. Strzałka oznacza drona, pomarańczowa kropka to szacowana pozycja postaci, a kratka odpowiada 1 m. Port jest dostępny tylko lokalnie. Podczas startu cel może być poza kadrem. Zegar symulacji rusza po połączeniu symulatora ze sterownikiem.

```bash
./lab ros2 node list
./lab ros2 run drone_lab smoke --follow
docker compose logs -f flight tracker
# Ctrl+C kończy podgląd logów
docker compose --profile record down
```

### Wariant w jednym kontenerze

Przy ograniczonym miejscu na dysku lub problemach z multicastem DDS uruchom pięć procesów przez ROS Launch. Zatrzymaj wcześniej drugi wariant. Oba używają tego samego portu i domeny ROS.

```bash
FOLLOW_XY=true docker compose -f compose.compact.yaml up -d --build
./lab --compact ros2 run drone_lab smoke --follow
docker compose -f compose.compact.yaml down
```

Do kolejnych poleceń `./lab` dodaj `--compact` w tym wariancie. Przy poleceniach Compose używaj wtedy `-f compose.compact.yaml` i zmieniaj konfigurację całego serwisu `compact`.

## Zmiana trybu w czasie lotu

Parametry węzła `/flight` można zmieniać bez restartu. Wybierz odstęp w zakresie 3,5–5,0 m. Wartość podaj z kropką. Przy wyłączonym `tracking` dron utrzymuje pozycję i kurs.

```bash
./lab ros2 param set /flight follow_xy true
./lab ros2 param set /flight distance 4.5
./lab ros2 topic echo /flight/mode --once
./lab ros2 param set /flight follow_xy false
```

W trybie **FOLLOW** regulator szacuje pozycję postaci z obrazu i pozy drona w chwili ekspozycji. Dwie kolejne zgodne obserwacje pozwalają rozpocząć ruch. Po utracie detekcji albo upływie 0,8 s bez świeżej klatki dron wyhamowuje i utrzymuje pozycję w pobliżu miejsca utraty. Mapa i wykres używają estymaty, więc do pomiaru rzeczywistego błędu użyj [testu porównawczego](docs/benchmark.md).

## Eksperymenty

1. **Dwa detektory.** Domyślny `vest` wykrywa pomarańczową kamizelkę w kontrolowanej scenie. Polecenie `DETECTOR=yolox docker compose up -d tracker` przełącza na YOLOX-S, klasę COCO `person` z progiem 0,35. Model wybiera najlepszą ramkę w każdej klatce, bez identyfikacji i bez utrzymywania tożsamości wielu osób. Na wolnym CPU częstotliwość detekcji może spaść. Przy opóźnieniu ≥0,8 s sterownik odrzuca pomiar.
2. **Utrata celu.** Wykonaj `./lab ros2 param set /camera hidden true`. Postać znika, a kontroler utrzymuje bieżący kurs i pozycję. Przywróć ją przez `./lab ros2 param set /camera hidden false`. Możesz też zatrzymać proces przez `docker compose stop tracker` i wznowić go przez `docker compose start tracker`. Po powrocie detekcji cel musi być w polu widzenia.
3. **Zawis bez śledzenia.** Uruchom od początku przez `docker compose down`, następnie `TRACKING=false docker compose up -d`. Porównaj błąd poziomy i wykres XY. W czasie 6,0–6,4 s każdego cyklu działa siła 0,032 N w kierunku +Y świata. Ustaw `GUST_N=0.0`, aby ją wyłączyć.
4. **Rejestracja ROS 2.** W wariancie wielokontenerowym wykonaj `docker compose --profile record up -d recorder`, następnie `docker compose --profile record stop recorder`. Katalog `bags/` zawiera nagranie MCAP wraz z metadanymi. Surowe RGB przy 10 Hz zajmuje około 276 MB/min. Zatrzymaj nagrywanie po eksperymencie.

Aby zachować ustawienia, skopiuj `.env.example` do `.env` i zmień np. `FOLLOW_XY=true`, `DISTANCE_M=4.0` oraz `DETECTOR=yolox`. Po zmianie wykonaj `docker compose up -d`. Dla `HEIGHT_M` i `GUST_N` używaj liczb z kropką. Parametry dobrano dla wysokości 2,6 m i stałego pochylenia kamery −15°. Zmiana wysokości może usunąć cel z kadru.

## Architektura

| Serwis | Zadanie | Główne wyjścia |
|---|---|---|
| simulator | Fizyka 6 DoF, CF2X, sensory, opcjonalny EKF | /clock, /drone/odom, /drone/imu, /drone/gps, /drone/baro (ekf_baro lub ekf_guard), /drone/baro_status (ekf_guard), /sim/truth |
| flight | Regulator lotu, śledzenie XY i rozdział ciągu | /drone/motors, /flight/mode, /flight/estimate, /flight/distance |
| camera | Renderowanie z pozycji drona, ruch postaci, parametry kamery | /camera/image_raw, /camera/camera_info |
| tracker | Detekcja w RGB, błąd kątowy, obraz z ramką | /vision/target, /vision/overlay/compressed |
| dashboard | Lokalny podgląd HTTP tylko do odczytu | /state, /frame.jpg |
| recorder | Opcjonalny zapis trzynastu tematów, profil record | bags/ |
| experiment | Porównanie regulatorów, profil report | reports/ |

Model drona jest częścią fizyki MuJoCo w [cf2x.xml](drone_lab/models/cf2x.xml). Kamera odtwarza scenę dla rzeczywistej pozy z /sim/truth, także przy aktywnym EKF. Detektor dostaje wyłącznie piksele. Własny detektor można dodać w [vision.py](drone_lab/vision.py) lub zastąpić cały serwis `tracker`. Opis sygnałów i założeń znajduje się w [dokumentacji modelu](docs/model.md).

### Testy i diagnostyka

```bash
./lab python -m unittest discover -s src/drone_lab/tests -v
./lab ros2 run drone_lab smoke
./lab ros2 topic hz /camera/image_raw
./lab ros2 topic echo /vision/target --once
```

Testy lokalne sprawdzają dynamikę, alokację ciągu, utratę celu, niepoprawne komendy oraz oba detektory na renderach. Test integracyjny wymaga działającej symulacji z ustawieniami domyślnymi, idealną odometrią i widoczną postacią. Do oceny EKF i scenariuszy z zakłóceniami użyj raportu zamiast progów testu domyślnego. Po zmianie kodu przebuduj obraz i odtwórz usługi przez `docker compose build simulator && docker compose up -d --force-recreate`.

Jeśli czas nie płynie, sprawdź `docker compose logs simulator flight` oraz `./lab ros2 topic info /drone/motors -v`. W przypadku braku obrazu sprawdź `docker compose logs camera tracker`. Wariant kompaktowy omija transport między kontenerami.

**Zakres** — eksperymenty w symulacji. Sterownik korzysta z idealnej odometrii lub estymaty EKF. Zakłada płaską nawierzchnię, znaną wysokość punktu na tułowiu oraz marsz jednej postaci wzdłuż osi Y. Nie realizuje omijania przeszkód. Nie podłączaj go do fizycznych napędów.
