# Bravo Delta

Robot paralelo de sobremesa para trasladar piezas pequeñas. Tres servos fijos mueven tres brazos y seis tirantes con rótulas. Cada pareja forma un paralelogramo que mantiene casi horizontal la plataforma de la ventosa. La herramienta se desplaza en X, Y y Z.

## Laboratorio de clasificación

La entrega digital del laboratorio está en el ZIP de publicación. La célula se sitúa en un recinto ficticio de 5,55 × 4,52 m con bancos de trabajo, carro de muestras, instrumentación, canaleta y resguardos parciales. Las cotas del mecanismo y de los obstáculos se mantienen en `config/delta.toml` y `config/laboratorio.toml`.

### Abrir la entrega

Descomprime el ZIP en una carpeta. FreeCAD y Blender pueden abrir sus archivos directamente. Para repetir los ensayos o regenerar el diseño, entra en `fuentes/` y prepara el entorno Python indicado en esta guía.

| Archivo | Qué revisar |
| --- | --- |
| `Bravo_Delta_Laboratorio.FCStd` y `Bravo_Delta_Laboratorio.step` | 155 componentes agrupados. Oculta el grupo del recinto en FreeCAD para inspeccionar la célula de cerca. |
| `Bravo_Delta_Laboratorio.blend` | Selecciona «Laboratorio · rodeo verificado» o «Laboratorio · trayectoria recta». Reproduce desde el fotograma 1. En la recta, el marcador de contacto coincide con el último fotograma. Cada escena ofrece cuatro cámaras. |
| `STL/` | Cinco mallas cerradas de referencia. Los archivos STL usan coordenadas en milímetros. |
| `CAD_Laboratorio.png`, `Laboratorio_Delta.png`, `Delta_Obstaculo.png`, `Delta_Utillaje.png`, `Delta_Contacto.png` | Isométrica de FreeCAD, conjunto del laboratorio, traslado, utillaje y primer contacto. |
| `Ensayo_Bravo_Delta.mp4` y `Comparativa_Delta.png` | Extracto del ciclo y planta de la posición XY medida de la pieza. |
| `Bravo_Delta_Lab.xml`, `ensayos/`, `movimiento_*.json` y `mallas.json` | Modelo MuJoCo, resultados por ruta, poses de animación y exportación intermedia del CAD. |
| `Verificacion_Laboratorio.json` y `SHA256SUMS` | Resultados de la verificación y huellas SHA-256 de los archivos empaquetados. |

### Ensayos y criterios de aceptación

En MuJoCo, el deflector de aluminio sobresale 67 mm sobre la mesa. El cuerpo simulado del sensor incluye el soporte y la carcasa. El rodeo usa puntos programados y posiciones de recogida y depósito conocidas. La instrumentación y la lectura fotoeléctrica son elementos de representación.

| Comprobación | Criterio | Resultado |
| --- | --- | --- |
| Recta con deflector | Terminar en el primer contacto entre pieza y deflector | Contacto a los 2,706 s. La pieza sigue acoplada al terminar la simulación. |
| Rodeo con deflector | Depositar y liberar sin contacto con obstáculos ni bastidor. Holgura de pieza superior a 10 mm y error final inferior a 1 mm. | Ciclo de 6,438 s, holgura mínima de 15,87 mm y error de depósito de 0,26 mm. |
| Banco original | Completar las cuatro parejas de estaciones en las 16 repeticiones | 16 de 16 ciclos. Error de depósito de 0,06 a 0,31 mm. |
| Control negativo | Rechazar el vacío cuando se pide recoger con 10 mm de descentrado | Acople rechazado. El comando devuelve código 1 y guarda la traza. |
| FreeCAD, STEP y STL | Reabrir todos los sólidos, comprobar límites y volumen del STEP, y confirmar el cierre de las mallas | 155 componentes, 267 sólidos en el STEP y 5 STL cerrados. |
| Blender | Evaluar la posición y rotación de los 11 cuerpos en cada fotograma contra la telemetría. Verificar modelos CAD, cámaras y fuentes. | 82 fotogramas en la recta y 194 en el rodeo. Cuatro cámaras por escena y dos fuentes empaquetadas. |
| Imágenes y vídeo | Abrir los PNG y decodificar la pista completa del vídeo | 6 PNG y 280 fotogramas H.264 a 1280 × 720, con una duración de 11,67 s. |

La holgura se calcula en cada paso de integración como una separación conservadora entre la envolvente de la pieza y los dos obstáculos. Los 6,438 s incluyen preparación, retorno y asentamiento. El vídeo muestra un extracto del ciclo a tiempo real y añade una comparación final.

La verificación cubre el diseño digital. Para fabricar o poner en marcha el prototipo quedan la selección de actuadores y vacío, las tolerancias de fabricación, el montaje, la calibración y la validación física de los resguardos. El modelo representa el agarre como una restricción de pose y la parada como el fin del ensayo simulado.

