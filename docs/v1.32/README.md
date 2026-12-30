# Ostatnia publikacja u sąsiednich odbiorników

30 grudnia 2026 UTC · ROS 2 Lyrical LTS · Fast DDS · CF2X · syntetyczna postać

**Część ostatnich publikacji dotarła do `latest`, ale nie do `drain`.** W 36 dodatkowych przesunięciach z [1.31](../v1.31/README.md) sprawdziliśmy, kto zapisał ostatnią wiadomość sprzed decyzji. W 12 przypadkach `drain` zdjął ją po terminie. W 13 przypadkach `latest` przyjął ją na czas, a `drain` jej nie zapisał. W 11 przypadkach nie zapisał jej żaden z trzech odbiorników. Domyślne węzły ROS pozostały bez zmian.

![Gdzie pojawiła się ostatnia publikacja](peers.svg)

## Ten sam klucz u trzech odbiorników

Nie uruchamialiśmy ponownie ROS 2. Dla każdego dodatkowego przesunięcia `drain` w 1.31 wzięliśmy ostatnią publikację z `sent_tick` nie większym niż krok decyzji minus 1. Potem sprawdziliśmy `received.csv` i `late.csv` odbiorników `drain`, `latest` i `single`.

| Gdzie była ostatnia publikacja | Dodatkowe przesunięcia |
|---|---:|
| `drain` zdjął ją po terminie | 12 |
| `latest` przyjął ją na czas, `drain` jej nie zapisał | 13 |
| Żaden odbiornik jej nie zapisał | 11 |

W 13 przypadkach wiadomość była w procesie, bo `latest` ją przyjął. Brak u `drain` nie oznacza wtedy utraty przed wszystkimi subskrypcjami. W 11 przypadkach ani `latest`, ani `single` nie zapisali tej publikacji jako przyjętej albo spóźnionej. Te 11 sekwencji to głównie długie pauzy i profil `replay`.

Ta klasyfikacja nie mówi, czy `drain` nie zdążył zdjąć wiadomości, czy kolejka `KEEP_LAST` ją wyrzuciła.

## Jak działa próba

[Porównanie](peers.py) czyta zapisy 1.31. [Kontrola](check.py) odtwarza tabelę i podsumowanie.

[peers.csv](peers.csv) · [summary.json](summary.json)

## Kontrola i granice

Sprawdziliśmy 36 dodatkowych przesunięć. Seria 1.31 działała przy obciążeniu około 28, więc ten podział nie opisuje spokojniejszego hosta. Domyślny sterownik pozostaje bez zmian.

## Dziennik badań z 30.12.2026

Korzystamy z preprintów sprawdzonych w [1.22](../v1.22/README.md). Tutaj ważne jest, czy brak wiadomości u `drain` był wspólny dla wszystkich odbiorników.

## Następny eksperyment

Przy trzech odbiorcach i budżecie 8 ms zapiszemy głębokość kolejki w chwili odczytu. Sprawdzimy, czy `drain` traci ostatnią publikację wtedy, gdy `latest` zdążył ją przyjąć. Zachowamy 90 sekwencji i tę samą regułę decyzji.
