# Treść odczytu odrzuconego po terminie kroku

30 grudnia 2026 UTC · ROS 2 Lyrical LTS · Fast DDS · CF2X · syntetyczna postać

**W większości zbędnych zdjęć ostatniej publikacji nie było ani w przyjętych, ani w spóźnionych odczytach.** Przy budżecie 8 ms i trzech odbiorcach zapisaliśmy treść odczytów odrzuconych po terminie kroku. W trzech seriach było 36 dodatkowych przesunięć. W 12 z nich ostatnia publikacja sprzed decyzji pojawiła się jako spóźniony odczyt. W 24 nie pojawiła się w żadnym z tych zapisów. P95 wieku `drain` wyniósł 250 ms. Domyślne węzły ROS pozostały bez zmian.

![Ostatnia publikacja w spóźnionym odczycie](late.svg)

## Trzy serie przy obciążonym hoście

Powtórzyliśmy 90 sekwencji z [1.18](../v1.18/README.md) przy układzie `trio` i budżecie 8 ms. Doszedł zapis `late.csv`: klucz, krok obsługi, czas źródłowy i tryb wiadomości zdjętej po terminie. Lotów nie powtarzaliśmy. Średnie obciążenie hosta było około 28–30.

| Seria | P95 `drain` | Średni wiek | Stan dostępny | Pominięte kroki `drain` | Dodatkowe przesunięcia `drain` | Ostatnia publikacja po terminie | Ostatniej nie zapisano |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | 250 ms | 78,4 ms | 90 | 491 | 8 | 2 | 6 |
| 2 | 250 ms | 78,7 ms | 89 | 917 | 11 | 2 | 9 |
| 3 | 250 ms | 94,0 ms | 89 | 752 | 17 | 8 | 9 |

Żadna seria nie przyjęła ostatniej publikacji w zbędnym zdjęciu. Spóźniony odczyt tej publikacji wyjaśnia tylko 12 z 36 przypadków. W pozostałych 24 odbiornik nie zapisał tej wiadomości wcale. Ta seria nie oddziela utraty w transporcie od wiadomości, która nie zdążyła wejść do kolejki przed końcem próby.

W seriach 2 i 3 `drain` nie przyjął stanu w jednej sekwencji. Wynik 50 ms z wcześniejszych spokojniejszych serii nie powtórzył się przy tym obciążeniu.

## Jak działa próba

Metoda jest taka jak w [1.26](../v1.26/README.md), ale budżet jest jeden i doszedł zapis spóźnionych odczytów. [Kontrola](check_all.py) sprawdza każdą serię oraz zgodność `late.csv` z licznikiem `late`.

[run1](run1/) · [run2](run2/) · [run3](run3/) · [odtworzenie](pace.py) · [testy](check_dispatch.py)

## Kontrola i granice

W każdej serii sprawdziliśmy 783 publikacje i 11 520 kroków. Decyzje zgadzały się z modelem czasu źródłowego. Trzy uruchomienia przy obciążeniu około 28 nie opisują spokojniejszego hosta. Domyślny sterownik pozostaje bez zmian.

## Dziennik badań z 30.12.2026

Korzystamy z preprintów sprawdzonych w [1.22](../v1.22/README.md). Tutaj ważne jest, czy brak ostatniej wiadomości zostawia ślad spóźnionego odczytu. W tej serii częściej nie zostawiał.

## Następny eksperyment

Powtórzymy zapis spóźnionych odczytów przy obciążeniu poniżej 2. Sprawdzimy, czy przy spokojniejszym hoście ostatnia publikacja częściej pojawia się jako spóźniony odczyt niż znika z obu zapisów. Zachowamy 90 sekwencji, budżet 8 ms i tę samą regułę decyzji.
