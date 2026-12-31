# Porównanie kolejności drain pierwszy i latest pierwszy

30 grudnia 2026 UTC · ROS 2 Lyrical LTS · Fast DDS · CF2X · syntetyczna postać

**Przy tym samym obciążeniu `drain` pierwszy dał mniej zbędnych zdjęć niż `latest` pierwszy.** W trzech parach przy budżecie 8 ms `drain` pierwszy dał łącznie 6 dodatkowych przesunięć, a `latest` pierwszy 21. P95 wieku `drain` przy `drain` pierwszym wyniósł 50, 150 i 50 ms, a przy `latest` pierwszym 150, 340 i 250 ms. Domyślne węzły ROS pozostały bez zmian.

![P95 i dodatkowe przesunięcia w parach kolejności](pair.svg)

## Trzy pary w jednym uruchomieniu

Każda para odtworzyła te same 90 sekwencji z [1.18](../v1.18/README.md) dwa razy: raz z kolejnością `drain`, `single`, `latest`, raz z kolejnością `latest`, `single`, `drain`. Kolejność par zmieniała się między sekwencjami. Lotów nie powtarzaliśmy. Obciążenie obu wariantów w parze było podobne.

| Para | Kolejność | P95 `drain` | Średni wiek | Pominięte kroki `drain` | Średnie obciążenie | Dodatkowe przesunięcia `drain` |
|---|---|---:|---:|---:|---:|---:|
| 1 | drain pierwszy | 50 ms | 54,4 ms | 105 | 17,64 | 3 |
| 1 | latest pierwszy | 150 ms | 65,6 ms | 316 | 17,65 | 4 |
| 2 | drain pierwszy | 150 ms | 51,1 ms | 47 | 16,39 | 1 |
| 2 | latest pierwszy | 340 ms | 92,4 ms | 204 | 16,39 | 9 |
| 3 | drain pierwszy | 50 ms | 48,9 ms | 40 | 14,58 | 2 |
| 3 | latest pierwszy | 250 ms | 70,7 ms | 195 | 14,60 | 8 |

Żaden wariant nie pominął potrzebnego przesunięcia. W każdej parze `drain` pierwszy miał mniej pominiętych kroków i mniej dodatkowych przesunięć. Przy `latest` pierwszym `latest` i `single` częściej zdążyły przed `drain`, a `drain` częściej zaczynał obsługę po swoim oknie.

Wynik zgadza się z kierunkiem z [1.34](../v1.34/README.md), ale tutaj obie kolejności działały w tej samej parze.

## Jak działa próba

Metoda zapisu jest taka jak w 1.34. Doszła druga kolejność w tym samym uruchomieniu. [Kontrola](check_all.py) sprawdza każdą parę.

[run1](run1/) · [run2](run2/) · [run3](run3/) · [odtworzenie](pace.py) · [testy](check_dispatch.py)

## Kontrola i granice

W każdej parze sprawdziliśmy 1566 publikacji i 23 040 kroków. Decyzje zgadzały się z modelem czasu źródłowego. Trzy pary na jednym hoście nie opisują innego obciążenia. Domyślny sterownik pozostaje bez zmian.

## Dziennik badań z 30.12.2026

Korzystamy z preprintów sprawdzonych w [1.22](../v1.22/README.md). Tutaj ważne jest porównanie dwóch kolejności w tej samej parze, a nie tylko między osobnymi seriami.

## Następny eksperyment

Przy kolejności `drain` pierwszy powtórzymy budżet 8 ms po przerwie. Sprawdzimy, czy 6 dodatkowych przesunięć z trzech par zostaje przy kolejnym uruchomieniu. Zachowamy 90 sekwencji i tę samą regułę decyzji.
