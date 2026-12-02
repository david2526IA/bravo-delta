"""Construye renders y un taller editable con las mallas reales del CAD."""

import argparse
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

MATERIALES = {
    "estructura": ((0.054, 0.069, 0.075), 0.65, 0.41),
    "acero": ((0.49, 0.53, 0.55), 0.81, 0.36),
    "inox": ((0.33, 0.36, 0.37), 0.78, 0.27),
    "acetal": ((0.59, 0.62, 0.60), 0.0, 0.54),
    "turquesa": ((0.045, 0.34, 0.30), 0.26, 0.34),
    "carbono": ((0.025, 0.031, 0.035), 0.30, 0.38),
    "goma": ((0.028, 0.030, 0.029), 0.0, 0.59),
    "bandeja": ((0.047, 0.16, 0.21), 0.14, 0.51),
    "pieza": ((0.72, 0.18, 0.036), 0.0, 0.36),
    "cobre": ((0.58, 0.36, 0.133), 0.75, 0.34),
    "ambar": ((0.79, 0.41, 0.064), 0.08, 0.48),
    "grafito": ((0.054, 0.062, 0.073), 0.0, 0.43),
    "naranja": ((0.64, 0.15, 0.029), 0.0, 0.41),
    "aluminio": ((0.52, 0.55, 0.57), 0.79, 0.29),
    "lente": ((0.017, 0.058, 0.068), 0.4, 0.16),
    "blanco": ((0.76, 0.79, 0.74), 0.03, 0.50),
    "negro": ((0.018, 0.024, 0.029), 0.0, 0.42),
    "rojo": ((0.49, 0.042, 0.025), 0.04, 0.42),
    "azul": ((0.04, 0.068, 0.17), 0.08, 0.43),
    "morado": ((0.14, 0.067, 0.19), 0.11, 0.46),
    "laton": ((0.61, 0.42, 0.14), 0.67, 0.32),
    "verde": ((0.048, 0.22, 0.12), 0.12, 0.42),
    "petroleo": ((0.039, 0.26, 0.22), 0.05, 0.35),
    "gris": ((0.33, 0.38, 0.40), 0.46, 0.41),
    "ámbar": ((0.70, 0.41, 0.04), 0.16, 0.36),
}


def grupo(escena: bpy.types.Scene, name: str) -> bpy.types.Collection:
    """Crea una colección funcional fácil de activar en Blender."""
    col = bpy.data.collections.new(name)
    escena.collection.children.link(col)
    return col


def pbr(nombre: str, color: tuple, metal: float, rugosidad: float) -> bpy.types.Material:
    """Crea un acabado físico con ruido de rugosidad y microrelieve a escala."""
    mat = bpy.data.materials.new(nombre)
    mat.diffuse_color, mat.use_nodes = (*color, 1), True
    nodos, enlaces = mat.node_tree.nodes, mat.node_tree.links
    bs = nodos.get("Principled BSDF")
    bs.inputs["Base Color"].default_value = (*color, 1)
    bs.inputs["Metallic"].default_value = metal
    bs.inputs["Roughness"].default_value = rugosidad
    textura = nombre in {"estructura", "acero", "inox", "carbono", "suelo", "acetal", "pieza", "turquesa", "petroleo"}
    if textura:
        coord = nodos.new("ShaderNodeTexCoord")
        ruido = nodos.new("ShaderNodeTexNoise")
        ruido.inputs["Scale"].default_value = 190 if nombre == "suelo" else 600
        ruido.inputs["Detail"].default_value = 3.2
        enlaces.new(coord.outputs["Object"], ruido.inputs["Vector"])
        mapa = nodos.new("ShaderNodeMapRange")
        mapa.inputs["To Min"].default_value = max(0.05, rugosidad - 0.115)
        mapa.inputs["To Max"].default_value = min(0.9, rugosidad + 0.13)
        enlaces.new(ruido.outputs["Fac"], mapa.inputs["Value"])
        enlaces.new(mapa.outputs["Result"], bs.inputs["Roughness"])
        bump = nodos.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.26 if nombre == "suelo" else 0.17
        bump.inputs["Distance"].default_value = 0.0012 if nombre == "suelo" else 0.00009
        enlaces.new(ruido.outputs["Fac"], bump.inputs["Height"])
        enlaces.new(bump.outputs["Normal"], bs.inputs["Normal"])
    if nombre == "acrílico":
        bs.inputs["Transmission Weight"].default_value = 0.98
        bs.inputs["IOR"].default_value = 1.489
        bs.inputs["Coat Weight"].default_value = 0.25
    return mat


