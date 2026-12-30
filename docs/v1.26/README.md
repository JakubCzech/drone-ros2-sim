# Powtórzenie par 8 i 9 ms po przerwie

30 grudnia 2026 UTC · ROS 2 Lyrical LTS · Fast DDS · CF2X · syntetyczna postać

**Po przerwie 9 ms nie zmniejszyło liczby zbędnych zdjęć `drain`.** W trzech parach 8 ms i 9 ms dały po 12 dodatkowych przesunięć `drain`. P95 wieku 50 ms utrzymał się tylko w pierwszej parze. W drugiej i trzeciej obciążenie hosta wzrosło, a P95 `drain` wyniósł 150 albo 240 ms. Domyślne węzły ROS pozostały bez zmian.

![P95 i dodatkowe przesunięcia w powtórzonych parach](again.svg)

## Trzy pary po przerwie

Powtórzyliśmy metodę z [1.25](../v1.25/README.md): 90 sekwencji, układ `trio`, budżety 8 i 9 ms w jednym uruchomieniu. Lotów nie powtarzaliśmy.

| Seria | Budżet | P95 `drain` | Średni wiek | Pominięte kroki `drain` | Średnie obciążenie | Dodatkowe przesunięcia `drain` |
|---|---|---:|---:|---:|---:|---:|
| 1 | 8 ms | 50 ms | 45,6 ms | 33 | 1,73 | 0 |
| 1 | 9 ms | 50 ms | 50,0 ms | 10 | 1,74 | 1 |
| 2 | 8 ms | 150 ms | 54,8 ms | 50 | 6,20 | 5 |
| 2 | 9 ms | 150 ms | 58,8 ms | 20 | 6,19 | 6 |
| 3 | 8 ms | 240 ms | 72,8 ms | 109 | 8,74 | 7 |
| 3 | 9 ms | 150 ms | 53,7 ms | 52 | 8,76 | 5 |

Żaden wariant nie pominął potrzebnego przesunięcia. W pierwszej parze, przy obciążeniu około 1,7, 8 ms nie dało dodatkowego przesunięcia, a 9 ms dało jedno: ziarno 1975, `quick`, długa pauza, wiek 640 ms i pominięty krok decyzji.

W drugiej i trzeciej parze zbędne zdjęcia wróciły przy obu budżetach. Z 24 dodatkowych przesunięć 4 pominęły krok decyzji. Pozostałe 20 wykonało ten krok na czas, ale stan był nieaktualny albo wskazywał ACQUIRE lub HOLD mimo lokalnego FOLLOW. Większa liczba pominiętych kroków szła razem z wyższym obciążeniem. W trzeciej serii przy 8 ms odbiornik `latest` nie przyjął stanu w jednej sekwencji.

Wynik 1.25, gdzie 9 ms zmniejszyło liczbę dodatkowych przesunięć z 5 do 2, nie powtórzył się w tej serii. Porównanie budżetów zostaje ważne tylko wewnątrz jednego uruchomienia i przy podobnym obciążeniu.

## Jak działa próba

Metoda i zapisy są takie jak w 1.25. [Kontrola](check_all.py) sprawdza każdą parę.

[run1](run1/) · [run2](run2/) · [run3](run3/) · [odtworzenie](pace.py) · [testy](check_dispatch.py)

## Kontrola i granice

W każdej parze sprawdziliśmy 1566 publikacji i 23 040 kroków. Decyzje zgadzały się z modelem czasu źródłowego. Ta seria zbiegła się ze wzrostem obciążenia hosta, więc nie oddziela wpływu budżetu od wpływu obciążenia. Domyślny sterownik pozostaje bez zmian.

## Dziennik badań z 30.12.2026

Korzystamy z preprintów sprawdzonych w [1.22](../v1.22/README.md). Tutaj ważne jest powtórzenie tej samej pary po przerwie. Jedna korzystna seria nie wystarcza, gdy kolejne uruchomienie trafia na inne obciążenie.

## Następny eksperyment

Powtórzymy pary 8 i 9 ms dopiero przy obciążeniu poniżej 2. Sprawdzimy, czy przy spokojniejszym hoście 9 ms znów zmniejsza dodatkowe przesunięcia. Zachowamy 90 sekwencji i tę samą regułę decyzji.
