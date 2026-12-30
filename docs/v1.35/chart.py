"""Draw extra drain shifts for drain-first and latest-first pairs."""
import json
from pathlib import Path

ROOT = Path(__file__).parent


def main():
    report = json.loads((ROOT/'summary.json').read_text())
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="420" viewBox="0 0 1000 420" role="img" aria-labelledby="title desc">',
           '<title id="title">Porównanie kolejności drain pierwszy i latest pierwszy</title>',
           '<desc id="desc">W trzech parach drain pierwszy dał 6 dodatkowych przesunięć, a latest pierwszy 21.</desc>',
           '<rect width="1000" height="420" fill="white"/>',
           '<g font-family="DejaVu Sans, sans-serif">',
           '<text x="36" y="52" font-size="28" fill="#143348" font-weight="700">Czy kolejność zmienia zbędne zdjęcie?</text>',
           '<text x="36" y="88" font-size="18" fill="#405d70">3 pary   /   90 sekwencji   /   budżet 8 ms   /   ROS 2 Lyrical</text>',
           '<line x1="36" y1="112" x2="964" y2="112" stroke="#d1dfe6" stroke-width="2"/>',
           '<text x="36" y="150" font-size="17" fill="#143348" font-weight="700">Para</text>',
           '<text x="240" y="150" font-size="17" fill="#143348" font-weight="700">drain pierwszy: P95 / dodatkowe</text>',
           '<text x="620" y="150" font-size="17" fill="#143348" font-weight="700">latest pierwszy: P95 / dodatkowe</text>']
    for i in (1, 2, 3):
        y = 210+(i-1)*50
        a, b = report[f'run{i}']['drain_first'], report[f'run{i}']['latest_first']
        svg.append(f'<text x="36" y="{y}" font-size="18" fill="#143348" font-weight="700">run{i}</text>')
        svg.append(f'<text x="240" y="{y}" font-size="18" fill="#006b5f" font-weight="700">{a["age_p95_ms"]} ms / {a["extra"]}</text>')
        svg.append(f'<text x="620" y="{y}" font-size="18" fill="#a3431a" font-weight="700">{b["age_p95_ms"]} ms / {b["extra"]}</text>')
    svg += ['<line x1="36" y1="360" x2="964" y2="360" stroke="#d1dfe6" stroke-width="2"/>',
            '<text x="36" y="396" font-size="17" fill="#143348" font-weight="700">W każdej parze drain pierwszy dał mniej dodatkowych przesunięć.</text>',
            '</g></svg>\n']
    (ROOT/'pair.svg').write_text('\n'.join(svg), encoding='utf-8')


if __name__ == '__main__':
    main()
