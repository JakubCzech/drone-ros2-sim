# Kiedy odroczyć alarm o utracie FOLLOW?

26 grudnia 2026 UTC · ROS 2 Lyrical LTS · 234 loty w MuJoCo · syntetyczna postać

**Przy działającej kamerze oczekiwanie na wynik już wykonanego zdjęcia usunęło 7 z 7 fałszywych alarmów w 54 nowych lotach.** Przy całkowitym zaniku obrazu wariant `pending130` zachował 250 ms wyprzedzenia. Gdy zdjęcie wykonano, ale wynik zaginął, mediana wyprzedzenia zmalała do 120 ms. Monitor pozostaje eksperymentem offline. Sterownik, domyślna kamera i limit 800 ms są bez zmian.

![Fałszywe alarmy po powrocie kamery i czas na reakcję przy braku obrazu lub wyniku](expiry.svg)

## Wyniki po powrocie kamery

- **[Obraz z pełnym zestawem wyników](normal-alerts.csv).** Po powrocie kamery nie było kolejnej przerwy w FOLLOW. Siedem fałszywych alarmów z bazy poprzedziło przyjęcie nowszego pomiaru o 30–130 ms. Względem bazy wariant `pending130` dał o 12,96 mniej fałszywych alarmów na 100 lotów. Przedział 95% dla różnicy wyniósł od −25,93 do −3,70. W [18 próbach referencyjnych](reference-alerts.csv) z wersji 1.10 ten sam wariant zmniejszył liczbę fałszywych alarmów z 8 do 0.
- **[Jeden wynik zaginął](single.json).** Wszystkie warianty ostrzegły o 25 ponownych wygaśnięciach śladu. Liczba fałszywych alarmów zmalała z 21 do 15 dla `pending130`. Zmiana na 100 lotów wyniosła −11,11 z przedziałem od −22,22 do 0. W tych 15 przypadkach nowy pomiar dotarł 10–120 ms po odroczonym ostrzeżeniu.
- **[Dwa wyniki zaginęły](burst-losses.csv).** Wszystkie warianty wykryły 46 kolejnych wygaśnięć śladu. W pozostałych ośmiu lotach FOLLOW nie wznowił się przed utratą obu wyników, więc druga przerwa nie wystąpiła. Żaden wariant nie zgłosił fałszywego alarmu. Oczekiwanie nie przyniosło tu korzyści.
- **[Zasłonięcie postaci na jednej klatce](hidden-losses.csv).** Wystąpiło 46 ponownych przerw. Baza ostrzegła na czas w 2 przypadkach (110 i 130 ms przed przerwą), w 5 kolejnych za późno. Żaden z wariantów odroczenia nie zachował dwóch trafień. Dlatego nie włączamy odroczenia domyślnie.

**Co odróżnia niewidoczną postać od opóźnionej detekcji?** Porównaliśmy 54 pary lotów z widoczną i zasłoniętą postacią. Historia ekspozycji i przyjętych pomiarów była w każdej parze taka sama aż do nadejścia wyniku. Wszystkie 46 przerw po zasłonięciu przypadło na chwilę odbioru ujemnego wyniku. W próbie 1748 przy +40 cm alarm w 11,21 s okazał się [fałszywy przy widocznej postaci](normal-alerts.csv) i [trafny przy zasłoniętej](hidden-alerts.csv). Samo powiadomienie o zdjęciu nie pozwala rozróżnić tych dwóch przypadków.

**Opóźnienie powiadomienia.** W [serii bez strat](normal.json) przy opóźnieniu metadanych o 0, 10 i 150 ms wariant `pending130` nadal usuwał siedem fałszywych alarmów. Przy 160 ms lub braku powiadomienia wszystkie siedem wróciło. Po utracie jednego wyniku już 150 ms opóźnienia wystarczyło, żeby liczba fałszywych alarmów wróciła do 21. To zależność od konkretnej częstotliwości i fazy pracy kamery.

