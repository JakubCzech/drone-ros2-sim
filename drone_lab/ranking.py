"""Self-contained HTML summary, also usable on the CSV from an earlier batch."""
import csv
from html import escape
import json
from pathlib import Path


def build(out):
    out = Path(out)
    with (out/'flights.csv').open() as f:
        rows = list(csv.DictReader(f))
    tune = json.loads((out/'tuning.json').read_text()) if (out/'tuning.json').exists() else None
    data = json.dumps(rows, separators=(',', ':')).replace('<', r'\u003c')
    scales = sorted({(r['kp'], r['ki'], r['kd']) for r in rows if r['controller'] == 'pid'})
    note = ''
    if len(scales) == 1:
        note = 'Mnożniki PID dla P / I / D · ' + escape(' / '.join(scales[0]))
    if tune:
        if scales != [tuple(map(str, tune['selected']))]:
            raise ValueError('Tuning metadata does not match the recorded PID gains')
    page = """<!doctype html>
<html lang="pl"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Porównanie regulatorów · Laboratorium lotu</title>
<style>
*{box-sizing:border-box}body{background:#edf3f5;color:#132c36;margin:0;font:16px/1.5 system-ui}
main{width:min(1060px,94%);margin:5vh auto}h1{font-size:clamp(28px,5vw,47px);line-height:1.1;letter-spacing:-.04em;margin:12px 0}
header,section{background:white;border:1px solid #d5e0e3;padding:clamp(16px,3vw,30px);margin:18px 0;border-radius:16px}
header{background:#102e3a;color:white}header small{color:#72dfc4;letter-spacing:.13em}
h2{font-size:21px;margin:0 0 15px}p{margin:8px 0}small{font-size:13px;font-weight:600}
label{display:inline-block;margin:12px 18px 0 0}select{font:inherit;border:1px solid #9ab8bd;padding:7px;border-radius:6px}
.wrap{overflow:auto}table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums;white-space:nowrap}
td,th{padding:10px 12px;border-bottom:1px solid #dae7e8;text-align:right}td:first-child,th:first-child{text-align:left}
th{font-size:13px;color:#425969}td:first-child{font-weight:700}tr.warn{background:#fff1e5;color:#983b17}
.bar{background:#dcebef;height:12px;border-radius:5px;width:100%;overflow:hidden;margin:6px 0 14px}
.bar i{display:block;background:#098774;height:100%}.dim{font-size:14px;color:#4a6573}#list{max-height:405px}#list thead{position:sticky;top:0;background:white}
</style><main><header><small>MUJOCO　/　CF2X　/　RGB + EKF</small>
<h1>Stabilizacja i śledzenie</h1><p id="subtitle"></p><p>NOTE</p></header>
<section><h2>Wyniki regulatorów</h2>
<p class="dim">Najpierw liczy się liczba lotów z naruszeniem, potem średnia kara. Niższa wartość jest lepsza.</p>
<label>Scenariusz <select id="case"><option value="">Wszystkie</option><option value="wind">Wiatr</option><option value="combined">Łączony</option></select></label>
<label>Opóźnienie <select id="lag"><option value="">Wszystkie</option></select></label>
<div id="bars" style="margin-top:24px"></div>
<div class="wrap"><table><thead><tr><th>Regulator</th><th>Loty</th><th>Naruszenia</th><th>Wysokość¹</th><th>Odstęp¹</th><th>Bok¹</th><th>FOLLOW</th></tr></thead><tbody id="rank"></tbody></table></div>
<p class="dim">¹ Średnia błędów RMSE w metrach od 5. sekundy. FOLLOW to udział czasu aktywnego śledzenia.</p>
</section>
<section><h2 id="count"></h2>
<p>Naruszenie oznacza odległość poziomą poniżej 3 m lub wyjście poza zakres wysokości 1,8–3,4 m od 5. sekundy. Odległość sprawdzana jest przez cały lot.</p>
<label><input type="checkbox" id="bad"> Tylko naruszenia</label>
<div class="wrap" id="list"><table><thead><tr><th>Próba</th><th>Regulator</th><th>Światło</th><th>Wiatr [N]</th><th>Szum</th><th>Zwłoka [ms]</th><th>Min. [m]</th><th>Kara</th></tr></thead><tbody id="runs"></tbody></table></div>
</section><p class="dim">Każdy lot trwa 12 s. Kara jest sumą błędu odstępu, 0,4 błędu bocznego, 2 błędów wysokości, 0,6 udziału czasu bez śledzenia i 10 za naruszenie. Światło to mnożnik jasności obrazu. Wiatr oznacza amplitudę wymuszenia. Szum mnoży odchylenia standardowe czujników.</p></main>
<script>
const rows=DATA, el=id=>document.getElementById(id);
el('subtitle').textContent='Liczba lotów '+rows.length+' · liczba zestawów warunków '+rows.length/3+' · 12 s na lot';
for(const v of [...new Set(rows.map(r=>+r.delay_ticks))].sort((a,b)=>a-b))el('lag').add(new Option(v*10+' ms',v));
const bad=r=>r.violation==='True';
function show(){
  const tests=rows.filter(r=>(!el('case').value||el('case').value===r.scenario)&&(!el('lag').value||el('lag').value===r.delay_ticks));
  const stats=['pid','lqr','mpc'].map(name=>{
    const group=tests.filter(r=>r.controller===name);
    const mean=k=>group.reduce((s,r)=>s+Number(r[k]),0)/group.length;
    return {name:name.toUpperCase(),n:group.length,v:group.filter(bad).length,s:mean('score'),z:mean('alt_rmse'),d:mean('range_rmse'),y:mean('lateral_rmse'),f:mean('follow_fraction')};
  }).filter(r=>r.n).sort((a,b)=>a.v-b.v||a.s-b.s);
  const ceiling=Math.max(...stats.map(r=>r.s),.001);
  el('bars').replaceChildren();el('rank').replaceChildren();el('runs').replaceChildren();
  function add(where,values,warn){
    const tr=el(where).insertRow();if(warn)tr.className='warn';
    for(const v of values)tr.insertCell().textContent=v;
  }
  for(const r of stats){
    const b=document.createElement('b'),bar=document.createElement('div'),i=document.createElement('i');
    b.textContent=r.name+' · '+r.s.toFixed(3);bar.className='bar';i.style.width=100*r.s/ceiling+'%';bar.append(i);el('bars').append(b,bar);
    add('rank',[r.name,r.n,r.v,...[r.z,r.d,r.y].map(x=>x.toFixed(3)),(100*r.f).toFixed(1)+'%'],r.v>0);
  }
  el('count').textContent='Loty z naruszeniem · '+tests.filter(bad).length+' / '+tests.length;
  for(const r of tests.sort((a,b)=>b.score-a.score)){
    if(el('bad').checked&&!bad(r))continue;
    add('runs',[r.seed,r.controller.toUpperCase(),r.light,r.force_n,r.noise,r.delay_ticks*10,(+r.min_distance).toFixed(3),(+r.score).toFixed(3)],bad(r));
  }
}
document.onchange=show;show();
</script></html>"""
    (out/'index.html').write_text(page.replace('NOTE', note).replace('DATA', data), encoding='utf-8')
