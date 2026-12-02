"""Verifica los archivos del laboratorio con sus aplicaciones nativas."""

import argparse
import json
import math
import subprocess
import sys
import tomllib
from pathlib import Path

NOMBRE = "Bravo_Delta_Laboratorio"
CONFIG = Path(__file__).resolve().parents[1] / "config"
IMAGENES = {
    "CAD_Laboratorio.png": (1600, 1000),
    "Laboratorio_Delta.png": (1920, 1080),
    "Delta_Contacto.png": (1920, 1080),
    "Delta_Obstaculo.png": (1920, 1080),
    "Delta_Utillaje.png": (1920, 1080),
    "Comparativa_Delta.png": (1280, 720),
}


def exigir(condicion: bool, mensaje: str) -> None:
    """Indica qué condición de aceptación ha fallado."""
    if not condicion:
        raise ValueError(mensaje)


def leer(ruta: Path) -> dict:
    """Lee un registro JSON de la entrega."""
    return json.loads(ruta.read_text(encoding="utf-8"))


def verificar_cad(carpeta: Path) -> dict:
    """Reabre los sólidos, contrasta sus cotas y valida las mallas cerradas."""
    import FreeCAD as App
    import Mesh
    import Part

    doc = App.openDocument(str(carpeta / f"{NOMBRE}.FCStd"))
    try:
        piezas = [o for o in doc.Objects if o.TypeId == "Part::Feature"]
        exigir(len(piezas) == 155, f"Se esperaban 155 componentes de CAD, hay {len(piezas)}")
        for pieza in piezas:
            exigir(pieza.Shape.isValid() and bool(pieza.Shape.Solids), f"Sólido inválido: {pieza.Name}")
        step = Part.read(str(carpeta / f"{NOMBRE}.step"))
        n_solidos = sum(len(p.Shape.Solids) for p in piezas)
        exigir(step.isValid() and len(step.Solids) == n_solidos == 267, "El STEP difiere en número de sólidos")
        for eje in ("X", "Y", "Z"):
            for extremo, reducir in (("Min", min), ("Max", max)):
                attr = eje + extremo
                nativo = reducir(getattr(p.Shape.BoundBox, attr) for p in piezas)
                exigir(math.isclose(getattr(step.BoundBox, attr), nativo, abs_tol=0.01), f"Límite STEP {attr}")
        volumen = sum(p.Shape.Volume for p in piezas)
        exigir(math.isclose(step.Volume, volumen, rel_tol=1e-8), "El volumen total del STEP no coincide con FreeCAD")

        cotas = tomllib.loads((CONFIG / "laboratorio.toml").read_text(encoding="utf-8"))
        nombres = {
            "Deflector": ("Deflector",),
            "BarreraOptica": ("PieSensor", "SoporteSensor", "BarreraOptica"),
        }
        obstaculos = {}
        for clave, grupo in nombres.items():
            limites = Part.makeCompound([doc.getObject(n).Shape for n in grupo]).BoundBox
            ancho, largo, alto = limites.XLength, limites.YLength, limites.ZLength
            datos = cotas["obstaculos"][clave]
            for medido, esperado in zip(
                (*limites.Center, ancho, largo, alto), datos["centro"] + datos["medida"], strict=True
            ):
                exigir(math.isclose(medido, esperado * 1000, abs_tol=0.01), f"Cota CAD de {clave}")
            obstaculos[clave] = [round(v, 3) for v in (ancho, largo, alto)]
        stl = {}
        for path in sorted((carpeta / "STL").glob("*.stl")):
            malla = Mesh.Mesh(str(path))
            exigir(malla.isSolid() and malla.CountFacets > 0, f"STL abierto o vacío: {path.name}")
            exigir(abs(malla.BoundBox.ZMin) < 0.02, f"El STL no asienta en Z=0: {path.name}")
            stl[path.name] = malla.CountFacets
        exigir(
            set(stl) == {"Brazo1.stl", "PiezaEnsayo.stl", "Plataforma.stl", "Pie1.stl", "Bandeja.stl"},
            "El juego de STL no está completo",
        )
        return {
            "freecad": ".".join(App.Version()[:3]),
            "componentes": len(piezas),
            "solidos_step": n_solidos,
            "obstaculos_mm": obstaculos,
            "facetas_stl_cerrados": stl,
        }
    finally:
        App.closeDocument(doc.Name)


