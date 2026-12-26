# Powrót do FOLLOW po utracie kolejnych wyników kamery

26 grudnia 2026 UTC · ROS 2 Lyrical LTS · MuJoCo 3.8.1 · CF2X · syntetyczna postać

**Po trzecim zdjęciu warto sprawdzić, czy sterownik odzyskał FOLLOW.** Przy limicie 330 ms przesunięcie dwóch kolejnych zdjęć na podstawie tej informacji skróciło średnią przerwę z 592,2 do 514,4 ms, a 95. percentyl z 1100 do 700 ms. Zmianę przetestowaliśmy wyłącznie offline. Domyślne sterowanie pozostało bez zmian.

![Czas poza FOLLOW w siedmiu wariantach i wpływ opóźnienia czwartego wyniku](latency.svg)

## Porównanie w 81 grupach

Czasy w milisekundach. Ostatnie trzy kolumny podają średni czas poza FOLLOW według liczby zgubionych wyników wśród pierwszych trzech zdjęć po sporze.

| Wariant | Średnia | P95 | Komplet (45) | Brak jednego (18) | Brak dwóch (18) |
|---|---:|---:|---:|---:|---:|
| Limit 250 ms | 595,6 | 1100 | 440 | 605 | 975 |
| Limit 290 ms | 608,9 | 1100 | 402 | 760 | 975 |
| Limit 330 ms z 1.15 (`receipt`) | 592,2 | 1100 | 372 | 760 | 975 |
| Limit z historii | 601,1 | 1100 | 408,7 | 708,3 | 975 |
| Historia i liczba trafień RGB | 540,0 | 850 | 408,7 | 708,3 | 700 |
| Historia i tryb lotu | 528,9 | 700 | 408,7 | 658,3 | 700 |
| **330 ms i tryb lotu** | **514,4** | **700** | 372 | 685 | 700 |

- **Sam limit z historii** skrócił przerwę w 12 parach i wydłużył ją w 9 względem 330 ms. Po trzech szybkich dostawach limit spadał do 250 ms. Gdy kolejne wyniki przychodziły z opóźnieniami 260, 40 i 100 ms, drugi zastąpił pierwszy czekający w buforze. Przerwa wzrosła z 350 do 600 ms.
- **Liczenie detekcji** zawiodło w sześciu próbach, gdy pierwszy wynik zginął, a trzeci zastąpił drugi w buforze. Kamera odebrała dwa trafienia, ale sterownik nadal czekał na potwierdzenie. Odczyt trybu przy tym samym limicie z historii skrócił każdą z tych przerw z 850 do 700 ms.
- **Stałe 330 ms z odczytem trybu** skróciło przerwę w 27 parach względem 330 ms bez tej informacji. W 18 parach zysk wyniósł 150 ms, w 9 wyniósł 400 ms. W 54 czas pozostał taki sam, w tym w 9 mimo przesunięcia zdjęć. Zysk wystąpił tylko przy utracie wyników.
- **Wpływ na ruch** wymaga dalszych testów. W 19 z 81 par minimalny odstęp poziomy zmalał, w skrajnym przypadku z 3,922 do 3,823 m. W 12 parach największa zmiana zadanego przyspieszenia XY między krokami wzrosła, maksymalnie o 1,20 m/s². Średni RMSE odstępu zmalał z 30,46 do 30,37 cm.

## Jak długo można czekać na czwarty wynik

W [oddzielnej próbie](fourth.py) porównaliśmy zwykły i przyspieszony termin przy limicie z historii i decyzji na podstawie trafień RGB. Po utracie dwóch kolejnych wyników zmienialiśmy opóźnienie czwartego od 40 do 360 ms co 10 ms lub pomijaliśmy go. Zbadaliśmy [408 przypadków przy stałej pozycji](fourth.csv). Dla środkowej historii i ziarna 1916 powtórzyliśmy [24 przypadki w locie](fourth_flights.csv). Wszystkie czasy zgadzały się z próbą statyczną.