### Verificar los archivos

Ejecuta estos comandos desde `fuentes/` en la copia descomprimida. Dentro del proyecto, ejecuta desde la raíz y sustituye `..` por `salidas/entrega`. Para la comprobación de CAD, usa un intérprete capaz de importar los módulos de FreeCAD. FFmpeg y ffprobe deben estar en el PATH.

```bash
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python diseno/verificar_laboratorio.py .. --parte archivos
python diseno/verificar_laboratorio.py .. --parte cad
blender -b --python-exit-code 1 -P diseno/verificar_laboratorio.py -- .. --parte blender
```

Desde la carpeta que contiene `SHA256SUMS`, ejecuta `sha256sum -c SHA256SUMS` para comprobar los archivos extraídos. El código de cada verificador indica si pasó el criterio y se puede guardar su salida con `--informe archivo.json`.

### Regenerar el laboratorio

Desde la raíz del proyecto o la carpeta `fuentes/` de la entrega. Prepara el entorno con `requirements.txt`. La reproducción se comprobó con Python 3.12, MuJoCo 3.5.0, FreeCAD 1.1.4 y Blender 4.5.16 LTS.

```bash
.venv/bin/python -m bravo_delta laboratorio --salida salidas/laboratorio
python diseno/cad_laboratorio.py --gui --vista-cad salidas/laboratorio/movimiento_rodeo.json salidas/laboratorio
blender -b --python-expr "import sys; sys.path.insert(0,'diseno')" \
  --python-exit-code 1 -P diseno/blender_laboratorio.py -- salidas/laboratorio
blender -b salidas/laboratorio/Bravo_Delta_Laboratorio.blend \
  --python-expr "import sys; sys.path.insert(0,'diseno')" \
  --python-exit-code 1 -P diseno/render_laboratorio.py -- salidas/laboratorio_frames
.venv/bin/python diseno/video_laboratorio.py salidas/laboratorio salidas/laboratorio_frames
```

En una sesión sin pantalla puedes omitir `--gui --vista-cad` al exportar los sólidos. Para los rótulos del vídeo usa Lato y FFmpeg. El archivo de Blender lleva las tipografías empaquetadas. Vuelve a renderizar el vídeo en una carpeta de fotogramas vacía si has cambiado el diseño o la trayectoria.

## Geometría y ensayos

Las cotas compartidas están en `config/delta.toml`. Brazo actuado de 130 mm, tirante de 320 mm entre rótulas, separación de 33 mm por pareja, ejes a 485 mm y mesa de utillaje a 103 mm del suelo de la célula.

Los 16 ciclos simulados se completaron en cuatro pares de estaciones, con masas de 13,9 a 22,3 g y descentrado aleatorio del origen de hasta ±2,5 mm por eje. La trayectoria usa interpolación quíntica, cinemática inversa y compensación de velocidad en el mando del servo. El máximo error de seguimiento registrado fue de 0,56 mm y el error de depósito de 0,06 a 0,31 mm. La pieza se elevó unos 58 mm y quedó apoyada tras desactivar el acople. Un intento con un offset nominal de 10 mm rechazó el agarre. Las métricas se obtuvieron en simulación con el acople ideal de MuJoCo. La aceptación exige elevar la pieza más de 50 mm, depositarla a menos de 12 mm del centro y evitar contacto entre robot y bastidor.

El agarre conmuta una restricción de pose cuando el centro de la ventosa llega a la tolerancia; la pieza vuelve a estar libre al soltarla. La simulación no calcula vacío, fugas, caudal, deformación del labio ni tolerancias de fabricación. Las coordenadas de las estaciones se conocen por calibración; el proyecto no detecta piezas por cámara. Quedan la selección de servos, reductoras, bomba y materiales, y las pruebas de montaje, resguardos y precisión del equipo físico.

## Ejecutar y regenerar

Desde el ZIP, ejecuta los comandos dentro de `fuentes/`. Usa Python 3.12 para instalar las versiones fijadas de MuJoCo, NumPy y Pillow.

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m bravo_delta evaluar --salida salidas/banco
.venv/bin/python -m bravo_delta exportar --ensayo salidas/banco/ciclo_000.json --salida salidas/entrega
```

Referencias de arquitectura paralela y restricciones dinámicas. [EPFL](https://www.epfl.ch/labs/rehassist/research/industrial-robotics/parallel-robotics/) · [MuJoCo](https://mujoco.readthedocs.io/en/3.5.0/XMLreference.html#equality)

## Licencia

El código propio se distribuye bajo [MIT](../LICENSE). La tipografía Lato conserva su [licencia OFL](../Licencias/Lato.txt).

## Demostración de portada

La animación de portada usa el intervalo de 2,45 a 7,50 s del MP4 del laboratorio, que reproduce las poses registradas en MuJoCo. El clip es una visualización de la simulación.
