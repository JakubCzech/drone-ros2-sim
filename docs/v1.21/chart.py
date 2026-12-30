"""Draw drain P95 and extra shifts for 4, 6 and 7 ms."""
import csv
from math import ceil
from pathlib import Path

ROOT = Path(__file__).parent
LAYOUTS = (('solo', 'Jeden odbiornik', '#006b5f'),
           ('trio', 'Trzej odbiorcy', '#a3431a'))
BUDGETS = (4, 6, 7)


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
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1100" height="500" viewBox="0 0 1100 500" role="img" aria-labelledby="title desc">',
           '<title id="title">Budżet 4, 6 i 7 ms dla odczytu grupowego</title>',
           '<desc id="desc">Jeden odbiornik odzyskuje P95 50 ms już przy 4 ms. Przy trzech odbiorcach 6 ms daje P95 50 ms, ale zostaje jedno dodatkowe przesunięcie.</desc>',
           '<rect width="1100" height="500" fill="white"/>',
           '<g font-family="DejaVu Sans, sans-serif">',
           '<text x="36" y="52" font-size="30" fill="#143348" font-weight="700">Jaki najkrótszy budżet odzyskuje 50 ms?</text>',
           '<text x="36" y="88" font-size="18" fill="#405d70">90 sekwencji   /   odczyt do czterech wiadomości   /   ROS 2 Lyrical</text>',
           '<line x1="36" y1="112" x2="1064" y2="112" stroke="#d1dfe6" stroke-width="2"/>']
    for i, budget in enumerate(BUDGETS):
        x = 430+i*210
        svg.append(f'<text x="{x}" y="150" font-size="17" fill="#143348" font-weight="700">{budget} ms</text>')
        svg.append(f'<text x="{x}" y="176" font-size="15" fill="#405d70">P95 / dodatkowe</text>')
    for i, (layout, label, color) in enumerate(LAYOUTS):
        y = 230+i*90
        svg.append(f'<text x="36" y="{y}" font-size="17" fill="{color}" font-weight="700">{label}</text>')
        for j, budget in enumerate(BUDGETS):
            group = [r for r in dds if r['layout'] == layout and int(r['budget_ms']) == budget
                     and r['policy'] == 'drain']
            ages = [int(r['age_ms']) for r in group if r['age_ms']]
            extra = sum(r['shift'] == 'True' and
                        flights[r['seed'], r['case'], r['fault'], 'drain']['local_mode'] == 'FOLLOW'
                        for r in group)
            x = 430+j*210
            width = p95(ages)*140/650
            svg.append(f'<line x1="{x}" y1="{y-8}" x2="{x+140}" y2="{y-8}" stroke="#d1dfe6" stroke-width="2"/>')
            svg.append(f'<rect x="{x}" y="{y-17}" width="{width:.1f}" height="18" rx="3" fill="{color}"/>')
            svg.append(f'<text x="{x+width+8:.1f}" y="{y}" font-size="18" fill="{color}" font-weight="700">{p95(ages)}</text>')
            svg.append(f'<text x="{x}" y="{y+28}" font-size="16" fill="#143348">{extra} dodatkowe</text>')
    svg += ['<line x1="36" y1="420" x2="1064" y2="420" stroke="#d1dfe6" stroke-width="2"/>',
            '<text x="36" y="458" font-size="17" fill="#143348" font-weight="700">P95 50 ms nie oznacza jeszcze zera dodatkowych przesunięć przy trzech odbiorcach.</text>',
            '</g></svg>\n']
    (ROOT/'window.svg').write_text('\n'.join(svg), encoding='utf-8')


if __name__ == '__main__':
    main()
