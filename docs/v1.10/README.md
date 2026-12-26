# Czy dron może ostrzec przed utratą FOLLOW?

26 grudnia 2026 UTC · ROS 2 Lyrical LTS · 292 loty MuJoCo · wyłącznie syntetyczne postacie

**Model z zapasowym EKF zmniejszył liczbę fałszywych alarmów z 18 do 9 względem prostej prognozy IMU/GPS.** Oba warianty wykryły 12 z 29 przerw z medianą wyprzedzenia 200 ms. Tylko osiem trafień było wspólnych. Model pozostaje diagnostyką offline. Nie zmienia sterowania, progów bezpieczeństwa ani działania węzłów ROS 2.

## Wyniki na 54 nowych ziarnach

W [108 lotach testowych](test.csv) obraz z kamery był dostępny przez cały czas. W 27 lotach wystąpiło 29 przerw. W 26 przypadkach zadziałała blokada wysokości. W trzech filtr odrzucił pomiar pozycji postaci i żadna metoda tego nie przewidziała. Wszystkie trafienia dotyczyły wysokości.

![Porównanie sześciu metod na tych samych 108 lotach](warning.svg)

| Metoda | Trafienia / 29 | Mediana wyprzedzenia | Fałszywe alarmy | Spóźnione | Loty z alarmem wśród 81 bez przerw |
|---|---:|---:|---:|---:|---:|
| Wiek pomiaru | 0 | — | 0 | 0 | 0 |
| Historia XY | 2 | 285 ms | 16 | 0 | 9 |
| Aktywny EKF | 0 | — | 7 | 1 | 7 |
| Historia XY i aktywny EKF | 4 | 310 ms | 11 | 0 | 8 |
| Prognoza IMU/GPS | 12 | 200 ms | 18 | 2 | 5 |
| Model z zapasowym EKF | 12 | 200 ms | 9 | 1 | 4 |

W porównaniu z prognozą IMU/GPS model dawał średnio o 8,33 mniej fałszywych alarmów na 100 lotów. Orientacyjny przedział 95% dla różnicy wyniósł od −15,74 do −0,93. Dla trafień różnica wyniosła 0,00 na 100 lotów z przedziałem od −4,63 do +5,56. Wykonaliśmy 10 000 losowań ze zwracaniem, zachowując oba znaki błędu w ramach jednego ziarna. Mała liczba zdarzeń i jeden scenariusz ruchu ograniczają wniosek.

**Trzy sekundy po korekcie.** W 17 lotach z korektą wystąpiły trzy przerwy. Żadna metoda nie ostrzegła w tym oknie. W próbach 1686 i 1721 od odzyskania FOLLOW do następnej przerwy upłynęło odpowiednio 20 i 50 ms. Obu przerw nie dało się przewidzieć z wymaganym wyprzedzeniem 100 ms podczas aktywnego FOLLOW. Model z zapasowym EKF ostrzegł wcześniej o pierwszej przerwie w każdym z tych lotów. W próbie 1700 blokada wystąpiła 1,92 s po korekcie, mimo wystarczająco długiego czasu na ostrzeżenie.

[Wszystkie alarmy](test-alerts.csv) · [Przerwy i wyprzedzenia](test-losses.csv) · [Wyniki i przedziały](test.json)

## Próby kontrolne

- W [54 lotach bez wymuszonego skoku ciśnienia](control.csv) nie było przerw. Model z zapasowym EKF nie ostrzegł ani razu. Prosta prognoza dała [jeden fałszywy alarm](control-alerts.csv) w próbie 1722. Przed 6,5 s w każdym z 54 zestawów dane wejściowe były identyczne dla kontroli i obu znaków skoku. Kontrolę dodaliśmy po kalibracji, bez zmiany progów.
- W [18 powtórkach z wyłączeniem kamery](outage.csv) wszystkie metody wykryły wszystkie wygaśnięcia śladu z medianą wyprzedzenia 250 ms. Wystarczył wspólny warunek wieku. To ostrzeżenie o wygaśnięciu śladu już po zaniku obrazu. W [dzienniku alarmów](outage-alerts.csv) widać osiem fałszywych zgłoszeń metody `age` po powrocie obrazu i dziewięć metody `backup` w całym oknie.
- **Przyczyna ośmiu fałszywych alarmów.** Dla ziaren 1675, 1677, 1679 i 1680 przy obu znakach błędu ostatni zaakceptowany pomiar pochodził z 10,60 s. Alarm wystąpił w 11,15 s. Kolejne zdjęcie wykonano już w 11,00 s, ale wynik dotarł dopiero 40–90 ms po alarmie. Śledzenie pozostało aktywne.

