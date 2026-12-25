# Czy po korekcie pozycji warto zmienić prędkość postaci w filtrze?

25 grudnia 2026 UTC · ROS 2 Lyrical LTS · MuJoCo · syntetyczne RGB

**Pozostawiamy prędkość wyznaczoną przez filtr.** Przy błędzie barometru +40 cm usunięcie składowej prędkości w kierunku korekty zmniejszyło średni błąd odstępu w pierwszej sekundzie z 27,46 do 24,32 cm. Przy −40 cm efekt wyniósł poniżej 1 mm, a w próbie 1588 pojawiła się dodatkowa przerwa w śledzeniu trwająca 590 ms. Nowe warianty działają wyłącznie w eksperymencie.

## Wyniki na nowych ziarnach

Przy dodatnim błędzie barometru doszło do 49 przełączeń EKF i 8 przyjętych korekt na 54 loty bazowe. Przy ujemnym błędzie było 50 przełączeń i 17 korekt na te same 54 ziarna. Poniżej podajemy średnie z lotów z korektą. Błędy to RMSE w centymetrach, skok to zmiana zadanego przyspieszenia XY w m/s² w chwili korekty.

| Barometr | Wariant | Pozycja postaci, 1 s | Odstęp, 1 s | Odstęp, 5–12 s | Skok | FOLLOW, 5–12 s |
|---|---|---:|---:|---:|---:|---:|
| +40 cm | Baza | 40,13 | 27,46 | 25,44 | 1,72 | 97,05% |
| +40 cm | Zerowanie | 48,38 | 24,48 | 23,17 | 1,69 | 97,05% |
| +40 cm | Projekcja | 36,67 | 24,32 | 23,90 | 1,74 | 97,05% |
| +40 cm | Projekcja z limitem | 38,94 | 26,07 | 24,68 | 1,65 | 97,05% |
| −40 cm | Baza | 38,11 | 104,83 | 63,14 | 1,23 | 99,55% |
| −40 cm | Zerowanie | 54,78 | 107,68 | 62,48 | 1,64 | 99,55% |
| −40 cm | Projekcja | 36,48 | 104,76 | 63,13 | 1,23 | 99,06% |
| −40 cm | Projekcja z limitem | 36,73 | 104,76 | 63,17 | 1,23 | 99,06% |

Dla pozycji postaci dostępne było 7 pełnych okien przy +40 cm i 17 przy −40 cm. Pozostałe kolumny mają odpowiednio 8 i 17 porównań. Przy +40 cm średni RMSE prędkości zmalał z 0,585 m/s w bazie do 0,557 m/s po projekcji z limitem. Przy −40 cm najmniejszy wynik dała pełna projekcja (0,390 wobec 0,429 m/s). Lepsza estymacja prędkości nie zawsze pomagała zachować śledzenie.

![Różnice błędu utrzymania odstępu w ośmiu lotach z korektą](velocity.svg)

- **+40 cm.** Projekcja poprawiła odstęp w pierwszej sekundzie w 7 z 8 prób. Średnia zmiana wyniosła −3,15 cm z orientacyjnym przedziałem 95% od −8,03 do −0,37 cm. W okresie 5–12 s zmiana wyniosła −1,55 cm (od −6,02 do +1,96 cm). Po pominięciu próby 1575 w analizie wrażliwości otrzymujemy odpowiednio −0,79 i +0,37 cm. Wariant z limitem zmniejszył średni skok polecenia, ale w 5 z 8 prób go zwiększył.
- **−40 cm.** W pierwszej sekundzie średnia zmiana RMSE odstępu po projekcji wyniosła −0,07 cm (od −0,47 do +0,29 cm). W [próbie 1588](1588-events.csv) wszystkie warianty utrzymały FOLLOW przez tę sekundę. Dopiero w 10,56 s, czyli 1,82 s po korekcie, odchylenie pomiaru od prognozy osiągnęło 1,289 m przy progu 1,2625 m. W bazie wynosiło 1,206 m. Przy obu projekcjach filtr odrzucił detekcję, mimo prawidłowej wysokości. FOLLOW wrócił w 11,15 s.
- **Stabilizacja i limity.** W porównywanych grupach średni RMSE wysokości pozostał w zakresie 14,45–14,50 cm przy +40 cm oraz 18,26–18,28 cm przy −40 cm. W każdym wariancie wykonano odpowiednio 390 i 816 zdjęć. We wszystkich 207 lotach najniższy odstęp poziomy wyniósł 3,259 m przy minimum 3 m. Od 5 s wysokość mieściła się w otwartym przedziale 1,8–3,4 m. Nie wystąpił FOLLOW przy zablokowanej wysokości.

[+40 cm, dane](up.csv) · [Statystyki](up.json) · [−40 cm, dane](down.csv) · [Statystyki](down.json) · [Próby kontrolne](control.csv)

