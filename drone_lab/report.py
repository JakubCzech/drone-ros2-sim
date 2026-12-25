"""Single-file, offline report. All traces use the same time and value axes per panel."""
from html import escape

from .scenarios import NAMES, STEP_CASES

NAMES_PL = dict(zip(NAMES, ('Bazowy', 'Zmienny wiatr', 'Szum i przerwa GPS', 'Utrata obrazu', 'Łączony')))
NAMES_PL.update(wind_gps='Wiatr i przerwa GPS', wind_noise='Wiatr i szum',
                baro_loss='Łączony bez barometru podczas zaniku GPS', baro_step='Łączony ze skokiem barometru',
                wind_blackout='Wiatr i utrata obrazu', wind_sensors='Wiatr, szum i przerwa GPS')
NAMES_PL.update({name: f'Barometr {offset*100:+.0f} cm od {start:g} s'
                 for name, (start, offset) in STEP_CASES.items()})
COLORS = {'pid': '#b15316', 'lqr': '#097765', 'mpc': '#495aca'}
FIELDS = [('distance_error_m', 'Błąd odległości XY'), ('altitude_error_m', 'Błąd wysokości'),
          ('position_error_m', 'Błąd pozycji z nawigacji'), ('lateral_error_m', 'Błąd poprzeczny Y')]


def graph(data, key, title):
    series = {k: [r for r in v if r['time_s'] >= 5.] for k, v in data.items()}
    end = max(v[-1]['time_s'] for v in series.values())
    values = [r[key] for v in series.values() for r in v]
    lo, hi = min(0., min(values)), max(.01, max(values))
    def x(t):
        return 58 + 468*(t-5.)/(end-5.)
    def y(a):
        return 180 - 154*(a-lo)/(hi-lo)
    svg = [f'<article><h3>{title} · m</h3><svg viewBox="0 0 550 215" role="img" aria-label="{title}">']
    for i in range(5):
        val = lo + i*(hi-lo)/4
        svg.append(f'<path d="M58 {y(val)}h468" stroke="#d9e3e1"/>'
                   f'<text x="49" y="{y(val)+4}" text-anchor="end">{val:.2f}</text>')
    for i in range(6):
        t = 5. + i*(end-5.)/5
        svg.append(f'<text x="{x(t)}" y="201" text-anchor="middle">{t:.1f} s</text>')
    svg.append(f'<path d="M58 {y(0)}h468" stroke="#829997" stroke-dasharray="4 4"/>')
    for algorithm, samples in series.items():
        points = ' '.join(f"{x(r['time_s']):.1f},{y(r[key]):.1f}" for r in samples)
        svg.append(f'<polyline data-algo="{algorithm}" stroke="{COLORS[algorithm]}" '
                   f'points="{points}" fill="none" stroke-width="2.1"/>')
    return ''.join(svg) + '</svg></article>'


def document(results, traces):
    first = results[0]
    page = ['''<!doctype html><html lang="pl"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Laboratorium lotu · Raport porównawczy</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f3f6f5;color:#142d34;font:15px/1.5 system-ui,sans-serif}
main{max-width:1180px;padding:24px;margin:auto}h1{font-size:clamp(26px,4vw,40px);margin:7px 0}
h2{font-size:22px;margin:12px 0}h3{font-size:15px;margin:0}p{max-width:950px;color:#425b60}
small{font:600 12px monospace;letter-spacing:1.6px;color:#097765}
nav,.legend{display:flex;flex-wrap:wrap;gap:8px;margin:20px 0}
button,label{border:1px solid #bfd2ce;border-radius:20px;background:white;padding:7px 13px;font:inherit;cursor:pointer}
button[aria-pressed=true]{background:#14343c;color:white;border-color:#14343c}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(445px,100%),1fr));gap:15px}
article,.table{background:white;border:1px solid #dfe7e5;border-radius:12px;padding:16px}
.table{overflow:auto}table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}
th,td{text-align:right;padding:8px 10px;white-space:nowrap}th:first-child,td:first-child{text-align:left}
th{font-size:13px;font-weight:600;color:#42636a}td{border-top:1px solid #e6ebea}
svg{display:block;width:100%;font-size:12px;fill:#536969}input{vertical-align:middle}
@media print{section[hidden]{display:block!important}section{break-before:page}nav{display:none}.grid{grid-template-columns:1fr 1fr}}
</style><main><small>CRAZYFLIE 2.X &nbsp; / &nbsp; MUJOCO &nbsp; / &nbsp; ROS 2 LYRICAL</small>
<h1>Stabilizacja i podążanie za postacią</h1>''']
    page.append(f'<p>Każdy lot trwa {first["duration_s"]:g} s. Ocena od 5. sekundy, wysokość 2,6 m, '
                f'odstęp 4 m, nawigacja {escape(first["estimator"].upper())}, ziarno {first["seed"]}. '
                'Detekcja kamizelki z obrazu RGB co 200 ms, opóźnienie 100 ms. '
                'Każdy regulator wykonuje oddzielny lot z tym samym przebiegiem zakłóceń.</p>')
    page.append('<nav>' + ''.join(f'<button data-name="{name}">{NAMES_PL[name]}</button>'
                                  for name in traces) + '</nav>')
    for name, data in traces.items():
        page.append(f'<section id="{name}"><h2>{NAMES_PL[name]}</h2><div class="table"><table>'
                    '<thead><tr><th>Regulator</th><th>Wysokość</th><th>Odległość XY</th><th>Oś Y</th>'
                    '<th>Nawigacja 3D</th><th>Maks. prędkość XY</th><th>Czas FOLLOW</th></tr></thead><tbody>')
        for row in results:
            if row['scenario'] != name:
                continue
            algo = row['controller']
            cells = ''.join(f'<td>{row[k]*100:.1f} cm</td>' for k in
                            ['alt_rmse', 'range_rmse', 'lateral_rmse', 'nav_rmse'])
            page.append(f'<tr><td style="color:{COLORS[algo]}"><b>{algo.upper()}</b></td>{cells}'
                        f'<td>{row["peak_speed"]:.2f} m/s</td><td>{row["follow_fraction"]:.1%}</td></tr>')
        page.append('</tbody></table></div><p>Pierwsze cztery miary to błędy średniokwadratowe '
                    'po wyciągnięciu pierwiastka (RMSE). Czas FOLLOW oznacza udział próbek z aktywnym podążaniem. '
                    'Wykresy pokazują wartości chwilowe.</p><div class="legend">')
        for k, color in COLORS.items():
            page.append(f'<label style="color:{color}"><input type="checkbox" checked value="{k}" '
                        f'style="accent-color:{color}"> {k.upper()}</label>')
        page.append('</div><div class="grid">' + ''.join(graph(data, *field) for field in FIELDS)
                    + '</div></section>')
    page.append('''<p>Dane syntetyczne. Stała wysokość punktu na tułowiu oraz jedna postać w scenie.
    Każda kombinacja to jeden przebieg. Wyniki nie opisują zachowania sprzętu ani autopilota PX4.</p></main>
<script>
const select=name=>{
 document.querySelectorAll('section').forEach(s=>s.hidden=s.id!==name);
 document.querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',b.dataset.name===name));
};
document.querySelectorAll('button').forEach(b=>b.onclick=()=>select(b.dataset.name));
document.querySelectorAll('input').forEach(c=>c.onchange=()=>{
 for(const line of c.closest('section').querySelectorAll('[data-algo='+c.value+']'))
   line.style.display=c.checked?'':'none';
});
select(document.querySelector('section').id);
</script></html>''')
    return ''.join(page)