## Dlaczego nie było ostrzeżenia w próbie 1588

W [próbie z projekcją prędkości](../v1.9/1588-events.csv) filtr odrzucił pomiar w 10,56 s, czyli 1,82 s po korekcie pozycji. Alarm musiałby wystąpić od 10,06 do 10,46 s. W tym czasie ostatni zaakceptowany obraz miał najwyżej 380 ms. Największe odchylenie w historii czterech ostatnich pomiarów osiągnęło 51,7% progu odrzucenia. W wariancie `keep`, który zachował FOLLOW, odchylenie dochodziło do 58,5%.

Dopiero pomiar dostarczony w 10,56 s przekroczył próg 1,2625 m. Błąd wyniósł 1,289 m w `project` i 1,206 m w `keep`. W `keep` pojawiły się dwa fałszywe ostrzeżenia, po jednym z `visual` i `joint`. W żadnym z czterech lotów referencyjnych nie przewidzieliśmy przerwy. Dwie wynikały z odrzucenia pomiaru XY, a dwie z blokady wysokości. W próbie 1586 druga blokada nastąpiła 50 ms po korekcie. W ocenie ograniczonej do trzech sekund po korekcie wymagane 100 ms wyprzedzenia było w tym przypadku nieosiągalne.

[Dane z powtórki](reference.csv) · [Przerwy](reference-losses.csv) · [Alarmy](reference-alerts.csv)

## Co mógł wiedzieć monitor

W [wersji 1.9](../v1.9/README.md) przy projekcji prędkości postaci wystąpiła dodatkowa przerwa w FOLLOW już po upływie pierwszej sekundy od korekty. Sprawdzamy, czy wiek obrazu i błędy prognozy położenia pozwalają rozpoznać taki problem wcześniej. Sygnał ostrzegawczy powstaje podczas odtwarzania danych, bez zmiany poleceń lotu.

| Metoda | Informacja dostępna w bieżącym kroku |
|---|---|
| `age` | Wiek od ekspozycji ostatniego przyjętego pomiaru osiąga 550 ms. Do limitu 800 ms pozostaje około 250 ms. |
| `visual` | Wiek pomiaru, maksimum i odchylenie standardowe ostatnich czterech przyjętych błędów prognozy XY oraz ich skumulowany nadmiar. |
| `height` | Zapas wysokości względem progu 2,21 m, prędkość opadania, odchylenie standardowe wysokości w aktywnym EKF oraz zapas za 250 ms w jednostkach niepewności. |
| `joint` | Wszystkie sygnały z `visual` i `height`. |
| `forecast` | Prosta ekstrapolacja zapasu na podstawie IMU/GPS o 250 ms przy stałej prędkości pionowej. Mniejszy zapas zwiększa ryzyko. |
| `backup` | Sygnały z `joint`, różnica wskazań filtrów, prognoza i niepewność IMU/GPS, wynik testu skoku ciśnienia ze znakiem oraz informacja o przełączeniu EKF. |

- Błąd XY dzielimy przez próg odrzucenia `0,85 + 1,65 Δt` w metrach, gdzie Δt oznacza czas między ekspozycjami w sekundach. Po nadejściu zaakceptowanego wyniku aktualizujemy sumę `max(0, suma + błąd względny − 0,35)`. Próbka odrzucona przez filtr nie może ostrzec przed własnym odrzuceniem. Po utracie FOLLOW historia jest zerowana.
- Przy prognozie aktywnej wysokości dzielimy zapas przez odchylenie standardowe z dolnym ograniczeniem 3 cm. Wynik ograniczamy do ±8. Przed przełączeniem IMU/GPS pracuje równolegle z filtrem barometrycznym. Po przełączeniu to aktywny filtr, różnica wskazań wynosi zero i pomijamy zamrożony wynik testu ciśnienia.
- W uczeniu było 53 337 kroków FOLLOW, w tym 574 z nadchodzącą przerwą. Wszystkie 14 przerw w tym zbiorze wynikało z blokady wysokości. Modele `visual`, `height`, `joint` i `backup` to regresje logistyczne ze standaryzacją wyłącznie na zbiorze uczącym i karą L2 o współczynniku 10, bez kary za wyraz wolny. Oceniamy kolejność wyników, bez założenia o poprawnej kalibracji prawdopodobieństw.
- Dla każdej metody poza `age` wybieramy próg na podstawie maksymalnego wyniku każdego z 44 lotów kalibracyjnych bez utraty FOLLOW między 5 a 15,5 s. Wymagamy ścisłego przekroczenia piątego najwyższego maksimum. Na tym zbiorze oznacza to najwyżej 4 loty z przekroczeniem. Nie jest to gwarancja dla innych lotów. Wszystkie warianty zachowują niezależny warunek wieku z `age`. Po alarmie potrzeba 100 ms poniżej obu progów lub utraty FOLLOW, aby ponownie uzbroić monitor.
- Najpierw sprawdziliśmy `age`, `visual`, `height` oraz `joint`. W kalibracji nie przewidziały żadnej z 11 przerw. Dodaliśmy `forecast` i `backup`, ponieważ przy przełączaniu EKF zapas wysokości może zmienić się skokowo. Zachowaliśmy pierwotne współczynniki i progi. Wszystkie warianty ustaliliśmy przed oceną zbioru testowego.

