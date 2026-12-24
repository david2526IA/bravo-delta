# Bravo Delta

Robot paralelo de sobremesa que recoge una pieza con ventosa y la deposita en una bandeja. La pregunta del ensayo es cuánto margen deja un rodeo programado cuando el camino directo está bloqueado por un deflector.

![El Delta recoge la pieza, rodea el deflector y la suelta](media/Demo.gif)

[Ver el vídeo y descargar CAD y Blender](https://github.com/david2526IA/bravo-delta/releases/latest) · [Resultados de los 16 pares](docs/evidencia/sensibilidad.json)

## Resultado

Probé dos rutas con **16 perturbaciones emparejadas**. Cada par comparte masa y descentrado inicial de la pieza. En las 16 rectas hubo contacto con el deflector y en los 16 rodeos se depositó sin contactos.

| Criterio del rodeo | Observado |
| --- | ---: |
| Holgura mínima de la pieza superior a 10 mm | 15,72 mm |
| Error final inferior a 1 mm | 0,33 mm como máximo |

Se usó la misma posición nominal de recogida y depósito, con hasta ±2,5 mm de descentrado por eje y ±25 % de variación de masa respecto a 18 g. La ventosa usa un acople ideal de MuJoCo, y el rodeo sigue puntos fijos con obstáculos conocidos. El ensayo mide el margen simulado y queda pendiente validar vacío, calibración y tolerancias físicas.

## Reproducir

Desde el repositorio, con Python 3.12. Este ensayo funciona por CPU.

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m bravo_delta sensibilidad --salida salidas/sensibilidad
```

El comando guarda el resultado por semilla y devuelve un error si alguna pareja incumple los criterios. El [manual](docs/manual.md) explica el ensamblaje FreeCAD, la escena de Blender, la comparación nominal, los límites del modelo y la verificación de los archivos.

[MIT para el código propio](LICENSE)

**Autor** [David (@david2526IA)](https://github.com/david2526IA)
