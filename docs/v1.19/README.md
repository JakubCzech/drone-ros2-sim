# Ile czasu potrzebuje odbiornik w kroku sterowania

29 grudnia 2026 UTC · ROS 2 Lyrical LTS · Fast DDS · CF2X · syntetyczna postać

**Przy 8 ms na obsługę kolejki odczyt do czterech wiadomości odzyskał wynik modelu.** W 90 sekwencjach z wersji 1.18 95. percentyl wieku stanu `drain` spadł z 250 do 50 ms względem budżetu 3 ms. Liczba dodatkowych przesunięć `drain` zmalała z 9 do 0. Znacznik HOLD nadal służy wyłącznie diagnostyce. Domyślne węzły i tematy ROS pozostały bez zmian.

![P95 wieku stanu i pominięte kroki przy budżecie 3, 5 i 8 ms](budget.svg)

## 270 odtworzeń tych samych sekwencji

Każdy budżet obsłużył te same 90 strumieni z [1.18](../v1.18/README.md). Kolejność budżetów zmieniała się między sekwencjami, a kolejność trzech odbiorników między odtworzeniami. Wiek mierzymy od chwili utworzenia ostatniego zaakceptowanego stanu do decyzji o czwartym zdjęciu. Pominięty krok oznacza, że odbiornik rozpoczął obsługę po terminie danego kroku 10 ms. P95 to obserwacja na pozycji ⌈0,95 × liczebność⌉.

| Budżet | Odbiornik | Wiek średni | P95 wieku | Pominięte kroki | Spóźnione odczyty | Brak śladu HOLD | Dodatkowe przesunięcia |
|---|---|---:|---:|---:|---:|---:|---:|
| 3 ms | `latest` | 86,7 ms | 250 ms | 76 | 21 | 21 | 9 |
| 3 ms | `single` | 146,8 ms | 350 ms | 210 | 29 | 4 | 25 |
| 3 ms | `drain` | 89,6 ms | 250 ms | 365 | 51 | 5 | 9 |
| 3 ms | `history` | 89,6 ms | 250 ms | 365 | 51 | 3 | 9 |
| 5 ms | `latest` | 108,9 ms | 250 ms | 187 | 17 | 21 | 15 |
| 5 ms | `single` | 145,2 ms | 350 ms | 18 | 9 | 4 | 24 |
| 5 ms | `drain` | 62,2 ms | 150 ms | 54 | 13 | 4 | 4 |
| 5 ms | `history` | 62,2 ms | 150 ms | 54 | 13 | 1 | 4 |
| 8 ms | `latest` | 81,4 ms | 250 ms | 33 | 5 | 21 | 10 |
| 8 ms | `single` | 145,2 ms | 350 ms | 58 | 10 | 3 | 24 |
| 8 ms | `drain` | 44,4 ms | 50 ms | 6 | 4 | 3 | 0 |
| 8 ms | `history` | 44,4 ms | 50 ms | 6 | 4 | 0 | 0 |

Żaden wariant nie pominął potrzebnego przesunięcia. Przy 8 ms odczyt grupowy zrównał się z modelem kolejki z 1.18: P95 50 ms, trzy utracone ślady HOLD bez znacznika i zero dodatkowych przesunięć. Przy 3 ms ten sam odbiornik pominął 365 kroków i dziewięć razy przyspieszył zdjęcie po lokalnym powrocie do FOLLOW.

W lotach 1.18 ruch po decyzji zależy tylko od tego, czy kamera przesunęła zdjęcie. Po przypisaniu decyzji DDS do tych lotów średni czas poza FOLLOW pozostał 500 ms, a P95 700 ms przy każdym budżecie. Najmniejszy odstęp po decyzji wyniósł 3,802 m. Dodatkowe przesunięcie nie wydłużyło przerwy, ale zmieniało późniejszy ruch tak jak w 1.18.

Więcej czasu nie poprawia odbiornika z jednym miejscem. Dla `latest` P95 pozostał 250 ms przy każdym budżecie, a przy 5 ms dodatkowych przesunięć było nawet więcej niż przy 3 ms. Samo wydłużenie okna nie zastępuje odczytu zaległych wiadomości.

## Pierwszy krok po długiej pauzie

Po pauzie od konfliktu do decyzji odbiornik grupowy musi odczytać kilka zaległych stanów w jednym kroku. Przy 8 ms zrobił to we wszystkich 18 takich sekwencjach i za każdym razem przyjął pięć wiadomości, licząc też próbkę sprzed pauzy. Przy 3 ms w trzech sekwencjach przyjął tylko jedną wiadomość, a w jednej nie zdążył rozpocząć obsługi. Wiek 640–650 ms oznaczał wtedy FOLLOW sprzed konfliktu.

W [90 parach](dds.csv) wieku `drain` budżet 8 ms dał świeższy stan w 18 przypadkach, ten sam w 71 i starszy w jednym. Ten jeden przypadek to ziarno 1975, `quick` i profil `open`: wiek wzrósł z 40 do 140 ms, ale ostatni tryb pozostał FOLLOW i decyzja się nie zmieniła.

Czas samej obsługi zwykle mieścił się w budżecie. Dla `drain` P95 czasu od rozpoczęcia do zakończenia kroku wyniósł 2,4 ms przy oknie 3 ms i 3,3 ms przy oknie 8 ms. Krok dłuższy niż 10 ms wystąpił u `drain` 1, 2 i 9 razy przy budżetach 3, 5 i 8 ms. Zmalała natomiast liczba kroków, które `drain` zakończył po terminie: 863, 186 i 33.

