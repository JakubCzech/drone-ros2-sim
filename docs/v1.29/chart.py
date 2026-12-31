"""Draw whether drain accepted the last usable publication."""
import csv
from pathlib import Path

ROOT = Path(__file__).parent


def main():
    rows = list(csv.DictReader((ROOT/'last.csv').open()))
    extra = [r for r in rows if r['extra'] == 'True']
    other = [r for r in rows if r['extra'] == 'False']
    extra_got = sum(r['accepted_last'] == 'True' for r in extra)
    other_got = sum(r['accepted_last'] == 'True' for r in other)
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="420" viewBox="0 0 1000 420" role="img" aria-labelledby="title desc">',
           '<title id="title">Czy drain przyjął ostatnią publikację przed decyzją</title>',
           f'<desc id="desc">Żadne z {len(extra)} dodatkowych przesunięć nie przyjęło ostatniej publikacji. W pozostałych decyzjach przyjęło ją {other_got} z {len(other)}.</desc>',
           '<rect width="1000" height="420" fill="white"/>',
           '<g font-family="DejaVu Sans, sans-serif">',
           '<text x="36" y="52" font-size="28" fill="#143348" font-weight="700">Czy kamera dostała ostatnią wiadomość?</text>',
           '<text x="36" y="88" font-size="18" fill="#405d70">1080 decyzji drain   /   serie 1.25 i 1.26   /   publikacja przed decyzją</text>',
           '<line x1="36" y1="112" x2="964" y2="112" stroke="#d1dfe6" stroke-width="2"/>',
           '<text x="36" y="180" font-size="18" fill="#143348" font-weight="700">Zbędne zdjęcie</text>',
           f'<text x="360" y="180" font-size="22" fill="#a3431a" font-weight="700">{extra_got} z {len(extra)}</text>',
           '<text x="560" y="180" font-size="18" fill="#143348">przyjęło ostatnią publikację</text>',
           '<text x="36" y="250" font-size="18" fill="#143348" font-weight="700">Pozostałe decyzje</text>',
           f'<text x="360" y="250" font-size="22" fill="#006b5f" font-weight="700">{other_got} z {len(other)}</text>',
           '<text x="560" y="250" font-size="18" fill="#143348">przyjęło ostatnią publikację</text>',
           '<line x1="36" y1="360" x2="964" y2="360" stroke="#d1dfe6" stroke-width="2"/>',
           '<text x="36" y="396" font-size="17" fill="#143348" font-weight="700">Brak ostatniej wiadomości był wspólny dla wszystkich zbędnych zdjęć.</text>',
           '</g></svg>\n']
    (ROOT/'last.svg').write_text('\n'.join(svg), encoding='utf-8')


if __name__ == '__main__':
    main()
