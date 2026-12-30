"""Draw whether latest ran before drain when only latest kept the last publication."""
import csv
from pathlib import Path

ROOT = Path(__file__).parent


def main():
    rows = list(csv.DictReader((ROOT/'order.csv').open()))
    before = sum(r['latest_before_drain'] == 'True' for r in rows)
    served = sum(r['drain_missed'] == '0' for r in rows)
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="420" viewBox="0 0 1000 420" role="img" aria-labelledby="title desc">',
           '<title id="title">Kolejność odbiorników przy ostatniej publikacji</title>',
           f'<desc id="desc">W {before} z {len(rows)} przypadków latest działał przed drain i przyjął ostatnią publikację. Drain obsłużył krok decyzji w {served} z nich.</desc>',
           '<rect width="1000" height="420" fill="white"/>',
           '<g font-family="DejaVu Sans, sans-serif">',
           '<text x="36" y="52" font-size="28" fill="#143348" font-weight="700">Czy drain działał za późno względem latest?</text>',
           f'<text x="36" y="88" font-size="18" fill="#405d70">{len(rows)} przypadków   /   latest przyjął ostatnią publikację   /   seria 1.31</text>',
           '<line x1="36" y1="112" x2="964" y2="112" stroke="#d1dfe6" stroke-width="2"/>',
           '<text x="36" y="180" font-size="18" fill="#143348" font-weight="700">latest przed drain</text>',
           f'<text x="420" y="180" font-size="22" fill="#a3431a" font-weight="700">{before} z {len(rows)}</text>',
           '<text x="36" y="250" font-size="18" fill="#143348" font-weight="700">drain obsłużył krok decyzji</text>',
           f'<text x="420" y="250" font-size="22" fill="#a3431a" font-weight="700">{served} z {len(rows)}</text>',
           '<line x1="36" y1="360" x2="964" y2="360" stroke="#d1dfe6" stroke-width="2"/>',
           '<text x="36" y="396" font-size="17" fill="#143348" font-weight="700">latest zdążył przyjąć wiadomość, zanim drain zaczął obsługę.</text>',
           '</g></svg>\n']
    (ROOT/'order.svg').write_text('\n'.join(svg), encoding='utf-8')


if __name__ == '__main__':
    main()