def mover(obj: bpy.types.Object, col: bpy.types.Collection) -> None:
    """Vincula la pieza a su colección funcional."""
    for previa in list(obj.users_collection):
        previa.objects.unlink(obj)
    col.objects.link(obj)


def caja(
    col: bpy.types.Collection, name: str, xyz: tuple, medida: tuple, mat: bpy.types.Material, bisel: float = 0.002
) -> bpy.types.Object:
    """Crea una caja con cantos quebrados y dimensiones físicas."""
    bpy.ops.mesh.primitive_cube_add(size=1, location=xyz)
    m = bpy.context.object
    m.name, m.dimensions = name, medida
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    m.data.materials.append(mat)
    if bisel:
        b = m.modifiers.new("Aristas reales", "BEVEL")
        b.width, b.segments = bisel, 3
        m.modifiers.new("Normales ponderadas", "WEIGHTED_NORMAL")
    mover(m, col)
    return m


def pivote(col: bpy.types.Collection, nombre: str) -> bpy.types.Object:
    """Crea un marco de cuerpo sólido editable."""
    obj = bpy.data.objects.new(nombre, None)
    col.objects.link(obj)
    obj.empty_display_type, obj.empty_display_size = "PLAIN_AXES", 0.03
    return obj


def etiqueta(
    col: bpy.types.Collection,
    valor: str,
    xyz: tuple,
    escala: float,
    mat: bpy.types.Material,
    rotacion: tuple = (0, 0, 0),
) -> None:
    """Aplica texto a una placa funcional."""
    datos = bpy.data.curves.new(valor, "FONT")
    datos.body, datos.size, datos.align_x = valor, escala, "CENTER"
    obj = bpy.data.objects.new(valor, datos)
    col.objects.link(obj)
    obj.location, obj.rotation_euler = xyz, rotacion
    datos.materials.append(mat)


def curva(
    col: bpy.types.Collection, nombre: str, puntos: list[tuple], mat: bpy.types.Material, radio: float
) -> bpy.types.Spline:
    """Crea el recorrido editable de un cable tubular."""
    datos = bpy.data.curves.new(nombre, "CURVE")
    datos.dimensions, datos.bevel_depth, datos.bevel_resolution = "3D", radio, 4
    s = datos.splines.new("BEZIER")
    s.bezier_points.add(len(puntos) - 1)
    for punto, xyz in zip(s.bezier_points, puntos, strict=True):
        punto.co = xyz
        punto.handle_left_type = punto.handle_right_type = "AUTO"
    obj = bpy.data.objects.new(nombre, datos)
    col.objects.link(obj)
    datos.materials.append(mat)
    return s


def entrada_malla(pieza: dict, mat: bpy.types.Material) -> bpy.types.Mesh:
    """Importa BREP teselado a escala y reúne costuras coplanares."""
    mesh = bpy.data.meshes.new(pieza["id"])
    vertices = [Vector(v) * 0.001 for v in pieza["vertices"]]
    mesh.from_pydata(vertices, [], pieza["caras"])
    mesh.validate()
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=0.0000005)
    bmesh.ops.dissolve_limit(bm, angle_limit=math.radians(0.30), verts=list(bm.verts), edges=list(bm.edges))
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    mesh.materials.append(mat)
    for polygon in mesh.polygons:
        polygon.use_smooth = len(polygon.vertices) <= 4 and abs(polygon.normal.z) < 0.999
    mesh.set_sharp_from_angle(angle=math.radians(38))
    return mesh


