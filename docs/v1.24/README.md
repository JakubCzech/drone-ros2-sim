# Obciążenie hosta i zbędne zdjęcie przy 8 ms

30 grudnia 2026 UTC · ROS 2 Lyrical LTS · Fast DDS · CF2X · syntetyczna postać

**Dodatkowe przesunięcia skupiły się w seriach z większą liczbą pominiętych kroków, a nie przy wyższym średnim obciążeniu.** W sześciu powtórzeniach budżetu 8 ms P95 wieku `drain` pozostał 50 ms. Cztery serie nie dały zbędnego zdjęcia `drain`. Dwie pozostałe dały łącznie trzy, przy 50 i 33 pominiętych krokach `drain`. Domyślne węzły ROS pozostały bez zmian.

![Dodatkowe przesunięcia i pominięte kroki w sześciu seriach](load.svg)

## Sześć niezależnych serii

Każde uruchomienie odtworzyło te same 90 sekwencji co w [1.23](../v1.23/README.md). Przed każdą sekwencją i po niej zapisywaliśmy 1-minutowe obciążenie hosta. Osobno liczyliśmy opóźnienie publikacji względem planu 10 ms. Przy parzystej liczbie sekwencji mediana P95 publikacji bierze wyższą z dwóch środkowych wartości. Lotów nie powtarzaliśmy.

| Seria | P95 `drain` | Średni wiek | Pominięte kroki `drain` | Średnie obciążenie | Górna mediana P95 publikacji | Dodatkowe przesunięcia `drain` |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 50 ms | 43,3 ms | 13 | 5,71 | 1,2 ms | 0 |
| 2 | 50 ms | 43,3 ms | 6 | 4,62 | 0,8 ms | 0 |
| 3 | 50 ms | 43,3 ms | 3 | 4,34 | 0,4 ms | 0 |
| 4 | 50 ms | 44,4 ms | 16 | 3,64 | 0,8 ms | 0 |
| 5 | 50 ms | 48,9 ms | 50 | 3,89 | 1,9 ms | 2 |
| 6 | 50 ms | 53,3 ms | 33 | 3,81 | 2,3 ms | 1 |

Żadna seria nie pominęła potrzebnego przesunięcia. W serii 6 `drain` stracił ślad HOLD w 4 z 90 sekwencji, a `history` w jednej: ziarno 1997, `last_two_lost`, długa pauza, wiek 650 ms. W pozostałych seriach `history` zachował ślad.

Średnie obciążenie było wyższe w seriach 1–3, które nie dały dodatkowego przesunięcia. Na tym hoście sama wartość `loadavg` nie wskazuje serii ze zbędnym zdjęciem.

Na poziomie pojedynczej sekwencji pominięte kroki też nie wystarczają. Dwa z trzech dodatkowych przesunięć miały zero pominiętych kroków `drain`. W serii 5 jeden przypadek `tail` pominął sam krok decyzji: ostatni stan był FOLLOW sprzed 250 ms. Drugi, po długiej pauzie, przyjął tylko trzy wiadomości i zostawił wiek 240 ms. W serii 6 profil `replay` zostawił wiek 240 ms przy jednym odczycie w kroku decyzji.

## Jak działa próba

Metoda jest taka jak w 1.23. Doszły zapisy `host.csv`. [Kontrola](check_all.py) sprawdza każdą serię oraz zgodność pominięć i opóźnień publikacji z pozostałymi tabelami.

[run1](run1/) · [run2](run2/) · [run3](run3/) · [run4](run4/) · [run5](run5/) · [run6](run6/) · [odtworzenie](pace.py) · [testy](check_dispatch.py)

## Kontrola i granice

W każdej serii sprawdziliśmy 783 publikacje, 11 520 kroków i 90 zapisów obciążenia. Decyzje zgadzały się z modelem czasu źródłowego. Sześć uruchomień na jednym hoście nie opisuje innego komputera. `loadavg` jest średnią z minuty i nie mierzy chwilowego opóźnienia kroku. Domyślny sterownik pozostaje bez zmian.

## Dziennik badań z 30.12.2026

Korzystamy z preprintów sprawdzonych w [1.22](../v1.22/README.md). Tutaj ważne jest rozdzielenie średniego obciążenia od pominiętego kroku decyzji. Prace o świeżości i terminach uzasadniają zapis obu wielkości przy tej samej sekwencji.

## Następny eksperyment

Przy trzech odbiorcach porównamy 8 i 9 ms w sześciu powtórzeniach. Sprawdzimy, czy dodatkowa milisekunda zmniejsza pominięcia kroku decyzji i dodatkowe przesunięcia `drain`. Zachowamy 90 sekwencji i tę samą regułę decyzji.