## Co zmienia się w filtrze

Wariant bazowy to [korekta warunkowa z wersji 1.8](../v1.8/README.md), uruchamiana wyłącznie w eksperymencie offline. Po zmianie estymatora wysokości filtr może jeszcze raz wyznaczyć pozycję postaci na podstawie wcześniejszego zdjęcia. Każdy wariant najpierw stosuje ten sam próg odrzucenia i tę samą aktualizację filtra alfa-beta. Dopiero po przyjęciu korekty zmienia się estymata prędkości postaci. Nie zmieniamy prędkości samej postaci w scenie.

| Wariant | Działanie po przyjęciu korekty położenia |
|---|---|
| `keep` | Zachowuje prędkość wyliczoną przez filtr. |
| `zero` | Zeruje obie składowe prędkości. |
| `project` | Usuwa składową równoległą do przesunięcia pozycji. Składowa prostopadła pozostaje bez zmian. |
| `bounded` | Ogranicza usuwaną składową do 0,3625 m/s. Przyjęto iloczyn 1,45 m/s² i nominalnego odstępu 0,25 s między zdjęciami. Jest to przybliżenie. Nie gwarantuje małego skoku przyspieszenia. |

W dwóch ostatnich wariantach dla wektora jednostkowego `u` w kierunku korekty odejmujemy od prędkości `v` wektor `(v · u) u`. W `bounded` ograniczamy wartość bezwzględną iloczynu skalarnego. Gdy kierunek jest nieokreślony, zachowujemy prędkość. Algorytm nie zna trajektorii postaci.

## Próby referencyjne i powtórki

W [próbach referencyjnych](reference.csv) 1474, 1489 i 1502 porównano cztery warianty. Po analizie pierwszych trzech wariantów w tych próbach dodano `bounded`. Przykładowo w 1489 skok przyspieszenia wynosił [0,06](1489-keep.csv), [1,89](1489-zero.csv), [1,52](1489-project.csv) i [1,32 m/s²](1489-bounded.csv). Ograniczenie zmiany prędkości złagodziło skok względem pełnej projekcji, ale pozostawiło go znacznie powyżej bazy. Wyników referencyjnych nie włączamy do tabeli nowych lotów.

[Powtórki 1552, 1575 i 1586](replays.csv) odtworzyły wyniki bazy i `project`. Plik zawiera pierwszy i ostatni krok okna oraz zmiany trybu, warunku wysokości lub czasu ostatniej detekcji. W 1586 korekta nastąpiła w 7,75 s. Blokada wysokości zatrzymała FOLLOW w 7,80 s. W obu wariantach warunek wysokości wrócił w 7,90 s, a FOLLOW w 8,08 s. Wszystkie cztery warianty utrzymały śledzenie przez 72 ze 100 kroków tego okna.

## Metoda i odtwarzanie

- Symulacja MuJoCo 3.8.1 trwała 12 s. Wykorzystano Crazyflie 2.x, PID (0,85 / 0,70 / 1,20), `ekf_guard`, kamerę `resume` z nominalną częstotliwością 4 Hz i detekcję kamizelki jednej syntetycznej postaci. Obraz RGB był dostępny przez cały lot. Zastosowano wiatr, zmienny szum i oświetlenie oraz zanik GPS od 6 do 7,5 s. Błąd barometru trwał od 6,5 do 11 s. Opóźnienia detekcji 40–280 ms losowano wspólnie dla tego samego czasu zdjęcia i ziarna.
- Dla obu znaków błędu użyto tych samych 54 ziaren 1539–1592. Najpierw uruchomiono `keep`. Jeśli filtr przyjął korektę, powtarzano lot w trzech pozostałych wariantach. W tabeli porównujemy tylko przypadki z korektą. Każdy wariant ma te same warunki, czas ekspozycji, moment korekty i prędkość wejściową. W próbach referencyjnych i kontrolnych zawsze uruchamiano komplet czterech wariantów.
- Okno obejmuje 100 kolejnych kroków po 10 ms, począwszy od kroku korekty. Po locie porównujemy pozycję przewidywaną przez filtr na chwilę sterowania oraz prędkość z dokładną trajektorią postaci. Przy niepełnym śledzeniu pomijamy RMSE pozycji i prędkości w tym oknie. Odstęp mierzymy również podczas przerw. Pole `jump_mps2` to norma różnicy zadanych przyspieszeń XY między krokiem korekty a poprzednim, po ograniczeniu prędkości i uwzględnieniu granicy toru. Nie jest to pomiar rzeczywistego przyspieszenia.
- RMSE odstępu dotyczy odległości poziomej od postaci względem zadanych 4 m. Oprócz okna sekundowego mierzymy okres od 5 do 12 s, podobnie jak udział FOLLOW i RMSE wysokości. Przedziały 95% dotyczą średniej różnicy względem `keep`. W każdej serii losujemy 10 000 razy ze zwracaniem całe pary prób, używając generatora NumPy `default_rng(1458)`. Mała liczba interwencji i wspólna trasa ograniczają wnioskowanie.

