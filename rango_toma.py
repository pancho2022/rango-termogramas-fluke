"""Calcula la mínima y la máxima de cada imagen .IS2 de una toma y propone un rango común.

Con un rango común, un mismo color representa la misma temperatura en todo el
video. El rango propuesto se escribe luego en Fluke Connect (o en rango_fijo.py).

Uso:
    python rango_toma.py                                   # abre una ventana
    python rango_toma.py CARPETA [CARPETA ...] --desde 4781 --hasta 6109
    python rango_toma.py CARPETA --toma 3 --emisividad 0.95 --paso 0.5

Salida:
    rango_<primera>_<última>.csv   una fila por imagen (mínima, máxima, percentiles)
    rango_<primera>_<última>.txt   resumen con el rango recomendado

Dos rangos:
    completo     va de la mínima más baja a la máxima más alta de la toma.
    recomendado  usa los percentiles de cada imagen (0,1 % y 99,9 %), para que un
                 píxel aislado no estire la escala, y deja saturar hasta el 5 %
                 de las imágenes en cada extremo (--recorte), para que unas pocas
                 imágenes atípicas no cambien la escala de todo el video.
Los dos se redondean hacia afuera al múltiplo de --paso (0,5 °C por defecto).
"""
import argparse
import csv
import math
import os
import sys

import numpy as np

import is2
import seleccionar


def _f(v):
    """Número con coma decimal, como en el resto del trabajo."""
    return ('%.2f' % v).replace('.', ',')


def _abajo(v, paso):
    return math.floor(v / paso + 1e-9) * paso


def _arriba(v, paso):
    return math.ceil(v / paso - 1e-9) * paso


def analizar(archivos, emisividad=None, p_bajo=0.1, p_alto=99.9, avance=None):
    """Devuelve una lista de diccionarios, uno por imagen .IS2."""
    filas = []
    is2s = [a for a in archivos if a.tipo == 'IS2']
    for i, a in enumerate(is2s, 1):
        T, meta = is2.leer(a.ruta, emisividad=emisividad)
        v = T[np.isfinite(T)]
        lo, hi = np.percentile(v, [p_bajo, p_alto])
        filas.append(dict(
            imagen=os.path.splitext(a.nombre)[0],
            numero=a.numero,
            captura=a.fecha.strftime('%Y-%m-%d %H:%M:%S') if a.fecha else '',
            minima=float(v.min()), maxima=float(v.max()),
            p_bajo=float(lo), p_alto=float(hi),
            media=float(v.mean()),
            emisividad=meta['emisividad'],
        ))
        if avance:
            avance(i, len(is2s))
    return filas


def proponer(filas, paso=0.5, recorte=5.0):
    """Rango completo y rango recomendado, redondeados hacia afuera.

    recorte: % de imágenes que se permite saturar en cada extremo. Sirve para
    que unas pocas imágenes atípicas (el agua recién vertida, una mano que
    cruza el cuadro) no estiren la escala de todo el video.
    """
    mn = min(filas, key=lambda f: f['minima'])
    mx = max(filas, key=lambda f: f['maxima'])
    bajos = np.array([f['p_bajo'] for f in filas])
    altos = np.array([f['p_alto'] for f in filas])
    lo = _abajo(float(np.percentile(bajos, recorte)), paso)
    hi = _arriba(float(np.percentile(altos, 100 - recorte)), paso)
    fuera_arriba = [f['imagen'] for f in filas if f['p_alto'] > hi]
    fuera_abajo = [f['imagen'] for f in filas if f['p_bajo'] < lo]
    return dict(
        completo=(_abajo(mn['minima'], paso), _arriba(mx['maxima'], paso)),
        recomendado=(lo, hi), recorte=recorte,
        fuera_arriba=fuera_arriba, fuera_abajo=fuera_abajo,
        img_min=mn['imagen'], img_max=mx['imagen'],
        min_real=mn['minima'], max_real=mx['maxima'],
    )


