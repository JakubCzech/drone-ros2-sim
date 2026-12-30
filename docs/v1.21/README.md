# Najkrótszy budżet odczytu grupowego

29 grudnia 2026 UTC · ROS 2 Lyrical LTS · Fast DDS · CF2X · syntetyczna postać

**Jeden odbiornik odzyskał wynik modelu już przy 4 ms.** W 90 sekwencjach P95 wieku `drain` wyniósł 50 ms, a dodatkowych przesunięć tego odbiornika nie było. Przy trzech odbiorcach 6 ms też dało P95 50 ms dla `drain`, ale raz przyspieszyło zdjęcie po długiej pauzie. 4 ms w tym układzie zostawiło P95 150 ms. Domyślne węzły ROS pozostały bez zmian.

![P95 wieku i dodatkowe przesunięcia przy 4, 6 i 7 ms](window.svg)

## 540 odtworzeń

Zachowaliśmy sekwencje, układy `solo` i `trio` oraz regułę decyzji z [1.20](../v1.20/README.md). Budżety 4, 6 i 7 ms uzupełniają wcześniejsze 3 i 8 ms. Kolejność sześciu par układu i budżetu zmieniała się między sekwencjami.

| Układ | Budżet | Odbiornik | Wiek średni | P95 wieku | Pominięte kroki | Brak śladu HOLD | Dodatkowe przesunięcia |
|---|---|---|---:|---:|---:|---:|---:|
| `solo` | 4 ms | `drain` | 43,3 ms | 50 ms | 6 | 3 | 0 |
| `solo` | 4 ms | `history` | 43,3 ms | 50 ms | 6 | 0 | 0 |
| `solo` | 6 ms | `drain` | 44,4 ms | 50 ms | 2 | 3 | 0 |
| `solo` | 6 ms | `history` | 44,4 ms | 50 ms | 2 | 0 | 0 |
| `solo` | 7 ms | `drain` | 43,3 ms | 50 ms | 0 | 3 | 0 |
| `solo` | 7 ms | `history` | 43,3 ms | 50 ms | 0 | 0 | 0 |
| `trio` | 4 ms | `drain` | 52,6 ms | 150 ms | 35 | 3 | 3 |
| `trio` | 4 ms | `history` | 52,6 ms | 150 ms | 35 | 0 | 3 |
| `trio` | 6 ms | `drain` | 51,4 ms | 50 ms | 8 | 4 | 1 |
| `trio` | 6 ms | `history` | 51,4 ms | 50 ms | 8 | 1 | 1 |
| `trio` | 7 ms | `drain` | 50,0 ms | 50 ms | 1 | 4 | 1 |
| `trio` | 7 ms | `history` | 50,0 ms | 50 ms | 1 | 1 | 1 |

Dla `latest` i `single` P95 pozostał odpowiednio 250 i 350 ms przy każdym budżecie `trio`. Żaden wariant nie pominął potrzebnego przesunięcia.

Przy `solo` wszystkie trzy budżety zrównały się z modelem: trzy utracone ślady HOLD bez znacznika i zero dodatkowych przesunięć. Przy 6 ms jedna długa pauza zostawiła wiek 150 ms, ale decyzja pozostała zgodna z lokalnym FOLLOW.

Przy `trio` 6 i 7 ms każde zostawiło jedną długą pauzę z wiekiem 650 ms i jednym odczytem. To wystarczyło do dodatkowego przesunięcia, choć P95 całej dziewięćdziesiątki pozostał 50 ms. W [1.20](../v1.20/README.md) budżet 8 ms w układzie `trio` nie dał takiego przesunięcia. Te serie pochodzą z osobnych uruchomień.

## Jak działa próba

Metoda jest taka jak w 1.20. Nadawca i odbiorcy działają w ROS 2 na jednym hoście. Kamera wymaga FOLLOW z chwili konfliktu lub później, w wieku do 200 ms. Lotów nie powtarzaliśmy.

[Odtworzenie](pace.py) · [kontrola](check.py) · [testy kolejności](check_dispatch.py) · [decyzje](dds.csv) · [kroki](ticks.csv)

## Kontrola i granice

Sprawdziliśmy 4698 publikacji, 7760 terminowych odczytów i 46 080 kroków. Decyzje zgadzały się z modelem czasu źródłowego. To jedna seria na jednym hoście. P95 50 ms nie jest gwarancją braku pojedynczego spóźnienia. Domyślny sterownik pozostaje bez zmian.

## Dziennik badań z 29.12.2026

Korzystamy z preprintów sprawdzonych w [1.19](../v1.19/README.md). Tutaj ważne jest, że percentyl może ukryć jedną nieudaną pauzę. Dlatego obok P95 liczymy dodatkowe przesunięcia i pierwszy krok po długiej pauzie.

## Następny eksperyment

W jednym uruchomieniu porównamy 6, 7 i 8 ms przy trzech odbiorcach. Sprawdzimy, czy 8 ms nadal usuwa dodatkowe przesunięcie po długiej pauzie. Zachowamy 90 sekwencji i tę samą regułę decyzji.