def verificar_blender(carpeta: Path) -> dict:
    """Comprueba las poses registradas de los once cuerpos en ambas escenas."""
    import bpy
    from mathutils import Quaternion, Vector

    bpy.ops.wm.open_mainfile(filepath=str(carpeta / f"{NOMBRE}.blend"))
    esperadas = {"recta": "Laboratorio · trayectoria recta", "rodeo": "Laboratorio · rodeo verificado"}
    exigir(set(bpy.data.scenes.keys()) == set(esperadas.values()), "Conjunto de escenas de Blender inesperado")
    fuentes = [font for font in bpy.data.fonts if font.filepath != "<builtin>"]
    exigir(len(fuentes) == 2 and all(font.packed_file for font in fuentes), "Tipografías sin empaquetar")
    ids = {p["id"] for p in json.loads((carpeta / "mallas.json").read_text(encoding="utf-8"))}
    resultados = {}
    for ruta, nombre in esperadas.items():
        s = bpy.data.scenes[nombre]
        bpy.context.window.scene = s
        registro = leer(carpeta / f"movimiento_{ruta}.json")
        marcos = {obj.name.split(".")[0]: obj for obj in s.objects if obj.type == "EMPTY"}
        exigir(set(marcos) == set(registro["nombres"]) and len(marcos) == 11, f"Marcos en {nombre}")
        exigir(
            {obj["FreeCAD"] for obj in s.objects if "FreeCAD" in obj} == ids and len(ids) == 155,
            f"Sólidos de origen CAD en {nombre}",
        )
        exigir(sum(obj.type == "CAMERA" for obj in s.objects) == 4 and s.camera is not None, f"Cámaras en {nombre}")
        fps = s.render.fps
        exigir(fps == 30, f"Frecuencia de animación en {nombre}")
        cuadros = {round(t * fps) + 1: poses for t, _, _, poses in registro["animacion"]}
        exigir(set(cuadros) == set(range(1, s.frame_end + 1)), f"Faltan fotogramas de telemetría en {nombre}")
        if ruta == "recta":
            marca = s.timeline_markers.get("CONTACTO CON DEFLECTOR")
            exigir(marca is not None and marca.frame == s.frame_end, "El contacto no coincide con el final en Blender")
        error_max = 0.0
        for frame, poses in cuadros.items():
            s.frame_set(frame)
            depsgraph = s.view_layers[0].depsgraph
            for cuerpo, (xyz, quat) in zip(registro["nombres"], poses, strict=True):
                obj = marcos[cuerpo].evaluated_get(depsgraph)
                error_max = max(error_max, (obj.location - Vector(xyz)).length)
                rotacion = Quaternion(quat)
                exigir(
                    min((obj.rotation_quaternion - rotacion).magnitude, (obj.rotation_quaternion + rotacion).magnitude)
                    < 2e-6,
                    f"Rotación distinta de la telemetría: {ruta}, {frame}, {cuerpo}",
                )
        exigir(error_max < 2e-6, f"Posición distinta de la telemetría en {nombre}")
        resultados[ruta] = {
            "fotogramas": len(cuadros),
            "cuerpos": len(marcos),
            "error_posicion_max_mm": error_max * 1000,
        }
    return {"blender": bpy.app.version_string, "fuentes_empaquetadas": len(fuentes), "escenas": resultados}


