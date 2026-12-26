# Kolejność potwierdzeń po sprzecznych wynikach kamery

26 grudnia 2026 UTC · ROS 2 Lyrical LTS · MuJoCo 3.8.1 · CF2X · syntetyczna postać

**Rozłożenie przesunięcia na dwa odstępy między zdjęciami skróciło 95. percentyl przerwy z 600 do 520 ms w głównej serii.** W drugiej serii, przy zmiennym czasie trzeciej odpowiedzi i komplecie wyników, lepiej działało uzależnienie zdjęcia od chwili dostawy poprzedniego wyniku. Gdy pierwszy wynik ginął, czekanie na niego traciło sens. Oba mechanizmy pozostają dostępne tylko w eksperymencie offline.

![Porównanie 95. percentyla czasu poza FOLLOW w dwóch seriach symulowanych lotów](jitter.svg)

## 300 lotów z macierzą opóźnień z wersji 1.14

Powtórzyliśmy w zamkniętej pętli [25 statycznych porównań](../v1.14/jitter.csv) z [poprzedniej iteracji](../v1.14/README.md). Po sprzeczności potrzeba dwóch różnych potwierdzeń do wznowienia FOLLOW. Pierwsze dwa wyniki po sporze docierały po 40, 100, 190, 200 lub 280 ms od własnej ekspozycji, trzeci po 100 ms. Po 25 par opóźnień na każde z trzech ziaren daje 75 porównań czterech wariantów.

| Wariant | Średnio poza FOLLOW | Mediana | P95 | Nieużyte pierwsze potwierdzenia | Najdłuższy odstęp zdjęć po sporze |
|---|---:|---:|---:|---:|---:|
| Domyślny (`immediate`) | 412,0 ms | 440 ms | 530 ms | 0/75 | 250 ms |
| Eksperyment 1.14 (`advance`) | 391,6 ms | 350 ms | 600 ms | 21/75 | 400 ms |
| Rozłożenie przesunięcia (`spread`) | **369,2 ms** | 350 ms | **520 ms** | 21/75 | 330 ms |
| Zdjęcie po odbiorze (`receipt`) | 377,6 ms | 370 ms | 580 ms | **0/75** | 330 ms |

- **Wszystkie siedem regresji z próby statycznej powtórzyło się dla każdego z trzech ziaren.** W 12 lotach wariantu 1.14 drugi wynik wyprzedził pierwszy, w 3 dotarły równocześnie, a w 6 drugi zastąpił pierwszy jeszcze w buforze.
- Rozłożenie przesunięcia przyspieszyło powrót o 80 ms w tych 21 lotach względem 1.14. W pozostałych 54 czas był taki sam. Wszystkie 21 przerw pozostało dłuższych niż w trybie domyślnym.
- Oczekiwanie na pierwszy wynik pozwoliło go użyć we wszystkich lotach. W porównaniu z 1.14 przerwa była krótsza w 21 lotach, taka sama w 15 i dłuższa w 39. Największy zysk wyniósł 360 ms, a największa strata 170 ms. Względem trybu domyślnego zniknęło 9 regresji i pojawiło się 9 innych.
- Wariant domyślny wykorzystał później wycofaną detekcję przez jeden krok w każdym locie. Pozostałe warianty uniknęły tego we wszystkich próbach. Po drugim komunikacie we wszystkich wariantach sterownik był już w HOLD. Nie było ponownych przerw po odzyskaniu FOLLOW.
- Średni RMSE odstępu wyniósł kolejno 31,30 / 31,50 / 31,44 / 31,35 cm. Najmniejszy odstęp w serii wyniósł 3,727 m. W pojedynczej parze wariant po odbiorze zmniejszył minimalny odstęp do postaci względem 1.14 nawet o 6,3 cm. Maksymalna zmiana zadanego przyspieszenia XY między krokami w tej serii nie przekroczyła 3,85 m/s².

## Jak powstaje różnica

[Harmonogram](../../drone_lab/confirmation_schedule.py) korzysta z zegara kamery i już dostarczonych komunikatów. Opóźnienia przypisuje [symulator](../../drone_lab/jitter_eval.py) według kolejności wykonania zdjęć. Harmonogram nie zna ich z góry.