def escena(nombre: str, muestras: int) -> bpy.types.Scene:
    """Configura sesión Cycles en metros y ajusta encuadre 1080p."""
    s = bpy.data.scenes.new(nombre)
    bpy.context.window.scene = s
    s.unit_settings.system = "METRIC"
    s.render.engine, s.cycles.samples = "CYCLES", muestras
    s.cycles.use_denoising = True
    s.cycles.adaptive_threshold = 0.014
    s.render.resolution_x, s.render.resolution_y, s.render.resolution_percentage = 1920, 1080, 100
    s.render.fps = 30
    s.render.image_settings.file_format = "PNG"
    s.view_settings.view_transform = "AgX"
    s.view_settings.look = "AgX - Medium High Contrast"
    s.view_settings.exposure = -0.98
    s.world = bpy.data.worlds.new(nombre)
    s.world.use_nodes = True
    fondo = s.world.node_tree.nodes.get("Background")
    fondo.inputs["Color"].default_value = (0.50, 0.57, 0.62, 1)
    fondo.inputs["Strength"].default_value = 0.28
    return s


def apuntar(obj: bpy.types.Object, objetivo: tuple) -> None:
    """Orienta la vista hacia un punto de trabajo."""
    obj.rotation_euler = (Vector(objetivo) - obj.location).to_track_quat("-Z", "Y").to_euler()


def camara(col: bpy.types.Collection, nombre: str, xyz: tuple, mira: tuple, focal: float) -> bpy.types.Object:
    """Crea una vista con distancia focal en milímetros."""
    datos = bpy.data.cameras.new(nombre)
    datos.lens, datos.clip_start, datos.clip_end = focal, 0.004, 60
    obj = bpy.data.objects.new(nombre, datos)
    col.objects.link(obj)
    obj.location = xyz
    apuntar(obj, mira)
    return obj


def luz(
    col: bpy.types.Collection,
    nombre: str,
    pos: tuple,
    obj: tuple,
    potencia: float,
    lado: float,
    color: tuple,
    lado2: float | None = None,
) -> None:
    """Iluminación de fuente superficial."""
    datos = bpy.data.lights.new(nombre, "AREA")
    datos.energy, datos.size, datos.color = potencia, lado, color
    if lado2:
        datos.shape, datos.size_y = "RECTANGLE", lado2
    elem = bpy.data.objects.new(nombre, datos)
    col.objects.link(elem)
    elem.location = pos
    apuntar(elem, obj)


