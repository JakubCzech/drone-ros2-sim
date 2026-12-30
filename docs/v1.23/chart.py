"""Draw extra drain shifts across three 8 ms repeats."""
import csv
from pathlib import Path

ROOT = Path(__file__).parent


def extras(path):
    flights = {(r['seed'], r['case'], r['fault'], r['policy']): r
               for r in csv.DictReader((ROOT.parent/'v1.18'/'flights.csv').open())}
    rows = list(csv.DictReader((path/'dds.csv').open()))
    drain = [r for r in rows if r['policy'] == 'drain']
    extra = sum(r['shift'] == 'True' and
                flights[r['seed'], r['case'], r['fault'], 'drain']['local_mode'] == 'FOLLOW'
                for r in drain)
    skipped = sum(int(r['skipped']) for r in drain)
    return extra, skipped


def main():
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="420" viewBox="0 0 1000 420" role="img" aria-labelledby="title desc">',
           '<title id="title">Trzy powtórzenia budżetu 8 ms</title>',
           '<desc id="desc">Dwa uruchomienia nie dały dodatkowego przesunięcia. Trzecie dało cztery, przy większej liczbie pominiętych kroków.</desc>',
           '<rect width="1000" height="420" fill="white"/>',
           '<g font-family="DejaVu Sans, sans-serif">',
           '<text x="36" y="52" font-size="30" fill="#143348" font-weight="700">Czy 8 ms zawsze wystarcza?</text>',
           '<text x="36" y="88" font-size="18" fill="#405d70">3 uruchomienia   /   90 sekwencji   /   trzej odbiorcy   /   ROS 2 Lyrical</text>',
           '<line x1="36" y1="112" x2="964" y2="112" stroke="#d1dfe6" stroke-width="2"/>',
           '<text x="36" y="150" font-size="17" fill="#143348" font-weight="700">Uruchomienie</text>',
           '<text x="280" y="150" font-size="17" fill="#143348" font-weight="700">Dodatkowe przesunięcia</text>',
           '<text x="620" y="150" font-size="17" fill="#143348" font-weight="700">Pominięte kroki drain</text>']
    for i, name in enumerate(('run1', 'run2', 'run3')):
        extra, skipped = extras(ROOT/name)
        y = 210+i*60
        color = '#006b5f' if extra == 0 else '#a3431a'
        svg.append(f'<text x="36" y="{y}" font-size="18" fill="{color}" font-weight="700">{name}</text>')
        svg.append(f'<text x="280" y="{y}" font-size="18" fill="{color}" font-weight="700">{extra}</text>')
        svg.append(f'<text x="620" y="{y}" font-size="18" fill="#143348">{skipped}</text>')
    svg += ['<line x1="36" y1="360" x2="964" y2="360" stroke="#d1dfe6" stroke-width="2"/>',
            '<text x="36" y="396" font-size="17" fill="#143348" font-weight="700">P95 wieku drain pozostał 50 ms we wszystkich trzech seriach.</text>',
            '</g></svg>\n']
    (ROOT/'repeat.svg').write_text('\n'.join(svg), encoding='utf-8')


if __name__ == '__main__':
    main()
