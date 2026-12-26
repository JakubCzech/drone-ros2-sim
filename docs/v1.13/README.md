# Dwie odpowiedzi dla jednej klatki

26 grudnia 2026 UTC · ROS 2 Lyrical LTS · MuJoCo 3.8.1 · 270 lotów CF2X · syntetyczna postać

**W wersji 1.12 odwrócenie kolejności sprzecznych odpowiedzi zmieniało zachowanie sterownika w 27 z 27 par. W wersji 1.13 obie kolejności dały identyczny przebieg we wszystkich 27 parach.** Sterownik odrzuca sporny pomiar. Średni czas poza FOLLOW wzrósł ze 160 do 303 ms w próbach z konfliktem. Limit 800 ms, blokada wysokości, nastawy PID i domyślny rytm zdjęć pozostały bez zmian.

![Wpływ kolejności sprzecznych wyników na czas poza FOLLOW przy trzech terminach dostawy](delivery.svg)

## Co się dzieje przy granicy 800 ms

Dron odebrał ostatni potwierdzony pomiar z 10,50 s. Zdjęcie z 11,00 s przetwarzamy przed krokiem sterowania w 11,29, 11,30 lub 11,31 s. Wiek tego zdjęcia wynosi 290–310 ms. Granica 800 ms dotyczy **poprzedniej** ekspozycji.

| Odbiór względem granicy | Jeden poprawny wynik, obie wersje | Sprzeczne wyniki, ostatni dodatni w 1.12 | Sprzeczne wyniki, ostatni ujemny w 1.12 | Sprzeczne wyniki, obie kolejności w 1.13 |
|---|---:|---:|---:|---:|
| −10 ms | 0 ms | 0 ms | 310 ms | 310 ms |
| 0 ms | 0 ms | 0 ms | 300 ms | 300 ms |
| +10 ms | 50 ms | 50 ms | 300 ms | 300 ms |

Podajemy średni czas poza FOLLOW od 11,29 s do końca lotu. Każda kolejność i chwila odbioru obejmują dziewięć ziaren. Jeśli pojedynczy wynik dociera po granicy, sterownik zdążył już przejść do HOLD. Wynik rozpoczyna ACQUIRE, a następny kończy przerwę w 11,35 s. Przy konflikcie potwierdzenie wymaga dwóch kolejnych zdjęć. FOLLOW wraca w 11,60 s. Duplikat i dostarczenie starszej wiadomości po nowszej dały taki sam przebieg jak pojedynczy wynik w każdej z 27 prób dla każdego wariantu i obu wersji.

**Koszt odrzucenia pomiaru.** W 54 lotach z konfliktem liczba przerw w badanym oknie wzrosła z 36 do 54. Mediana powrotu po przerwie pozostała równa 300 ms. We wszystkich 270 lotach minimalny odstęp wyniósł 3,363 m. Nie odnotowaliśmy naruszeń kontrolowanych granic. Przy dodatnim wyniku na końcu pary minimalny odstęp zmalał w 5 z 27 porównań, najwięcej o 6,35 cm w próbie 1821 przy −10 ms.

W próbie 1818 przy −10 ms największa zmiana zadanego przyspieszenia poziomego między kolejnymi krokami wzrosła z 0,75 do 3,45 m/s². Maksimum we wszystkich lotach z konfliktem wyniosło 3,67 m/s² w obu wersjach. Jest to zmiana żądania regulatora w kroku 10 ms. Nie mierzyliśmy bezpośrednio przyspieszenia kadłuba w tej próbie.

[Loty](flights.csv) · [Porównania kolejności](orders.csv) · [Grupy](groups.csv) · [Podsumowanie](summary.json)

## Obsługa wyników i kolejka ROS 2

[Odbiornik](../../drone_lab/control.py) zakłada jedną kamerę i jeden końcowy wynik dla danego czasu ekspozycji. Identyczna wiadomość nie zmienia stanu. Starszy lub nieprawidłowy znacznik czasu jest ignorowany. Jeśli dwa wyniki o tym samym znaczniku różnią się widocznością lub kątem, sterownik wycofuje obserwację. Kolejne kopie tej samej klatki nie mogą jej przywrócić. W przypadku wielu detektorów publikujących niezależne hipotezy potrzebna byłaby osobna reguła łączenia ich wyników.