## Jak działa próba

Publikujący i trzej odbiorcy działają w dwóch procesach ROS 2 na jednym hoście, bez sieci zewnętrznej. Używamy Fast DDS, UDPv4, domeny lokalnej i subskrypcji `DiagnosticArray` z `KEEP_LAST`. Nadawca wysyła zapisane [strumienie](../v1.18/streams.csv) według zegara monotonicznego i nie czeka na odczyty. Odbiornik zaczyna krok 3, 5 albo 8 ms przed terminem. Nadal obowiązuje limit jednego, jednego albo czterech wywołań oraz jedno ponowienie po pustym `spin_once` przy odczycie grupowym.

Zachowaliśmy poprawkę z 1.18, pojemność kolejek i pole czasu HOLD. Kamera nadal wymaga FOLLOW z chwili konfliktu lub później, w wieku do 200 ms. Loty nie były powtarzane: decyzje odtwarzamy z odebranych wiadomości, a 44 zdjęcia i blokady sterownika pochodzą z zamkniętej pętli 1.18. Ta próba nie mierzy trajektorii przy sprzężeniu przez DDS.

Środowisko różni się od kontenera z 1.18. Tam przy 3 ms P95 wieku po poprawce wyniósł 640 ms. Tutaj przy tym samym budżecie `drain` uzyskał 250 ms. Porównanie budżetów jest miarodajne tylko wewnątrz tej serii.

[Odtworzenie](pace.py) zapisuje decyzje, publikacje, odczyty i czasy każdego kroku. [Kontrola](check.py) przelicza kolejkę i decyzje bez ROS. [Testy obsługi](check_dispatch.py) sprawdzają limit wywołań, termin i naprzemienną kolejność budżetów.

## Kontrola wyników i granice wniosków

Sprawdziliśmy 2349 publikacji, 5419 terminowych odczytów i 34 560 kroków odbiorników. Każda wiadomość w danej subskrypcji wystąpiła najwyżej raz. Decyzje zgadzały się z niezależnym modelem czasu źródłowego. Znacznik HOLD nie zmienił wieku, pominięć ani przesunięć względem `drain`.

To jedna seria na jednym hoście, bez izolacji kontenera z 1.18. Trzy ziarna powtarzają harmonogramy wiadomości. Wyniki nie wyznaczają gwarantowanego czasu rzeczywistego ani prawdopodobieństwa awarii. Domyślny sterownik pozostaje bez zmian.

## Dziennik badań z 29.12.2026

Przejrzeliśmy wykazy arXiv z 26–28 grudnia dla robotyki, sterowania i sieci. Daty dotyczą pierwszego zgłoszenia. Sprawdziliśmy tytuły, autorów, abstrakty i wersje preprintów. Prace pomogły wybrać pomiary. Nie trenowaliśmy sieci ani nie odtwarzaliśmy modeli autorów.

| Źródło pierwotne | Zastosowanie w próbie |
|---|---|
| [Tadrous, Hold-Up and Freshness-for-Access Contracts, 28.12.2026](https://arxiv.org/abs/2612.45242v1) | Świeżość zależy od tego, czy aktualizacja w ogóle została przyjęta. Osobno liczymy wiek stanu i brak śladu HOLD. |
| [Ohri i in., MetaLore-ISAC, 28.12.2026](https://arxiv.org/abs/2612.44924v1) | Świeżość konkuruje z innymi zadaniami o ten sam przedział czasu. Budżet odbiornika mierzymy wewnątrz kroku 10 ms. |
| [Luo i in., CayleyTopo, 28.12.2026](https://arxiv.org/abs/2612.44460v1) | Liczy się ukończenie całej grupy transferów przed wspólnym terminem. Po pauzie sprawdzamy, czy odbiornik zdążył odczytać zaległe stany przed decyzją. |
| [Mansouri i Mähönen, Rare High-Delay Events, 27.12.2026](https://arxiv.org/abs/2612.44005v1) | Rzadkie duże opóźnienia mogą zdominować percentyl. Raportujemy P95 razem z pominiętymi krokami i pojedynczymi wyjątkami. |
| [Gacanin, Connected Physical AI Systems, 27.12.2026](https://arxiv.org/abs/2612.43990v1) | Pętla sterowania nie może czekać na odległy serwer. Próba zostaje przy lokalnym DDS i jawnym terminie kroku. |
| [Feng i in., AerialWAM, 26.12.2026](https://arxiv.org/abs/2612.42894v1) | Decyzja korzysta z ostatniej dostępnej obserwacji. Kamera widzi wyłącznie stan przyjęty przed swoim terminem. |
| [Bae i in., FoveaNav, 26.12.2026](https://arxiv.org/abs/2612.42457v1) | Wybór fragmentu obrazu nie zastępuje aktualnego stanu sterownika. Zachowujemy tę samą regułę potwierdzenia FOLLOW. |

W dokumentacji Lyrical sprawdziliśmy [opis wykonawców](https://docs.ros.org/en/lyrical/ROS-Framework/client-libraries/About-Executors/About-Executors.html). Domyślny wykonawca `rclpy` nadal wymaga pomiaru faktycznie wywołanych funkcji odbioru.

## Następny eksperyment

Porównamy jeden odbiornik grupowy z trzema odbiornikami w tym samym kroku przy 3 i 8 ms. Sprawdzimy, czy pominięcia przy 3 ms wynikają z samego okna, czy z kolejnej obsługi kilku subskrypcji. Zachowamy te same 90 sekwencji i regułę decyzji kamery.
