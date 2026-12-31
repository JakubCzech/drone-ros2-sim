# Kolejność odbiorników przy ostatniej publikacji

30 grudnia 2026 UTC · ROS 2 Lyrical LTS · Fast DDS · CF2X · syntetyczna postać

**W 13 przypadkach `latest` przyjął ostatnią publikację, zanim `drain` zaczął obsługę.** Wszystkie te przypadki pochodzą z dodatkowych przesunięć w [1.32](../v1.32/README.md). W każdym z nich `latest` działał przed `drain` i przyjął tę wiadomość w kroku decyzji. W 11 przypadkach `drain` obsłużył ten sam krok i mimo to jej nie zapisał. Domyślne węzły ROS pozostały bez zmian.

![Kolejność odbiorników przy ostatniej publikacji](order.svg)

## Kolejność w kroku decyzji

Nie uruchamialiśmy ponownie ROS 2. Kolejność trzech odbiorników zmienia się z numerem sekwencji. Dla 13 przypadków, w których `latest` przyjął ostatnią publikację, a `drain` jej nie zapisał, odtworzyliśmy tę kolejność z zapisów [1.31](../v1.31/README.md).

| Obserwacja | Przypadki |
|---|---:|
| `latest` przed `drain` | 13 |
| `latest` przyjął wiadomość w kroku decyzji | 13 |
| `drain` obsłużył krok decyzji | 11 |
| `drain` pominął krok decyzji | 2 |

We wszystkich 13 przypadkach kolejność była `latest`, `single`, `drain`. `latest` zdążył więc przyjąć wiadomość, a `drain` obsługiwał krok później. W 11 przypadkach `drain` mimo to nie zapisał tej publikacji ani jako przyjętej, ani jako spóźnionej. Samo późniejsze miejsce w kolejności nie tłumaczy, dlaczego subskrypcja `drain` jej nie oddała.

Dwa pominięte kroki decyzji to seria 2, ziarno 1975, `medium_short`, profil `replay` oraz ziarno 1975, `edge90`, profil `tail`.

## Jak działa próba

[Porównanie](order.py) czyta zapisy 1.31 i 1.32. [Kontrola](check.py) odtwarza tabelę i podsumowanie.

[order.csv](order.csv) · [summary.json](summary.json)

## Kontrola i granice

Sprawdziliśmy 13 przypadków. Ta analiza nie mierzy chwili dostarczenia wiadomości do każdej subskrypcji. Domyślny sterownik pozostaje bez zmian.

## Dziennik badań z 30.12.2026

Korzystamy z preprintów sprawdzonych w [1.22](../v1.22/README.md). Tutaj ważne jest, czy `drain` przegapił wiadomość dlatego, że działał przed `latest`. W tych 13 przypadkach było odwrotnie.

## Następny eksperyment

Przy trzech odbiorcach i budżecie 8 ms ustawimy `drain` przed `latest` w osobnej serii. Sprawdzimy, czy ostatnia publikacja nadal trafia do `latest`, gdy `drain` obsługuje krok pierwszy. Zachowamy 90 sekwencji i tę samą regułę decyzji.
