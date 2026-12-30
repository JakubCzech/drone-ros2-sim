"""Draw drain P95 and extra shifts for 6, 7 and 8 ms with three readers."""
import csv
from math import ceil
from pathlib import Path

ROOT = Path(__file__).parent
BUDGETS = (6, 7, 8)
COLORS = {6: '#a3431a', 7: '#a3431a', 8: '#006b5f'}


def load(name):
    with (ROOT/(name+'.csv')).open(encoding='utf-8') as f:
        return list(csv.DictReader(f))


def p95(values):
    ordered = sorted(values)
    return ordered[ceil(.95*len(ordered))-1]


def main():
    dds = load('dds')
    flights = {(r['seed'], r['case'], r['fault'], r['policy']): r
               for r in csv.DictReader((ROOT.parent/'v1.18'/'flights.csv').open())}
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1100" height="460" viewBox="0 0 1100 460" role="img" aria-labelledby="title desc">',
           '<title id="title">Budżet 6, 7 i 8 ms przy trzech odbiorcach</title>',
           '<desc id="desc">Przy 6, 7 i 8 ms P95 wieku odczytu grupowego wynosi 50 ms. Tylko 8 ms nie dało dodatkowego przesunięcia zdjęcia.</desc>',
           '<rect width="1100" height="460" fill="white"/>',
           '<g font-family="DejaVu Sans, sans-serif">',
           '<text x="36" y="52" font-size="30" fill="#143348" font-weight="700">Czy 8 ms nadal usuwa zbędne zdjęcie?</text>',
           '<text x="36" y="88" font-size="18" fill="#405d70">90 sekwencji   /   trzej odbiorcy   /   jedno uruchomienie   /   ROS 2 Lyrical</text>',
           '<line x1="36" y1="112" x2="1064" y2="112" stroke="#d1dfe6" stroke-width="2"/>',
           '<text x="36" y="150" font-size="17" fill="#143348" font-weight="700">Budżet</text>',
           '<text x="280" y="150" font-size="17" fill="#143348" font-weight="700">P95 wieku drain [ms]</text>',
           '<text x="640" y="150" font-size="17" fill="#143348" font-weight="700">Dodatkowe przesunięcia</text>',
           '<text x="900" y="150" font-size="17" fill="#143348" font-weight="700">Brak HOLD</text>']
    for i, budget in enumerate(BUDGETS):
        y = 210+i*70
        group = [r for r in dds if int(r['budget_ms']) == budget and r['policy'] == 'drain']
        ages = [int(r['age_ms']) for r in group if r['age_ms']]
        extra = sum(r['shift'] == 'True' and
                    flights[r['seed'], r['case'], r['fault'], 'drain']['local_mode'] == 'FOLLOW'
                    for r in group)
        lost = sum(r['knows_hold'] == 'False' for r in group)
        color = COLORS[budget]
        width = p95(ages)*280/650
        svg.append(f'<text x="36" y="{y}" font-size="18" fill="{color}" font-weight="700">{budget} ms</text>')
        svg.append(f'<line x1="280" y1="{y-8}" x2="560" y2="{y-8}" stroke="#d1dfe6" stroke-width="2"/>')
        svg.append(f'<rect x="280" y="{y-17}" width="{width:.1f}" height="18" rx="3" fill="{color}"/>')
        svg.append(f'<text x="{288+width:.1f}" y="{y}" font-size="18" fill="{color}" font-weight="700">{p95(ages)}</text>')
        svg.append(f'<text x="640" y="{y}" font-size="18" fill="#143348">{extra}</text>')
        svg.append(f'<text x="900" y="{y}" font-size="18" fill="#143348">{lost} / 90</text>')
    svg += ['<line x1="36" y1="400" x2="1064" y2="400" stroke="#d1dfe6" stroke-width="2"/>',
            '<text x="36" y="436" font-size="17" fill="#143348" font-weight="700">P95 50 ms przy 6 i 7 ms nie wystarczyło, żeby uniknąć zbędnego zdjęcia.</text>',
            '</g></svg>\n']
    (ROOT/'confirm.svg').write_text('\n'.join(svg), encoding='utf-8')


if __name__ == '__main__':
    main()