1. Pomiar z 10,50 s pozostaje ważny do 11,30 s. Wynik z 10,75 s ginie. Trafienie z 11,00 s przychodzi w 11,24 s, a wymuszona sprzeczna odpowiedź w 11,25 s. W każdym kroku kamera podejmuje decyzję przed odbiorem wiadomości. W chwili sporu pierwsze nowsze zdjęcie z 11,25 s jest już wykonane.
2. Tryb domyślny zachowuje rytm co 250 ms. Trzy warianty eksperymentalne używają [bufora z wersji 1.14](../../drone_lab/retraction.py). Dodatni wynik o wieku co najmniej 200 ms czeka 50 ms, ujemny działa od razu. Limit 800 ms liczymy od ekspozycji.
3. Wariant 1.14 przesuwa drugie zdjęcie z 11,50 na 11,35 s. Trzecie zostaje w 11,75 s. Wariant `spread` robi je w 11,67 s, w połowie czasu do powrotu na pierwotny rytm w 12,00 s. Zamiast luki 400 ms powstają odstępy 320 i 330 ms.
4. Wariant `receipt` czeka na odbiór pierwszej odpowiedzi i uwzględnia bufor. Drugie zdjęcie wypada najwcześniej 100 ms po pierwszym i najpóźniej 330 ms po nim, również przy braku wyniku. Przy przyspieszeniu zdjęcia rozkłada przesunięcie tak jak `spread`. Przy opóźnieniu zachowuje trzeci termin 11,75 s.

Przy parze **190 i 40 ms** w 1.14 drugi wynik dociera w 11,39 s, przed pierwszym z 11,44 s. Sterownik pomija starszy pomiar i wraca do FOLLOW w 11,85 s. Wariant `spread` wraca w 11,77 s. Wariant `receipt` wykonuje drugie zdjęcie w 11,45 s i otrzymuje wynik w 11,49 s. Przerwy trwają odpowiednio 600, 520 i 240 ms.

## Zmienny czas trzeciego wyniku i utrata wiadomości

Rozszerzyliśmy test po pierwszym porównaniu. Na stałej pozie 2,6 m sprawdziliśmy 205 zestawów po cztery warianty, czyli 820 prób. Pierwsze 25 zestawów powtarza macierz z lotów. W kolejnych czas dostawy pierwszej i drugiej odpowiedzi wynosił 50, 90, 140, 210 albo 260 ms. Dla trzeciej użyliśmy 40, 100, 190, 200 i 280 ms. Osobne zestawy obejmowały utratę pierwszego wyniku, trzeciego albo obu. Kamera nadal wykonywała zdjęcia.

W 160 kolejnych lotach z ziarnem 1886 odtworzyliśmy 40 z tych nowych zestawów. Dla kompletu wyników wybraliśmy 25 trójek według kwadratu łacińskiego. Dla każdej pary pozycji wszystkie kombinacje opóźnień występują raz. Braki reprezentuje po pięć zestawów na rodzaj utraty.

| P95 poza FOLLOW | Domyślny | 1.14 | Rozłożenie | Po odbiorze |
|---|---:|---:|---:|---:|
| 125 nowych trójek na stałej pozie, komplet wyników | 510 ms | 830 ms | 750 ms | 570 ms |
| 25 trójek w locie, komplet wyników | 510 ms | 830 ms | 750 ms | 570 ms |
| 25 par na stałej pozie, brak pierwszego | 780 ms | 830 ms | 750 ms | 850 ms |
| 25 par na stałej pozie, brak trzeciego | 510 ms | 850 ms | 850 ms | 570 ms |

Przy komplecie wyników i opóźnieniach **210 / 90 / 280 ms** sterownik 1.14 wrócił do FOLLOW po 830 ms. Wariant po odbiorze potrzebował 350 ms. Średnia dla 25 trójek w locie spadła z 400,4 do 354 ms. Najniższy P95 nadal uzyskał wariant domyślny kosztem użycia później wycofanej detekcji.

W pięciu dodatkowych grupach z utratą pierwszego wyniku średnia przerwa wyniosła 602 ms po rozłożeniu przesunięcia i 682 ms przy czekaniu na odbiór. Gdy ginął wyłącznie trzeci wynik, średnie wyniosły 270 i 354 ms. Przy braku obu wyników każdy wariant potrzebował 850 ms. Przerwa mogła przekroczyć 800 ms, ponieważ w tym czasie sterownik czekał poza FOLLOW. Pięć przypadków na rodzaj utraty to mała próba. Przy utracie trzeciego wyniku wybraliśmy równe opóźnienia pierwszego i drugiego, dlatego ta grupa nie pokazuje skrajnych wartości z pełnej macierzy.