def montar(s: bpy.types.Scene, piezas: list, mallas: dict, registro: dict, mats: dict) -> int:
    """Anima los once cuerpos de la célula desde datos registrados."""
    col = grupo(s, "Máquina · sólidos del CAD")
    cableado = grupo(s, "Neumática y cableado")
    marcos = {}
    for clave, (pos, quat) in registro["neutro"].items():
        obj = pivote(col, clave)
        obj.rotation_mode = "QUATERNION"
        obj.location, obj.rotation_quaternion = pos, quat
        marcos[clave] = obj
    for p in piezas:
        obj = bpy.data.objects.new(p["nombre"], mallas[p["id"]])
        col.objects.link(obj)
        obj["FreeCAD"] = p["id"]
        obj.parent = marcos.get(p["marco"])
    tubo = curva(
        cableado,
        "Tubo de vacío PA Ø5",
        [(0, 0, 0.54), (0.006, -0.007, 0.49), (0.059, -0.032, 0.385), (0.038, -0.021, 0.29), (0.007, -0.002, 0.239)],
        mats["carbono"],
        0.0025,
    )
    curva(
        cableado,
        "Alimentación hacia la bandeja",
        [
            (0, 0, 0.54),
            (-0.09, 0.03, 0.563),
            (-0.22, 0.14, 0.548),
            (-0.305, 0.26, 0.514),
            (-0.308, 0.282, 0.34),
            (-0.31, 0.28, 0.12),
        ],
        mats["goma"],
        0.005,
    )
    n_plataforma = registro["nombres"].index("plataforma")
    ultimo, elegido = 1, None
    for t, fase, activo, poses in registro["animacion"]:
        f = round(t * 30) + 1
        for nombre, (pos, quat) in zip(registro["nombres"], poses, strict=True):
            obj = marcos[nombre]
            obj.location, obj.rotation_quaternion = pos, quat
            obj.keyframe_insert("location", frame=f)
            obj.keyframe_insert("rotation_quaternion", frame=f)
        x, y, z = poses[n_plataforma][0]
        for j, p in (
            (2, (0.047 + x * 0.23, -0.020 + y * 0.2, 0.378)),
            (3, (x + 0.031, y - 0.023, z + 0.061)),
            (4, (x + 0.007, y - 0.002, z + 0.008)),
        ):
            control = tubo.bezier_points[j]
            control.co = p
            control.keyframe_insert("co", frame=f)
        if fase == "Elevación" and activo and elegido is None and z > 0.206:
            elegido = f
        ultimo = f
    for marco in marcos.values():
        for c in marco.animation_data.action.fcurves:
            for k in c.keyframe_points:
                k.interpolation = "LINEAR"
    s.frame_end = ultimo
    return elegido or ultimo // 2


