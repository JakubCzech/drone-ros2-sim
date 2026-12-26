# Powrót do FOLLOW po wycofaniu detekcji

26 grudnia 2026 UTC · ROS 2 Lyrical LTS · MuJoCo 3.8.1 · 432 loty CF2X · syntetyczna postać

**Przy opóźnieniu potwierdzeń równym 100 ms wcześniejsze zdjęcie skróciło przerwę o 150 ms w każdej z 96 par z konfliktem.** Dopiero bufor 50 ms usunął wszystkie kroki z później wycofaną obserwacją. Połączenie obu zmian skróciło średni czas poza FOLLOW o 45,2% względem 1.13. W próbie statycznej przy zmiennych czasach dostawy powrót bywał wolniejszy o 310 ms. Oba mechanizmy pozostają eksperymentalne.

![Czas poza FOLLOW w symulacji lotu i zmiana czasu powrotu dla 25 par opóźnień przy stałej pozycji](retraction.svg)

## Wyniki lotów

Każdy wiersz obejmuje te same 96 scenariuszy z konfliktem. Kroki i loty w drugiej kolumnie liczą użycie detekcji przed jej odwołaniem. We wszystkich tych krokach sterownik przyjął też pomiar do prowadzenia w XY.

| Wariant | Kroki / loty ze sporną detekcją | Średnio poza FOLLOW | Mediana powrotu | Największy skok zadanego przyspieszenia XY | Średni RMSE odstępu |
|---|---:|---:|---:|---:|---:|
| 1.13 | 96 / 36 | 325,0 ms | 310 ms | 3,752 m/s² | 31,17 cm |
| Bufor 50 ms | 0 / 0 | 328,1 ms | 310 ms | 3,761 m/s² | 31,17 cm |
| Wcześniejsze zdjęcie | 96 / 36 | 175,0 ms | 160 ms | 3,530 m/s² | 31,37 cm |
| Obie zmiany | 0 / 0 | 178,1 ms | 160 ms | 3,530 m/s² | 31,38 cm |

- We wszystkich 384 lotach z konfliktem sterownik był w HOLD i odrzucał sporny pomiar już w kroku odbioru drugiego komunikatu. Problem pojawiał się wcześniej, gdy dodatni wynik docierał jako pierwszy. Po obu zmianach przerwa skróciła się o 150 ms w 84 parach, o 140 ms w 6 i o 110 ms w 6.
- **Próba kontrolna bez sprzeczności** obejmuje dodatkowo 12 lotów na wariant. Samo przesunięcie zdjęcia nie uruchomiło się ani razu. Przy odbiorze 10 ms przed wygaśnięciem poprzedniego pomiaru bufor wywołał 50 ms przerwy w 6 z 12 przypadków. W skrajnym przypadku skok polecenia XY wzrósł o 2,112 m/s² względem 1.13.
- **Margines odstępu zmalał w części prób.** Po obu zmianach minimalny odstęp zmniejszył się w 67 z 96 par z konfliktem, maksymalnie o 25,6 cm (ziarno 1849, trafienie w 11,24 s, korekta 50 ms później). Najmniejszy odstęp w całej serii wyniósł 3,550 m. W 432 lotach nie stwierdziliśmy przekroczeń granic odstępu, wysokości, wieku przyjętego pomiaru ani obejścia blokady wysokości.

## Co i jak zmierzyliśmy

W [1.13](../v1.13/README.md) obie wiadomości docierały przed tym samym odczytem odometrii. Teraz pomiędzy komunikatami o widoczności tej samej syntetycznej postaci sterownik wykonuje do pięciu kroków. Porównujemy cztery warianty offline. Domyślny sterownik, kamera i usługi ROS 2 zachowują ustawienia z 1.13.

- Wariant `immediate` to [sterownik 1.13](../../drone_lab/control.py). Odbiera wyniki od razu i unieważnia zdjęcie przy sprzeczności.
- Wariant `wait` przetrzymuje dodatni wynik przez 50 ms, jeśli w pierwszym kroku po odbiorze ma już przynajmniej 200 ms. Korekta ujemna działa od razu. Ten sam komunikat nie uruchamia licznika ponownie. Nowszy pomiar zastępuje oczekujący. Poprzednia obserwacja i nowa zachowują limit 800 ms od własnej ekspozycji.
- Wariant `camera` zmienia tylko harmonogram po sprzeczności. Pierwsze nowsze zdjęcie z 11,25 s może być już w drodze. Drugie wykonujemy po co najmniej 100 ms od pierwszego, najwcześniej w kroku po wykryciu sprzeczności. W tej serii wypada to w 11,35 s zamiast 11,50 s. Wracamy do pierwotnego rytmu w 11,75 s, więc kolejna luka rośnie z 250 do 400 ms.
- Wariant `advance` łączy obie zmiany. [Kod odbiornika i kamery](../../drone_lab/retraction.py) korzysta tylko z dostępnych komunikatów. [Generator scenariuszy](../../drone_lab/retraction_eval.py) wstrzykuje usterki i liczy wyniki osobno.

