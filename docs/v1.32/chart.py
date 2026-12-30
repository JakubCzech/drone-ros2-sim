"""Draw where the last publication appeared when drain missed it."""
import csv
from pathlib import Path

ROOT = Path(__file__).parent
LABELS = (('drain_late', 'drain zdjął ją po terminie'),
          ('latest_accepted', 'latest przyjął ją na czas'),
          ('unseen', 'żaden odbiornik jej nie zapisał'))


def main():
    rows = list(csv.DictReader((ROOT/'peers.csv').open()))
    counts = {key: sum(r['kind'] == key for r in rows) for key, _ in LABELS}
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="420" viewBox="0 0 1000 420" role="img" aria-labelledby="title desc">',
           '<title id="title">Gdzie pojawiła się ostatnia publikacja</title>',
           f'<desc id="desc">Z {len(rows)} dodatkowych przesunięć {counts["drain_late"]} miało ostatnią publikację jako spóźniony odczyt drain, {counts["latest_accepted"]} jako przyjętą przez latest, a {counts["unseen"]} nie zapisało jej u żadnego odbiornika.</desc>',
           '<rect width="1000" height="420" fill="white"/>',
           '<g font-family="DejaVu Sans, sans-serif">',
           '<text x="36" y="52" font-size="28" fill="#143348" font-weight="700">Czy wiadomość dotarła do innego odbiornika?</text>',
           f'<text x="36" y="88" font-size="18" fill="#405d70">{len(rows)} dodatkowych przesunięć   /   seria 1.31   /   ostatnia publikacja</text>',
           '<line x1="36" y1="112" x2="964" y2="112" stroke="#d1dfe6" stroke-width="2"/>']
    for i, (key, label) in enumerate(LABELS):
        y = 180+i*60
        width = 40+counts[key]*18
        svg.append(f'<text x="36" y="{y}" font-size="18" fill="#143348" font-weight="700">{label}</text>')
        svg.append(f'<rect x="430" y="{y-22}" width="{width}" height="28" fill="#a3431a"/>')
        svg.append(f'<text x="{440+width}" y="{y}" font-size="18" fill="#143348" font-weight="700">{counts[key]}</text>')
    svg += ['<line x1="36" y1="360" x2="964" y2="360" stroke="#d1dfe6" stroke-width="2"/>',
            '<text x="36" y="396" font-size="17" fill="#143348" font-weight="700">Część wiadomości dotarła do latest, ale nie do drain.</text>',
            '</g></svg>\n']
    (ROOT/'peers.svg').write_text('\n'.join(svg), encoding='utf-8')


if __name__ == '__main__':
    main()