def taller(s: bpy.types.Scene, mats: dict, vista: str) -> None:
    """Viste la bancada con un banco realista, zonas de acceso y protecciones laterales."""
    col = grupo(s, "Laboratorio y protecciones")
    foto = grupo(s, "Cámaras y luz de taller")
    suelo = pbr("suelo", (0.12, 0.16, 0.16), 0.07, 0.54)
    pared = pbr("Polvo mineral", (0.42, 0.46, 0.44), 0.0, 0.69)
    vidrio = pbr("acrílico", (0.86, 0.96, 0.96), 0.0, 0.072)
    caja(col, "Pavimento de resina", (0, 0, -0.884), (8, 7, 0.13), suelo, 0)
    caja(col, "Pared de taller", (0, 1.56, 0.52), (6.6, 0.08, 2.7), pared, 0)
    caja(col, "Rodapié", (0, 1.514, -0.759), (6.6, 0.012, 0.12), mats["estructura"])
    for y in (-1.9, -1.02, 0.82):
        caja(col, "Junta sellada", (0.1, y, -0.8188), (6.3, 0.004, 0.0005), mats["goma"], 0)
    caja(col, "Banco de montaje fenólico", (0.02, 0, -0.0277), (1.07, 0.814, 0.055), mats["acetal"], 0.007)
    for x in (-0.445, 0.47):
        for y in (-0.36, 0.36):
            caja(col, "Pata de acero del banco", (x, y, -0.433), (0.047, 0.047, 0.754), mats["estructura"], 0.005)
            caja(col, "Pata niveladora", (x, y, -0.797), (0.064, 0.061, 0.031), mats["goma"], 0.008)
    for y in (-0.36, 0.36):
        caja(col, "Travesaño del banco", (0, y, -0.567), (0.93, 0.044, 0.047), mats["estructura"], 0.004)
    caja(col, "Cajonera industrial", (-0.22, -0.035, -0.40), (0.37, 0.63, 0.67), mats["estructura"], 0.012)
    for z in (-0.16, -0.283, -0.411, -0.54, -0.664):
        caja(col, "Frente de cajón", (-0.22, -0.350, z), (0.337, 0.029, 0.106), mats["gris"], 0.004)
        caja(col, "Tirador", (-0.22, -0.371, z + 0.026), (0.117, 0.026, 0.014), mats["acero"], 0.003)
    caja(col, "Resguardo posterior de policarbonato", (0, 0.283, 0.313), (0.584, 0.004, 0.372), vidrio)
    if vista != "detalle":
        caja(col, "Resguardo lateral de policarbonato", (0.311, 0.0, 0.313), (0.004, 0.530, 0.372), vidrio)
    if vista != "detalle":
        caja(col, "Base de bandeja de entrada", (-0.205, 0.137, 0.108), (0.116, 0.086, 0.010), mats["bandeja"], 0.003)
        for lado in (-1, 1):
            caja(
                col,
                "Borde de bandeja de entrada",
                (-0.205 + lado * 0.055, 0.137, 0.119),
                (0.006, 0.086, 0.025),
                mats["bandeja"],
                0.002,
            )
        for i in range(3):
            pieza = caja(
                col, "Pieza en espera", (-0.237 + i * 0.032, 0.137, 0.123), (0.023, 0.024, 0.018), mats["pieza"], 0.002
            )
            pieza.rotation_euler.z = math.radians((-5, 1, 3)[i])
        etiqueta(col, "ENTRADA", (-0.207, 0.077, 0.1032), 0.008, mats["grafito"])
    # Los canalones y bancos de atrás definen la escala del laboratorio.
    caja(col, "Canaleta de instrumentación", (0.11, 1.505, -0.08), (3.15, 0.026, 0.071), mats["gris"], 0.007)
    for x in (-0.75, 0.74, 1.83):
        caja(col, "Caja de toma industrial", (x, 1.482, -0.079), (0.085, 0.022, 0.056), mats["acetal"], 0.004)
        for xx in (x - 0.017, x + 0.017):
            caja(col, "Alvéolo de toma", (xx, 1.468, -0.079), (0.009, 0.004, 0.012), mats["negro"], 0.001)
    if vista == "familia":
        caja(
            col,
            "Banco de instrumentos del laboratorio",
            (1.24, 1.06, -0.14),
            (1.16, 0.54, 0.059),
            mats["estructura"],
            0.007,
        )
        for x in (0.73, 1.75):
            for y in (0.83, 1.30):
                caja(
                    col,
                    "Soporte de banco de instrumentos",
                    (x, y, -0.489),
                    (0.038, 0.038, 0.65),
                    mats["estructura"],
                    0.003,
                )
        for x in (1.06, 1.36):
            caja(col, "Contenedor de taller apilable", (x, 1.15, -0.054), (0.21, 0.27, 0.11), mats["bandeja"], 0.011)
        caja(col, "Distribución de aire", (1.40, 1.48, 0.65), (0.78, 0.04, 0.025), mats["acero"], 0.003)
    # Estación de parada y señal de alimentación sobre el panel fijo de la bancada.
    caja(col, "Caja de pulsadores", (0.402, -0.191, 0.078), (0.118, 0.102, 0.154), mats["estructura"], 0.008)
    caja(col, "Frontal amarillo de parada", (0.403, -0.245, 0.105), (0.076, 0.012, 0.074), mats["ambar"], 0.007)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=12, radius=0.028, location=(0.403, -0.253, 0.105))
    seta = bpy.context.object
    seta.name, seta.scale.y = "Seta de paro", 0.36
    seta.data.materials.append(mats["rojo"])
    mover(seta, col)
    curva(
        col,
        "Cable de alimentación con prensaestopas",
        [(0.402, -0.144, 0.13), (0.397, -0.084, 0.11), (0.404, 0.13, 0.07), (0.405, 0.39, 0.028), (0.38, 0.445, -0.11)],
        mats["negro"],
        0.004,
    )
    caja(col, "Placa de identificación", (0, -0.3001, 0.55), (0.216, 0.004, 0.021), mats["negro"], 0.001)
    etiqueta(col, "BRAVO DELTA", (0, -0.3025, 0.546), 0.012, mats["blanco"], (math.pi / 2, 0, 0))
    etiqueta(col, "PUESTO DE CLASIFICACIÓN", (0, -0.254, 0.104), 0.009, mats["estructura"])
    for x in (-0.62, 0.62):
        caja(col, "Luminaria difusa", (x, 0.26, 1.38), (0.93, 0.11, 0.028), mats["blanco"], 0.007)
    luz(foto, "Difusa principal", (0.17, -0.88, 1.30), (0, 0, 0.19), 94, 0.84, (1.0, 0.94, 0.84), 0.49)
    luz(foto, "Ventana de fábrica", (-1.22, -0.06, 0.92), (0, 0, 0.27), 82, 0.71, (0.77, 0.89, 1.0), 0.58)
    luz(foto, "Recorte superior", (0.26, 0.64, 1.04), (0, 0, 0.13), 73, 0.56, (0.88, 1.0, 0.95), 0.32)
    luz(
        foto,
        "Línea LED sobre el área de trabajo",
        (0.03, -0.02, 0.509),
        (0, 0, 0.111),
        3.8,
        0.18,
        (0.94, 0.98, 1.0),
        0.046,
    )
    if vista == "detalle":
        s.camera = camara(foto, "Rótulas y ventosa", (0.397, -0.541, 0.348), (0.008, -0.003, 0.188), 60)
    elif vista == "familia":
        s.camera = camara(foto, "Las tres bases a escala", (2.05, -3.30, 1.32), (0.32, -0.36, -0.23), 36)
    else:
        s.camera = camara(foto, "Célula en montaje", (1.02, -1.53, 0.720), (0.005, -0.003, 0.255), 39)
        camara(foto, "Vista lateral de mantenimiento", (-1.16, -0.57, 0.663), (0, 0, 0.23), 43)
        camara(foto, "Cenital del utillaje", (0, 0, 0.448), (0, 0, 0.105), 42)