Gdy zginęły drugi i trzeci wynik, przyspieszone zdjęcie z dostawą po 190 ms pozwoliło wrócić do FOLLOW po 790 ms. Przy dostawie po 200 ms włączył się bufor 50 ms. Pierwszy pomiar stracił ważność i sterownik czekał na piąty wynik. Przerwa wzrosła do **1020 ms**. Przy utracie również czwartego wyniku oba warianty potrzebowały **1350 ms**. Wynik 700 ms z głównej serii zależy więc od założonego czasu dostawy.

## Co wie kamera w chwili decyzji

Używamy [kontrolera i harmonogramu z 1.15](../v1.15/README.md). Każdy krok symulacji trwa 10 ms. Na początku kroku kamera wybiera termin zdjęcia. Potem przychodzą wiadomości i sterownik aktualizuje stan. Kamera może poznać wynik tej aktualizacji dopiero w kolejnym kroku.

- Odpowiedzi z 10,00, 10,25 i 10,50 s przychodzą po 80/110/130, 200/240/260 albo 270/300/320 ms. Wynik zdjęcia z 10,75 s ginie. Dla zdjęcia z 11,00 s trafienie dociera w 11,24 s, a sprzeczna odpowiedź w 11,25 s. W tym ostatnim kroku powstaje pierwsze nowsze zdjęcie. Czasy liczymy od chwili sporu.
- **Limit** oznacza maksymalny odstęp między pierwszym a drugim nowszym zdjęciem. Warianty stałe czekają do 250, 290 lub 330 ms. Mogą wykonać zdjęcie wcześniej po otrzymaniu wyniku i uwzględnieniu bufora. Przy wieku dodatniego wyniku od 200 ms bufor trwa 50 ms. Limit ważności to nadal 800 ms od ekspozycji.
- **Historia** wykorzystuje medianę trzech poprzednich opóźnień, medianę ich bezwzględnych odchyleń od mediany i ewentualny bufor 50 ms dla wolnej dostawy. Suma ograniczona do 250–330 ms daje w tych profilach 250, 310 i 330 ms. Bierzemy pierwsze dostawy z czterech poprzednich okresów, z pominięciem spornej klatki. Przy zbyt krótkiej historii wracamy do 330 ms. Wartość zamrażamy przy konflikcie.
- **Wcześniejsze zdjęcie** jest możliwe po trzeciej ekspozycji. Wariant `reserve` uruchamia je, gdy odebrano mniej niż dwa różne dodatnie wyniki. Wariant `mode` sprawdza, czy sterownik pozostawał poza FOLLOW po poprzednim kroku. Ta różnica jest istotna, gdy nowy wynik zastąpił starszy w buforze. Oba warianty przesuwają najwyżej dwa kolejne zdjęcia. Zachowują odstępy 100–330 ms i wracają na pierwotny harmonogram przy szóstym zdjęciu.

Po utracie drugiego i trzeciego wyniku pierwsza ekspozycja z 11,25 s wygaśnie w 12,05 s. Zwykły czwarty wynik dociera w 12,10 s, więc dopiero piąty w 12,35 s przywraca FOLLOW. Po przesunięciu czwarty wynik dociera w 11,95 s. Jest jeszcze czas na potwierdzenie pierwszego pomiaru. **Przerwa skraca się z 1100 do 700 ms.**

## Warunki i kontrola porównania

W głównej serii badamy trzy ziarna (1892, 1903, 1914), trzy historie i dziewięć scenariuszy przyszłych dostaw. Każda historia występuje z każdą przyszłością. Pięć scenariuszy przekazuje wszystkie trzy kolejne wyniki, dwa pomijają pierwszy, dwa pomijają dwie kolejne odpowiedzi. Szczegóły czasów zawiera [generator prób](../../drone_lab/latency_eval.py). Każda z 81 grup porównuje sześć wariantów. Po pierwszych obserwacjach dodaliśmy [osobną serię 81 lotów](fixed_mode.py) ze stałym limitem 330 ms i sygnałem z regulatora, żeby ocenić wpływ samej historii. To porównanie eksploracyjne na tych samych warunkach.

