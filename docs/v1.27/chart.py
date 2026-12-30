"""Draw extra-shift classes from the 1.23-1.26 drain decisions."""
import csv
from pathlib import Path

ROOT = Path(__file__).parent
LABELS = (('missed', 'Pominięty krok decyzji'),
          ('stale_follow', 'FOLLOW na czas, ale stary'),
          ('wrong_mode', 'Inny tryb na czas'))


def main():
    rows = list(csv.DictReader((ROOT/'cases.csv').open()))
    counts = {key: sum(r['kind'] == key for r in rows) for key, _ in LABELS}
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="420" viewBox="0 0 1000 420" role="img" aria-labelledby="title desc">',
           '<title id="title">Przyczyny dodatkowych przesunięć w seriach 1.23–1.26</title>',
           f'<desc id="desc">Z {len(rows)} dodatkowych przesunięć {counts["missed"]} pominęło krok decyzji, {counts["stale_follow"]} zostawiło stary FOLLOW, a {counts["wrong_mode"]} przyjęło inny tryb na czas.</desc>',
           '<rect width="1000" height="420" fill="white"/>',
           '<g font-family="DejaVu Sans, sans-serif">',
           '<text x="36" y="52" font-size="28" fill="#143348" font-weight="700">Dlaczego kamera przesuwa zdjęcie za wcześnie?</text>',
           f'<text x="36" y="88" font-size="18" fill="#405d70">{len(rows)} przypadków   /   serie 1.23–1.26   /   odbiornik drain   /   lokalny FOLLOW</text>',
           '<line x1="36" y1="112" x2="964" y2="112" stroke="#d1dfe6" stroke-width="2"/>']
    for i, (key, label) in enumerate(LABELS):
        y = 180+i*60
        width = 40+counts[key]*18
        svg.append(f'<text x="36" y="{y}" font-size="18" fill="#143348" font-weight="700">{label}</text>')
        svg.append(f'<rect x="360" y="{y-22}" width="{width}" height="28" fill="#a3431a"/>')
        svg.append(f'<text x="{370+width}" y="{y}" font-size="18" fill="#143348" font-weight="700">{counts[key]}</text>')
    svg += ['<line x1="36" y1="360" x2="964" y2="360" stroke="#d1dfe6" stroke-width="2"/>',
            '<text x="36" y="396" font-size="17" fill="#143348" font-weight="700">Większość zbędnych zdjęć powstała przy kroku decyzji wykonanym na czas.</text>',
            '</g></svg>\n']
    (ROOT/'causes.svg').write_text('\n'.join(svg), encoding='utf-8')


if __name__ == '__main__':
    main()