def verificar_archivos(carpeta: Path) -> dict:
    """Comprueba el modelo físico, los resultados y la decodificación de medios."""
    import mujoco
    from PIL import Image

    modelo = mujoco.MjModel.from_xml_path(str(carpeta / "Bravo_Delta_Lab.xml"))
    exigir(modelo.neq == 7 and modelo.nu == 3, "Cierres o actuadores ausentes en el MJCF")
    exigir(not modelo.eq_active0[modelo.equality("vacio").id], "El acople aparece activado al iniciar")
    cfg = tomllib.loads((CONFIG / "laboratorio.toml").read_text(encoding="utf-8"))
    for clave, cotas in cfg["obstaculos"].items():
        geom = modelo.geom(clave)
        exigir(
            all(math.isclose(a, b, abs_tol=1e-9) for a, b in zip(geom.pos, cotas["centro"], strict=True)),
            f"Posición de {clave} en MuJoCo",
        )
        exigir(
            all(math.isclose(a * 2, b, abs_tol=1e-9) for a, b in zip(geom.size, cotas["medida"], strict=True)),
            f"Dimensiones de {clave} en MuJoCo",
        )
    ensayos = carpeta / "ensayos" if (carpeta / "ensayos").is_dir() else carpeta
    resumen = leer(ensayos / "ensayos.json")
    recta, rodeo = resumen["recta"], resumen["rodeo"]
    for ruta in ("recta", "rodeo"):
        detalles = leer(ensayos / f"ensayo_{ruta}.json")
        traza = detalles.pop("traza")
        exigir(detalles == resumen[ruta], f"Resumen y traza no coinciden: {ruta}")
        exigir(math.isclose(traza[-1]["t_s"], detalles["tiempo_s"], abs_tol=0.021), f"Traza incompleta: {ruta}")
    exigir(
        not recta["exito"]
        and not recta["liberada"]
        and recta["contactos_obstaculos"] == [["Deflector", "volumen_pieza"]],
        "La recta debería detenerse con la pieza agarrada al detectar el deflector",
    )
    exigir(math.isclose(recta["tiempo_s"], recta["primer_contacto_obstaculo_s"]), "El impacto no detuvo la prueba")
    exigir(
        rodeo["exito"] and rodeo["liberada"] and not rodeo["contactos_obstaculos"] and not rodeo["contactos_bastidor"],
        "El rodeo debería liberar la pieza sin contactos",
    )
    exigir(
        rodeo["holgura_traslado_m"] > 0.01 and rodeo["error_deposito_m"] < 0.001,
        "El rodeo incumple la holgura mínima de 10 mm o supera 1 mm de error de depósito",
    )
    for nombre, dimensiones in IMAGENES.items():
        with Image.open(carpeta / nombre) as img:
            exigir(img.format == "PNG" and img.size == dimensiones, f"Tamaño o formato de {nombre}")
            img.verify()
    video = carpeta / "Ensayo_Bravo_Delta.mp4"
    datos = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=codec_name,width,height,nb_frames,duration",
            "-of",
            "json",
            str(video),
        ],
        text=True,
    )
    pista = json.loads(datos)["streams"][0]
    exigir(
        (pista["codec_name"], pista["width"], pista["height"], int(pista["nb_frames"])) == ("h264", 1280, 720, 280),
        "Especificación del vídeo inesperada",
    )
    subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i", str(video), "-f", "null", "-"], check=True)
    return {
        "mujoco": mujoco.__version__,
        "imagenes_png": len(IMAGENES),
        "video": pista,
        "recta_contacto_s": recta["primer_contacto_obstaculo_s"],
        "rodeo_ciclo_s": rodeo["tiempo_s"],
        "rodeo_holgura_mm": rodeo["holgura_traslado_m"] * 1000,
        "rodeo_error_deposito_mm": rodeo["error_deposito_m"] * 1000,
    }


def main() -> None:
    """Selecciona solo las comprobaciones del intérprete que se está usando."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("carpeta", type=Path)
    parser.add_argument("--parte", choices=("cad", "blender", "archivos"), required=True)
    parser.add_argument("--informe", type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else None)
    verificar = {"cad": verificar_cad, "blender": verificar_blender, "archivos": verificar_archivos}[args.parte]
    resultado = json.dumps(verificar(args.carpeta.resolve()), ensure_ascii=False, indent=2)
    if args.informe:
        args.informe.write_text(resultado + "\n", encoding="utf-8")
    print(resultado)


if __name__ == "__main__":
    main()
