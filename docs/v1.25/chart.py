"""Draw extra drain shifts for paired 8 and 9 ms repeats."""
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
           '<title id="title">Porównanie 8 i 9 ms w trzech parach uruchomień</title>',
           '<desc id="desc">Budżet 9 ms zmniejszył liczbę dodatkowych przesunięć z 5 do 2, ale ich nie usunął.</desc>',
           '<rect width="1000" height="420" fill="white"/>',
           '<g font-family="DejaVu Sans, sans-serif">',
           '<text x="36" y="52" font-size="30" fill="#143348" font-weight="700">Czy 9 ms usuwa zbędne zdjęcie?</text>',
           '<text x="36" y="88" font-size="18" fill="#405d70">3 pary   /   90 sekwencji   /   trzej odbiorcy   /   ROS 2 Lyrical</text>',
           '<line x1="36" y1="112" x2="964" y2="112" stroke="#d1dfe6" stroke-width="2"/>',
           '<text x="36" y="150" font-size="17" fill="#143348" font-weight="700">Seria</text>',
           '<text x="280" y="150" font-size="17" fill="#143348" font-weight="700">Dodatkowe przy 8 ms</text>',
           '<text x="620" y="150" font-size="17" fill="#143348" font-weight="700">Dodatkowe przy 9 ms</text>']
    for i in (1, 2, 3):
        y = 210+(i-1)*60
        a, b = extra(ROOT/f'run{i}', 8), extra(ROOT/f'run{i}', 9)
        svg.append(f'<text x="36" y="{y}" font-size="18" fill="#143348" font-weight="700">run{i}</text>')
        svg.append(f'<text x="280" y="{y}" font-size="18" fill="{"#a3431a" if a else "#006b5f"}" font-weight="700">{a}</text>')
        svg.append(f'<text x="620" y="{y}" font-size="18" fill="{"#a3431a" if b else "#006b5f"}" font-weight="700">{b}</text>')
    svg += ['<line x1="36" y1="360" x2="964" y2="360" stroke="#d1dfe6" stroke-width="2"/>',
            '<text x="36" y="396" font-size="17" fill="#143348" font-weight="700">W pierwszej parze 9 ms zostawiło sekwencję bez przyjętego stanu.</text>',
            '</g></svg>\n']
    (ROOT/'nine.svg').write_text('\n'.join(svg), encoding='utf-8')


if __name__ == '__main__':
    main()