Każdy lot trwa 13 s. Model CF2X, PID, estymator `ekf_guard`, detekcja kamizelki na jednej syntetycznej postaci oraz scenariusz `combined` są wspólne. Zmieniamy oświetlenie, szum i siłę podmuchów między ziarnami. Nadal występują przerwy GPS i zanik kamery od 8 do 10 s. Każdy lot zużywa 44 zdjęcia. Odstępy 100–330 ms dotyczą sekwencji po konflikcie. Późniejszym zdjęciom przypisujemy opóźnienia według kolejności wykonania. W głównej serii od czwartego zdjęcia dostawa trwa 100 ms.

Mierzymy czas poza FOLLOW od 11,24 s do końca lotu. Powrót wymaga 20 kolejnych kroków w FOLLOW. P95 to wartość na pozycji zaokrąglonej w górę z 0,95 × liczebność. Minimalny odstęp poziomy mierzymy od startu, a błędy wysokości i odstępu od 5 s. Raport dotyczy czasu symulacji. Równe wagi scenariuszy nie są modelem częstości awarii. Przerwy powyżej 800 ms oznaczają czekanie poza FOLLOW na nowe pomiary.

[Odtworzenie w Compose](../experiments.md#limit-oczekiwania-na-potwierdzenie) · [harmonogram](../../drone_lab/latency_schedule.py) · [testy](../../tests/test_latency.py) · [tabela lotów](flights.csv) · [porównania](pairs.csv) · [statystyki](summary.json) · [stały limit z sygnałem FOLLOW](fixed_mode.csv) · [niezależna kontrola czasu](check.py)

## Weryfikacja i ograniczenia

Łącznie wykonaliśmy 591 lotów (486 + 81 + 24). W żadnym nie wykryliśmy użycia wycofanego pomiaru, ponownego wyjścia z FOLLOW po powrocie, przekroczenia granicy wieku pomiaru w FOLLOW ani naruszenia blokady wysokości. Po 5 s wysokość pozostała między 1,8 a 3,4 m. Najmniejszy odstęp poziomy w całej serii wyniósł 3,202 m, a w dodatkowej serii ze stałym limitem i odczytem trybu 3,221 m. Próg w teście to 3 m.

Dla 486 głównych lotów sprawdziliśmy 631 800 kroków, w tym zgodność ruchu przed zmianą harmonogramu, terminy zdjęć i dostaw, odstęp, wysokość i wiek pomiaru w FOLLOW. [Niezależny model czasu](check.py) odtworzył długości przerw we wszystkich lotach i próbach statycznych. Model zakłada poprawną detekcję poza wstrzykniętymi błędami i brak blokady wysokości w czasie powrotu.

Wszystkie loty wykonaliśmy lokalnie z Pythonem 3.12.14. Sprawdziliśmy cztery konfiguracje Compose. Po zbudowaniu pakietu w kontenerze ROS 2 Lyrical bez sieci z Pythonem 3.14.4 przeszło 215 testów. W kontenerze dla ziarna 1892 powtórzyliśmy 45 lotów z szybką historią przed dodaniem wariantu `mode` oraz 54 ze średnią historią po jego dodaniu. Zgadzały się czasy i wszystkie pola dyskretne poszczególnych lotów. Różnice w odległościach i zmianie przyspieszenia były mniejsze niż 0,000001 m i 0,000001 m/s². Otrzymaliśmy również identyczny plik z 408 próbami statycznymi.

W kontenerze powtórzyliśmy także dziewięć lotów ze stałym limitem i odczytem trybu (ziarno 1903, wolna historia) oraz sześć z utratą drugiego i trzeciego wyniku (ziarno 1916, czwarty wynik po 190 ms, 200 ms lub utracony). Czasy i pola dyskretne pozostały identyczne. W tych lotach różnica minimalnego odstępu przekroczyła wstępnie przyjętą tolerancję 0,001 mm i wyniosła maksymalnie 0,284 mm. Różnica RMSE odstępu nie przekroczyła 0,019 mm. Pozostałych lotów nie powtarzaliśmy w kontenerze.

Odczyt trybu korzysta ze stanu lokalnego po poprzednim kroku. Nie mierzyliśmy opóźnień DDS. Trzy ziarna powtarzają te same wzorce dostaw. Warianty wykorzystujące tryb dodaliśmy po analizie błędów liczenia trafień. Do oceny ich skuteczności poza tym zestawem potrzeba niezależnych prób.

## Dziennik badań z 26.12.2026

Przejrzeliśmy m.in. wykazy arXiv z 25 grudnia w działach robotyki i systemów sterowania. Dla poniższych preprintów sprawdziliśmy abstrakty, autorów, daty zgłoszenia i historię wersji w arXiv. Daty dotyczą wersji pierwszych. Prace podpowiedziały, jak rozdzielić skutki opóźnień i decyzji regulatora. Nie odtwarzaliśmy modeli autorów ani nie trenowaliśmy sieci.

| Źródło pierwotne | Zastosowanie w tym badaniu |
|---|---|
| [Gupta i in., NeuROAM, 24.12.2026](https://arxiv.org/abs/2612.40204v1) | W zadaniu SLAM przerywana łączność ogranicza liczbę wykrytych powrotów do znanych miejsc. Osobno traktujemy wiadomości spóźnione i całkowicie utracone. Nie używamy nagrań autorów. |
| [Xu i in., DexTrust, 24.12.2026](https://arxiv.org/abs/2612.40788v1) | W uczeniu manipulacji wiarygodność obserwacji z wideo ma różne znaczenie w zależności od fazy ruchu. Sprawdzamy, czy po sprzeczności stan sterownika lepiej określa potrzebę zdjęcia niż liczba dostarczonych detekcji. |
| [Wang, Adapting Strong Receding-Horizon Quadruped Stair Policies, 24.12.2026](https://arxiv.org/abs/2612.40820v1) | Autor porównuje mechanizmy adaptacji i utrzymanie dotychczasowych umiejętności. Wydzielamy zmianę limitu, przesunięcie zdjęć oraz informację zwrotną z FOLLOW. Sprawdzamy także loty bez dalszych strat. |
| [Xue i in., WorldPACE, 24.12.2026](https://arxiv.org/abs/2612.40834v1) | Autorzy rozdzielają wizualną jakość prognoz i zgodność z dynamiką. Sprawdzamy przewidywania prostego modelu czasu w zamkniętej pętli z fizyką MuJoCo. |
| [Gao i in., An Efficient Routing and Scheduling Framework for Asynchronous Traffic Shaping in TSN, 23.12.2026](https://arxiv.org/abs/2612.38120v1) | Podział budżetu czasowego i korekta harmonogramu motywują ograniczenie obu kolejnych odstępów po przesunięciu zdjęcia. Nie modelujemy sieci TSN. |
| [Distante, SAIL-JEPA, 23.12.2026](https://arxiv.org/abs/2612.39384v1) | Efekt uczonej prognozy w planowaniu ruchu żaglówki zależał od trasy i pozostałych zmian. Powtarzamy decyzję opartą na FOLLOW ze stałym limitem, żeby oddzielić wpływ historii dostaw. |
| [Lin, Toward Disturbance Intelligence, 22.12.2026](https://arxiv.org/abs/2612.37564v1) | Symulacja stałopłata bada skutki zakłóceń i pracę regulatora. W porównaniach CF2X utrzymujemy takie same podmuchy wewnątrz grup i raportujemy odstęp oraz zmianę poleceń przyspieszenia. |
| [Sariisik i Coleri, Knapsack-DRL-Based Robust Resource Allocation, 13.12.2026](https://arxiv.org/abs/2612.20771v1) | Autorzy uwzględniają niepewność kanału i graniczny wiek informacji w sterowaniu sieciowym. U nas rozrzut trzech opóźnień jest jedynie heurystyką. Próg ważności pomiaru pozostaje niezależny od estymatora. |

## Następny eksperyment

W symulacji rozdzielimy kamerę i sterownik. Opóźnimy informację o trybie o 10, 30, 50 i 100 ms, pominiemy ją lub dostarczymy stary FOLLOW po przejściu do HOLD. Porównamy stały limit 330 ms bez informacji zwrotnej, z odczytem lokalnym i z opóźnioną wiadomością. Na nowych ziarnach zmierzymy P95, zbędne przesunięcia zdjęć, minimalny odstęp oraz największą zmianę polecenia XY. Zachowamy 44 zdjęcia i próg ważności 800 ms.