`make benchmark-velocity JOBS=4` zapisuje CSV i JSON w `reports/velocity/`. [Uruchomienie wybranej serii](../experiments.md#prędkość-postaci-po-korekcie-pozycji) · [Kod](../../drone_lab/velocity_eval.py) · [Testy](../../tests/test_velocity.py)

## Dziennik badań

25 grudnia 2026 UTC sprawdzono abstrakty autorów i daty pierwszych zgłoszeń w arXiv. Są to preprinty. W tej iteracji testujemy hipotezę geometryczną, bez treningu modeli AI.

| Źródło pierwotne | Wniosek dla projektu |
|---|---|
| [Gadzhiev i Morochko, Learned versus Kinematic Trajectory Prediction, 17.11.2026](https://arxiv.org/abs/2611.23198v1) | Przy rzadszych obserwacjach pieszych autorzy uzyskali dobry wynik modelu stałej prędkości. Dlatego porównujemy każdą zmianę z zachowaniem prędkości. |
| [Salehi i in., Robust Trajectory Prediction Under Sensing and V2X Noise, 18.11.2026](https://arxiv.org/abs/2611.28128v1) | Błędy estymacji ruchu wpływają na prognozy. Mierzymy oddzielnie błąd prędkości i położenia przy zaszumionych czujnikach. |
| [Shebly i in., Direction-Aware Kinematics-Conditioned Graph Hypernetwork, 30.11.2026](https://arxiv.org/abs/2611.41838v1) | Autorzy wykorzystują kierunkowe cechy ruchu. U nas prosty rzut pozwala oddzielić składową prędkości wzdłuż korekty od prostopadłej. |
| [Zhang i in., UniTWM, 24.12.2026](https://arxiv.org/abs/2612.40159v1) | Praca łączy bieżącą obserwację, prognozę i decyzje śledzenia. Sprawdzamy, czy trafniejsza prognoza poprawia utrzymanie odstępu w pętli sterowania. |
| [Wei i in., CRISP, 30.11.2026](https://arxiv.org/abs/2611.41122v1) | Autorzy badają niepewność całego horyzontu ruchu. W raporcie podajemy kompletność okna i niepewność średnich różnic. Nie kalibrowaliśmy obszarów predykcji. |
| [Jaffar i in., PiP-X revisited, 23.12.2026](https://arxiv.org/abs/2612.40079v1) | Planowanie ze sprzężeniem zwrotnym autorzy oceniają w powtarzanych symulacjach. U nas zmiana prognozy trafia do działającego regulatora w każdym locie. |
| [Kim i in., Deep State Space Model Predictive Control, 15.12.2026, wersja 2 z 16.12.2026](https://arxiv.org/abs/2612.24270v2) | Badanie predykcyjnego sterowania wielowirnikowcem w RotorPy motywuje pomiar reakcji regulatora. Utrzymujemy stałe nastawy PID, aby wyodrębnić wpływ estymaty prędkości. |
| [Ganguli i in., From Inference Accuracy to Closed-Loop Safety, 15.12.2026](https://arxiv.org/abs/2612.24608v1) | Opóźnienie zmienia wartość estymaty w sterowaniu. Porównujemy prognozę w chwili sterowania i rejestrujemy skok polecenia przyspieszenia. |

## Weryfikacja i kolejny eksperyment

Porównano 207 unikalnych lotów, w tym 78 przy +40 cm, 105 przy −40 cm, 12 referencyjnych i 12 kontrolnych bez wymuszonego skoku ciśnienia. W kontrolnych nie było alarmów i wyniki czterech wariantów w obrębie ziarna były identyczne. Trzy bazowe loty referencyjne odtworzyły wszystkie 22 wspólne pola z wersji 1.8. Dodatkowe powtórki diagnostyczne nie zwiększają liczby porównań.

W izolowanym kontenerze ROS 2 Lyrical po kompilacji pakietu przeszło 114 testów. Sprawdzono cztery konfiguracje Compose. Dla 12 lotów referencyjnych porównano wyniki i 1200 kroków sterowania w Pythonie 3.12 oraz w kontenerze z Pythonem 3.14. Czasy i tryby sterownika były zgodne. Maksymalna różnica minimalnego odstępu wyniosła 1,16 × 10⁻⁸ m.

**Następny eksperyment** obejmie trzy sekundy po korekcie. Sprawdzimy, czy wiek ostatniego pomiaru i rozrzut odchyleń od prognozy pozwalają wcześniej wykryć ryzyko kolejnej utraty FOLLOW. Użyjemy próby 1588 i nowych ziaren, mierząc liczbę przerw, fałszywe alarmy i najmniejszy odstęp bez zmiany progów bezpieczeństwa.
