# Zapas czasu na starcie kroku decyzji

30 grudnia 2026 UTC · ROS 2 Lyrical LTS · Fast DDS · CF2X · syntetyczna postać

**Późny start kroku decyzji nie wyjaśnia większości zbędnych zdjęć.** W seriach 1.25 i 1.26 sprawdziliśmy 1080 decyzji `drain`. Przy 24 dodatkowych przesunięciach wykonanych na czas mediana zapasu do końca kroku wyniosła 6,54 ms. Przy pozostałych decyzjach 7,79 ms. Tylko 2 z 24 decyzji na czas miały mniej niż 1 ms zapasu. Domyślne węzły ROS pozostały bez zmian.

![Zapas czasu na starcie kroku decyzji](slack.svg)

## Zapisany start obsługi

Nie uruchamialiśmy ponownie ROS 2. Z `ticks.csv` w [1.25](../v1.25/README.md) i [1.26](../v1.26/README.md) policzyliśmy, ile czasu zostało do końca kroku, gdy `drain` zaczynał obsługę decyzji. Dodatkowe przesunięcie oznacza `shift` przy lokalnym FOLLOW z [1.18](../v1.18/README.md).

| Grupa | Decyzje | Minimum | 5. percentyl | Mediana | Poniżej 1 ms |
|---|---:|---:|---:|---:|---:|
| Zbędne zdjęcie na czas | 24 | 0,24 ms | 0,46 ms | 6,54 ms | 2 |
| Zbędne zdjęcie po pominięciu | 7 | −10,06 ms | −10,06 ms | −2,90 ms | 7 |
| Pozostałe decyzje | 1049 | −6,42 ms | 4,24 ms | 7,79 ms | 8 |

Ujemny zapas oznacza, że obsługa zaczęła się po terminie kroku. Siedem dodatkowych przesunięć po pominięciu miało taki start. Dwadzieścia cztery decyzje na czas zaczęły się przed terminem, a ich mediana zapasu była tylko o 1,25 ms mniejsza niż w pozostałych decyzjach.

Dwa przypadki z zapasem poniżej 1 ms pochodzą z trzeciej serii 1.26: ziarno 1975, `quick`, profil `replay` przy 9 ms oraz ziarno 1986, `quick`, długa pauza przy 8 ms. Oba zostawiły FOLLOW. Pozostałe zbędne zdjęcia na czas miały kilka milisekund zapasu, więc samo spóźnienie startu ich nie tłumaczy.

## Jak działa próba

[Pomiar](slack.py) czyta zapisane kroki decyzji. [Kontrola](check.py) odtwarza tabelę i podsumowanie.

[slack.csv](slack.csv) · [summary.json](summary.json)

## Kontrola i granice

Sprawdziliśmy 1080 decyzji. Zapas liczymy względem planu kroku 10 ms, a nie względem chwili publikacji. Ta analiza nie mówi, czy wiadomość była już w kolejce DDS. Domyślny sterownik pozostaje bez zmian.

## Dziennik badań z 30.12.2026

Korzystamy z preprintów sprawdzonych w [1.22](../v1.22/README.md). Tutaj ważne jest, czy decyzja na nieaktualnym stanie zaczęła się blisko końca okna. W tych zapisach zwykle zaczęła się wcześniej.

## Następny eksperyment

Przy trzech odbiorcach i budżecie 8 ms porównamy wiek ostatniej przyjętej wiadomości z opóźnieniem publikacji. Sprawdzimy, czy stary FOLLOW zostaje wtedy, gdy publikacja sama spóźniła się względem planu. Zachowamy 90 sekwencji i tę samą regułę decyzji.