W 460 lotach zweryfikowaliśmy 598 000 kroków. W każdym locie czas poza FOLLOW był zgodny z odpowiadającą mu próbą statyczną. Najmniejszy odstęp wyniósł 3,633 m. Nie wykryliśmy odstępu poniżej 3 m, wyjścia poza zakres wysokości 1,8–3,4 m od 5 s, naruszenia blokady wysokości ani użycia przeterminowanego pomiaru w FOLLOW.

## Warunki i weryfikacja

[Uruchomienie w Compose](../experiments.md#zmienny-czas-dostawy-potwierdzeń) · [loty](flights.csv) · [grupy porównawcze](pairs.csv) · [statystyki](summary.json) · [próba statyczna](sensitivity.csv) · [dodatkowe loty](transfer.csv) · [testy](../../tests/test_jitter.py)

- Model CF2X leci przez 13 s przy 100 Hz. Używamy PID, `ekf_guard`, detektora kamizelki na renderowanym obrazie i scenariusza `combined` z podmuchami, szumem, przerwą GPS i zanikiem obrazu 8–10 s. Ziarna 1849, 1855 i 1870 różnicują oświetlenie, wiatr i szum. W każdej grupie cztery warianty mają identyczne warunki zewnętrzne.
- Czas poza FOLLOW liczymy od 11,24 s do końca lotu. Powrót oznacza początek 20 kolejnych kroków w FOLLOW. P95 to obserwacja o pozycji 0,95 × liczebność zaokrąglonej w górę w rosnącym szeregu. Odstęp zdjęć mierzymy od 11,25 do 12,00 s. Wynik uznajemy za użyty, jeśli sterownik widzi postać na podstawie tej ekspozycji w co najmniej jednym kroku.
- [Kontrola tabel](check.py) wyznacza termin przyjęcia każdej detekcji niezależnie od kolejki symulatora. W tym teście nowszy wynik dostarczony do chwili zwolnienia poprzedniego włącznie zastępuje poprzedni. Porównujemy czasy z [próbą statyczną](sensitivity.py) i z [lotami dodatkowymi](transfer.py). Zmiana warunków detekcji lub blokady wysokości może naruszyć tę zgodność.
- Wniosków nie należy przenosić na sprzęt. Mierzymy czas symulacji i ręcznie zadane usterki przy jednej syntetycznej postaci. Powtórzenia opóźnień dla różnych ziaren są zależne. Serie różnią się zarówno zakresem opóźnień, jak i warunkami lotu. Różnica między seriami nie izoluje wpływu samej trzeciej wiadomości.

Sprawdziliśmy cztery konfiguracje Compose. Lokalna seria korzystała z Pythona 3.12.14. Po zbudowaniu pakietu w kontenerze ROS 2 Lyrical z Pythonem 3.14.4 bez sieci przeszło 200 testów. Powtórzyliśmy 100 lotów dla ziarna 1849. Wszystkie czasy, pola dyskretne i różnice czasów były identyczne. Różnice odstępu i RMSE były poniżej 0,000001 m, a zmiany zadanego przyspieszenia poniżej 0,000001 m/s². W kontenerze zgadzały się również wszystkie 820 prób statycznych oraz czasy z czterech lotów dodatkowych z utratą pierwszej odpowiedzi. Pozostałych lotów nie powtarzaliśmy w kontenerze. Po wydzieleniu wspólnej funkcji liczenia metryk ponownie przeliczyliśmy zapisy 432 lotów z wersji 1.14 i otrzymaliśmy identyczne cztery pliki wynikowe.

## Dziennik badań z 26.12.2026

Przejrzeliśmy wykaz robotyki arXiv z 25 grudnia oraz wcześniejsze prace o niepewności. Daty poniżej to pierwsze zgłoszenia. Sprawdziliśmy autorów, tytuły, wersje i abstrakty na stronach preprintów. Wnioski o liczbie klatek i przerwach dotyczą wyłącznie naszej symulacji. Nie trenowaliśmy sieci ani nie odtwarzaliśmy wyników autorów.

| Źródło pierwotne | Wniosek do eksperymentu |
|---|---|
| [Guo i in., Physics-informed Anomaly Detection for Unmanned Aerial Vehicles, 24.12.2026](https://arxiv.org/abs/2612.40285v1) | Autorzy łączą wiedzę o dynamice lotu z uczonym wykrywaniem anomalii. U nas kryteria odległości i wysokości sprawdzamy bezpośrednio na trajektorii, niezależnie od poprawności detekcji. |
| [Pang i Zhou, HyViGS-SLAM, 24.12.2026](https://arxiv.org/abs/2612.41122v1) | W systemie asynchronicznym szybka estymacja pozy i obliczenia modelu geometrycznego działają w osobnych rytmach. Zachowujemy stały zegar sterowania i zmieniamy wyłącznie czasy zdjęć i odpowiedzi. |
| [He i Li, SplatWorlds, 24.12.2026](https://arxiv.org/abs/2612.40948v1) | Autorzy rozdzielają warunki wizualne i dynamikę interakcji w symulacji. U nas porównanie przy stałej pozie izoluje transport, a powtórka w MuJoCo ujawnia wpływ decyzji na odstęp. |
| [Li i in., Motion World Models for Robot Control, 24.12.2026](https://arxiv.org/abs/2612.41448v1) | Model przewiduje obraz, ruch i głębię. Przy przyszłych próbach predykcji ruchu trzeba nadal rozróżniać prognozę i dwa niezależne zdjęcia potrzebne do wznowienia FOLLOW. |
| [Chen i in., CPS-Aware Robustness Evaluation of Camera Perception, 23.12.2026](https://arxiv.org/abs/2612.39590v1) | Znaczenie błędu percepcji zależy od warunków i jego skutków dla sterowania. Wyniki dla zmiany kolejności, braku pierwszej i braku trzeciej odpowiedzi podajemy oddzielnie. |
| [Yan, A Hidden Path, 23.12.2026](https://arxiv.org/abs/2612.40082v1) | W MPPI przeniesienie planu do kolejnego kroku tworzy dodatkowe sprzężenie zwrotne. W naszej pętli wpływ harmonogramu na stabilizację mierzymy przy stałym PID i identycznych zakłóceniach w grupie. |
| [Tan i in., SwiftRTC, 23.12.2026](https://arxiv.org/abs/2612.39884v1) | Równoległe obliczanie kolejnego kroku wideo i działania skraca czas wnioskowania w badanych modelach. W naszym teście wynik kolejnego zdjęcia może wyprzedzić poprzedni, dlatego liczymy także faktycznie użyte pomiary. |
| [Xiao i in., Rotation-Aware UAV Thermal Geo-localization, 15.12.2026](https://arxiv.org/abs/2612.23820v1) | Autorzy oceniają niepewność dopasowania i zgodność z predykcją filtra Kalmana. Nasz detektor nie przekazuje takiej miary. Odebranie wyniku nie wystarcza do przyjęcia go przez sterownik. |
| [Lin i in., Uncertainty-Guided Path Planning for Robust Underwater Localization, 11.12.2026](https://arxiv.org/abs/2612.18633v1) | Planowanie łączy postęp z jakością lokalizacji. W naszym prostszym zadaniu planujemy wyłącznie chwile obserwacji. Osobno oceniamy czas przerwy oraz odległość od postaci. |
| [Yang i in., Uncertainty Is Not Always the Value of Computation, 06.12.2026](https://arxiv.org/abs/2612.09562v1) | Przy ograniczonym budżecie zysk z kolejnej obserwacji zależy od jej jakości. Dlatego zmieniamy również czas i dostępność trzeciego wyniku, utrzymując stałą liczbę zdjęć. |

## Następny eksperyment

Opóźnionego pierwszego wyniku i jego utraty nie da się rozróżnić na podstawie samego braku komunikatu. Porównamy maksymalne oczekiwanie 250, 290 i 330 ms z wariantem korzystającym z historii czasu dostaw. Na oddzielnych ziarnach sprawdzimy również serie utraconych odpowiedzi. Kryteria to P95, średni czas poza FOLLOW, liczba kroków z wycofaną detekcją oraz minimalny odstęp przy 44 zdjęciach i niezmienionej granicy ważności 800 ms.
