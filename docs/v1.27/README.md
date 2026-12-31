# Przyczyny dodatkowych przesunięć przy lokalnym FOLLOW

30 grudnia 2026 UTC · ROS 2 Lyrical LTS · Fast DDS · CF2X · syntetyczna postać

**Większość zbędnych zdjęć nie wynikała z pominiętego kroku decyzji.** W seriach 1.23–1.26 znaleźliśmy 38 dodatkowych przesunięć `drain` przy lokalnym FOLLOW. Osiem pominęło krok decyzji. Trzynaście wykonało ten krok na czas i zostawiło stary FOLLOW. Siedemnaście przyjęło na czas ACQUIRE albo HOLD. Domyślne węzły ROS pozostały bez zmian.

![Przyczyny dodatkowych przesunięć](causes.svg)

## Klasyfikacja zapisanych decyzji

Nie uruchamialiśmy ponownie ROS 2. Porównaliśmy zapisane decyzje z [1.23](../v1.23/README.md), [1.24](../v1.24/README.md), [1.25](../v1.25/README.md) i [1.26](../v1.26/README.md) z lokalnym trybem z [1.18](../v1.18/README.md). Dodatkowe przesunięcie oznacza `shift` przy lokalnym FOLLOW.

| Seria | Przypadki | Pominięty krok | Stary FOLLOW na czas | Inny tryb na czas |
|---|---:|---:|---:|---:|
| 1.23 | 4 | 0 | 1 | 3 |
| 1.24 | 3 | 1 | 2 | 0 |
| 1.25 | 7 | 3 | 3 | 1 |
| 1.26 | 24 | 4 | 7 | 13 |
| Razem | 38 | 8 | 13 | 17 |

Przy 8 ms było 24 przypadki, przy 9 ms 14. Pominięty krok decyzji wystąpił po 4 razy przy każdym budżecie. Najczęstsze pary to `quick` z długą pauzą (8), `edge20` z długą pauzą (6) i `quick` z profilem `replay` (5).

Pominięty krok zostawia zwykle brak stanu albo FOLLOW sprzed setek milisekund. Stary FOLLOW na czas oznacza, że odbiornik zdążył podjąć decyzję, ale ostatnia przyjęta wiadomość była starsza niż reguła wycofania. Inny tryb na czas oznacza, że kamera dostała ACQUIRE albo HOLD, choć lokalny lot był już w FOLLOW.

Sam brak pominiętych kroków nie wystarcza, żeby uznać decyzję za świeżą. Ta klasyfikacja nie mówi, czy opóźnienie powstało przy publikacji, w kolejce DDS, czy przy późnym starcie obsługi.

## Jak działa próba

[Klasyfikacja](classify.py) czyta zapisane `dds.csv` i `ticks.csv`. [Kontrola](check.py) odtwarza tabelę i podsumowanie.

[cases.csv](cases.csv) · [summary.json](summary.json)

## Kontrola i granice

Sprawdziliśmy 38 wierszy. Klasyfikacja zależy od zapisanego kroku decyzji i lokalnego trybu z 1.18. Nie powtarza lotów ani transportu DDS. Domyślny sterownik pozostaje bez zmian.

## Dziennik badań z 30.12.2026

Korzystamy z preprintów sprawdzonych w [1.22](../v1.22/README.md). Tutaj ważne jest rozdzielenie pominiętego kroku od decyzji podjętej na czas na nieaktualnym stanie.

## Następny eksperyment

Przy trzech odbiorcach i budżecie 8 ms zapiszemy opóźnienie startu kroku decyzji. Sprawdzimy, czy stary FOLLOW i obcy tryb pojawiają się wtedy, gdy obsługa zaczyna się blisko końca okna. Zachowamy 90 sekwencji i tę samą regułę decyzji.
