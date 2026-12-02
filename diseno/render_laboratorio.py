"""Renderiza la secuencia de traslado del Blender del laboratorio para el vídeo."""

import math
import sys
from pathlib import Path

import bpy
from escena_blender import apuntar, gpu

FPS = 24
INICIO = 0.63
FINAL = 5.86


def main() -> None:
    """Captura a tiempo real desde la recogida hasta la retirada."""
    salida = Path(sys.argv[-1]).resolve()
    salida.mkdir(parents=True, exist_ok=True)
    s = bpy.data.scenes["Laboratorio · rodeo verificado"]
    bpy.context.window.scene = s
    gpu([s])
    s.render.use_persistent_data = True
    s.render.resolution_x, s.render.resolution_y, s.render.resolution_percentage = 1280, 720, 100
    s.cycles.denoising_use_gpu = s.cycles.device == "GPU"
    s.cycles.samples = 10
    s.cycles.adaptive_threshold = 0.095
    s.cycles.max_bounces = 6
    s.cycles.transmission_bounces = 5
    cam = next(obj for obj in s.objects if obj.type == "CAMERA" and obj.name.startswith("04 · Frente"))
    s.camera = cam
    cam.data.lens = 48
    for i in range(math.ceil((FINAL - INICIO) * FPS)):
        fotograma = salida / f"traslado_{i:04d}.png"
        if fotograma.exists():
            continue
        t = i / FPS + INICIO
        f = t * s.render.fps + 1
        s.frame_set(int(f), subframe=f % 1)
        fase = i / ((FINAL - INICIO) * FPS)
        cam.location = (0.32 - 0.085 * fase, -0.65 + 0.025 * fase, 0.334 + 0.032 * fase)
        apuntar(cam, (0.019, 0.012, 0.197))
        temporal = fotograma.with_suffix(".tmp.png")
        s.render.filepath = str(temporal)
        bpy.ops.render.render(write_still=True)
        temporal.replace(fotograma)


if __name__ == "__main__":
    main()
