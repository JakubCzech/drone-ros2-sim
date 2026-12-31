# Czy 9 ms usuwa zbędne zdjęcie

30 grudnia 2026 UTC · ROS 2 Lyrical LTS · Fast DDS · CF2X · syntetyczna postać

**W tych trzech parach budżet 9 ms dał mniej dodatkowych przesunięć `drain`, ale ich nie usunął.** Przy trzech odbiorcach 8 ms dało łącznie 5 zbędnych zdjęć `drain`, a 9 ms dało 2. W tych samych parach `latest` miał 31 i 29 takich przesunięć, a `single` 74 i 74. W pierwszej parze 9 ms zostawiło jedną sekwencję bez przyjętego stanu. Domyślne węzły ROS pozostały bez zmian.

![Dodatkowe przesunięcia przy 8 i 9 ms](nine.svg)

## Trzy pary uruchomień

Każde uruchomienie odtworzyło 90 sekwencji dwa razy: z budżetem 8 ms i 9 ms. Kolejność budżetów zmieniała się między sekwencjami. Zapisywaliśmy też obciążenie hosta jak w [1.24](../v1.24/README.md). Lotów nie powtarzaliśmy.

| Seria | Budżet | Dostępny stan | P95 `drain` | Pominięte kroki `drain` | Dodatkowe przesunięcia `drain` |
|---|---|---:|---:|---:|---:|
| 1 | 8 ms | 90 | 140 ms | 55 | 4 |
| 1 | 9 ms | 89 | 50 ms | 57 | 2 |
| 2 | 8 ms | 90 | 50 ms | 11 | 1 |
| 2 | 9 ms | 90 | 50 ms | 3 | 0 |
| 3 | 8 ms | 90 | 50 ms | 14 | 0 |
| 3 | 9 ms | 90 | 50 ms | 4 | 0 |

Żaden wariant nie pominął potrzebnego przesunięcia. Brak stanu zawsze powodował przyspieszenie zdjęcia.

Pierwsza para miała więcej pominiętych kroków niż dwie pozostałe. Przy 8 ms P95 wyniósł wtedy 140 ms. Przy 9 ms P95 został 50 ms, ale sekwencja 1997, `quick`, `long` nie przyjęła żadnej wiadomości: krok decyzji rozpoczął się po terminie. Druga dodatkowa decyzja przy 9 ms zostawiła FOLLOW sprzed 240 ms.

W drugiej parze 9 ms nie dało dodatkowego przesunięcia, a 8 ms dało jedno. W trzeciej oba budżety były czyste. Sama dodatkowa milisekunda nie wystarczyła w najsłabszej parze.

## Jak działa próba

Metoda jest taka jak w 1.24, z dwoma budżetami w jednym uruchomieniu. [Kontrola](check_all.py) sprawdza każdą parę osobno.

[run1](run1/) · [run2](run2/) · [run3](run3/) · [odtworzenie](pace.py) · [testy](check_dispatch.py)

## Kontrola i granice

W każdej parze sprawdziliśmy 1566 publikacji i 23 040 kroków. Decyzje zgadzały się z modelem czasu źródłowego. P95 przy 9 ms w pierwszej parze liczono z 89 dostępnych stanów; brakujący stan nie zmienia wyniku 50 ms. Zamiast sześciu powtórzeń zapowiedzianych w 1.24 wykonaliśmy trzy pary, bo każda para porównuje oba budżety w jednym uruchomieniu. Trzy pary na jednym hoście nie opisują innego obciążenia. Domyślny sterownik pozostaje bez zmian.

## Dziennik badań z 30.12.2026

Korzystamy z preprintów sprawdzonych w [1.22](../v1.22/README.md). Tutaj ważne jest porównanie dwóch budżetów w tej samej parze, a nie tylko między osobnymi seriami.

## Następny eksperyment

Przy trzech odbiorcach i budżecie 9 ms powtórzymy pierwszą, słabszą parę po przerwie. Sprawdzimy, czy brak stanu i dodatkowe przesunięcia wracają przy podobnej liczbie pominiętych kroków. Zachowamy 90 sekwencji i tę samą regułę decyzji.
