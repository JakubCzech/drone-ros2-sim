# Wykrywanie skoku barometru w symulacji

25 grudnia 2026 · ROS 2 Lyrical LTS · MuJoCo 3.8.1 · CF2X · syntetyczna postać

**W 53 z 54 prób detektor zadziałał podczas awarii i poprawnie rozpoznał znak przesunięcia.** Mediana opóźnienia dla tych alarmów wyniosła 0,45 s. W 27 lotach bez skoku nie było alarmu. Wariant `ekf_guard` pozostaje opcjonalny ze względu na opóźnienie detekcji i przerwy w śledzeniu po zmianie filtru.

## Wyniki 162 lotów na nowych ziarnach

Punktem odniesienia jest `ekf_baro` z [wersji 1.2.0](../v1.2/README.md), commit `e05ac55`. W 54 parach ze skokiem o ±0,40 m średni RMSE wysokości zmalał o **48%**. Poprawę odnotowaliśmy w 53 parach. Średnia różnica wyniosła −11,37 cm, a orientacyjny przedział 95% od −13,66 do −9,15 cm. W 27 parach kontrolnych oba warianty miały takie same miary lotu, w tym RMSE wysokości 6,64 cm.

| Miara w 54 parach z awarią | Bazowy EKF z barometrem | EKF z monitorem |
|---|---:|---:|
| Średni RMSE wysokości względem celu 2,6 m | 23,70 cm | 12,33 cm |
| Średni RMSE estymaty Z względem symulatora | 20,46 cm | 11,70 cm |
| Pokrycie błędu estymaty Z przedziałem ±2σ | 46,83% | 89,34% |
| Średni RMSE odstępu względem 4 m | 0,571 m | 0,448 m |
| Najmniejszy odstęp poziomy | 3,310 m | 3,354 m |
| Udział czasu FOLLOW | 73,68% | 72,03% |

Bazowy EKF odrzuca pojedynczy pomiar barometru przy NIS powyżej 25. W żadnej z 54 prób nie odrzucił odczytu podczas awarii. W czterech próbach pierwsze odrzucenie nastąpiło po jej ustąpieniu. W [tabeli lotów](flights.csv) zdarzenie dla bazy to pierwsze odrzucenie, a dla monitora to pierwsze przełączenie filtru. Odrzucenie jednej próbki nie wyłącza czujnika.

| Początek przesunięcia | Alarmy w trakcie awarii | Mediana opóźnienia | RMSE wysokości przed → po |
|---|---:|---:|---:|
| 5,50 s, przed zanikiem GPS | 18/18 | 0,375 s | 28,28 → 11,46 cm |
| 6,50 s, podczas zaniku GPS | 18/18 | 1,10 s | 24,25 → 15,00 cm |
| 8,00 s, po powrocie GPS | 17/18 | 0,35 s | 18,57 → 10,53 cm |

Mediana opóźnienia przy największym szumie wyniosła 1,85 s. Najdłuższe trafne wykrycie zajęło 2,85 s. W próbie 713 ze skokiem −0,40 m o 8 s alarm nastąpił dopiero w 11,10 s, po ustąpieniu awarii o 11 s. Detektor wskazał dodatni skok, zgodny z powrotem czujnika. To niezaliczone wykrycie. RMSE wysokości wzrósł w tej parze o 2,1 mm.

## Koszt przełączenia

Udział FOLLOW spadł w 10 parach, wzrósł w jednej i pozostał bez zmian w 43. Błąd odstępu wzrósł w połowie par mimo niższej średniej. Przykład 714 pokazuje, dlaczego ocena samej wysokości jest niewystarczająca.

![Estymata przecina próg utrzymania śledzenia po odłączeniu barometru](switch.svg)

W 7,60 s estymata spadła z 2,796 do 2,130 m w jednym kroku. Pozycja w symulatorze wynosiła wtedy 2,200 m. [Sterownik](../../drone_lab/control.py) wymaga wysokości powyżej 85% z 2,6 m, czyli 2,21 m. Przerwał śledzenie przed utratą obrazu. Do FOLLOW powrócił po 10,29 s czasu symulacji. W tej parze udział FOLLOW zmalał o 13,57 punktu procentowego. W próbie 728 wystąpiła podobna zmiana estymaty i największy wzrost RMSE odstępu o 0,455 m.