Każdy lot trwa 13 s przy 100 Hz. Użyliśmy modelu CF2X, regulatora PID ze skalami 0,85 / 0,70 / 1,20, estymatora `ekf_guard` i detektora kamizelki na renderowanych obrazach RGB. Scenariusz `combined` obejmuje podmuchy, szum czujników od 5 do 11 s, brak GPS od 6 do 7,5 s oraz zanik obrazu od 8 do 10 s. Kamera pracuje nominalnie przy 4 Hz. W każdym locie wykonała 44 zdjęcia.

Ostatni zaakceptowany pomiar z 10,50 s traci ważność w 11,30 s. Pomijamy dostawę wyniku z 10,75 s. Rzeczywiste trafienie detektora z 11,00 s odbieramy pojedynczo lub w parze z wymuszonym brakiem detekcji. Pierwszy komunikat dociera 60 lub 10 ms przed wygaśnięciem poprzedniego pomiaru. Drugi dociera po 0, 10, 20 lub 50 ms. Badamy obie kolejności. Każdy krok zaczyna się od decyzji o zdjęciu, potem odbieramy wiadomości, odczytujemy stan i obliczamy sterowanie. Dla pozostałych zdjęć opóźnienie wynosi 100 ms.

Sześć ziaren (1836, 1840, 1849, 1851, 1855, 1862), dwa terminy i dziewięć przypadków dają 108 dopasowanych grup po cztery loty. Ziarna zmieniają oświetlenie, siłę wiatru i szum. Te powtórzenia nie opisują rozkładu awarii w rzeczywistym systemie. Wariant samej kamery dodaliśmy po pierwszych próbach, aby rozdzielić efekty obu zmian.

Czas poza FOLLOW liczymy od 11,24 s do końca lotu. Powrót mierzymy od pierwszego wyjścia do początku 20 kolejnych kroków w FOLLOW. Przy braku przerwy wpisujemy 0. Skok przyspieszenia to największa norma różnicy dwóch kolejnych poleceń XY w badanym oknie. Odstęp mierzymy w poziomie w całym locie, a wysokość i RMSE od 5 s. Próg odstępu to 3 m, dozwolony zakres wysokości to 1,8–3,4 m bez końców przedziału.

## Gdzie korzyść znika

1. **Korekta przychodzi zbyt późno.** [Próba przy stałej pozycji](timing.py) obejmuje czasy dostawy 150–350 ms i odstępy między komunikatami 0–100 ms, co 10 ms. W 231 porównaniach suma kroków widoczności z podważonym pomiarem spada z 1155 do 515, a kroków z tym pomiarem przyjętym do sterowania XY z 880 do 365. Przy opóźnieniu poniżej 200 ms bufor się nie włącza. Przy aktywnym buforze i korekcie po 60 ms pozostaje jeden krok.
2. **Potwierdzenia przychodzą w innej kolejności.** [Druga próba statyczna](jitter.py) ustala dodatni wynik w 11,24 s i ujemny w 11,25 s. Każde z dwóch następnych zdjęć ma opóźnienie 40, 100, 190, 200 albo 280 ms. Obie zmiany razem skracają powrót względem 1.13 w 18 z 25 par, wydłużają w 7. Przy opóźnieniach 190 i 40 ms wynik wcześniejszego drugiego zdjęcia dociera w 11,39 s, przed pierwszym w 11,44 s. Starszy zostaje pominięty. Dopiero następny wynik w 11,85 s pozwala wrócić do FOLLOW. Przerwa rośnie z 290 do 600 ms. Również dwa odbiory w tym samym kroku lub zastąpienie czekającej detekcji mogą pozbawić sterownik pierwszego potwierdzenia.

Obie próby używają stałej pozycji na wysokości 2,6 m i syntetycznych kątów. Nie wliczamy ich do lotów. Czasy oznaczają czas symulacji. Nie mierzyliśmy obciążenia procesora ani opóźnień rzeczywistej sieci DDS.

## Weryfikacja i odtworzenie

