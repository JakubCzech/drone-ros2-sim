# Spóźnione odczyty przy dodatkowych przesunięciach

30 grudnia 2026 UTC · ROS 2 Lyrical LTS · Fast DDS · CF2X · syntetyczna postać

**Większość zbędnych zdjęć miała spóźniony odczyt, ale nie wszystkie.** W seriach 1.25 i 1.26 było 31 dodatkowych przesunięć `drain`. W 21 przypadkach odbiornik zapisał co najmniej jeden odczyt po terminie kroku. W 8 przypadkach nie było spóźnionego odczytu, ale był pominięty krok. W 2 przypadkach nie było ani jednego, ani drugiego. Domyślne węzły ROS pozostały bez zmian.

![Spóźnione odczyty przy dodatkowych przesunięciach](late.svg)

## Ślad po terminie kroku

Nie uruchamialiśmy ponownie ROS 2. Z wierszy `drain` w [1.25](../v1.25/README.md) i [1.26](../v1.26/README.md) wzięliśmy liczniki `late` i `skipped`. Spóźniony odczyt oznacza wiadomość zdjętą z kolejki po terminie kroku. Taki odczyt nie wchodzi do decyzji.

| Ślad | Dodatkowe przesunięcia |
|---|---:|
| Co najmniej jeden spóźniony odczyt | 21 |
| Tylko pominięty krok | 8 |
| Bez spóźnienia i bez pominięcia | 2 |

Dwa przypadki bez obu śladów pochodzą z 1.26 przy 9 ms. Pierwszy to seria 2, ziarno 1986, `edge20`, wczesna pauza: 8 odczytów, ostatni tryb ACQUIRE, wiek 50 ms. Drugi to seria 3, ziarno 1975, `medium_short`, długa pauza: 3 odczyty, ostatni tryb FOLLOW, wiek 250 ms. W obu `drain` nie przyjął ostatniej publikacji sprzed decyzji.

Spóźniony odczyt nie wystarcza do zbędnego zdjęcia. W pozostałych 1049 decyzjach 77 miało co najmniej jeden taki odczyt.

## Jak działa próba

[Klasyfikacja](late.py) czyta zapisane wiersze `drain`. [Kontrola](check.py) odtwarza tabelę i podsumowanie.

[late.csv](late.csv) · [summary.json](summary.json)

## Kontrola i granice

Sprawdziliśmy 1080 decyzji. Licznik `late` nie zapisuje treści spóźnionej wiadomości, więc nie wiemy, czy była to ostatnia publikacja. Domyślny sterownik pozostaje bez zmian.

## Dziennik badań z 30.12.2026

Korzystamy z preprintów sprawdzonych w [1.22](../v1.22/README.md). Tutaj ważne jest, czy brak ostatniej wiadomości zostawił ślad spóźnionego odczytu.

## Następny eksperyment

Przy trzech odbiorcach i budżecie 8 ms zapiszemy treść odczytu odrzuconego po terminie kroku. Sprawdzimy, czy w zbędnym zdjęciu była to ostatnia publikacja sprzed decyzji. Zachowamy 90 sekwencji i tę samą regułę decyzji.