[Wybrane próbki dla 713, 714 i 728](replay.csv) zawierają co dziesiąty krok od 5 s, zmiany trybu oraz próbki sąsiadujące z alarmem. Dla każdego z tych ziaren odtworzono wszystkie sześć lotów. Wiersze podsumowania zgodziły się z pierwszym wykonaniem.

## Protokół i odtworzenie

1. Na [znanych ziarnach 600–611](development.csv) porównaliśmy dwie konfiguracje. Okno 40 próbek i próg 4,50 dały 9 wykryć w trakcie 12 awarii. Okno 60 próbek i próg 4,25 dały 12/12. W obu seriach na 12 kontrolach nie było alarmów. Wyniki rozwojowe są zaokrąglone. Przed właściwą próbą zamroziliśmy drugą konfigurację.
2. Dla każdego z ziaren 702–728 wykonaliśmy po dwa loty kontrolne i po dwa z każdym znakiem przesunięcia. Warianty dzielą realizację zakłóceń i nastawy PID 0,85 / 0,70 / 1,20. Początek skoku zrównoważono względem poziomu szumu i opóźnienia kamery. Wszystkie skoki kończą się w 11 s, więc czas ich trwania różni się między grupami. Nie można wyizolować samego wpływu dostępności GPS.
3. Użyliśmy scenariusza z wiatrem, potrójnym szumem od 5 do 11 s, brakiem GPS od 6 do 7,5 s oraz obrazu od 8 do 10 s. Render i detekcja kamizelki działają z częstością 4 Hz. Sterowanie i EKF pracują przy 100 Hz. Każdy lot trwa 12 s. Ocena od 5 s obejmuje również zawis. W żadnym ze 162 lotów odstęp nie spadł poniżej 3 m ani wysokość od 5 s nie wyszła poza otwarty przedział 1,8–3,4 m.
4. [Podsumowanie](summary.json) stosuje 10 000 losowań bootstrap ze zwracaniem, ziarno 702. Jednostką losowania jest ziarno lotu z oboma znakami przesunięcia. Krótkie loty na jednym torze i brak fałszywych alarmów w 27 kontrolach nie gwarantują niezawodności przy dłuższej pracy.

```bash
make benchmark-faults JOBS=4
# Po zbudowaniu obrazu można odtworzyć sześć lotów ze śladami 100 Hz
docker compose --profile report run --rm --no-deps experiment \
  ros2 run drone_lab fault_eval --replay 714 --out /reports/faults --jobs 3
```

