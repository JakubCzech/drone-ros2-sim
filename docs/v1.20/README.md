# Czy 3 ms wystarcza jednemu odbiornikowi

29 grudnia 2026 UTC · ROS 2 Lyrical LTS · Fast DDS · CF2X · syntetyczna postać

**Samo ograniczenie do jednego odbiornika nie zastąpiło budżetu 8 ms.** Przy 3 ms odczyt grupowy bez sąsiednich subskrypcji obniżył 95. percentyl wieku z 250 do 150 ms względem trzech odbiorców, ale nie odzyskał 50 ms z modelu. Przy 8 ms oba układy osiągnęły 50 ms dla `drain` i nie wykonały dodatkowego przesunięcia tego odbiornika. W układzie `trio` `latest` i `single` nadal dały wtedy 10 i 24 dodatkowe przesunięcia. Domyślne węzły ROS pozostały bez zmian.

![P95 wieku i pominięte kroki dla jednego i trzech odbiorników](layout.svg)

## 360 odtworzeń

Użyliśmy tych samych 90 sekwencji co w [1.18](../v1.18/README.md) i [1.19](../v1.19/README.md). Układ `solo` ma jedną subskrypcję `drain`. Układ `trio` obsługuje `latest`, `single` i `drain` kolejno w tym samym oknie, jak w 1.19. Kolejność czterech par układu i budżetu zmieniała się między sekwencjami. Znacznik HOLD pozostaje diagnostyką.

| Układ | Budżet | Odbiornik | Wiek średni | P95 wieku | Pominięte kroki | Brak śladu HOLD | Dodatkowe przesunięcia |
|---|---|---|---:|---:|---:|---:|---:|
| `solo` | 3 ms | `drain` | 58,2 ms | 150 ms | 43 | 4 | 3 |
| `solo` | 3 ms | `history` | 58,2 ms | 150 ms | 43 | 1 | 3 |
| `solo` | 8 ms | `drain` | 43,8 ms | 50 ms | 4 | 3 | 0 |
| `solo` | 8 ms | `history` | 43,8 ms | 50 ms | 4 | 0 | 0 |
| `trio` | 3 ms | `latest` | 125,4 ms | 650 ms | 300 | 21 | 16 |
| `trio` | 3 ms | `single` | 173,0 ms | 650 ms | 220 | 8 | 25 |
| `trio` | 3 ms | `drain` | 70,7 ms | 250 ms | 136 | 3 | 6 |
| `trio` | 3 ms | `history` | 70,7 ms | 250 ms | 136 | 1 | 6 |
| `trio` | 8 ms | `latest` | 77,0 ms | 250 ms | 11 | 21 | 10 |
| `trio` | 8 ms | `single` | 139,7 ms | 350 ms | 11 | 3 | 24 |
| `trio` | 8 ms | `drain` | 44,4 ms | 50 ms | 12 | 3 | 0 |
| `trio` | 8 ms | `history` | 44,4 ms | 50 ms | 12 | 0 | 0 |

Żaden wariant nie pominął potrzebnego przesunięcia. W 90 parach `drain` przy 3 ms układ `solo` dał świeższy stan w 11 przypadkach, ten sam w 72 i starszy w 7. Trzej odbiorcy zwiększają koszt krótkiego okna, ale 3 ms nie wystarcza także w pojedynkę.

Po długiej pauzie przy 8 ms oba układy odczytały pięć wiadomości we wszystkich 18 sekwencjach. Przy 3 ms `solo` raz przyjął tylko jedną wiadomość, a `trio` zrobił to również raz. Wiek 640–650 ms oznaczał wtedy FOLLOW sprzed konfliktu.

Wyniki `trio` przy 3 ms różnią się od 1.19, gdzie `drain` miał P95 250 ms i 365 pominiętych kroków. Obie serie pochodzą z tego samego hosta, ale z osobnych uruchomień. Porównujemy układy tylko wewnątrz tej serii.

## Jak działa próba

Każdy układ ma własny proces publikujący i własny temat. Nadawca czeka na jedną albo trzy lokalne subskrypcje, potem wysyła zapisane strumienie bez potwierdzeń. Odbiornik zaczyna krok 3 albo 8 ms przed terminem. Limit wywołań i ponowienie po pustym `spin_once` są takie jak w 1.19. Lotów nie powtarzaliśmy. Decyzje odtwarzamy z odebranych wiadomości.

[Odtworzenie](pace.py) · [kontrola](check.py) · [testy kolejności](check_dispatch.py) · [decyzje](dds.csv) · [kroki](ticks.csv)

## Kontrola i granice

Sprawdziliśmy 3132 publikacje, 5044 terminowe odczyty i 30 720 kroków. Decyzje zgadzały się z modelem czasu źródłowego. Znacznik HOLD nie zmienił wieku ani przesunięć względem `drain`. To jedna seria na jednym hoście. Nie wyznacza gwarancji czasu rzeczywistego. Domyślny sterownik pozostaje bez zmian.

## Dziennik badań z 29.12.2026

Korzystamy z tych samych sprawdzonych preprintów co w [1.19](../v1.19/README.md). Tutaj ważne jest rozdzielenie kosztu krótkiego okna od kosztu kilku subskrypcji w jednym kroku. Prace o świeżości i terminach grupowych transferów uzasadniają osobny pomiar `solo` i `trio`. Nie trenowaliśmy sieci.

## Następny eksperyment

Przy jednym i trzech odbiornikach porównamy 4, 6 i 7 ms. Sprawdzimy, który najkrótszy budżet odzyskuje P95 50 ms dla odczytu grupowego. Zachowamy 90 sekwencji i tę samą regułę decyzji.
