# Co dzieje się z obrazem po przełączeniu estymatora wysokości?

25 grudnia 2026 UTC · ROS 2 Lyrical LTS · MuJoCo · syntetyczne RGB

**Korekta warunkowa zapobiegła 6 z 6 odrzuceń pomiaru przy przełączeniu filtra.** Przy dodatnim błędzie barometru dron spędził łącznie o 3,23 s więcej w trybie FOLLOW w 54 lotach, przy tej samej liczbie zdjęć. W dwóch przypadkach z drugiej serii, w których korekta zadziałała, pogorszyła utrzymanie odstępu. Pozostaje dostępna tylko w eksperymencie. Domyślne ustawienia ROS 2 nie zmieniły się.

![Dodatkowy czas FOLLOW i zmiana błędu odstępu w sześciu próbach](switch.svg)

## Wyniki dla błędu barometru +40 cm

W bazie filtr odrzucił 6 z 31 par zdjęć rozdzielonych przełączeniem (19,4%) i 3 z 1436 pozostałych (0,21%). Wszystkie sześć odrzuconych par przy przełączeniu miało odstęp 250 ms. Pary w tym samym locie są zależne, a alarmy występowały w trudnych warunkach. Sama różnica odsetków nie rozstrzyga o przyczynie.

| Wariant | Odrzucenia przy przełączeniu | Wszystkie odrzucenia XY | Udział FOLLOW | RMSE odstępu | Błąd XY po przełączeniu |
|---|---:|---:|---:|---:|---:|
| Baza 1.7 | 6 / 31 | 9 / 1467 | 96,01% | 33,42 cm | 37,21 cm |
| Przeliczenie opóźnionych klatek | 4 / 30 | 8 / 1468 | 96,22% | 33,84 cm | 36,49 cm |
| Pełna korekta historii | 0 / 31 | 3 / 1473 | 96,86% | 34,54 cm | 36,55 cm |
| Korekta warunkowa | 0 / 31 | 3 / 1473 | 96,86% | 33,25 cm | 37,68 cm |

- **Korekta warunkowa** dała taki sam czas FOLLOW jak pełna korekta przy 6 przesunięciach historii zamiast 29. W pozostałych 48 lotach wszystkie miary pozostały zgodne z bazą. Łącznie zmiana udziału FOLLOW wynosi +0,85 punktu procentowego (orientacyjny przedział 95% od +0,27 do +1,56). Zmiana średniego RMSE odstępu wynosi −0,17 cm (od −1,38 do +0,67 cm).
- **Wyniki obu serii różnią się.** W pierwszej korekta warunkowa zmniejszyła liczbę odrzuceń przy przełączeniu z 4 do 0 i średni RMSE odstępu z 35,56 do 34,65 cm. W drugiej usunęła 2 odrzucenia, ale średni RMSE wzrósł z 31,28 do 31,85 cm. Średnią łączną silnie zmienia pojedyncza próba 1474. W trzech z sześciu prób z korektą odstęp poprawił się, w trzech pogorszył.
- **Przeliczenie zdjęć** w 19 lotach z opóźnioną detekcją sprzed alarmu zmniejszyło średni błąd pojedynczego pomiaru z 88,18 do 37,05 cm. To inna miara niż błąd przefiltrowanej pozycji w tabeli. W 16 lotach błąd pomiaru zmalał, w 3 wzrósł. Po przełączeniu liczba przyjętych aktualizacji w pierwszej sekundzie wyniosła 167 w bazie i 179 po korekcie warunkowej. Dla obu wariantów wynik XY był dostępny w 49 lotach.
- **Wysokość** pozostawała pod kontrolą tego samego PID. Średni RMSE wysokości wyniósł około 14,7 cm w każdym wariancie. W 18 nowych próbach z odblokowaniem po utracie FOLLOW czasy powrotu nie zmieniły się, a mediana wyniosła 235 ms. Korzyść na nowych ziarnach polegała na uniknięciu kolejnych przerw w śledzeniu. Każdy wariant wykonał 2619 zdjęć.

[Wyniki łączne](up.json) · [Seria I](flights.json) · [Seria II](validation.json)

## Odwrócenie błędu i próby kontrolne

Przy [błędzie −40 cm](down.json) warunkowa korekta historii zmniejszyła liczbę odrzuceń przy przełączeniu z 8/23 do 0/23. Średni udział FOLLOW od 5 s wzrósł z 98,01% do 100%, a średni RMSE odstępu zmalał z 56,60 do 55,78 cm. W sześciu próbach z interwencją błąd odstępu zmalał, w dwóch wzrósł. Pełna korekta dała 54,75 cm przy 23 przesunięciach historii. W [36 lotach kontrolnych](control.json) bez skoku ciśnienia nie było alarmów. Dla każdego z dziewięciu ziaren wszystkie cztery warianty dały identyczne wyniki.

We wszystkich **376 lotach** minimalna odległość pozioma wyniosła 3,109 m przy wymaganych 3 m. Od 5 s wysokość pozostawała w otwartym przedziale 1,8–3,4 m. Nie wystąpił FOLLOW przy niespełnionym warunku wysokości. Wynik dotyczy jednej sceny w symulatorze.