Ocenialiśmy wyłącznie alarmy bazujące na wieku pomiaru. W 54 nowych lotach przed wyłączeniem kamery wystąpiło też 11 przerw związanych z wysokością. Żaden z porównywanych wariantów ich nie przewidział. Wcześniejszy model regresji logistycznej z zapasowym EKF nie brał udziału w tym porównaniu.

## Co zmienia monitor

[Monitor wieku pomiaru](../../drone_lab/freshness.py) nie wydaje poleceń lotu. Pracuje co 10 ms, już po obsłudze dostarczonych wyników. Wykorzystuje wyłącznie aktualny stan śledzenia, czas ostatniej zaakceptowanej ekspozycji i znacznik najnowszego zgłoszonego zdjęcia. Nie zna przyszłego czasu dostarczenia ani wyniku detekcji.

- **Baza 1.10** ostrzega przy wieku 550 ms. Do nominalnego końca ważności pomiaru pozostaje 250 ms. Dla porównania wariant `fixed` zawsze czeka do 680 ms.
- **Oczekiwanie warunkowe** w chwili przekroczenia 550 ms sprawdza, czy kamera zgłosiła nowsze zdjęcie. Jeśli tak, czeka najwyżej do wcześniejszego z dwóch terminów. Pierwszy to 280 ms od wykonania nowego zdjęcia, drugi to 50, 100 lub 130 ms od progu bazowego. Przy braku zgłoszenia lub przekroczeniu terminu ostrzega od razu.
- Późniejsze powiadomienia nie mogą przesuwać ustalonego terminu. Tylko przyjęcie nowszego pomiaru odświeża ślad. Jeżeli wynik dotrze w ostatnim dopuszczalnym kroku, sterownik przetwarza go przed monitorem. Zakończenie FOLLOW zeruje stan monitora. Po alarmie ponowne uzbrojenie wymaga 100 ms poniżej progu albo utraty śladu.
- **Koszt błędnej decyzji zależy od przyczyny przerwy.** Limit 680 ms zostawia nominalnie 120 ms do wygaśnięcia śladu. Ujemny wynik detekcji albo blokada wysokości mogą przerwać FOLLOW wcześniej. Monitor nie daje gwarancji wyprzedzenia dla tych przyczyn.

