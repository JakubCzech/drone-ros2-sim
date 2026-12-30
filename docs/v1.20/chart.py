"""Draw solo versus trio drain results from the checked tables."""
import csv
from math import ceil
from pathlib import Path

ROOT = Path(__file__).parent
ROWS = (('solo', 3, 'Jeden odbiornik, 3 ms', '#a3431a'),
        ('trio', 3, 'Trzej odbiorcy, 3 ms', '#a3431a'),
        ('solo', 8, 'Jeden odbiornik, 8 ms', '#006b5f'),
        ('trio', 8, 'Trzej odbiorcy, 8 ms', '#006b5f'))


def load(name):
    with (ROOT/(name+'.csv')).open(encoding='utf-8') as f:
        return list(csv.DictReader(f))


def p95(values):
    ordered = sorted(values)
    return ordered[ceil(.95*len(ordered))-1]


def main():
    dds, ticks = load('dds'), load('ticks')
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1100" height="520" viewBox="0 0 1100 520" role="img" aria-labelledby="title desc">',
           '<title id="title">Jeden odbiornik i trzech odbiorców przy 3 i 8 ms</title>',
           '<desc id="desc">Przy 8 ms odczyt grupowy osiąga P95 50 ms w obu układach. Przy 3 ms nawet jeden odbiornik zostaje przy 150 ms.</desc>',
           '<rect width="1100" height="520" fill="white"/>',
           '<g font-family="DejaVu Sans, sans-serif">',
           '<text x="36" y="52" font-size="30" fill="#143348" font-weight="700">Czy 3 ms wystarcza jednemu odbiornikowi?</text>',
           '<text x="36" y="88" font-size="18" fill="#405d70">90 sekwencji   /   odczyt do czterech wiadomości   /   ROS 2 Lyrical</text>',
           '<line x1="36" y1="112" x2="1064" y2="112" stroke="#d1dfe6" stroke-width="2"/>',
           '<text x="36" y="150" font-size="17" fill="#143348" font-weight="700">Układ</text>',
           '<text x="430" y="150" font-size="17" fill="#143348" font-weight="700">P95 wieku [ms]</text>',
           '<text x="760" y="150" font-size="17" fill="#143348" font-weight="700">Pominięte kroki</text>',
           '<text x="940" y="150" font-size="17" fill="#143348" font-weight="700">Brak HOLD</text>']
    for i, (layout, budget, label, color) in enumerate(ROWS):
        y = 200+i*70
        group = [r for r in dds if r['layout'] == layout and int(r['budget_ms']) == budget
                 and r['policy'] == 'drain']
        ages = [int(r['age_ms']) for r in group if r['age_ms']]
        missed = sum(int(r['missed']) for r in ticks if r['layout'] == layout
                     and int(r['budget_ms']) == budget and r['reader'] == 'drain')
        lost = sum(r['knows_hold'] == 'False' for r in group)
        width = p95(ages)*280/650
        svg.append(f'<text x="36" y="{y}" font-size="17" fill="{color}" font-weight="700">{label}</text>')
        svg.append(f'<line x1="430" y1="{y-8}" x2="710" y2="{y-8}" stroke="#d1dfe6" stroke-width="2"/>')
        svg.append(f'<rect x="430" y="{y-17}" width="{width:.1f}" height="18" rx="3" fill="{color}"/>')
        svg.append(f'<text x="{438+width:.1f}" y="{y}" font-size="18" fill="{color}" font-weight="700">{p95(ages)}</text>')
        svg.append(f'<text x="760" y="{y}" font-size="18" fill="#143348">{missed}</text>')
        svg.append(f'<text x="940" y="{y}" font-size="18" fill="#143348">{lost} / 90</text>')
    svg += ['<line x1="36" y1="460" x2="1064" y2="460" stroke="#d1dfe6" stroke-width="2"/>',
            '<text x="36" y="496" font-size="17" fill="#143348" font-weight="700">Samo ograniczenie do jednego odbiornika nie zastąpiło budżetu 8 ms.</text>',
            '</g></svg>\n']
    (ROOT/'layout.svg').write_text('\n'.join(svg), encoding='utf-8')


if __name__ == '__main__':
    main()
