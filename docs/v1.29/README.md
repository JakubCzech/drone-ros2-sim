# Ostatnia publikacja przed decyzją kamery

30 grudnia 2026 UTC · ROS 2 Lyrical LTS · Fast DDS · CF2X · syntetyczna postać

**Każde zbędne zdjęcie powstało bez ostatniej publikacji sprzed decyzji.** W seriach 1.25 i 1.26 sprawdziliśmy 1080 decyzji `drain`. Żadne z 31 dodatkowych przesunięć nie przyjęło ostatniej wiadomości, którą można było użyć w kroku decyzji. W pozostałych decyzjach `drain` przyjął ją w 1023 z 1049 przypadków. Domyślne węzły ROS pozostały bez zmian.

![Przyjęcie ostatniej publikacji przed decyzją](last.svg)

## Publikacja, która mogła jeszcze wejść do decyzji

Nie uruchamialiśmy ponownie ROS 2. Wiadomość wysłana w kroku T jest dostępna od kroku T+1. Dla decyzji w kroku D ostatnią użyteczną publikacją jest więc ostatnia wiadomość z `sent_tick` nie większym niż D−1. Porównaliśmy ją z `received.csv` odbiornika `drain` w [1.25](../v1.25/README.md) i [1.26](../v1.26/README.md).

| Grupa | Decyzje | Przyjęła ostatnią publikację | Nie przyjęła |
|---|---:|---:|---:|
| Dodatkowe przesunięcie przy lokalnym FOLLOW | 31 | 0 | 31 |
| Pozostałe decyzje | 1049 | 1023 | 26 |

W żadnym z 31 przypadków ostatnia publikacja nie wyszła dopiero po starcie obsługi decyzji. Mediana jej opóźnienia względem planu była poniżej 1 ms. Samo spóźnienie nadawcy nie tłumaczy więc braku tej wiadomości.

Brak ostatniej publikacji nie zawsze daje zbędne zdjęcie. Z 26 pozostałych decyzji bez tej wiadomości 15 zachowało lokalny FOLLOW i nie przesunęło zdjęcia, a 11 miało lokalny ACQUIRE, więc przesunięcie było potrzebne.

## Jak działa próba

[Porównanie](last.py) czyta zapisane publikacje, odbiory i decyzje. [Kontrola](check.py) odtwarza tabelę i podsumowanie.

[last.csv](last.csv) · [summary.json](summary.json)

## Kontrola i granice

Sprawdziliśmy 1080 decyzji. Ta analiza nie rozróżnia, czy wiadomość nie dotarła do procesu, czy została odrzucona po terminie kroku. Domyślny sterownik pozostaje bez zmian.

## Dziennik badań z 30.12.2026

Korzystamy z preprintów sprawdzonych w [1.22](../v1.22/README.md). Tutaj ważne jest, czy decyzja miała ostatnią wiadomość, a nie tylko czy krok zaczął się na czas.

## Następny eksperyment

Przy trzech odbiorcach i budżecie 8 ms zapiszemy, czy ostatnia publikacja dotarła do procesu przed decyzją, czy dopiero po terminie kroku. Zachowamy 90 sekwencji i tę samą regułę decyzji.
