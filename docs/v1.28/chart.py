"""Draw remaining decision-window time for extra and other drain decisions."""
import csv
from pathlib import Path
from statistics import median

ROOT = Path(__file__).parent


def main():
    rows = list(csv.DictReader((ROOT/'slack.csv').open()))
    extra = [float(r['remain_ms']) for r in rows if r['extra'] == 'True' and r['missed'] == '0']
    other = [float(r['remain_ms']) for r in rows if r['extra'] == 'False']
    late = sum(v < 1 for v in extra)
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="420" viewBox="0 0 1000 420" role="img" aria-labelledby="title desc">',
           '<title id="title">Zapas czasu na starcie kroku decyzji</title>',
           f'<desc id="desc">Przy dodatkowych przesunięciach wykonanych na czas mediana zapasu wyniosła {median(extra):.2f} ms. Przy pozostałych decyzjach {median(other):.2f} ms.</desc>',
           '<rect width="1000" height="420" fill="white"/>',
           '<g font-family="DejaVu Sans, sans-serif">',
           '<text x="36" y="52" font-size="28" fill="#143348" font-weight="700">Czy decyzja startuje za późno?</text>',
           '<text x="36" y="88" font-size="18" fill="#405d70">1080 decyzji drain   /   serie 1.25 i 1.26   /   zapas do końca kroku</text>',
           '<line x1="36" y1="112" x2="964" y2="112" stroke="#d1dfe6" stroke-width="2"/>',
           '<text x="36" y="180" font-size="18" fill="#143348" font-weight="700">Zbędne zdjęcie na czas</text>',
           f'<text x="420" y="180" font-size="22" fill="#a3431a" font-weight="700">mediana {median(extra):.2f} ms</text>',
           f'<text x="720" y="180" font-size="18" fill="#143348">{len(extra)} decyzji</text>',
           '<text x="36" y="250" font-size="18" fill="#143348" font-weight="700">Pozostałe decyzje</text>',
           f'<text x="420" y="250" font-size="22" fill="#006b5f" font-weight="700">mediana {median(other):.2f} ms</text>',
           f'<text x="720" y="250" font-size="18" fill="#143348">{len(other)} decyzji</text>',
           '<line x1="36" y1="360" x2="964" y2="360" stroke="#d1dfe6" stroke-width="2"/>',
           f'<text x="36" y="396" font-size="17" fill="#143348" font-weight="700">Tylko {late} z {len(extra)} decyzji na czas miały mniej niż 1 ms zapasu.</text>',
           '</g></svg>\n']
    (ROOT/'slack.svg').write_text('\n'.join(svg), encoding='utf-8')


if __name__ == '__main__':
    main()
