"""Renderiza la trayectoria registrada con las mallas del CAD."""

import sys
from pathlib import Path

import bpy
from escena_blender import gpu


def main() -> None:
    """Dibuja todo el ciclo desde la cámara de detalle."""
    destino = Path(sys.argv[-1]).resolve()
    destino.mkdir(parents=True, exist_ok=True)
    escena = next(s for s in bpy.data.scenes if s.name.startswith("02"))
    bpy.context.window.scene = escena
    escena.render.resolution_percentage = 60
    escena.cycles.samples = 16
    escena.cycles.adaptive_threshold = 0.045
    escena.cycles.use_denoising = True
    escena.render.use_persistent_data = True
    escena.render.filepath = str(destino / "delta_")
    gpu([escena])
    bpy.ops.render.render(animation=True)


if __name__ == "__main__":
    main()