## Jak działa korekta

Przy `ekf_guard` filtr IMU/GPS pracuje równolegle z filtrem używającym barometru. Eksperyment zachowuje położenie i orientację z zapasowego filtra z chwili ekspozycji. Po wykryciu awarii można dzięki temu przeliczyć punkt XY z tych samych kątów kamery. Obraz jest dostępny dopiero po opóźnieniu detekcji. Danych o pozycji syntetycznej postaci używamy wyłącznie do oceny po zakończeniu lotu.

| Wariant | Co zmienia się po alarmie |
|---|---|
| `baseline` | Jak w [wersji 1.7](../v1.7/README.md), każda detekcja korzysta z pozycji podawanej w chwili ekspozycji przez aktywny wtedy filtr. |
| `pending` | Dla spóźnionej detekcji sprzed alarmu używamy zapisanej pozycji zapasowego filtra. |
| `aligned` | Oprócz przeliczenia spóźnionych detekcji przy kolejnej aktualizacji przesuwamy dotychczasową estymatę XY o różnicę obu projekcji ostatniego przyjętego zdjęcia. |
| `on_reject` | Przesuwamy estymatę tylko dla pary zdjęć po obu stronach przełączenia, gdy zwykła prognoza przekracza próg odrzucenia. Filtr ponownie sprawdza ten sam próg po korekcie. |

Korekta nie zmienia prędkości zapisanej w filtrze. Zwykła aktualizacja pozycji i prędkości następuje dopiero po przyjęciu pomiaru. Bufor przechowuje pozycje krócej niż 800 ms. Przy braku poprawnej projekcji zapasowej obowiązuje pierwotny pomiar. Nadal wymagana jest odpowiednia wysokość, prawidłowa geometria promienia i zgodność dwóch obserwacji. Próg odrzucenia wynosi `0,85 + 1,65 × Δt` m dla odstępu Δt w sekundach. To uproszczona reguła, bez probabilistycznej kalibracji niepewności.

## Dwie powtórki znanych błędów

| Próba | Odstęp zdjęć | Odchylenie przed i po korekcie warunkowej | Próg | Powrót do stabilnego FOLLOW |
|---|---:|---:|---:|---:|
| 1350, 1 odczyt | 310 ms | [1,380](1350-n1-baseline.csv) → [0,501 m](1350-n1-on_reject.csv) | 1,3615 m | 780 → 200 ms |
| 1353, 4 odczyty | 250 ms | [1,563](1353-n4-baseline.csv) → [0,511 m](1353-n4-on_reject.csv) | 1,2625 m | 510 → 330 ms |

W 1350 przełączenie w 7,60 s rozdzieliło zdjęcia z 7,50 i 7,81 s. W 1353 nastąpiło w 7,80 s, między zdjęciami z 7,75 i 8,00 s. Przeliczenie samego spóźnionego zdjęcia zmniejszyło błąd względem postaci odpowiednio z 1,158 do 0,405 m i z 1,729 do 0,610 m. Korekta warunkowa działa później, przy porównaniu obu pomiarów. W pozostałych dwóch ustawieniach czas powrotu się nie zmienił. [16 lotów referencyjnych](reference.csv) nie wchodzi do oceny na nowych ziarnach.

## Protokół

- Każdy lot trwał 12 s w symulatorze MuJoCo 3.8.1 z modelem Crazyflie 2.x, regulatorem PID (0,85 / 0,70 / 1,20), pojedynczą syntetyczną postacią i detektorem kamizelki na renderowanych obrazach RGB. Kamera `resume` pracowała z bazową częstotliwością 4 Hz, bez wyłączenia obrazu. W nowych lotach wystarczał jeden odczyt potwierdzający wysokość.
- Wprowadzono wiatr, szum i zanik GPS od 6 do 7,5 s. Błąd barometru trwał od 6,5 do 11 s. Sygnał o wysokości docierał po 10 ms, detekcja po 40–280 ms w krokach 10 ms. Warianty dzieliły wymuszenia i wylosowane opóźnienie dla danego ziarna i chwili ekspozycji.
- [Pierwsza seria](flights.csv) obejmuje ziarna 1458–1484, [druga](validation.csv) ziarna 1485–1511. Obie mają błąd +40 cm. Wariant warunkowy powstał po analizie pierwszej serii, przed analizą drugiej. [Ujemny błąd −40 cm](down.csv) i [kontrola bez skoku](control.csv) powtarzają odpowiednio 27 i 9 ziaren z pierwszej serii. Są to testy wrażliwości.
- Od 5 s liczymy udział FOLLOW, RMSE wysokości i RMSE odchylenia poziomego odstępu od 4 m. `xy_pairs` zlicza aktualizacje filtra z nowym zdjęciem od 5 s i prawidłową poprzednią obserwacją. `crossing` wymaga, żeby wcześniejsze zdjęcie wykonano przed przełączeniem, a drugie w chwili przełączenia lub później. Zmiana decyzji filtra może zmienić dalsze zdjęcia i liczbę par. `stable_s` mierzymy od odblokowania wysokości do początku 0,5 s nieprzerwanego FOLLOW.
- `post_error_m` to średnia odległość przefiltrowanej pozycji XY od prawdziwej pozycji postaci w chwili ekspozycji, dla przyjętych aktualizacji w pierwszej sekundzie od przełączenia. Brak wyniku pozostaje pusty. Każdy lot z wynikiem waży tyle samo, choć liczba przyjętych aktualizacji może się różnić. Przedziały 95% dla średniej różnicy względem bazy liczymy metodą bootstrap na parach lotów, losując całe ziarna 10 000 razy z generatorem NumPy `default_rng(1458)`. Są orientacyjne, szczególnie przy małej liczbie interwencji.