def guardar(filas, rango, destino, p_bajo, p_alto):
    os.makedirs(destino, exist_ok=True)
    base = os.path.join(destino, 'rango_%s_%s' % (filas[0]['imagen'], filas[-1]['imagen']))
    pb, pa = ('%g' % p_bajo).replace('.', ','), ('%g' % p_alto).replace('.', ',')
    cols = ['imagen', 'captura', 'minima_C', 'maxima_C', 'percentil_%s_C' % pb, 'percentil_%s_C' % pa,
            'media_C', 'emisividad']
    # Punto y coma y coma decimal: Excel en español lo abre bien con doble clic.
    with open(base + '.csv', 'w', newline='', encoding='utf-8-sig') as fh:
        w = csv.writer(fh, delimiter=';')
        w.writerow(cols)
        for f in filas:
            w.writerow([f['imagen'], f['captura'], _f(f['minima']), _f(f['maxima']), _f(f['p_bajo']),
                        _f(f['p_alto']), _f(f['media']), _f(f['emisividad'])])
    texto = resumen(filas, rango, p_bajo, p_alto)
    with open(base + '.txt', 'w', encoding='utf-8') as fh:
        fh.write(texto)
    return base, texto


def _lista(nombres):
    if not nombres:
        return 'ninguna'
    if len(nombres) <= 4:
        return ', '.join(nombres)
    return '%d imágenes, de %s a %s' % (len(nombres), nombres[0], nombres[-1])


def resumen(filas, r, p_bajo, p_alto):
    c, k = r['completo'], r['recomendado']
    return '\n'.join([
        'Toma: %s a %s (%d imágenes)' % (filas[0]['imagen'], filas[-1]['imagen'], len(filas)),
        'Mínima más baja: %s °C (%s)' % (_f(r['min_real']), r['img_min']),
        'Máxima más alta: %s °C (%s)' % (_f(r['max_real']), r['img_max']),
        '',
        'Rango recomendado: %s °C a %s °C' % (_f(k[0]), _f(k[1])),
        '  Imágenes que se saturan arriba: %s' % _lista(r['fuera_arriba']),
        '  Imágenes que se saturan abajo:  %s' % _lista(r['fuera_abajo']),
        'Rango completo:    %s °C a %s °C  (ninguna imagen se satura)' % (_f(c[0]), _f(c[1])),
        '',
        'Criterio: en cada imagen se toman los percentiles %s %% y %s %%; luego se deja fuera '
        'hasta el %s %% de las imágenes en cada extremo.' % (str(p_bajo).replace('.', ','),
                                                         str(p_alto).replace('.', ','),
                                                         ('%g' % r['recorte']).replace('.', ',')),
        'Escriba el rango elegido en Fluke Connect (escala manual) para todas las imágenes de la toma.',
        '',
    ])


