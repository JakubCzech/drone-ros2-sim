# Obsługa drain przed pozostałymi odbiornikami

30 grudnia 2026 UTC · ROS 2 Lyrical LTS · Fast DDS · CF2X · syntetyczna postać

**Gdy `drain` był obsługiwany pierwszy, dodatkowych przesunięć było mniej niż w 1.31.** W trzech seriach przy budżecie 8 ms było ich łącznie 8, wobec 36 w 1.31. P95 wieku `drain` wyniósł 140, 50 i 140 ms. W żadnym z 8 przypadków `latest` nie przyjął ostatniej publikacji, której `drain` nie zapisał. Domyślne węzły ROS pozostały bez zmian.

![P95 i dodatkowe przesunięcia przy obsłudze drain jako pierwszego](first.svg)

## Stała kolejność drain, single, latest

Powtórzyliśmy 90 sekwencji z [1.18](../v1.18/README.md) przy układzie `trio` i budżecie 8 ms. W każdym kroku obsługiwaliśmy najpierw `drain`, potem `single`, potem `latest`. Zapis spóźnionych odczytów został z [1.31](../v1.31/README.md). Lotów nie powtarzaliśmy. Średnie obciążenie hosta było około 18–21, niższe niż około 28 w 1.31.

| Seria | P95 `drain` | Średni wiek | Pominięte kroki `drain` | Średnie obciążenie | Dodatkowe przesunięcia `drain` |
|---|---:|---:|---:|---:|---:|
| 1 | 140 ms | 62,7 ms | 154 | 20,55 | 2 |
| 2 | 50 ms | 49,7 ms | 129 | 21,16 | 2 |
| 3 | 140 ms | 61,8 ms | 63 | 18,35 | 4 |

Żadna seria nie pominęła potrzebnego przesunięcia i każda przyjęła stan we wszystkich 90 sekwencjach. Z 8 dodatkowych przesunięć 3 zapisały ostatnią publikację jako spóźniony odczyt `drain`, a 5 nie zapisało jej wcale. Wzorzec z 1.32, w którym `latest` przyjął wiadomość, a `drain` jej nie zapisał, nie wystąpił.

Ta seria nie oddziela wpływu kolejności od niższego obciążenia. Pokazuje tylko, że przy obsłudze `drain` jako pierwszego i obciążeniu około 20 wynik był lepszy niż w 1.31.

## Jak działa próba

Metoda jest taka jak w 1.31, ale kolejność odbiorników jest stała. [Kontrola](check_all.py) sprawdza każdą serię.

[run1](run1/) · [run2](run2/) · [run3](run3/) · [odtworzenie](pace.py) · [testy](check_dispatch.py)

## Kontrola i granice

W każdej serii sprawdziliśmy 783 publikacje i 11 520 kroków. Decyzje zgadzały się z modelem czasu źródłowego. Porównanie z 1.31 nie jest parą przy tym samym obciążeniu. Domyślny sterownik pozostaje bez zmian.

## Dziennik badań z 30.12.2026

Korzystamy z preprintów sprawdzonych w [1.22](../v1.22/README.md). Tutaj ważne jest, czy `drain` traci ostatnią publikację dlatego, że obsługuje krok po `latest`.

## Następny eksperyment

W jednym uruchomieniu porównamy obie kolejności: `drain` pierwszy i `latest` pierwszy. Sprawdzimy, czy przy tym samym obciążeniu kolejność zmienia liczbę dodatkowych przesunięć. Zachowamy 90 sekwencji, budżet 8 ms i tę samą regułę decyzji.
