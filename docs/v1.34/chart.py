"""Draw drain age and extra shifts when drain is serviced first."""
import json
from pathlib import Path

ROOT = Path(__file__).parent


def main():
    report = json.loads((ROOT/'summary.json').read_text())
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="420" viewBox="0 0 1000 420" role="img" aria-labelledby="title desc">',
           '<title id="title">Obsługa drain przed pozostałymi odbiornikami</title>',
           '<desc id="desc">Gdy drain był obsługiwany pierwszy, trzy serie dały łącznie 8 dodatkowych przesunięć. P95 wieku wyniósł 140, 50 i 140 ms.</desc>',
           '<rect width="1000" height="420" fill="white"/>',
           '<g font-family="DejaVu Sans, sans-serif">',
           '<text x="36" y="52" font-size="28" fill="#143348" font-weight="700">Czy drain powinien być pierwszy?</text>',
           '<text x="36" y="88" font-size="18" fill="#405d70">3 serie   /   90 sekwencji   /   budżet 8 ms   /   kolejność drain, single, latest</text>',
           '<line x1="36" y1="112" x2="964" y2="112" stroke="#d1dfe6" stroke-width="2"/>',
           '<text x="36" y="150" font-size="17" fill="#143348" font-weight="700">Seria</text>',
           '<text x="240" y="150" font-size="17" fill="#143348" font-weight="700">P95 drain</text>',
           '<text x="460" y="150" font-size="17" fill="#143348" font-weight="700">Dodatkowe przesunięcia</text>',
           '<text x="740" y="150" font-size="17" fill="#143348" font-weight="700">Pominięte kroki</text>']
    for i in (1, 2, 3):
        y = 210+(i-1)*50
        row = report[f'run{i}']
        svg.append(f'<text x="36" y="{y}" font-size="18" fill="#143348" font-weight="700">run{i}</text>')
        svg.append(f'<text x="240" y="{y}" font-size="18" fill="#a3431a" font-weight="700">{row["age_p95_ms"]} ms</text>')
        svg.append(f'<text x="460" y="{y}" font-size="18" fill="#a3431a" font-weight="700">{row["extra"]}</text>')
        svg.append(f'<text x="740" y="{y}" font-size="18" fill="#143348" font-weight="700">{row["skipped"]}</text>')
    svg += ['<line x1="36" y1="360" x2="964" y2="360" stroke="#d1dfe6" stroke-width="2"/>',
            '<text x="36" y="396" font-size="17" fill="#143348" font-weight="700">Ta seria miała niższe obciążenie niż 1.31, więc nie oddziela samej kolejności.</text>',
            '</g></svg>\n']
    (ROOT/'first.svg').write_text('\n'.join(svg), encoding='utf-8')


if __name__ == '__main__':
    main()
