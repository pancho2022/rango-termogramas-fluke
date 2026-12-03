"""Selecciona archivos .IS2 / .IS3 por número, fecha u hora y los copia a una carpeta.

Sirve para no seleccionar a mano decenas de archivos en Fluke Connect Desktop:
se copian a una carpeta nueva y luego se importa esa carpeta completa.

También agrupa los archivos en "tomas": una toma es una serie de imágenes
seguidas, sin pausas largas entre ellas (por defecto, más de 60 s).

Uso con ventana (doble clic o sin argumentos):
    python seleccionar.py

Uso en consola:
    python seleccionar.py CARPETA --tomas
    python seleccionar.py CARPETA --desde 1026 --hasta 1115 --copiar aleta
    python seleccionar.py CARPETA --toma 3 --copiar manos_toma3
    python seleccionar.py CARPETA --fecha 2026-11-10 --hora 09:30-10:15 --copiar vasos
"""
import argparse
import csv
import datetime as dt
import glob
import json
import os
import re
import shutil
import sys
import zipfile

EXTENSIONES = ('.is2', '.is3')
PAUSA_TOMA = 60  # segundos sin fotos que separan una toma de la siguiente


class Archivo:
    def __init__(self, ruta):
        self.ruta = ruta
        self.nombre = os.path.basename(ruta)
        self.tipo = os.path.splitext(self.nombre)[1][1:].upper()
        m = re.search(r'(\d+)', self.nombre)
        self.numero = int(m.group(1)) if m else -1
        self.fecha = None  # fecha y hora de captura (reloj de la cámara)
        self.tmin = self.tmax = None
        self.toma = 0
        self._leer_metadatos()

    def _leer_metadatos(self):
        try:
            z = zipfile.ZipFile(self.ruta)
        except (zipfile.BadZipFile, OSError):
            # Los .IS3 (video) no son ZIP: se usa la fecha de modificación.
            self.fecha = dt.datetime.fromtimestamp(os.path.getmtime(self.ruta))
            return
        with z:
            # La cámara escribe el ZIP al capturar: la fecha interna es la de captura.
            self.fecha = dt.datetime(*z.infolist()[0].date_time)
            if 'ImageProperties.json' in z.namelist():
                try:
                    p = json.loads(z.read('ImageProperties.json'))
                    self.tmin = float(p.get('IRPROP_THERMAL_IMAGE_MIN_TEMP_C'))
                    self.tmax = float(p.get('IRPROP_THERMAL_IMAGE_MAX_TEMP_C'))
                except (TypeError, ValueError):
                    pass

    def fila(self):
        f = self.fecha.strftime('%Y-%m-%d %H:%M:%S') if self.fecha else ''
        t = lambda v: '' if v is None else '%.1f' % v
        return [self.nombre, self.tipo, f, self.toma, t(self.tmin), t(self.tmax)]


def listar(carpeta):
    rutas = [r for r in glob.glob(os.path.join(carpeta, '*')) if r.lower().endswith(EXTENSIONES)]
    archivos = sorted((Archivo(r) for r in rutas), key=lambda a: (a.numero, a.nombre))
    agrupar_tomas(archivos)
    return archivos


def agrupar_tomas(archivos, pausa=PAUSA_TOMA):
    """Numera las tomas: nueva toma si pasan más de `pausa` s desde la foto anterior."""
    toma, anterior = 0, None
    for a in archivos:
        if anterior is None or a.fecha is None or anterior.fecha is None or \
                abs((a.fecha - anterior.fecha).total_seconds()) > pausa:
            toma += 1
        a.toma = toma
        anterior = a


def resumen_tomas(archivos):
    tomas = {}
    for a in archivos:
        tomas.setdefault(a.toma, []).append(a)
    filas = []
    for n, grupo in sorted(tomas.items()):
        ini, fin = grupo[0], grupo[-1]
        fecha = ini.fecha.strftime('%Y-%m-%d') if ini.fecha else ''
        hora = '%s-%s' % (ini.fecha.strftime('%H:%M:%S'), fin.fecha.strftime('%H:%M:%S')) if ini.fecha and fin.fecha else ''
        filas.append((n, len(grupo), ini.nombre, fin.nombre, fecha, hora))
    return filas