[Implementacja monitora](../../drone_lab/loss_warning.py) · [Eksperyment](../../drone_lab/risk_eval.py) · [Współczynniki i progi](models.json) · [Uruchomienie w Compose](../experiments.md#ostrzeżenia-przed-utratą-follow)

## Metoda pomiaru

Każdy lot trwał 15,5 s. Crazyflie 2.x w MuJoCo 3.8.1 śledził jedną syntetyczną postać z kamizelką. Sterownik pracuje z częstotliwością 100 Hz. Wykorzystuje PID z nastawami 0,85 / 0,70 / 1,20 i estymator `ekf_guard`. Kamera `resume` działa nominalnie z częstotliwością 4 Hz przy opóźnieniu 40–280 ms. Badamy wiatr, szum, przerwę GPS od 6 do 7,5 s oraz, poza kontrolą, błąd barometru ±40 cm od 6,5 do 11 s. W nowych próbach używamy eksperymentalnego wariantu `project` z 1.9. Informacje o scenariuszu, przyszłych pomiarach i stanie rzeczywistym symulatora nie trafiają do modelu.

| Seria | Ziarna | Loty | Przeznaczenie |
|---|---|---:|---|
| [Uczenie](train.json) | 1620–1646 | 54 | Dopasowanie modeli |
| [Kalibracja](calibration.json) | 1647–1673 | 54 | Wyznaczenie progów i decyzja o dodaniu sygnałów IMU/GPS |
| [Test](test.json) | 1674–1727 | 108 | Dwa znaki błędu na każde z 54 nowych ziaren |
| [Brak obrazu](outage.json) | 1674–1682 | 18 | Powtórzenie podzbioru testu z wyłączeniem kamery od 9,5 do 10,5 s |
| [Kontrola](control.json) | 1674–1727 | 54 | Te same ziarna bez wymuszonego skoku ciśnienia ani wyłączenia obrazu |
| [Referencja](reference.json) | 1565, 1586, 1588 | 4 | Znane przypadki z 1.9, w tym 1588 także z `keep` |

Zdarzeniem jest przejście z FOLLOW do innego trybu. Oceniamy alarmy w przedziale [5 s, 15 s). Dodatkowe pół sekundy na końcu lotu pozwala odróżnić brak zdarzenia od zdarzenia tuż za oknem oceny. Drugie zestawienie obejmuje trzy sekundy od przyjęcia korekty pozycji. Monitor nie resetuje się na początku tego okna. Zliczamy tylko alarmy i przerwy w tym samym oknie.

Pierwszy alarm od 100 do 500 ms przed najbliższą przerwą otrzymuje oznaczenie `hit`. Kolejne w tym przedziale to `repeat`. Ostrzeżenie z wyprzedzeniem poniżej 100 ms jest spóźnione (`late`). Brak przerwy przez 500 ms oznacza fałszywy alarm (`false`). Jeżeli przerwa wystąpi w horyzoncie prognozy, lecz poza ocenianym oknem, alarm otrzymuje oznaczenie `outside`. Mediana wyprzedzenia obejmuje tylko trafienia.

## Dziennik badań z 26.12.2026

Sprawdziliśmy abstrakty autorów i historię wersji w arXiv. Poniżej podajemy daty pierwszych zgłoszeń oraz daty sprawdzonych aktualizacji. To preprinty. Własny eksperyment sprawdza wybrane hipotezy w MuJoCo, bez odtwarzania wyników autorów.

| Źródło pierwotne | Wpływ na eksperyment |
|---|---|
| [Wu i in., Smoke Before Fire, 15.12.2026, wersja 3 z 22.12.2026](https://arxiv.org/abs/2612.24820v3) | ReSET gromadzi i zeruje oznaki awarii polityk wizyjno-językowych. Sprawdziliśmy prostą sumę odchyleń narastającą przy kolejnych pomiarach. |
| [Wen i in., When Visual Signals Fade, 21.12.2026](https://arxiv.org/abs/2612.35168v1) | Osłabienie sygnału wizualnego może towarzyszyć awarii. Wydzieliliśmy wariant korzystający tylko z historii pomiarów obrazu i błędów prognozy XY. |
| [Costa i in., Predicting What Matters, 23.12.2026](https://arxiv.org/abs/2612.38688v1) | Autorzy wiążą ryzyko prognozy z działaniem robota. Naszą etykietą jest rzeczywista utrata trybu w symulacji. |
| [Gebreyesus i in., Conformal Prediction for Reliable Visual Place Recognition, 16.12.2026](https://arxiv.org/abs/2612.26890v1) | Praca o kwantyfikacji niepewności w lokalizacji motywuje rozdzielenie kalibracji i oceny. Stosujemy próg empiryczny bez gwarancji konforemnej. |
| [Dao i Le, Actuator-Lag-Aligned Composite Learning, 26.11.2026, wersja 2 z 16.12.2026](https://arxiv.org/abs/2611.36724v2) | W adaptacyjnym sterowaniu dronem istotne jest opóźnienie napędu. W naszym pomiarze rozdzielamy czas ekspozycji od czasu dostępności wyniku i pozostawiamy stałe nastawy PID. |
| [Lai i in., Tube Certified Motion Planning, 09.12.2026](https://arxiv.org/abs/2612.14810v1) | Planowanie przy ograniczonych zakłóceniach uwzględnia możliwy błąd śledzenia. Mierzymy zapas do granicy wysokości. Ekstrapolacja nie daje certyfikatu bezpieczeństwa. |
| [Fang i in., MoRA-World, 24.12.2026](https://arxiv.org/abs/2612.40964v1) | Autorzy łączą generowanie obrazu z informacją przestrzenną. Tutaj porównujemy metody na tych samych powtarzalnych przebiegach fizyki i obrazu RGB. |
| [Yu i in., PalmEV, 03.12.2026](https://arxiv.org/abs/2612.05193v1) | W pracy o małym dronie percepcja zdarzeniowa działa przy ograniczonych zasobach. Nasz monitor przelicza historię odchyleń tylko po nadejściu nowej detekcji. |

## Weryfikacja i następny eksperyment

W 292 lotach minimalny odstęp poziomy wyniósł 3,167 m przy wymaganym minimum 3 m. Od 5 s wysokość pozostała w otwartym przedziale 1,8–3,4 m. Nie było FOLLOW przy zablokowanej wysokości. Monitor nie wpływał na lot, więc wyniki nie dowodzą poprawy stabilności sterownika.

Sprawdziliśmy 238 pierwotnych przebiegów przed dodaniem diagnostyki zapasowego filtra i po jej dodaniu. Zgodziły się metryki lotów, wcześniejsze wejścia monitora i momenty utraty FOLLOW. Powtórki nie zwiększają liczby lotów w zestawieniu. Cztery przypadki z 1.9 odtworzyły czasy przełączeń, korekt i RMSE odstępu w pierwszych 12 s. Niezależne przeliczenie alarmów ze śladów pomiarowych potwierdziło ich czasy dla wszystkich serii.

Pełne dane wygenerowaliśmy w MuJoCo z Pythonem 3.12. Sprawdziliśmy cztery konfiguracje Compose. W odizolowanym kontenerze ROS 2 Lyrical z Pythonem 3.14 zbudowaliśmy pakiet, uruchomiliśmy 130 testów i cztery loty referencyjne z zapisanymi modelami. Wszystkie testy przeszły. W 50 wierszach porównania czasy i klasyfikacje alarmów oraz przerw były zgodne. Maksymalna różnica minimalnego odstępu wyniosła 2,25 × 10⁻⁹ m.

**Następny eksperyment.** Na nowych ziarnach porównamy próg wieku 550 ms z krótkim odroczeniem alarmu, gdy kamera zgłosiła już wykonanie kolejnego zdjęcia. Sprawdzimy też przypadki, w których wynik tego zdjęcia nigdy nie dociera. Zmierzymy fałszywe alarmy po powrocie obrazu oraz odsetek przerw z wyprzedzeniem co najmniej 100 ms. Limit ważności śladu 800 ms pozostaje stały.
