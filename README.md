# Termografía didáctica: lectura y edición de imágenes Fluke .IS2

Código del trabajo de integración curricular «Termografía didáctica de termofluidos para la visualización y comprensión de fenómenos de termofluidos» (Escuela Politécnica Nacional, Facultad de Ingeniería Mecánica).

Lee los archivos radiométricos `.IS2` de una cámara Fluke Ti480 PRO, calcula la temperatura de cada píxel y genera imágenes con un rango fijo de temperatura. Con un rango fijo, un mismo color representa la misma temperatura en toda la secuencia, y las imágenes se pueden unir en un video.

## Archivos

| Archivo | Función |
|---|---|
| `is2.py` | Lee un `.IS2` y devuelve la matriz de temperatura (480 × 640, °C). |
| `rango_toma.py` | Calcula la mínima y la máxima de cada imagen de una toma, guarda un CSV y propone un rango común para el video. |
| `rango_fijo.py` | Colorea todas las imágenes de una carpeta con el mismo rango y guarda un CSV con mínima, máxima y punto central. |
| `seleccionar.py` | Agrupa los `.IS2` / `.IS3` en tomas, filtra por número, fecha u hora y copia la selección a una carpeta. |
| `paleta_fluke.npy` | Paleta de 256 colores tomada de la barra de color de la cámara. |

## Uso

```
pip install -r requirements.txt
python rango_fijo.py carpeta_is2 salida --min 25 --max 85
python rango_fijo.py carpeta_is2 salida --min 15 --max 33 --emisividad 0.95
```

Si `--min` es mayor que `--max`, la paleta se invierte.

### Rango común de una toma

Doble clic en `rango_toma.bat`: se elige la carpeta, se escribe (opcional) el número de la primera y la última imagen y se pulsa «Calcular rango». Desde la consola:

```
python rango_toma.py "C:\fotos fluke\17 nov 2" --desde 4781 --hasta 6109
python rango_toma.py carpeta1 carpeta2 --toma 3 --emisividad 0.95
```

Se guardan dos archivos en la carpeta de las imágenes: `rango_<primera>_<última>.csv` (una fila por imagen: mínima, máxima, percentiles 0,1 % y 99,9 %, media; se abre con Excel) y `rango_<primera>_<última>.txt` (el resumen). El resumen da dos rangos, redondeados a 0,5 °C:

- **Recomendado:** deja saturar hasta el 5 % de las imágenes en cada extremo (`--recorte`), para que unas pocas imágenes atípicas no estiren la escala. Indica cuáles se saturan.
- **Completo:** de la mínima más baja a la máxima más alta; ninguna imagen se satura.

El rango elegido se escribe en Fluke Connect (escala manual) para todas las imágenes de la toma. Ejemplo: en los vasos (IR_04781 a IR_06109, 330 imágenes) el programa propone 19,0 °C a 42,5 °C; en el video se usó 19,5 °C a 42 °C.

Para seleccionar archivos sin hacerlo uno por uno:

```
python seleccionar.py                      # abre una ventana
python seleccionar.py carpeta_is2 --tomas  # lista las tomas
python seleccionar.py carpeta_is2 --desde 1026 --hasta 1115 --copiar aleta
python seleccionar.py carpeta_is2 --toma 2 3 --copiar manos
```

Una toma es una serie de imágenes sin pausas de más de 60 s (se cambia con `--pausa`). La carpeta de destino recibe un `indice.csv` con lo copiado.

## Rangos usados en el trabajo

| Experimento | Rango |
|---|---|
| Aleta de aluminio | 25 a 85 °C |
| Vasos con agua caliente | 19,5 a 42 °C |
| Impresión 3D | 25 a 60 °C |
| Mano humana | 15 a 33 °C |

## Método

1. Se extrae la señal del detector y la curva de calibración de fábrica del archivo.
2. Se separa la radiación del objeto de la reflejada por el entorno, con la emisividad y la temperatura de fondo.
3. Se calcula la temperatura de cada píxel con la curva de calibración.

En 90 imágenes de la aleta, la mínima, la máxima y el punto central coincidieron con Fluke Connect Desktop 2.0.11, con una diferencia máxima de 0,05 °C.

## Créditos

El formato `.IS2` se interpretó con ayuda del repositorio abierto [Fluke-Thermal-Reader_Python](https://github.com/LoriGH25/Fluke-Thermal-Reader_Python) (licencia MIT). El código se escribió con apoyo del asistente Claude (Anthropic). Los videos del trabajo se montaron en DaVinci Resolve.

## Licencia

MIT.
