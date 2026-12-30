"""Draw the budget comparison from the checked DDS tables."""
import csv
from math import ceil
from pathlib import Path

ROOT = Path(__file__).parent
POLICIES = (('latest', '1 miejsce, 1 odczyt', '#326282'),
            ('single', '4 miejsca, 1 odczyt', '#a3431a'),
            ('drain', '4 miejsca, do 4 odczytów', '#006b5f'),
            ('history', 'Jak wyżej + czas HOLD', '#006b5f'))
BUDGETS = (3, 5, 8)


def rows(name):
    with (ROOT/(name+'.csv')).open(encoding='utf-8') as f:
        return list(csv.DictReader(f))


def p95(values):
    ordered = sorted(values)
    return ordered[ceil(.95*len(ordered))-1]


def main():
    dds, ticks = rows('dds'), rows('ticks')
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1240" height="640" viewBox="0 0 1240 640" role="img" aria-labelledby="title desc">',
           '<title id="title">Czas na obsługę kolejki trybu w kroku 10 ms</title>',
           '<desc id="desc">Przy 8 ms odczyt do czterech wiadomości odzyskuje 95. percentyl wieku 50 ms z modelu. Przy 3 ms ten sam odbiornik zostaje przy 250 ms.</desc>',
           '<rect width="1240" height="640" fill="white"/>',
           '<g font-family="DejaVu Sans, sans-serif">',
           '<text x="36" y="52" font-size="32" fill="#143348" font-weight="700">Ile czasu potrzebuje odbiornik w kroku 10 ms?</text>',
           '<text x="36" y="90" font-size="19" fill="#405d70">90 sekwencji   /   3 budżety   /   naprzemienna kolejność   /   ROS 2 Lyrical</text>',
           '<line x1="36" y1="116" x2="1204" y2="116" stroke="#d1dfe6" stroke-width="2"/>',
           '<text x="36" y="156" font-size="18" fill="#143348" font-weight="700">Odbiornik</text>']
    for i, budget in enumerate(BUDGETS):
        x = 430+i*260
        svg.append(f'<text x="{x}" y="156" font-size="18" fill="#143348" font-weight="700">{budget} ms na krok</text>')
        svg.append(f'<text x="{x}" y="182" font-size="15" fill="#405d70">P95 wieku [ms]</text>')
        svg.append(f'<text x="{x+150}" y="182" font-size="15" fill="#405d70">Pominięte kroki</text>')
    for i, (policy, label, color) in enumerate(POLICIES):
        y = 230+i*80
        svg.append(f'<text x="36" y="{y}" font-size="17" fill="{color}" font-weight="700">{label}</text>')
        reader = 'drain' if policy == 'history' else policy
        for j, budget in enumerate(BUDGETS):
            group = [r for r in dds if r['policy'] == policy and int(r['budget_ms']) == budget]
            ages = [int(r['age_ms']) for r in group if r['age_ms']]
            missed = sum(int(r['missed']) for r in ticks
                         if r['reader'] == reader and int(r['budget_ms']) == budget)
            x = 430+j*260
            width = min(140, ages and p95(ages)*140/650)
            svg.append(f'<line x1="{x}" y1="{y-8}" x2="{x+140}" y2="{y-8}" stroke="#d1dfe6" stroke-width="2"/>')
            svg.append(f'<rect x="{x}" y="{y-17}" width="{width:.1f}" height="18" rx="3" fill="{color}"/>')
            svg.append(f'<text x="{x+width+8:.1f}" y="{y}" font-size="18" fill="{color}" font-weight="700">{p95(ages)}</text>')
            svg.append(f'<text x="{x+150}" y="{y}" font-size="18" fill="#143348">{missed}</text>')
    svg += ['<line x1="36" y1="530" x2="1204" y2="530" stroke="#d1dfe6" stroke-width="2"/>',
            '<text x="36" y="568" font-size="18" fill="#143348" font-weight="700">Przy 8 ms odczyt grupowy nie wykonał dodatkowego przesunięcia zdjęcia.</text>',
            '<text x="36" y="600" font-size="16" fill="#405d70">Pominięte kroki liczymy raz na odbiornik. Znacznik HOLD nie zmienia decyzji kamery.</text>',
            '</g></svg>\n']
    (ROOT/'budget.svg').write_text('\n'.join(svg), encoding='utf-8')


if __name__ == '__main__':
    main()
