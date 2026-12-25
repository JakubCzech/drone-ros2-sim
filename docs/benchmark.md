# Pomiar dystansu w symulacji

Uruchom w działającym zestawie Compose. Dla wariantu kompaktowego wstaw `--compact` zaraz po `./lab`. Program tworzy odrębną instancję MuJoCo, nie wysyła komend do uruchomionego sterownika. Czas obliczeń zależy od CPU.

```bash
./lab ros2 run drone_lab benchmark --detector vest --hz 10 --delay 0.1
./lab ros2 run drone_lab benchmark --detector yolox --hz 4 --delay 0.3
```

Program generuje klatki z kamery, wykrywa cel w RGB i przekazuje pomiar kontrolerowi po zadanym opóźnieniu w czasie symulacji. Ruch drona wynika z ciągu czterech wirników. Rzeczywista trajektoria postaci służy wyłącznie do obliczania statystyk. W celu zachowania powtarzalności częstotliwość i opóźnienie są symulowane. Test nie mierzy czasu inferencji na sprzęcie użytkownika.

## Przykładowy przebieg

Czas trwania 24 s, odstęp zadany 4 m, wysokość 2,6 m, boczna siła 0,032 N przez 0,4 s od 6. i 18. sekundy. Ruch postaci w osi Y jest sinusoidalny. Liczba detekcji obejmuje czas od 5. sekundy, a statystyki lotu od 8. sekundy do końca próby. Każdy wiersz odpowiada jednemu przebiegowi.

| Wariant | Detekcje | Średni błąd bezwzględny odległości XY | Zakres odległości XY | Średnia bezwzględna różnica Y |
|---|---:|---:|---:|---:|
| Kamizelka, 10 Hz, 100 ms | 190/190 | 0,057 m | 3,839–4,089 m | 0,380 m |
| YOLOX-S, 4 Hz, 300 ms | 76/76 | 0,107 m | 3,934–4,635 m | 0,887 m |

Dla obu przebiegów dron spędził cały oceniany odcinek w trybie FOLLOW. Różne opóźnienia i częstotliwości uniemożliwiają przypisanie różnicy wyłącznie detektorom. Wyniki dotyczą jednej syntetycznej sceny, idealnej odometrii i jednego modelu postaci.

## Interpretacja pliku JSON

- `range_mae_m` to średnia z wartości bezwzględnej różnicy między faktyczną odległością poziomą a nastawą.
- `lateral_mae_m` mierzy rozbieżność pozycji wzdłuż pasa. Może być duża nawet przy małym błędzie dystansu.
- `follow_fraction` to udział kroków z potwierdzonym śledzeniem. Wartość poniżej 1 może wynikać z utraty obrazu lub nieciągłości obserwacji.
- `max_alt_error_m` i `max_speed_m_s` to maksymalne odchylenie wysokości i prędkość pozioma w ocenianym odcinku.

Do próby utraty strumienia ustaw `--delay 0.9`. Kontroler powinien odrzucać wszystkie pomiary starsze niż limit i zwrócić `follow_fraction` równe 0. Test ukrywania pojedynczego celu w działającej symulacji opisano w [README](../README.md).