def _hora(texto):
    return dt.datetime.strptime(texto.strip(), '%H:%M').time()


def filtrar(archivos, desde=None, hasta=None, fecha=None, hora=None, toma=None, tipo=None):
    """Filtros opcionales. hora = 'HH:MM-HH:MM'. toma = número o lista de números."""
    if hora:
        h1, h2 = (_hora(x) for x in hora.split('-'))
    if isinstance(toma, int):
        toma = [toma]
    out = []
    for a in archivos:
        if desde is not None and a.numero < desde:
            continue
        if hasta is not None and a.numero > hasta:
            continue
        if fecha and (a.fecha is None or a.fecha.strftime('%Y-%m-%d') != fecha):
            continue
        if hora and (a.fecha is None or not h1 <= a.fecha.time() <= h2):
            continue
        if toma and a.toma not in toma:
            continue
        if tipo and a.tipo != tipo.upper():
            continue
        out.append(a)
    return out


def copiar(archivos, destino, mover=False):
    """Copia (o mueve) los archivos y guarda un indice.csv con lo copiado."""
    os.makedirs(destino, exist_ok=True)
    for a in archivos:
        (shutil.move if mover else shutil.copy2)(a.ruta, os.path.join(destino, a.nombre))
    with open(os.path.join(destino, 'indice.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['archivo', 'tipo', 'fecha_captura', 'toma', 'min_C_camara', 'max_C_camara'])
        w.writerows(a.fila() for a in archivos)
    return len(archivos)


# ---------------------------------------------------------------- consola

def consola(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('carpeta', help='carpeta con los .IS2 / .IS3')
    ap.add_argument('--desde', type=int, help='número inicial, por ejemplo 1026 (IR_01026)')
    ap.add_argument('--hasta', type=int, help='número final, incluido')
    ap.add_argument('--fecha', help='AAAA-MM-DD')
    ap.add_argument('--hora', help='intervalo HH:MM-HH:MM')
    ap.add_argument('--toma', type=int, nargs='+', help='número(s) de toma, ver --tomas')
    ap.add_argument('--tipo', choices=['IS2', 'IS3', 'is2', 'is3'])
    ap.add_argument('--pausa', type=int, default=PAUSA_TOMA, help='segundos que separan dos tomas (60)')
    ap.add_argument('--tomas', action='store_true', help='mostrar las tomas encontradas')
    ap.add_argument('--copiar', metavar='DESTINO', help='carpeta donde copiar la selección')
    ap.add_argument('--mover', action='store_true', help='mover en vez de copiar')
    a = ap.parse_args(argv)

    archivos = listar(a.carpeta)
    if a.pausa != PAUSA_TOMA:
        agrupar_tomas(archivos, a.pausa)
    if not archivos:
        sys.exit('No hay archivos .IS2 / .IS3 en %s' % a.carpeta)

    if a.tomas:
        print('%-5s %6s  %-14s %-14s %-10s %s' % ('toma', 'fotos', 'primera', 'última', 'fecha', 'hora'))
        for n, c, i, f, d, h in resumen_tomas(archivos):
            print('%-5d %6d  %-14s %-14s %-10s %s' % (n, c, i, f, d, h))
        return

    sel = filtrar(archivos, a.desde, a.hasta, a.fecha, a.hora, a.toma, a.tipo)
    if not sel:
        sys.exit('Ningún archivo cumple el filtro.')
    print('%d archivos: %s ... %s' % (len(sel), sel[0].nombre, sel[-1].nombre))
    if a.copiar:
        n = copiar(sel, a.copiar, a.mover)
        print('%s %d archivos en %s' % ('Movidos' if a.mover else 'Copiados', n, os.path.abspath(a.copiar)))
    else:
        for x in sel:
            print('  '.join(str(v) for v in x.fila()))
        print('Agrega --copiar CARPETA para copiarlos.')


# ---------------------------------------------------------------- ventana

def ventana():
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    estado = {'archivos': [], 'carpeta': ''}
    root = tk.Tk()
    root.title('Seleccionar termogramas')
    root.geometry('980x620')

    barra = ttk.Frame(root, padding=6)
    barra.pack(fill='x')
    lbl_carpeta = ttk.Label(barra, text='Sin carpeta')

    filtros = ttk.Frame(root, padding=(6, 0))
    filtros.pack(fill='x')
    campos = {}
    for i, (clave, texto, ancho) in enumerate([('desde', 'Desde N.º', 8), ('hasta', 'Hasta N.º', 8),
                                               ('fecha', 'Fecha AAAA-MM-DD', 11),
                                               ('hora', 'Hora HH:MM-HH:MM', 12), ('toma', 'Toma(s) 1,3', 8)]):
        ttk.Label(filtros, text=texto).grid(row=0, column=2 * i, padx=(0, 3))
        e = ttk.Entry(filtros, width=ancho)
        e.grid(row=0, column=2 * i + 1, padx=(0, 10))
        campos[clave] = e

    cuerpo = ttk.Panedwindow(root, orient='horizontal')
    cuerpo.pack(fill='both', expand=True, padx=6, pady=6)

    marco_t = ttk.Labelframe(cuerpo, text='Tomas (clic = seleccionar la toma)')
    tabla_t = ttk.Treeview(marco_t, columns=('toma', 'fotos', 'primera', 'ultima', 'hora'), show='headings')
    for c, t, w in [('toma', 'Toma', 45), ('fotos', 'Fotos', 50), ('primera', 'Primera', 95),
                    ('ultima', 'Última', 95), ('hora', 'Hora', 125)]:
        tabla_t.heading(c, text=t)
        tabla_t.column(c, width=w, anchor='center')
    tabla_t.pack(fill='both', expand=True)
    cuerpo.add(marco_t, weight=1)

    marco_a = ttk.Labelframe(cuerpo, text='Archivos (Ctrl o Mayús + clic para elegir varios)')
    cols = ('archivo', 'tipo', 'fecha', 'toma', 'tmin', 'tmax')
    tabla_a = ttk.Treeview(marco_a, columns=cols, show='headings', selectmode='extended')
    for c, t, w in [('archivo', 'Archivo', 110), ('tipo', 'Tipo', 45), ('fecha', 'Captura', 145),
                    ('toma', 'Toma', 45), ('tmin', 'Mín °C', 60), ('tmax', 'Máx °C', 60)]:
        tabla_a.heading(c, text=t)
        tabla_a.column(c, width=w, anchor='center')
    sb = ttk.Scrollbar(marco_a, orient='vertical', command=tabla_a.yview)
    tabla_a.configure(yscrollcommand=sb.set)
    tabla_a.pack(side='left', fill='both', expand=True)
    sb.pack(side='right', fill='y')
    cuerpo.add(marco_a, weight=2)

    pie = ttk.Frame(root, padding=6)
    pie.pack(fill='x')
    lbl_sel = ttk.Label(pie, text='0 seleccionados')
    lbl_sel.pack(side='left')

    def cargar_tablas(lista):
        tabla_a.delete(*tabla_a.get_children())
        for a in lista:
            tabla_a.insert('', 'end', iid=a.ruta, values=a.fila())
        tabla_t.delete(*tabla_t.get_children())
        for n, c, i, f, d, h in resumen_tomas(estado['archivos']):
            tabla_t.insert('', 'end', iid=str(n), values=(n, c, i, f, ('%s %s' % (d[5:], h)).strip()))
        actualizar_contador()

    def abrir():
        carpeta = filedialog.askdirectory(title='Carpeta con los .IS2 / .IS3')
        if not carpeta:
            return
        root.config(cursor='watch')
        root.update()
        estado['archivos'] = listar(carpeta)
        estado['carpeta'] = carpeta
        root.config(cursor='')
        lbl_carpeta.config(text='%s  (%d archivos)' % (carpeta, len(estado['archivos'])))
        cargar_tablas(estado['archivos'])

    def aplicar():
        v = {k: e.get().strip() for k, e in campos.items()}
        try:
            tomas = [int(x) for x in re.split(r'[,\s]+', v['toma']) if x] or None
            sel = filtrar(estado['archivos'],
                          int(v['desde']) if v['desde'] else None,
                          int(v['hasta']) if v['hasta'] else None,
                          v['fecha'] or None, v['hora'] or None, tomas)
        except ValueError as err:
            messagebox.showerror('Filtro', 'Revisa el filtro: %s' % err)
            return
        cargar_tablas(sel)
        tabla_a.selection_set(tabla_a.get_children())

    def limpiar():
        for e in campos.values():
            e.delete(0, 'end')
        cargar_tablas(estado['archivos'])

    def elegir_toma(_evento):
        tomas = {int(i) for i in tabla_t.selection()}
        ids = [a.ruta for a in estado['archivos'] if a.toma in tomas]
        visibles = set(tabla_a.get_children())
        if not set(ids) <= visibles:
            cargar_tablas(estado['archivos'])
        tabla_a.selection_set(ids)
        if ids:
            tabla_a.see(ids[0])

    def actualizar_contador(_evento=None):
        lbl_sel.config(text='%d seleccionados de %d visibles' % (len(tabla_a.selection()), len(tabla_a.get_children())))

    def copiar_sel(mover=False):
        rutas = set(tabla_a.selection())
        sel = [a for a in estado['archivos'] if a.ruta in rutas]
        if not sel:
            messagebox.showinfo('Copiar', 'No hay archivos seleccionados.')
            return
        destino = filedialog.askdirectory(title='Carpeta de destino (puede ser nueva)', mustexist=False)
        if not destino:
            return
        if mover and not messagebox.askyesno('Mover', 'Se moverán %d archivos. ¿Continuar?' % len(sel)):
            return
        n = copiar(sel, destino, mover)
        if mover:
            estado['archivos'] = listar(estado['carpeta'])
            cargar_tablas(estado['archivos'])
        messagebox.showinfo('Listo', '%d archivos en:\n%s\n\nEn Fluke Connect, importa esa carpeta completa.' % (n, destino))
        if sys.platform.startswith('win'):
            os.startfile(destino)

    ttk.Button(barra, text='Abrir carpeta…', command=abrir).pack(side='left')
    lbl_carpeta.pack(side='left', padx=10)
    ttk.Button(filtros, text='Filtrar', command=aplicar).grid(row=0, column=10, padx=4)
    ttk.Button(filtros, text='Quitar filtro', command=limpiar).grid(row=0, column=11)
    ttk.Button(pie, text='Mover selección…', command=lambda: copiar_sel(True)).pack(side='right')
    ttk.Button(pie, text='Copiar selección…', command=copiar_sel).pack(side='right', padx=6)
    ttk.Button(pie, text='Seleccionar todo', command=lambda: (tabla_a.selection_set(tabla_a.get_children()))).pack(side='right')
    tabla_t.bind('<<TreeviewSelect>>', elegir_toma)
    tabla_a.bind('<<TreeviewSelect>>', actualizar_contador)
    for e in campos.values():
        e.bind('<Return>', lambda _e: aplicar())

    if len(sys.argv) > 1 and os.path.isdir(sys.argv[1]):
        estado['carpeta'] = sys.argv[1]
        estado['archivos'] = listar(sys.argv[1])
        lbl_carpeta.config(text='%s  (%d archivos)' % (sys.argv[1], len(estado['archivos'])))
        cargar_tablas(estado['archivos'])
    root.mainloop()


if __name__ == '__main__':
    if len(sys.argv) == 1 or (len(sys.argv) == 2 and os.path.isdir(sys.argv[1]) and sys.argv[1] != '-h'):
        ventana()
    else:
        consola(sys.argv[1:])