def consola(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('carpetas', nargs='+', help='una o más carpetas con archivos .IS2')
    ap.add_argument('--desde', type=int, help='número de la primera imagen, p. ej. 4781')
    ap.add_argument('--hasta', type=int, help='número de la última imagen, p. ej. 6109')
    ap.add_argument('--toma', type=int, nargs='+', help='número de toma (ver seleccionar.py --tomas)')
    ap.add_argument('--fecha', help='AAAA-MM-DD')
    ap.add_argument('--hora', help='HH:MM-HH:MM')
    ap.add_argument('--emisividad', type=float, help='por defecto, la guardada por la cámara')
    ap.add_argument('--paso', type=float, default=0.5, help='redondeo del rango, °C (0,5 por defecto)')
    ap.add_argument('--pbajo', type=float, default=0.1, help='percentil bajo, %% (0,1 por defecto)')
    ap.add_argument('--palto', type=float, default=99.9, help='percentil alto, %% (99,9 por defecto)')
    ap.add_argument('--recorte', type=float, default=5.0,
                    help='%% de imágenes que se permite saturar en cada extremo (5 por defecto; 0 = ninguna)')
    ap.add_argument('--salida', help='carpeta para el CSV y el resumen (por defecto, la primera carpeta)')
    a = ap.parse_args(argv)

    archivos = reunir(a.carpetas)
    sel = seleccionar.filtrar(archivos, a.desde, a.hasta, a.fecha, a.hora, a.toma, 'IS2')
    if not sel:
        sys.exit('No hay archivos .IS2 con esos filtros.')
    print('Leyendo %d imágenes...' % len(sel))
    filas = analizar(sel, a.emisividad, a.pbajo, a.palto,
                     avance=lambda i, n: print('\r  %d/%d' % (i, n), end='', flush=True))
    print()
    rango = proponer(filas, a.paso, a.recorte)
    base, texto = guardar(filas, rango, a.salida or a.carpetas[0], a.pbajo, a.palto)
    print(texto)
    print('Tabla: %s.csv' % base)


def reunir(carpetas):
    """Junta varias carpetas; si un número de imagen se repite, se usa la primera copia."""
    vistos, archivos = set(), []
    for c in carpetas:
        for a in seleccionar.listar(c):
            if a.nombre.upper() not in vistos:
                vistos.add(a.nombre.upper())
                archivos.append(a)
    archivos.sort(key=lambda a: (a.numero, a.nombre))
    seleccionar.agrupar_tomas(archivos)
    return archivos


def ventana():
    import tkinter as tk
    from tkinter import filedialog, messagebox

    root = tk.Tk()
    root.title('Rango de temperatura de una toma')
    v = {k: tk.StringVar() for k in ('carpeta', 'desde', 'hasta', 'emisividad')}
    v['paso'] = tk.StringVar(value='0,5')
    estado = tk.StringVar(value='Elija la carpeta con los archivos .IS2.')

    def elegir():
        c = filedialog.askdirectory(title='Carpeta con archivos .IS2')
        if c:
            v['carpeta'].set(c)

    def num(s, tipo=float):
        s = s.get().strip().replace(',', '.')
        return tipo(s) if s else None

    def calcular():
        try:
            if not v['carpeta'].get():
                raise ValueError('Elija una carpeta.')
            archivos = reunir([v['carpeta'].get()])
            sel = seleccionar.filtrar(archivos, num(v['desde'], int), num(v['hasta'], int), tipo='IS2')
            if not sel:
                raise ValueError('No hay archivos .IS2 en ese intervalo.')

            def avance(i, n):
                estado.set('Leyendo %d de %d...' % (i, n))
                root.update()
            filas = analizar(sel, num(v['emisividad']), avance=avance)
            rango = proponer(filas, num(v['paso']) or 0.5)
            base, texto = guardar(filas, rango, v['carpeta'].get(), 0.1, 99.9)
            estado.set('Listo. Tabla guardada en %s.csv' % os.path.basename(base))
            messagebox.showinfo('Rango de la toma', texto + '\nTabla: ' + base + '.csv')
        except Exception as e:  # se muestra el error en la ventana
            estado.set('Error: %s' % e)
            messagebox.showerror('Error', str(e))

    f = tk.Frame(root, padx=12, pady=12)
    f.pack(fill='both')
    tk.Button(f, text='Carpeta...', command=elegir).grid(row=0, column=0, sticky='w')
    tk.Entry(f, textvariable=v['carpeta'], width=55).grid(row=0, column=1, columnspan=3, sticky='we')
    for i, (k, t) in enumerate([('desde', 'Desde imagen n.º (opcional)'), ('hasta', 'Hasta imagen n.º (opcional)'),
                                ('emisividad', 'Emisividad (vacío = la de la cámara)'), ('paso', 'Redondeo, °C')], 1):
        tk.Label(f, text=t).grid(row=i, column=0, sticky='w', pady=2)
        tk.Entry(f, textvariable=v[k], width=12).grid(row=i, column=1, sticky='w')
    tk.Button(f, text='Calcular rango', command=calcular).grid(row=5, column=0, pady=8, sticky='w')
    tk.Label(f, textvariable=estado, fg='gray25').grid(row=6, column=0, columnspan=4, sticky='w')
    root.mainloop()


if __name__ == '__main__':
    if len(sys.argv) > 1:
        consola(sys.argv[1:])
    else:
        ventana()
