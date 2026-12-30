"""Draw late-callback classes for extra drain shifts."""
import csv
from pathlib import Path

ROOT = Path(__file__).parent
LABELS = (('late', 'Był spóźniony odczyt'),
          ('skipped_only', 'Tylko pominięty krok'),
          ('neither', 'Bez spóźnienia i bez pominięcia'))


def main():
    rows = [r for r in csv.DictReader((ROOT/'late.csv').open()) if r['extra'] == 'True']
    counts = {key: sum(r['kind'] == key for r in rows) for key, _ in LABELS}
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="420" viewBox="0 0 1000 420" role="img" aria-labelledby="title desc">',
           '<title id="title">Spóźnione odczyty przy dodatkowych przesunięciach</title>',
           f'<desc id="desc">Z {len(rows)} dodatkowych przesunięć {counts["late"]} miało spóźniony odczyt, {counts["skipped_only"]} tylko pominięty krok, a {counts["neither"]} żadnego z tych śladów.</desc>',
           '<rect width="1000" height="420" fill="white"/>',
           '<g font-family="DejaVu Sans, sans-serif">',
           '<text x="36" y="52" font-size="28" fill="#143348" font-weight="700">Czy wiadomość przyszła po terminie?</text>',
           f'<text x="36" y="88" font-size="18" fill="#405d70">{len(rows)} dodatkowych przesunięć   /   serie 1.25 i 1.26   /   odbiornik drain</text>',
           '<line x1="36" y1="112" x2="964" y2="112" stroke="#d1dfe6" stroke-width="2"/>']
    for i, (key, label) in enumerate(LABELS):
        y = 180+i*60
        width = 40+counts[key]*16
        svg.append(f'<text x="36" y="{y}" font-size="18" fill="#143348" font-weight="700">{label}</text>')
        svg.append(f'<rect x="430" y="{y-22}" width="{width}" height="28" fill="#a3431a"/>')
        svg.append(f'<text x="{440+width}" y="{y}" font-size="18" fill="#143348" font-weight="700">{counts[key]}</text>')
    svg += ['<line x1="36" y1="360" x2="964" y2="360" stroke="#d1dfe6" stroke-width="2"/>',
            '<text x="36" y="396" font-size="17" fill="#143348" font-weight="700">Dwa zbędne zdjęcia nie miały ani spóźnionego odczytu, ani pominiętego kroku.</text>',
            '</g></svg>\n']
    (ROOT/'late.svg').write_text('\n'.join(svg), encoding='utf-8')


if __name__ == '__main__':
    main()
