"""Genera imágenes térmicas con un rango fijo de temperatura.

Uso:
    python rango_fijo.py CARPETA_IS2 SALIDA --min 25 --max 85 [--emisividad 0.95]

Todas las imágenes de la carpeta se colorean con el mismo rango, de modo que
un mismo color representa la misma temperatura en toda la secuencia.
Si --min es mayor que --max la paleta se invierte.
"""
import argparse
import csv
import glob
import os

import numpy as np
from PIL import Image

import is2


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('entrada', help='carpeta con archivos .IS2')
    ap.add_argument('salida', help='carpeta de salida')
    ap.add_argument('--min', type=float, required=True, dest='tmin', help='temperatura del color más oscuro, °C')
    ap.add_argument('--max', type=float, required=True, dest='tmax', help='temperatura del color más claro, °C')
    ap.add_argument('--emisividad', type=float, default=None, help='por defecto, la guardada por la cámara')
    ap.add_argument('--paleta', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), 'paleta_fluke.npy'))
    ap.add_argument('--escala', type=int, default=2, help='factor de ampliación de la imagen')
    a = ap.parse_args()

    paleta = np.load(a.paleta)  # 256 x 3, uint8
    os.makedirs(a.salida, exist_ok=True)
    archivos = sorted(glob.glob(os.path.join(a.entrada, '*.IS2')) + glob.glob(os.path.join(a.entrada, '*.is2')))
    filas = []
    for ruta in archivos:
        nombre = os.path.splitext(os.path.basename(ruta))[0]
        T, meta = is2.leer(ruta, emisividad=a.emisividad)
        filas.append((nombre, round(float(np.nanmin(T)), 2), round(float(np.nanmax(T)), 2),
                      round(float(T[240, 320]), 2), meta['emisividad']))
        T = np.nan_to_num(T, nan=min(a.tmin, a.tmax))
        idx = (np.clip((T - a.tmin) / (a.tmax - a.tmin), 0, 1) * 255).astype(np.uint8)
        img = Image.fromarray(paleta[idx])
        if a.escala > 1:
            img = img.resize((img.width * a.escala, img.height * a.escala), Image.BICUBIC)
        img.save(os.path.join(a.salida, nombre + '.jpg'), quality=93)
    with open(os.path.join(a.salida, 'temperaturas.csv'), 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['imagen', 'minima_C', 'maxima_C', 'centro_C', 'emisividad'])
        w.writerows(filas)
    print('%d imágenes en %s' % (len(filas), a.salida))


if __name__ == '__main__':
    main()