[Implementacja eksperymentu](../../drone_lab/expiry_eval.py) · [Testy](../../tests/test_expiry.py) · [Uruchomienie w Compose](../experiments.md#alarm-przy-opóźnionym-wyniku-kamery)

## Jak porównaliśmy warianty

W symulacji MuJoCo 3.8.1 jedna syntetyczna postać nosi kamizelkę. Crazyflie 2.x korzysta z PID (0,85 / 0,70 / 1,20), filtra `ekf_guard`, eksperymentalnej projekcji prędkości z 1.9 i kamery `resume` o nominalnej częstotliwości 4 Hz. Lot trwa 15,5 s. Sygnał GPS zanika od 6 do 7,5 s. Błąd barometru wynosi ±40 cm od 6,5 do 11 s. Ekspozycje ustają od 9,5 do 10,5 s. Opóźnienie wyniku to 40–280 ms, wspólne dla tego samego ziarna i chwili ekspozycji.

[Powtórzyliśmy 18 lotów z 1.10](reference.csv) na ziarnach 1674–1682. W czterech nowych seriach używamy tych samych 27 ziaren 1740–1766, po dwa znaki błędu na ziarno. Każdy monitor ocenia ten sam lot. Prób nie traktujemy jako niezależnych powtórzeń między seriami. W porównaniach z bazą losujemy ze zwracaniem całe pary ze wspólnym ziarnem 10 000 razy. Przedziały percentylowe 95% mają charakter orientacyjny.

Utrata wyniku oznacza, że kamera wykonała zdjęcie, ale wynik nigdy nie trafił do sterownika. W 10 z 54 lotów rytm kamery przesunął się po wcześniejszej blokadzie wysokości. Pierwsza wersja testu pomijała w nich wstrzyknięcie awarii. Poprawiliśmy symulator prób tak, aby wybrać faktyczną ekspozycję w przedziale [11,00 s, 11,25 s), a w wariancie z dwiema stratami także w [11,25 s, 11,50 s). Powtórzyliśmy 20 dotkniętych tym przypadków. Pierwotne nieudane próby są wyłączone z zestawienia. W serii `hidden` zdjęcie z pierwszego przedziału nie zawiera widocznej postaci, a wynik dociera normalnie.

Zachowaliśmy [definicję trafienia z 1.10](../v1.10/README.md). Pierwszy alarm 100–500 ms przed kolejnym wyjściem z FOLLOW jest trafny. Przy wyprzedzeniu poniżej 100 ms jest spóźniony. Bez przerwy przez 500 ms jest fałszywy. Mediana uwzględnia tylko trafienia. Liczymy alarmy i przerwy w przedziale [5 s, 15 s). Dodatkowe 0,5 s pozwala sprawdzić koniec okna. W grupach `blackout` i `recovery` zliczamy przerwy według chwili utraty FOLLOW, a fałszywe alarmy według chwili zgłoszenia. Grupa `recovery` zaczyna się w 10,50 s.

## Dziennik badań z 26.12.2026

Sprawdziliśmy metadane, daty pierwszych zgłoszeń i abstrakty autorów w arXiv. Poniższe odnośniki wskazują na pierwsze wersje preprintów. Wyniki w tabelach pochodzą z własnego eksperymentu w MuJoCo.

| Źródło | Znaczenie dla eksperymentu |
|---|---|
| [Banerjee i Ulukus, Fundamental Tradeoffs in Sampling, Transmission and Information Freshness, 26.11.2026](https://arxiv.org/abs/2611.36546v1) | Autorzy rozdzielają próbkowanie, transmisję i opóźnioną informację zwrotną. Osobno symulujemy brak zdjęcia i utratę wyniku. |
| [Baykal i in., Scheduling Cloud DNN Inference in Autonomous CPS, 22.12.2026](https://arxiv.org/abs/2612.37979v1) | Spóźniona predykcja dotyczy wcześniejszego stanu. Wiek liczymy od ekspozycji i sprawdzamy także czas pozostający na reakcję. |
| [Y. Hong i in., NUDGE, 23.12.2026](https://arxiv.org/abs/2612.38437v1) | Autorzy korygują opóźnione działanie z użyciem bieżącej informacji. Tu ograniczyliśmy zmianę do terminu alarmu. |
| [Xiao i Hsu, Adaptability-Aware Task and Motion Planning, 21.12.2026](https://arxiv.org/abs/2612.35510v1) | Planowanie przy niepewności zależy od możliwości uzyskania nowych pomiarów. Sprawdziliśmy także przypadek, gdy oczekiwany pomiar nigdy nie nadchodzi. |
| [Marques i Berenson, CLAMPS, 11.12.2026](https://arxiv.org/abs/2612.17805v1) | Autorzy kalibrują niepewność w zależności od trybu kontaktu. W naszym teście raportujemy oddzielne wyniki dla różnych przyczyn przerw. Nie stosujemy kalibracji konforemnej. |
| [H. Hong i in., IC², 23.12.2026](https://arxiv.org/abs/2612.38689v1) | Autorzy ograniczają liczbę prognoz modelu świata w nawigacji wizyjnej. Sprawdzamy, co można wywnioskować z samego powiadomienia o zdjęciu, bez dodatkowej inferencji. |
| [Harandi, Adaptive Interconnection and Damping Assignment for a Class of UAVs, 23.12.2026](https://arxiv.org/abs/2612.40033v1) | Praca bada adaptacyjną stabilizację w zawisie. Dla porównywalności ostrzeżeń utrzymaliśmy stały PID i sprawdziliśmy wysokość. |
| [Silvetti-Schmitt i in., Exploiting Continuous and Morphological Symmetries for Learning Quadrotor Dynamics, 23.12.2026](https://arxiv.org/abs/2612.39153v1) | Symetrie mogą pomóc w uczeniu dynamiki drona. Tu pozostawiliśmy niezmieniony model dynamiki, aby wyodrębnić wpływ opóźnienia. |
| [Singh, Simulator-to-Simulator Gap of Learned Quadrotor Swarms, 21.12.2026](https://arxiv.org/abs/2612.34739v1) | Różnice sterowników i symulatorów mogą zmienić wyniki. Wnioski dotyczą wariantu CF2X w MuJoCo i wymagają osobnej oceny dla Gazebo. |

Dodatkowy przegląd miar aktualności informacji przygotowali [Liyanaarachchi i Ulukus, Timeliness, 23.12.2026](https://arxiv.org/abs/2612.39811v1).

## Weryfikacja i kolejny eksperyment

W 234 lotach minimalny odstęp poziomy wyniósł 3,160 m przy wymaganym minimum 3 m. Od 5 s wysokość pozostawała w otwartym przedziale 1,8–3,4 m. Nie odnotowaliśmy FOLLOW przy zablokowanej wysokości. Eksperyment ocenia jakość ostrzeżeń i nie mierzy poprawy sterowania.

Dla 18 lotów referencyjnych odtworzyliśmy 21 wspólnych pól raportu z 1.10, wszystkie 26 alarmów bazowych i 18 przerw. Niezależne przeliczenie na podstawie ciągów ekspozycji i zaakceptowanych pomiarów potwierdziło czasy oraz klasyfikacje alarmów w pięciu seriach. Do chwili wprowadzenia awarii każda próba miała ten sam przebieg wejść monitora co odpowiadający jej lot bez awarii.

**Rozdzielczość czasu.** Z 305 wygaśnięć śladu 264 nastąpiły po 800 ms, a 41 po 810 ms. Sterownik porównuje różnicę dwóch czasów w sekundach z 0,8. Przykładowo w próbie 1747 różnica 11,60 − 10,80 po zaokrągleniu binarnym jest nieznacznie mniejsza niż 0,8. Próg zadziałał w kolejnym kroku. Liczymy tu zdarzenia we wszystkich seriach, w tym powtórki tych samych warunków przed powrotem obrazu.

**Powtarzalność.** Pełną serię wykonaliśmy z Pythonem 3.12.14. W odizolowanym kontenerze ROS 2 Lyrical z Pythonem 3.14.4 przeszły 143 testy, w tym 13 nowych. Sprawdziliśmy też cztery konfiguracje Compose. W obu środowiskach używaliśmy MuJoCo 3.8.1, NumPy 2.3.5 i OpenCV 4.13.0.

Osobny test zgodności liczbowej przekroczył próg bezwzględny 10⁻⁵ w 8 z 18 lotów referencyjnych. [Różnice wartości w kontenerze względem serii głównej](portability.csv) dotyczą miar ruchu. Największe różnice to 0,00158 m/s dla maksymalnej prędkości poziomej i 0,224 mm dla bocznego RMSE. W powtórce tych ośmiu lotów w kontenerze wyniki były identyczne z pierwszym uruchomieniem w kontenerze. Nie ustaliliśmy przyczyny różnic między środowiskami. We wszystkich 27 900 krokach zgadzały się sygnały wejściowe monitora. Czasy, statusy alarmów i przerwy były identyczne.

**Następny eksperyment.** Porównamy obecną kontrolę wieku pomiaru z porównaniem całkowitoliczbowych znaczników czasu. Sprawdzimy granicę 800 ms, w tym dostarczenie wyniku dokładnie na granicy, udział czasu w FOLLOW i minimalny odstęp. Cel to wyeliminowanie opóźnionych wygaśnięć bez przedwczesnych blokad.