## Odtwarzanie i weryfikacja

`make benchmark-switch JOBS=4` zapisuje dane w `reports/switch/`. [Instrukcja Compose](../experiments.md#korekta-pozycji-po-przełączeniu-ekf) opisuje krótsze uruchomienie. [Algorytm](../../drone_lab/switch_tracker.py) działa tylko w [eksperymencie](../../drone_lab/switch_eval.py). [Testy regresji](../../tests/test_switch.py) obejmują wygaśnięcie danych, utratę śledzenia, błędną projekcję, ponowną kontrolę progu i odtworzenie próby 1350.

W izolowanym kontenerze ROS 2 Lyrical po kompilacji pakietu przeszło 106 testów. Sprawdzono cztery konfiguracje Compose. W 16 powtórkach referencyjnych porównano wyniki i zdarzenia filtra między lokalnym Pythonem 3.12 a Pythonem 3.14 w kontenerze. Czasy i decyzje były zgodne. Maksymalna różnica odchylenia od prognozy wyniosła 1,04 × 10⁻⁷ m. Cztery loty bazowe odtworzyły wszystkie 35 wspólnych pól z wersji 1.7. Sprawdzono kompletność 376 unikalnych zestawów parametrów i zgodność podsumowań z CSV.

## Dziennik badań

Sprawdzono abstrakty i historię wersji autorów w arXiv 25 grudnia 2026. Podano daty pierwszego zgłoszenia. Są to preprinty. Badamy prostą korektę geometryczną, bez treningu modeli AI.

| Źródło pierwotne | Związek z doświadczeniem |
|---|---|
| [Xu i in., ZeroSync, 23.12.2026](https://arxiv.org/abs/2612.39182v1) | Autorzy uczą dopasowania czasowego przez kontrolowane przesunięcia. U nas osobno zapisujemy czas wykonania i dostarczenia zdjęcia. |
| [Zhang i in., VIStream, 02.12.2026](https://arxiv.org/abs/2612.04142v1) | Łączenie geometrii obrazu i pomiarów inercyjnych wymaga spójności pozycji. Porównujemy dwie projekcje tej samej obserwacji. |
| [Ando i in., SplatTether, 26.11.2026](https://arxiv.org/abs/2611.35452v1) | Model przewiduje kowariancje i waży błędy reprojekcji. W naszej prostszej metodzie sprawdzamy odchylenie od prognozy i rzeczywisty błąd pozycji osobno. |
| [Guo i in., Physics-informed Anomaly Detection for Unmanned Aerial Vehicles, 24.12.2026](https://arxiv.org/abs/2612.40285v1) | Autorzy badają wykrywanie anomalii przy różnym szumie. Zachowujemy ten sam detektor i porównujemy skutki jego alarmu dla obu znaków błędu. |
| [Hong i in., IC², 23.12.2026](https://arxiv.org/abs/2612.38689v1) | Planowanie korzysta z kierunku rozbieżności obrazu. W naszym eksperymencie kierunek przesunięcia wynika z różnicy dwóch projekcji XY. |
| [Yuceel i in., TrackMotif, 23.12.2026](https://arxiv.org/abs/2612.38358v1) | Autorzy badają uogólnienie na nowe trasy mikrodrona. Oddzielamy powtórki wybranych błędów od oceny na nowych ziarnach. Trasa postaci jest wspólna. |
| [Bose i in., FACT, 10.12.2026](https://arxiv.org/abs/2612.17272v1) | W symulacji planowania MPPI przykład awarii pomaga wykryć błędne dane. Dwa znane przypadki wykorzystaliśmy do diagnozy i testów regresji. |
| [Lei i in., WARP, 02.12.2026, wersja 2 z 12.12.2026](https://arxiv.org/abs/2612.03394v2) | Estymacja zaburzeń wymaga odróżnienia wpływu modelu od sił zewnętrznych. Porównujemy stabilizację przy wspólnych podmuchach i nastawach PID. |

**Następny eksperyment** sprawdzi, jak zachowana po korekcie prędkość postaci wpływa na błąd odstępu. Porównamy prognozę pozycji i polecenia przyspieszenia przez sekundę po korekcie w 1474, 1489 i 1502 oraz na nowych ziarnach. Oddzielnie zmierzymy czas FOLLOW, RMSE odstępu i najmniejszy dystans przy tych samych ograniczeniach.