def gpu(escenas: list) -> None:
    """Selecciona OptiX o CUDA con retorno a CPU."""
    pref = bpy.context.preferences.addons["cycles"].preferences
    for tipo in ("OPTIX", "CUDA"):
        try:
            pref.compute_device_type = tipo
            pref.refresh_devices()
        except (RuntimeError, TypeError):
            continue
        if not any(d.type == tipo for d in pref.devices):
            continue
        for d in pref.devices:
            d.use = d.type == tipo
        for s in escenas:
            s.cycles.device = "GPU"
        return


def main() -> None:
    """Guarda el taller editable, imágenes 1080p."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mallas", type=Path)
    parser.add_argument("movimiento", type=Path)
    parser.add_argument("salida", type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    piezas = json.loads(args.mallas.read_text(encoding="utf-8"))
    registro = json.loads(args.movimiento.read_text(encoding="utf-8"))
    mats = {n: pbr(n, *par) for n, par in MATERIALES.items()}
    mallas = {p["id"]: entrada_malla(p, mats[p["material"]]) for p in piezas}
    inicial = bpy.context.scene
    configuracion = [
        ("01 · Célula de clasificación", "celula", "Delta_Taller", 112),
        ("02 · Herramienta y paralelogramos", "detalle", "Delta_Detalle", 112),
    ]
    tomas = []
    for titulo, vista, render, samples in configuracion:
        s = escena(titulo, samples)
        frame = montar(s, piezas, mallas, registro, mats)
        taller(s, mats, vista)
        s.frame_set(frame)
        tomas.append((s, render))
    bpy.data.scenes.remove(inicial)
    gpu([s for s, _ in tomas])
    bpy.context.window.scene = tomas[0][0]
    for zona in bpy.context.screen.areas:
        if zona.type == "VIEW_3D":
            zona.spaces.active.region_3d.view_perspective = "CAMERA"
    bpy.ops.wm.save_as_mainfile(filepath=str((args.salida / "Bravo_Delta.blend").resolve()), compress=True)
    for s, render in tomas:
        bpy.context.window.scene = s
        s.render.filepath = str((args.salida / f"{render}.png").resolve())
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main()
