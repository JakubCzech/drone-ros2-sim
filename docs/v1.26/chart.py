"""Draw extra drain shifts for the repeated 8 and 9 ms pairs."""
import csv
from pathlib import Path

ROOT = Path(__file__).parent


def extra(path, budget):
    flights = {(r['seed'], r['case'], r['fault'], r['policy']): r
               for r in csv.DictReader((ROOT.parent/'v1.18'/'flights.csv').open())}
    rows = [r for r in csv.DictReader((path/'dds.csv').open())
            if r['policy'] == 'drain' and int(r['budget_ms']) == budget]
    return sum(r['shift'] == 'True' and
               flights[r['seed'], r['case'], r['fault'], 'drain']['local_mode'] == 'FOLLOW'
               for r in rows)


def main():
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="420" viewBox="0 0 1000 420" role="img" aria-labelledby="title desc">',
           '<title id="title">Powtórzenie par 8 i 9 ms przy rosnącym obciążeniu</title>',
           '<desc id="desc">W trzech parach 8 ms i 9 ms dały po 12 dodatkowych przesunięć. P95 50 ms utrzymał się tylko w pierwszej parze.</desc>',
           '<rect width="1000" height="420" fill="white"/>',
           '<g font-family="DejaVu Sans, sans-serif">',
           '<text x="36" y="52" font-size="28" fill="#143348" font-weight="700">Czy 9 ms pomaga przy większym obciążeniu?</text>',
           '<text x="36" y="88" font-size="18" fill="#405d70">3 pary   /   90 sekwencji   /   trzej odbiorcy   /   ROS 2 Lyrical</text>',
           '<line x1="36" y1="112" x2="964" y2="112" stroke="#d1dfe6" stroke-width="2"/>',
           '<text x="36" y="150" font-size="17" fill="#143348" font-weight="700">Seria</text>',
           '<text x="240" y="150" font-size="17" fill="#143348" font-weight="700">8 ms: P95 / dodatkowe</text>',
           '<text x="620" y="150" font-size="17" fill="#143348" font-weight="700">9 ms: P95 / dodatkowe</text>']
    p95 = {(1, 8): 50, (1, 9): 50, (2, 8): 150, (2, 9): 150, (3, 8): 240, (3, 9): 150}
    for i in (1, 2, 3):
        y = 210+(i-1)*60
        a, b = extra(ROOT/f'run{i}', 8), extra(ROOT/f'run{i}', 9)
        svg.append(f'<text x="36" y="{y}" font-size="18" fill="#143348" font-weight="700">run{i}</text>')
        svg.append(f'<text x="240" y="{y}" font-size="18" fill="#a3431a" font-weight="700">{p95[i, 8]} ms / {a}</text>')
        svg.append(f'<text x="620" y="{y}" font-size="18" fill="#a3431a" font-weight="700">{p95[i, 9]} ms / {b}</text>')
    svg += ['<line x1="36" y1="360" x2="964" y2="360" stroke="#d1dfe6" stroke-width="2"/>',
            '<text x="36" y="396" font-size="17" fill="#143348" font-weight="700">Przy obciążeniu powyżej 6 dodatkowe przesunięcia wróciły przy obu budżetach.</text>',
            '</g></svg>\n']
    (ROOT/'again.svg').write_text('\n'.join(svg), encoding='utf-8')


if __name__ == '__main__':
    main()