[Program porównawczy](../../drone_lab/fault_eval.py) zapisuje tabele w `reports/faults`, a pełne przebiegi pojedynczego ziarna w osobnym podkatalogu. [Instrukcja ROS 2](../experiments.md#wykrywanie-przesunięcia-barometru) opisuje uruchomienie na żywo i temat `/drone/baro_status`.

## Jak działa detektor

[Monitor](../../drone_lab/baro_monitor.py) wykorzystuje sekwencję innowacji, czyli różnic między pomiarami a prognozami przed korekcją. Przy każdej próbce barometru dodaje hipotezę o skoku o nieznanym znaku. W oknie 60 próbek przy 20 Hz rozważa do 60 możliwych chwil początku zmiany. Każda hipoteza przechowuje odpowiedź stanu D na jednostkowy skok. W predykcji propagujemy D przez jakobian EKF. W korekcji sygnatura innowacji to `g = u − H D`, gdzie u wynosi 1 dla barometru i 0 dla pozostałych pomiarów. Po przyjęciu pomiaru aktualizujemy `D ← reset (D + K g)`. Dzięki temu monitor uwzględnia, że część błędu została już włączona do estymaty.

Dla innowacji r i jej kowariancji S sumujemy `a = Σ gᵀ S⁻¹ r` i `b = Σ gᵀ S⁻¹ g`. Po przynajmniej czterech odczytach od hipotetycznego początku oceniamy `|a| / √b`. Alarm pojawia się, gdy maksimum osiągnie co najmniej 4,25. Szacunek skoku wynosi `a / b`. Wkład innowacji ciśnienia ograniczamy do ±3 jej odchyleń standardowych, także gdy sam EKF odrzuca skończony odczyt. Monitor zeruje historię, gdy brakuje zaplanowanej próbki barometru albo odczyt ma wartość NaN lub nieskończoną. Jest to uproszczony test oparty na GLR. Próg dobrano doświadczalnie i nie odpowiada gwarantowanemu prawdopodobieństwu alarmu.

W [nawigacji](../../drone_lab/navigation.py) drugi filtr od początku dostaje te same próbki IMU i GPS, bez barometru. Z chwilą alarmu jego stan i kowariancja zastępują wynik pierwszego filtru do końca danej symulacji. Obliczenia przed przełączeniem wymagają dwóch filtrów. Brakuje automatycznego powrotu po usunięciu awarii. Detektor nie dostaje ziarna, scenariusza, etykiety awarii, pozycji referencyjnej ani obrazu.

## Źródła i wybór eksperymentu

Przegląd z 25 grudnia 2026. Daty arXiv odnoszą się do podlinkowanych preprintów. Własne testy nie odtwarzają wyników publikacji. Nie trenowaliśmy sieci.

| Publikacja | Wniosek dla projektu |
|---|---|
| [Willsky i Jones, A generalized likelihood ratio approach…, IEEE TAC, luty 1976, s. 108–112](https://doi.org/10.1109/TAC.1976.1101146) | Klasyczny punkt odniesienia dla badania skoków. Nasz wariant używa lokalnej linearyzacji, ograniczenia amplitudy i skończonego okna w nieliniowym EKF. |
| [Yang i in., PolicyKF, 13.12.2026](https://arxiv.org/abs/2612.20605v1) oraz [Majewski i Żugaj, Learned Memory Attenuation in Sage-Husa Kalman Filters, 18.05.2026](https://arxiv.org/abs/2605.18704v1) | Autorzy wykorzystują bezwymiarowe statystyki lub sekwencje wybielonych innowacji w modelach rekurencyjnych. Najpierw mierzymy skuteczność prostszego detektora z pamięcią. To będzie punkt odniesienia dla uczenia adaptacyjnych wag. |
| [Engelsman i Klein, Estimation-Aware Control, 11.11.2026](https://arxiv.org/abs/2611.15498v1) | Niepewność estymaty wpływa na reakcję regulatora. Dlatego mierzymy w zamkniętej pętli zarówno pokrycie ±2σ, jak i odchylenie od zadanej wysokości. PID pozostaje stały. |
| [Valuev i in., DroneDiffusion, 11.11.2026](https://arxiv.org/abs/2611.15277v1) | Autorzy rozdzielają wiarygodność percepcji i geometrię przeszkód w planowaniu. U nas po zaniku obrazu oceniamy odstęp i czas FOLLOW osobno. Test nie obejmuje mapy wiarygodności obrazu ani omijania przeszkód. |
| [Singh, Simulator-to-Simulator Gap of Learned Quadrotor Swarms, 21.12.2026](https://arxiv.org/abs/2612.34739v1) | Wyniki zależą m.in. od modelu oddziaływań aerodynamicznych i nasycenia napędów. W parach zachowujemy identyczną fizykę i alokację ciągu. Nie przenosimy wniosków na PX4 ani na inne symulatory. |

## Weryfikacja i następny eksperyment

W izolowanym kontenerze ROS 2 Lyrical pakiet zbudowano przez colcon. Przeszło 57 testów, w tym [testy monitora i lot regresyjny 605](../../tests/test_baro_monitor.py). Sprawdzono cztery konfiguracje Compose, sześć lotów kontrolnych oraz odtworzenie sześciu przypadków dla ziarna 714 w kontenerze. W uruchomieniu pięciu węzłów sygnał diagnostyczny dla ziarna 605 zmienił się na `isolated` w 6,20 s. Główna seria 162 lotów działała lokalnie na CPU z renderowaniem EGL.

Następny eksperyment powinien zachować próg wysokości 2,21 m i sprawdzić, czy ponowne przeliczenie pozycji postaci z ostatnich klatek po zmianie filtru skraca przerwy w FOLLOW. W próbach 714 i 728 należy oddzielić utratę śledzenia z powodu zbyt niskiej wysokości od braku nowych klatek. Warto mierzyć czas do odzyskania FOLLOW po powrocie poprawnego obrazu i wysokości, minimalny odstęp oraz RMSE wysokości. Do niezależnej oceny potrzebne są nowe ziarna poza seriami 600–611 i 702–728 oraz różne chwile zaniku obrazu.