[Instrukcja Compose](../experiments.md#wycofanie-pomiaru-po-kroku-sterowania) · [loty](flights.csv) · [porównania](pairs.csv) · [grupy](groups.csv) · [podsumowanie](summary.json) · [czasy korekt](timing.csv) · [zmienne opóźnienia](jitter.csv) · [testy](../../tests/test_retraction.py)

Pełna seria działała lokalnie na Pythonie 3.12.14. Z zapisów 561 600 kroków przeliczyliśmy czasy, kroki użycia pomiaru, błędy lotu, skoki poleceń i granice bezpieczeństwa. Sprawdziliśmy też zgodność trajektorii i poleceń przed dotarciem wyniku przesuniętego zdjęcia w obu parach wariantów kamery.

Sprawdziliśmy cztery konfiguracje Compose. Po zbudowaniu pakietu w odizolowanym kontenerze ROS 2 Lyrical z Pythonem 3.14.4 przeszło 190 testów. Powtórzyliśmy 72 loty dla ziarna 1836 w dwóch seriach (54 i 18 lotów). Wszystkie pola dyskretne zgadzały się z przebiegiem lokalnym. Różnice minimalnego odstępu oraz obu RMSE były poniżej 0,008 mm, a skoku przyspieszenia poniżej 0,00044 m/s². Obie tabele prób statycznych były identyczne. Pozostałych pięciu ziaren nie powtarzaliśmy w kontenerze.

## Dziennik badań z 26.12.2026

Sprawdziliśmy metadane, historię wersji i abstrakty dziewięciu preprintów na stronach autorów w arXiv, w tym dwa z [wykazu robotyki](https://arxiv.org/list/cs.RO/2026-12) ogłoszonego 25 grudnia. Daty w tabeli oznaczają zgłoszenie pierwszej wersji. API wyszukiwania arXiv zwracało błędy limitu zapytań i przekroczenia czasu. Przegląd jest wybiórczy. Wyniki powyżej pochodzą z naszego symulatora. Nie trenowaliśmy nowego modelu AI.

| Źródło pierwotne | Wniosek do projektu |
|---|---|
| [Jiang i Shi, History-Guided Cross-Sensor Attention, 24.12.2026](https://arxiv.org/abs/2612.40398v1) | Estymator korzysta z historii czujników, by wykrywać pozornie poprawne dane po awarii. Sprawdzamy, jak długo sterownik faktycznie korzysta z wyniku wycofanego przez kolejny komunikat. |
| [Y. Zhang i in., EmbodiedPerf, 24.12.2026](https://arxiv.org/abs/2612.40954v1) | Autorzy rozdzielają opóźnienie wnioskowania i wykonanie zadania. W naszym teście natychmiastowe zatrzymanie po sprzeczności może współistnieć z długą przerwą w FOLLOW. |
| [Yang i in., Temporal Prediction and Perception-Guided Compression, 23.12.2026](https://arxiv.org/abs/2612.39400v1) | Praca o LiDAR bada, jak ruch w trakcie przesyłania danych wpływa na detekcję i śledzenie. Porównujemy zmianę chwili pomiaru przy stałej liczbie zdjęć. |
| [Javed i in., Uncertainty Weighted AoA Localization for UAV Swarms, 23.12.2026](https://arxiv.org/abs/2612.38965v1) | Turbulencje mogą różnie obciążać pomiary kierunku. Sam wiek pomiaru nie świadczy o dokładności kąta. Nasz test dotyczy sprzecznych flag widoczności. |
| [Lu i Han, PRIME, 21.12.2026](https://arxiv.org/abs/2612.34875v1) | Sieć przewiduje prędkość na podstawie historii IMU. Ewentualną predykcję ruchu trzeba oceniać oddzielnie, zachowując czas ekspozycji oryginalnego pomiaru. |
| [J. Zhang i in., Embodied Drone Tracking in the Wild, 19.12.2026](https://arxiv.org/abs/2612.31889v1) | EDT-Bench łączy przerwy widoczności ze zmianami perspektywy podczas lotu. Dlatego obok prób statycznych powtarzamy loty w zamkniętej pętli. |
| [Li i in., Posterior-Rooted Scenario Generation for HMDP-MPC, 18.12.2026](https://arxiv.org/abs/2612.31697v1) | Planowanie z alternatywnymi scenariuszami zachowuje informację o niepewności zachowania innych uczestników. U nas obie kolejności komunikatów pozostają osobnymi scenariuszami, bez przypisywania prawdopodobieństw. |
| [Risi i in., Agentic Controller Design, 14.12.2026](https://arxiv.org/abs/2612.22550v1) | Projektowanie regulatora wymaga oceny szybkości i płynności. Raportujemy osobno czas powrotu i skok zadanego przyspieszenia. |
| [Zhao i in., Physics-Informed Learning for Quadrotor Dynamics, 12.12.2026](https://arxiv.org/abs/2612.19549v1) | Przy uczeniu dynamiki błędy mogą narastać wzdłuż trajektorii. Zachowujemy wspólny model napędu i PID oraz liczymy błędy lotu po starcie. |

## Następny eksperyment

W lotach z dynamiką MuJoCo odtworzymy siedem regresji z próby statycznej i przypadki bez regresji przy opóźnieniach 40–280 ms. Sprawdzimy, czy rozłożenie przesunięcia na dwa zdjęcia ograniczy następną lukę do 330 ms bez zwiększenia liczby klatek. Ocenimy 95. percentyl czasu poza FOLLOW, liczbę ponownych przerw i kroki oparte na wycofanym pomiarze. Granica ważności pozostanie równa 800 ms.