W [węźle Flight](../../drone_lab/flight.py) zwiększyliśmy głębokość kolejki odbiorczej `/vision/target` z 1 do 2. W [teście transportu](queue_probe.py) węzeł Tracker publikował po dwie sprzeczne wiadomości z tym samym czasem, naprzemiennie w obu kolejnościach. Przed obsługą przez executor czekaliśmy na potwierdzenie odbioru obu wiadomości. Dwa dodatkowe odbiorniki miały kolejki o głębokości 1 i 2. Wszystkie tematy zostały odizolowane.

| Reguła odbioru | Głębokość kolejki | Odebrane obie wiadomości | Pary zakończone dodatnim wynikiem |
|---|---:|---:|---:|
| 1.12, ostatnia odpowiedź rozstrzyga | 1 | 0/60 | 30/60 |
| 1.12, ostatnia odpowiedź rozstrzyga | 2 | 60/60 | 30/60 |
| 1.13, odrzucenie konfliktu | 1 | 0/60 | 30/60 |
| 1.13, odrzucenie konfliktu | 2 | 60/60 | 0/60 |

[Zapis próby](queue.json) zawiera odbiorniki porównawcze (`one`, `two`) i faktyczny węzeł lotu (`flight`). Użyliśmy kodu [1.12.0](https://github.com/JakubCzech/drone-ros2-sim/commit/959f202aed0330377ed614ab20ed6197a6fd6280) oraz 1.13 z Fast DDS w odizolowanym kontenerze. Powtórzenie z ustawieniem `FASTDDS_BUILTIN_TRANSPORTS=UDPv4` z Compose dało te same liczby. To próba odbioru wiadomości, odrębna od lotów.

**Granice wyniku.** Kolejka o głębokości 2 nie gwarantuje odebrania dowolnie długiej serii. Gdy krok sterowania wypada między sprzecznymi odpowiedziami, pierwsza może już wpłynąć na lot. Sprzeczność odebrana później zatrzyma użycie bieżącego pomiaru przy następnym kroku. Nie da się cofnąć wysłanego polecenia. W tej serii używaliśmy stałej częstotliwości zdjęć. Eksperymentalne harmonogramy `feedback` i `resume` nadal mogą reagować na pierwszy odebrany wynik.

## Jak odtworzyć porównanie

[Instrukcja Compose](../experiments.md#kolejność-wyników-kamery) · [Program](../../drone_lab/delivery_eval.py) · [Testy](../../tests/test_delivery.py)

- Każdy z dziewięciu nowych zestawów warunków (ziarna od 1800 do 1824 co 3) obejmuje trzy terminy, pięć scenariuszy i dwóch odbiorców. Powtórzenia współdzielą warunki. Liczby par opisują ten test i nie szacują częstości konfliktów w praktyce.
- Lot trwa 13 s przy 100 Hz. Używamy PID, `ekf_guard` i scenariusza `combined` z podmuchami, utratą GPS i zakłóceniami czujników. Kamera działa przy 4 Hz z przerwą od 8 do 10 s. Wykonuje 44 zdjęcia. Detektor rozpoznaje barwę kamizelki syntetycznej postaci. Nie używaliśmy rzeczywistych nagrań.
- Zwykłe opóźnienie wynosi 100 ms. Pomijamy wynik z 10,75 s, a w wariancie `reordered` dostarczamy go 10 ms po nowszym. W `duplicate` po 10 ms ponawiamy dodatni wynik z 11,00 s. W `hit_last` i `miss_last` łączymy rzeczywistą dodatnią detekcję z wymuszonym brakiem detekcji dla tej samej klatki. To celowo wstrzyknięta niespójność. Oba komunikaty docierają w jednym kroku.
- Bazowy odbiornik `last` odtwarza metodę `Pilot.observe` z 1.12. Wariant `guard` używa aktualnego sterownika. Porównujemy w każdym kroku tryb, czas przyjętej ekspozycji, widoczność, pozycję XYZ i żądane przyspieszenie XY. Oprócz zgodności kolejności kontrolujemy obecność awarii, czasy dostaw, harmonogram zdjęć i wiek pomiarów.
- Powrót mierzymy od pierwszego wyjścia z FOLLOW w badanym oknie do początku 20 kolejnych kroków w FOLLOW. RMSE liczymy od 5 s. Odstęp poziomy ma wynosić co najmniej 3 m przez cały lot, wysokość po 5 s ma pozostawać między 1,8 a 3,4 m, a blokada wysokości ma wykluczać FOLLOW.

Sprawdziliśmy cztery konfiguracje Compose. W kontenerze ROS 2 Lyrical przeszły 172 testy. Po zmianie długości kolejki ponownie zbudowaliśmy pakiet i powtórzyliśmy 32 testy dotyczące odbioru, integracji ROS i ważności pomiarów. Wszystkie przeszły. Pełna kampania używała Pythona 3.12.14. W kontenerze z Pythonem 3.14.4 dla ziarna 1800 powtórzyliśmy 30 lotów. Czasy reakcji i porównania kolejności były identyczne. Różnice minimalnego odstępu i obu RMSE były poniżej 0,001 mm. Ta próba nie obejmuje pozostałych ośmiu ziaren.

## Dziennik badań z 26.12.2026

Sprawdziliśmy tytuły, autorów, daty zgłoszeń i abstrakty ośmiu preprintów w arXiv. Podajemy daty pierwszego zgłoszenia i wersje użyte do przeglądu. Wnioski liczbowe wyżej dotyczą naszego symulatora. W tej iteracji nie trenowaliśmy modelu AI.

| Praca | Znaczenie dla eksperymentu |
|---|---|
| [Pareek i in., Surviving the Delay Cliff in Continuous Control RL, 16.12.2026, wersja 2 z 21.12.2026](https://arxiv.org/abs/2612.25689v2) | Autorzy porównują sterowanie przy wielokrokowych opóźnieniach w MuJoCo. U nas zmiana o jeden krok przy terminie ważności pomiaru wystarcza do wywołania przerwy. |
| [Dong i in., QIRTrack, 23.12.2026](https://arxiv.org/abs/2612.38290v1) | Praca rozdziela jakość lokalizacji i dowody dotyczące tożsamości obiektu. Nasz prostszy test bada sprzeczność dwóch informacji o widoczności oraz konsekwencje odrzucenia klatki. |
| [He i Liu, Unified Hypothesis-Driven Multi-Object Tracking, 08.12.2026](https://arxiv.org/abs/2612.12224v1) | Przy asynchronicznych radarach autorzy łączą detekcje według czasu pomiaru. Tutaj grupujemy komunikaty według ekspozycji i osobno sprawdzamy kolejność dostaw. |
| [Ali i in., Concurrent Learning for Allocation Map Identification in Geometric Adaptive Control of Multirotors, 19.12.2026](https://arxiv.org/abs/2612.32302v1) | Autorzy badają adaptacyjną identyfikację wpływu wirników na ruch wielowirnikowca. W naszych parach zachowujemy stały model napędu i regulator, aby wyodrębnić zmianę w odbiorniku. |
| [Theiler i Kantaros, Pick Two, 21.12.2026](https://arxiv.org/abs/2612.35355v1) | Analiza uczonych funkcji bezpieczeństwa pokazuje koszty dopuszczania niebezpiecznych stanów i ograniczania sterowania. Osobno mierzymy użycie spornej obserwacji i utracony czas śledzenia. |
| [Karakai i Lindemann, Spatiotemporally Robust Motion Planning for STL Tasks, 01.12.2026](https://arxiv.org/abs/2612.02197v1) | Planowanie z marginesem czasowym i przestrzennym uzasadnia wspólne badanie progu czasu i minimalnego odstępu. Nie wyznaczamy formalnej gwarancji odporności. |
| [Li i in., FoundationCov, 29.11.2026](https://arxiv.org/abs/2611.39478v1) | Praca przewiduje niepewność głębi, pozy i parametrów kamery. Obecny interfejs przekazuje dwa kąty i widoczność. Bez informacji o jakości nie rozstrzygamy, który ze sprzecznych wyników jest bardziej wiarygodny. |
| [Kim i in., Image Robustness Does Not Imply Video Robustness, 01.12.2026](https://arxiv.org/abs/2612.02350v1) | Autorzy pokazują, że testy pojedynczych obrazów słabo przewidują skutki utraty pakietów w wideo. Dlatego badamy przebieg całego lotu oraz faktyczną kolejkę ROS. |

## Następny eksperyment

Rozdzielimy sprzeczne odpowiedzi o 0, 1, 2 lub 5 kroków i wprowadzimy odczyt odometrii pomiędzy nimi. Zmierzymy liczbę kroków sterowania opartych na później wycofanej obserwacji, czas reakcji na sprzeczność, maksymalną zmianę przyspieszenia i przerwę w FOLLOW. Porównamy obecną reakcję z krótkim odroczeniem przyjęcia wyniku przy zachowaniu granicy 800 ms.
