"""Offline comparison of the three 316 flight traces. No plotting dependencies."""
import csv


def comparison(out):
    curves = [('ekf', 'Bazowy EKF', '#31445b'), ('ekf_imu', 'Szum z IMU', '#bb551a'),
              ('ekf_baro', 'EKF z barometrem', '#00796c')]
    traces = {}
    for mode, _, _ in curves:
        with (out/f'trace-{mode}.csv').open() as f:
            traces[mode] = [row for row in csv.DictReader(f) if float(row['time_s']) >= 5.]

    def x(t):
        return 80 + (t-5)*120

    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="694" viewBox="0 0 1000 694">',
           '<title>Próba 316. Wysokość i błąd estymacji w symulacji</title>',
           '<rect width="100%" height="100%" fill="#ffffff"/>',
           '<g font-family="DejaVu Sans, sans-serif" font-size="15" fill="#243c51">',
           '<text x="48" y="41" font-size="22" font-weight="bold">Próba 316 · PID · CF2X</text>']
    for (mode, label, color), left in zip(curves, (396, 569, 744)):
        svg.append(f'<path d="M{left} 35h30" stroke="{color}" stroke-width="4"/>'
                   f'<text x="{left+39}" y="40">{label}</text>')
    panels = [('altitude_error_m', 'Wysokość w symulatorze względem celu 2,6 m', -.8),
              ('estimate_error_z_m', 'Błąd estymacji wysokości względem symulatora', -.2)]
    for (key, title, low), top in zip(panels, (138, 449)):
        def y(value):
            return top + (low+1.-value)*195

        svg.append(f'<text x="48" y="{top-49}" font-size="17" font-weight="bold">{title} [m]</text>')
        for start, end, label, fill in [(6, 7.5, 'Bez GPS', '#ffeed7'), (8, 10, 'Bez obrazu', '#e9f1fb')]:
            svg.append(f'<rect x="{x(start)}" y="{top}" width="{x(end)-x(start)}" height="195" fill="{fill}"/>'
                       f'<text x="{x((start+end)/2)}" y="{top-11}" text-anchor="middle">{label}</text>')
        for i in range(6):
            val = round(low+i*.2, 1)
            tick = f'{val:.1f}'.replace('.', ',')
            stroke = '#8599a5' if val == 0 else '#dbe3ea'
            svg.append(f'<path d="M80 {y(val)}h840" stroke="{stroke}"/>'
                       f'<text x="68" y="{y(val)+5}" text-anchor="end">{tick}</text>')
        for t in range(5, 13):
            svg.append(f'<text x="{x(t)}" y="{top+220}" text-anchor="middle">{t} s</text>')
        for mode, _, color in curves:
            points = ' '.join(f"{x(float(r['time_s'])):.1f},{y(float(r[key])):.1f}" for r in traces[mode])
            dash = 'stroke-dasharray="7 4"' if mode == 'ekf_imu' else ''
            svg.append(f'<polyline fill="none" stroke="{color}" stroke-width="3" {dash} points="{points}"/>')
    return '\n'.join(svg + ['</g></svg>\n'])
