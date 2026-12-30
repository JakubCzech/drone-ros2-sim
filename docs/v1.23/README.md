# Czy 8 ms zawsze wystarcza trzem odbiorcom

30 grudnia 2026 UTC · ROS 2 Lyrical LTS · Fast DDS · CF2X · syntetyczna postać

**P95 50 ms utrzymał się w trzech uruchomieniach, ale zero dodatkowych przesunięć `drain` nie.** Dwa przebiegi z budżetem 8 ms i trzema odbiornikami nie przyspieszyły zdjęcia `drain` po lokalnym FOLLOW. Trzeci zrobił to cztery razy, przy wyraźnie większej liczbie pominiętych kroków. W tych samych przebiegach `latest` i `single` nadal dawały dodatkowe przesunięcia. Domyślne węzły ROS pozostały bez zmian.

![Dodatkowe przesunięcia i pominięte kroki w trzech powtórzeniach](repeat.svg)

## Trzy niezależne serie

Każde uruchomienie odtworzyło te same 90 sekwencji co w [1.22](../v1.22/README.md). Budżet wynosił 8 ms, układ `trio`. Serie startowały kolejno, każda z własną domeną ROS. Lotów nie powtarzaliśmy.

| Seria | P95 `drain` | Średni wiek `drain` | Pominięte kroki `drain` | Brak HOLD `drain` | Brak HOLD `history` | Dodatkowe przesunięcia `drain` |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 50 ms | 43,3 ms | 6 | 3 | 0 | 0 |
| 2 | 50 ms | 43,8 ms | 9 | 3 | 0 | 0 |
| 3 | 50 ms | 52,1 ms | 48 | 3 | 0 | 4 |

Żadna seria nie pominęła potrzebnego przesunięcia. We wszystkich trzech `history` zachował ślad HOLD. Sam percentyl nie odróżnił trzeciego przebiegu od dwóch pierwszych.

W trzeciej serii dodatkowe przesunięcia dotyczyły ziarna 1986 i 1997. Dwa przypadki to długa pauza: wiek 240 ms przy trzech odczytach oraz 250 ms przy dwóch. Dwa pozostałe zostawiły ACQUIRE w wieku 50 ms, mimo lokalnego FOLLOW. W profilu `open` odbiornik pominął 10 kroków, a w chwili decyzji nie przyjął nowej wiadomości.

Pierwsze dwie serie są zgodne z [1.22](../v1.22/README.md). Trzecia pokazuje, że 8 ms na tym hoście nie usuwa zbędnego zdjęcia w każdym uruchomieniu.

## Jak działa próba

Metoda jest taka jak w 1.22, z jednym budżetem. [Odtworzenie](pace.py) uruchamialiśmy trzy razy. [Kontrola](check_all.py) sprawdza każdą serię osobno.

[run1](run1/) · [run2](run2/) · [run3](run3/) · [testy](check_dispatch.py)

## Kontrola i granice

W każdej serii sprawdziliśmy 783 publikacje i 11 520 kroków. Decyzje zgadzały się z modelem czasu źródłowego. Trzy uruchomienia na jednym hoście nie opisują innego obciążenia ani innego komputera. Domyślny sterownik pozostaje bez zmian.

## Dziennik badań z 30.12.2026

Korzystamy z preprintów sprawdzonych w [1.22](../v1.22/README.md). Tutaj ważne jest powtórzenie tej samej konfiguracji. Jedna seria bez dodatkowego przesunięcia nie wystarcza do wniosku o stałym zapasie czasu.

## Następny eksperyment

Przy trzech odbiorcach i budżecie 8 ms zapiszemy obciążenie hosta oraz czasy publikacji w kolejnych powtórzeniach. Sprawdzimy, czy dodatkowe przesunięcia skupiają się przy większej liczbie pominiętych kroków. Zachowamy 90 sekwencji i tę samą regułę decyzji.
