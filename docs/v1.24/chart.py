"""Draw extra shifts and skipped drain ticks for six 8 ms repeats."""
import csv
from pathlib import Path

ROOT = Path(__file__).parent


def stats(path):
    flights = {(r['seed'], r['case'], r['fault'], r['policy']): r
               for r in csv.DictReader((ROOT.parent/'v1.18'/'flights.csv').open())}
    drain = [r for r in csv.DictReader((path/'dds.csv').open()) if r['policy'] == 'drain']
    extra = sum(r['shift'] == 'True' and
                flights[r['seed'], r['case'], r['fault'], 'drain']['local_mode'] == 'FOLLOW'
                for r in drain)
    skipped = sum(int(r['drain_skipped']) for r in csv.DictReader((path/'host.csv').open()))
    return extra, skipped


def main():
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1100" height="520" viewBox="0 0 1100 520" role="img" aria-labelledby="title desc">',
           '<title id="title">Sześć powtórzeń budżetu 8 ms z obciążeniem hosta</title>',
           '<desc id="desc">Cztery serie nie dały dodatkowego przesunięcia. Dwie serie z większą liczbą pominiętych kroków dały łącznie trzy.</desc>',
           '<rect width="1100" height="520" fill="white"/>',
           '<g font-family="DejaVu Sans, sans-serif">',
           '<text x="36" y="52" font-size="30" fill="#143348" font-weight="700">Czy obciążenie hosta tłumaczy zbędne zdjęcie?</text>',
           '<text x="36" y="88" font-size="18" fill="#405d70">6 uruchomień   /   90 sekwencji   /   8 ms   /   trzej odbiorcy</text>',
           '<line x1="36" y1="112" x2="1064" y2="112" stroke="#d1dfe6" stroke-width="2"/>',
           '<text x="36" y="150" font-size="17" fill="#143348" font-weight="700">Seria</text>',
           '<text x="220" y="150" font-size="17" fill="#143348" font-weight="700">Dodatkowe</text>',
           '<text x="420" y="150" font-size="17" fill="#143348" font-weight="700">Pominięte kroki drain</text>']
    for i in range(1, 7):
        extra, skipped = stats(ROOT/f'run{i}')
        y = 200+(i-1)*45
        color = '#006b5f' if extra == 0 else '#a3431a'
        svg.append(f'<text x="36" y="{y}" font-size="18" fill="{color}" font-weight="700">run{i}</text>')
        svg.append(f'<text x="220" y="{y}" font-size="18" fill="{color}" font-weight="700">{extra}</text>')
        svg.append(f'<text x="420" y="{y}" font-size="18" fill="#143348">{skipped}</text>')
    svg += ['<line x1="36" y1="460" x2="1064" y2="460" stroke="#d1dfe6" stroke-width="2"/>',
            '<text x="36" y="496" font-size="17" fill="#143348" font-weight="700">Średnie obciążenie było wyższe w seriach bez dodatkowego przesunięcia.</text>',
            '</g></svg>\n']
    (ROOT/'load.svg').write_text('\n'.join(svg), encoding='utf-8')


if __name__ == '__main__':
    main()
