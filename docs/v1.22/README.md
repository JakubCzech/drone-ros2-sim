# Czy 8 ms nadal usuwa zbędne zdjęcie

30 grudnia 2026 UTC · ROS 2 Lyrical LTS · Fast DDS · CF2X · syntetyczna postać

**W jednym uruchomieniu tylko 8 ms nie dało dodatkowego przesunięcia `drain`.** Przy trzech odbiorcach budżety 6, 7 i 8 ms wszystkie osiągnęły P95 wieku 50 ms dla odczytu grupowego. Przy 6 ms `drain` dwa razy przyspieszył zdjęcie po lokalnym powrocie do FOLLOW, przy 7 ms raz, a przy 8 ms ani razu. Domyślne węzły ROS pozostały bez zmian.

![P95 wieku i dodatkowe przesunięcia przy 6, 7 i 8 ms](confirm.svg)

## 270 odtworzeń

Użyliśmy tych samych 90 sekwencji co w [1.21](../v1.21/README.md). Tym razem działał wyłącznie układ `trio`: `latest`, `single` i `drain` w jednym oknie. Kolejność budżetów zmieniała się między sekwencjami. Znacznik HOLD pozostaje diagnostyką.

| Budżet | Odbiornik | Wiek średni | P95 wieku | Pominięte kroki | Brak śladu HOLD | Dodatkowe przesunięcia |
|---|---|---:|---:|---:|---:|---:|
| 6 ms | `latest` | 76,7 ms | 250 ms | 5 | 21 | 9 |
| 6 ms | `single` | 139,7 ms | 350 ms | 18 | 3 | 24 |
| 6 ms | `drain` | 53,3 ms | 50 ms | 45 | 4 | 2 |
| 6 ms | `history` | 53,3 ms | 50 ms | 45 | 1 | 2 |
| 7 ms | `latest` | 88,1 ms | 250 ms | 39 | 21 | 10 |
| 7 ms | `single` | 144,1 ms | 350 ms | 1 | 4 | 24 |
| 7 ms | `drain` | 50,3 ms | 50 ms | 7 | 4 | 1 |
| 7 ms | `history` | 50,3 ms | 50 ms | 7 | 1 | 1 |
| 8 ms | `latest` | 83,3 ms | 250 ms | 34 | 21 | 9 |
| 8 ms | `single` | 143,0 ms | 350 ms | 46 | 4 | 24 |
| 8 ms | `drain` | 44,4 ms | 50 ms | 3 | 3 | 0 |
| 8 ms | `history` | 44,4 ms | 50 ms | 3 | 0 | 0 |

Żaden wariant nie pominął potrzebnego przesunięcia. Dla `drain` P95 50 ms pojawił się już przy 6 ms, tak jak w 1.21. Różnica dotyczy pojedynczych sekwencji, których percentyl nie pokazuje.

Przy 6 ms jedna długa pauza zostawiła wiek 650 ms i jeden odczyt, a druga 150 ms przy czterech odczytach. Przy 7 ms jedna długa pauza skończyła się wiekiem 650 ms; odbiornik nie zdążył rozpocząć obsługi przed decyzją. Przy 8 ms jedna długa pauza miała wiek 150 ms przy czterech odczytach. Lokalny tryb był wtedy ACQUIRE, więc przesunięcie było potrzebne. Znacznik HOLD przy 8 ms odzyskał wszystkie trzy ślady, których sam odczyt HOLD nie zachował.

Wynik 8 ms zgadza się z [1.20](../v1.20/README.md), gdzie w osobnym uruchomieniu też nie było dodatkowego przesunięcia. Ta seria porównuje budżety tylko wewnątrz jednego przebiegu.

## Jak działa próba

Metoda jest taka jak w 1.20 i 1.21. Nadawca i trzej odbiorcy działają w ROS 2 na jednym hoście. Kamera wymaga FOLLOW z chwili konfliktu lub później, w wieku do 200 ms. Lotów nie powtarzaliśmy.

[Odtworzenie](pace.py) · [kontrola](check.py) · [testy kolejności](check_dispatch.py) · [decyzje](dds.csv) · [kroki](ticks.csv)

## Kontrola i granice

Sprawdziliśmy 2349 publikacji, 5604 terminowe odczyty i 34 560 kroków. Decyzje zgadzały się z modelem czasu źródłowego. To jedna seria na jednym hoście. Zero dodatkowych przesunięć przy 8 ms nie jest gwarancją, że kolejne uruchomienie da ten sam wynik. Domyślny sterownik pozostaje bez zmian.

## Dziennik badań z 30.12.2026

Daty poniżej dotyczą pierwszego zgłoszenia. Sprawdziliśmy tytuły, autorów i abstrakty. Prace pomogły oddzielić wynik zagregowany od pojedynczej decyzji. Nie trenowaliśmy sieci.

| Źródło pierwotne | Zastosowanie w próbie |
|---|---|
| [Yang, A Theory of Collective Communications, 28.12.2026](https://arxiv.org/abs/2612.45381v1) | Liczy się ukończenie całej grupy transferów. Po pauzie sprawdzamy, czy odbiornik zdążył odczytać zaległe stany przed decyzją. |
| [Wang i in., S2Ctrl, 28.12.2026](https://arxiv.org/abs/2612.45130v1) | Dodatkowy sygnał nie może blokować bieżącej pętli. Odczyt trybu zostaje w oknie kroku i nie wstrzymuje publikacji. |
| [Yang i in., RoboNCAP, 28.12.2026](https://arxiv.org/abs/2612.44596v1) | Ukończenie zadania może ukryć pojedyncze ryzyko. Obok P95 liczymy dodatkowe przesunięcia i długie pauzy. |
| [Chen i in., Multi-UAV Control Platform, 6.12.2026](https://arxiv.org/abs/2612.09370v1) | Ważność sprawdza się ponownie w chwili użycia. Kamera korzysta wyłącznie ze stanu przyjętego przed swoim terminem. |

## Następny eksperyment

Powtórzymy budżet 8 ms przy trzech odbiorcach w trzech niezależnych uruchomieniach. Sprawdzimy, czy zero dodatkowych przesunięć utrzymuje się poza jedną serią. Zachowamy 90 sekwencji i tę samą regułę decyzji.
