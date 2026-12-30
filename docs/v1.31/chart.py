"""Draw whether extra shifts rejected the last publication after the deadline."""
import json
from pathlib import Path

ROOT = Path(__file__).parent


def main():
    report = json.loads((ROOT/'summary.json').read_text())
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="420" viewBox="0 0 1000 420" role="img" aria-labelledby="title desc">',
           '<title id="title">Ostatnia publikacja w spóźnionym odczycie</title>',
           f'<desc id="desc">Z {report["extra"]} dodatkowych przesunięć {report["last_late"]} odrzuciło ostatnią publikację po terminie, a {report["last_absent"]} nie zapisało jej ani jako przyjętej, ani jako spóźnionej.</desc>',
           '<rect width="1000" height="420" fill="white"/>',
           '<g font-family="DejaVu Sans, sans-serif">',
           '<text x="36" y="52" font-size="28" fill="#143348" font-weight="700">Czy ostatnia wiadomość przyszła za późno?</text>',
           '<text x="36" y="88" font-size="18" fill="#405d70">3 serie   /   90 sekwencji   /   budżet 8 ms   /   obciążony host</text>',
           '<line x1="36" y1="112" x2="964" y2="112" stroke="#d1dfe6" stroke-width="2"/>',
           '<text x="36" y="150" font-size="17" fill="#143348" font-weight="700">Seria</text>',
           '<text x="220" y="150" font-size="17" fill="#143348" font-weight="700">Zbędne zdjęcia</text>',
           '<text x="460" y="150" font-size="17" fill="#143348" font-weight="700">Ostatnia po terminie</text>',
           '<text x="740" y="150" font-size="17" fill="#143348" font-weight="700">Ostatniej nie zapisano</text>']
    for i in (1, 2, 3):
        y = 210+(i-1)*50
        row = report[f'run{i}']
        svg.append(f'<text x="36" y="{y}" font-size="18" fill="#143348" font-weight="700">run{i}</text>')
        svg.append(f'<text x="220" y="{y}" font-size="18" fill="#a3431a" font-weight="700">{row["extra"]}</text>')
        svg.append(f'<text x="460" y="{y}" font-size="18" fill="#a3431a" font-weight="700">{row["last_late"]}</text>')
        svg.append(f'<text x="740" y="{y}" font-size="18" fill="#a3431a" font-weight="700">{row["last_absent"]}</text>')
    svg += ['<line x1="36" y1="360" x2="964" y2="360" stroke="#d1dfe6" stroke-width="2"/>',
            f'<text x="36" y="396" font-size="17" fill="#143348" font-weight="700">W {report["last_absent"]} z {report["extra"]} zbędnych zdjęć ostatniej publikacji nie było w zapisie.</text>',
            '</g></svg>\n']
    (ROOT/'late.svg').write_text('\n'.join(svg), encoding='utf-8')


if __name__ == '__main__':
    main()
