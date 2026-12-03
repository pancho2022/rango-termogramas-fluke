"""Lectura de archivos .IS2 de cámaras termográficas Fluke.

Devuelve la temperatura de cada píxel en °C. El archivo .IS2 es un ZIP que
contiene la señal del detector (IR.data), la curva de calibración de fábrica
(CalibrationData.gpbenc) y los parámetros de la captura (IRImageInfo.gpbenc).

Probado con una Fluke Ti480 PRO (640 x 480 píxeles).
"""
import json
import struct
import zipfile

import numpy as np

ANCHO, ALTO = 640, 480


def _protobuf(buf):
    """Decodificador mínimo de protobuf: lista de (campo, tipo, valor)."""
    i, out = 0, []

    def varint(i):
        r = s = 0
        while True:
            b = buf[i]
            i += 1
            r |= (b & 0x7F) << s
            s += 7
            if b < 0x80:
                return r, i

    while i < len(buf):
        key, i = varint(i)
        campo, tipo = key >> 3, key & 7
        if tipo == 0:
            v, i = varint(i)
        elif tipo == 1:
            v = buf[i:i + 8]
            i += 8
        elif tipo == 2:
            n, i = varint(i)
            v = buf[i:i + n]
            i += n
        elif tipo == 5:
            v = struct.unpack('<f', buf[i:i + 4])[0]
            i += 4
        else:
            raise ValueError('tipo de campo no soportado: %d' % tipo)
        out.append((campo, tipo, v))
    return out


def _calibracion(z):
    """Tramos de la curva de calibración: (T_min, T_max, a, b, c), señal = a + b*T + c*T^2."""
    top = _protobuf(z.read('CalibrationData.gpbenc'))
    inner = [v for f, w, v in top if f == 3 and w == 2][0]
    tramos = []
    for f, w, v in _protobuf(inner):
        if f == 9 and w == 2:
            d = {ff: vv for ff, ww, vv in _protobuf(v)}
            tramos.append((d[1], d[2], d[3], d[4], d[5]))
    return tramos


def _senal(T, tramos):
    for lo, hi, a, b, c in tramos:
        if lo <= T <= hi:
            return a + b * T + c * T * T
    raise ValueError('temperatura fuera de la calibración: %s' % T)


def _temperatura(S, tramos):
    T = np.full(S.shape, np.nan)
    for lo, hi, a, b, c in tramos[1:]:
        s_lo = a + b * lo + c * lo * lo
        s_hi = a + b * hi + c * hi * hi
        m = (S >= s_lo) & (S <= s_hi) & np.isnan(T)
        if not m.any():
            continue
        disc = b * b - 4 * c * (a - S[m])
        T[m] = (-b + np.sqrt(np.maximum(disc, 0))) / (2 * c)
    return T


def leer(ruta, emisividad=None, fondo=None):
    """Lee un archivo .IS2.

    emisividad, fondo: si se dejan en None se usan los valores guardados por
    la cámara. Devuelve (T, meta): T es una matriz de 480 x 640 en °C y meta
    un diccionario con la emisividad, la temperatura de fondo y la transmisión.
    """
    z = zipfile.ZipFile(ruta)
    info = {f: v for f, w, v in _protobuf(z.read('Images/Main/IRImageInfo.gpbenc'))}
    eps_cam, fondo_cam, tau = info.get(10), info.get(11), info.get(12, 1.0)
    eps = eps_cam if emisividad is None else emisividad
    bg = fondo_cam if fondo is None else fondo
    datos = z.read('Images/Main/IR.data')
    bruto = np.frombuffer(datos[-ANCHO * ALTO * 2:], dtype='<u2').reshape(ALTO, ANCHO).astype(np.float64)
    tramos = _calibracion(z)
    # Se separa la radiación del objeto de la reflejada del entorno.
    S = (bruto - (1 - eps) * _senal(bg, tramos)) / eps
    T = _temperatura(S, tramos)
    props = json.loads(z.read('ImageProperties.json')) if 'ImageProperties.json' in z.namelist() else {}
    return T, dict(emisividad=eps, emisividad_camara=eps_cam, fondo=bg, transmision=tau, propiedades=props)
