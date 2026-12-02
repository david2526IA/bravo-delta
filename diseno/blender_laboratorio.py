"""Viste los sólidos FreeCAD y reproduce las dos pruebas del laboratorio en Blender."""

import argparse
import json
import math
import random
import sys
import tomllib
from pathlib import Path

import bpy
from escena_blender import (
    MATERIALES,
    caja,
    camara,
    curva,
    entrada_malla,
    escena,
    gpu,
    grupo,
    luz,
    montar,
    mover,
    pbr,
)
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
CONFIG = tomllib.loads((ROOT / "config" / "laboratorio.toml").read_text(encoding="utf-8"))
SALA = CONFIG["sala"]
PISO = SALA["piso_z"]
FONDO = SALA["limites_xy"][3]
VERTICAL = (math.pi / 2, 0, 0)
FONT_DIR = Path("/usr/share/fonts/truetype/lato")
NOMBRE = "Bravo_Delta_Laboratorio"
XYZ = tuple[float, float, float]
Materiales = dict[str, bpy.types.Material]
Camaras = dict[str, bpy.types.Object]

ACABADOS = {
    "estructura": ((0.11, 0.126, 0.125), 0.68, 0.37),
    "acetal": ((0.35, 0.38, 0.34), 0, 0.54),
    "turquesa": ((0.064, 0.294, 0.242), 0.19, 0.34),
    "seguridad": ((0.72, 0.36, 0.025), 0.25, 0.38),
    "boton_rojo": ((0.62, 0.025, 0.014), 0, 0.27),
    "fenolico": ((0.074, 0.087, 0.090), 0, 0.48),
    "enlucido": ((0.57, 0.55, 0.46), 0, 0.76),
    "epoxi": ((0.27, 0.27, 0.244), 0, 0.47),
    "esmalte": ((0.21, 0.29, 0.25), 0.13, 0.37),
    "ventana": ((0.59, 0.78, 0.79), 0.14, 0.31),
    "policarbonato": ((0.93, 0.99, 1.0), 0, 0.042),
    "abedul": ((0.30, 0.18, 0.095), 0, 0.53),
    "papel": ((0.82, 0.80, 0.68), 0, 0.77),
    "tinta": ((0.056, 0.064, 0.054), 0, 0.71),
    "luz_dia": ((0.54, 0.72, 0.83), 0, 0.48),
    "difusor": ((0.86, 0.94, 0.96), 0, 0.34),
    "display": ((0.021, 0.050, 0.043), 0.14, 0.28),
    "verde_led": ((0.32, 0.77, 0.38), 0, 0.26),
}


def ruido(mat: bpy.types.Material, escala: float, detalle: float) -> bpy.types.Node:
    """Genera ruido métrico que mantiene su fase entre piezas fijas."""
    n, e = mat.node_tree.nodes, mat.node_tree.links
    coord = n.new("ShaderNodeTexCoord")
    tex = n.new("ShaderNodeTexNoise")
    tex.inputs["Scale"].default_value = escala
    tex.inputs["Detail"].default_value = detalle
    e.new(coord.outputs["Object"], tex.inputs["Vector"])
    return tex


def tintes(
    mat: bpy.types.Material,
    factor: bpy.types.NodeSocket,
    oscuro: XYZ,
    claro: XYZ,
    negro: float = 0.0,
    blanco: float = 1.0,
) -> bpy.types.NodeSocket:
    """Convierte un ruido escalar en un intervalo controlado de color."""
    nodos, enlaces = mat.node_tree.nodes, mat.node_tree.links
    rampa = nodos.new("ShaderNodeValToRGB")
    for e, posicion, color in zip(rampa.color_ramp.elements, (negro, blanco), (oscuro, claro), strict=True):
        e.position, e.color = posicion, (*color, 1)
    enlaces.new(factor, rampa.inputs["Fac"])
    return rampa.outputs["Color"]


def materiales() -> Materiales:
    """Combina los materiales de máquina con acabados y microtexturas del recinto."""
    m = {n: pbr(n, *par) for n, par in (MATERIALES | ACABADOS).items()}
    texturas = {
        "enlucido": (2.7, (0.43, 0.421, 0.38), (0.52, 0.508, 0.46), 200, 0.0012),
        "epoxi": (3.4, (0.183, 0.183, 0.165), (0.258, 0.25, 0.218), 370, 0.00055),
        "fenolico": (16, (0.033, 0.037, 0.033), (0.097, 0.10, 0.089), 810, 0.00019),
        "esmalte": (10, (0.19, 0.24, 0.20), (0.23, 0.285, 0.24), 480, 0.00012),
        "abedul": (78, (0.23, 0.12, 0.05), (0.43, 0.255, 0.113), 730, 0.00022),
    }
    for nombre, (grano, oscuro, claro, micro, espesor) in texturas.items():
        mat = m[nombre]
        n, e = mat.node_tree.nodes, mat.node_tree.links
        bs = n.get("Principled BSDF")
        color = tintes(mat, ruido(mat, grano, 5).outputs["Fac"], oscuro, claro, 0.14, 0.84)
        if nombre == "epoxi":
            coord, chips = n.new("ShaderNodeTexCoord"), n.new("ShaderNodeTexVoronoi")
            chips.inputs["Scale"].default_value = 380
            e.new(coord.outputs["Object"], chips.inputs["Vector"])
            chip = tintes(mat, chips.outputs["Distance"], (0.47, 0.46, 0.40), (0, 0, 0), 0.04, 0.18)
            mezcla = n.new("ShaderNodeMixRGB")
            mezcla.blend_type = "ADD"
            mezcla.inputs[0].default_value = 0.32
            e.new(color, mezcla.inputs[1])
            e.new(chip, mezcla.inputs[2])
            color = mezcla.outputs["Color"]
        e.new(color, bs.inputs["Base Color"])
        bump = n.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.28
        bump.inputs["Distance"].default_value = espesor
        e.new(ruido(mat, micro, 2).outputs["Fac"], bump.inputs["Height"])
        e.new(bump.outputs["Normal"], bs.inputs["Normal"])
    for nombre in ("acero", "inox"):
        mat = m[nombre]
        n, e = mat.node_tree.nodes, mat.node_tree.links
        bump = next(nodo for nodo in n if nodo.type == "BUMP")
        ruido_lija = ruido(mat, 850, 2)
        anisot = n.new("ShaderNodeVectorMath")
        anisot.operation = "MULTIPLY"
        anisot.inputs[1].default_value = (0.075, 1.0, 0.88)
        e.new(ruido_lija.inputs["Vector"].links[0].from_socket, anisot.inputs[0])
        e.new(anisot.outputs["Vector"], ruido_lija.inputs["Vector"])
        e.new(ruido_lija.outputs["Fac"], bump.inputs["Height"])
        bump.inputs["Strength"].default_value = 0.095
        bump.inputs["Distance"].default_value = 0.000022
    for nombre, fuerza in (("luz_dia", 1.65), ("difusor", 2.2), ("verde_led", 1.35)):
        bs = m[nombre].node_tree.nodes.get("Principled BSDF")
        bs.inputs["Emission Color"].default_value = m[nombre].diffuse_color
        bs.inputs["Emission Strength"].default_value = fuerza
    for nombre, peso in (("ventana", 0.50), ("policarbonato", 0.95)):
        bs = m[nombre].node_tree.nodes.get("Principled BSDF")
        bs.inputs["Transmission Weight"].default_value = peso
        bs.inputs["IOR"].default_value = 1.49
    return m


def texto(
    col: bpy.types.Collection,
    body: str,
    xyz: XYZ,
    h: float,
    mat: bpy.types.Material,
    *,
    bold: bool = False,
    giro: XYZ = VERTICAL,
    align: str = "CENTER",
) -> bpy.types.Object:
    """Coloca rotulación editable a la altura de su soporte."""
    font = FONT_DIR / ("Lato-Bold.ttf" if bold else "Lato-Regular.ttf")
    datos = bpy.data.curves.new(body, "FONT")
    datos.body, datos.size, datos.align_x = body, h, align
    if font.exists():
        datos.font = bpy.data.fonts.load(str(font), check_existing=True)
    obj = bpy.data.objects.new(body, datos)
    obj.location, obj.rotation_euler = xyz, giro
    datos.materials.append(mat)
    col.objects.link(obj)
    return obj


def placa(
    col: bpy.types.Collection,
    lineas: tuple[tuple[str, float], ...],
    pos: XYZ,
    medida: tuple[float, float],
    fondo: bpy.types.Material,
    letra: bpy.types.Material,
    titulo: str,
) -> None:
    """Compone una tarjeta de identificación con soporte físico y una o dos líneas."""
    x, y, z = pos
    ancho, alto = medida
    caja(col, titulo, pos, (ancho, 0.0014, alto), fondo, 0.00055)
    for i, (linea, tamaño) in enumerate(lineas):
        texto(col, linea, (x, y - 0.00082, z + alto * (0.12 - 0.30 * i)), tamaño, letra, bold=i == 0)


def cilindro(
    col: bpy.types.Collection,
    nombre: str,
    pos: XYZ,
    radio: float,
    largo: float,
    mat: bpy.types.Material,
    giro: XYZ = (0, 0, 0),
    vertices: int = 32,
) -> bpy.types.Object:
    """Crea un componente redondo con chaflán a escala."""
    bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=radio, depth=largo, location=pos, rotation=giro)
    obj = bpy.context.object
    obj.name = nombre
    obj.data.materials.append(mat)
    bevel = obj.modifiers.new("Canto mecanizado", "BEVEL")
    bevel.width, bevel.segments = min(0.0012, radio * 0.19, largo * 0.17), 3
    obj.modifiers.new("Normales ponderadas", "WEIGHTED_NORMAL")
    mover(obj, col)
    return obj


def superficie(
    col: bpy.types.Collection,
    nombre: str,
    vertices: list[Vector],
    faces: list[tuple[int, ...]],
    mat: bpy.types.Material,
) -> bpy.types.Object:
    """Agrupa marcas a ras del pavimento en una sola malla."""
    malla = bpy.data.meshes.new(nombre)
    malla.from_pydata(vertices, [], faces)
    obj = bpy.data.objects.new(nombre, malla)
    malla.materials.append(mat)
    col.objects.link(obj)
    return obj


def sala(s: bpy.types.Scene, m: Materiales) -> None:
    """Completa acabados, circulación, señalización y redes de servicio."""
    col = grupo(s, "Acabados · arquitectura e instalaciones")
    for yy in (-1.57, 0.79):
        caja(col, "Junta de retracción sellada", (-0.32, yy, PISO + 0.0003), (5.54, 0.006, 0.0005), m["negro"], 0)
    caja(col, "Junta de paño", (0.78, 0, PISO + 0.0003), (0.005, 4.49, 0.0005), m["negro"], 0)
    # La ventana mira a un pasillo iluminado con perfilería y un estor técnico.
    caja(col, "Difusión exterior tras ventana", (-1.565, FONDO + 0.41, 0.84), (2.8, 0.026, 1.63), m["luz_dia"])
    for x in (-2.67, -2.04, -1.32, -0.62):
        caja(col, "Pilar tras el vidrio", (x, FONDO + 0.23, 0.85), (0.081, 0.047, 1.6), m["gris"], 0)
    for z in (0.38, 0.405, 1.245):
        caja(col, "Perfil exterior tras el vidrio", (-1.59, FONDO + 0.228, z), (2.25, 0.036, 0.022), m["gris"], 0)
    for z in (1.19, 1.22, 1.25, 1.28):
        caja(col, "Lama superior", (-1.56, FONDO - 0.037, z), (2.09, 0.022, 0.019), m["abedul"], 0.0015)
    caja(col, "Alféizar", (-1.56, FONDO - 0.053, 0.292), (2.24, 0.14, 0.027), m["fenolico"], 0.003)
    caja(col, "Canaleta detrás del banco", (-1.17, FONDO - 0.026, 0.15), (3.45, 0.06, 0.094), m["acetal"])
    for i, x in enumerate((-2.40, -1.65, -0.83, 0.21)):
        caja(col, "Salida de dos tomas", (x, FONDO - 0.066, 0.15), (0.117, 0.028, 0.074), m["papel"], 0.004)
        for xd in (x - 0.022, x + 0.022):
            cilindro(col, "Hueco de toma Schuko", (xd, FONDO - 0.082, 0.15), 0.014, 0.005, m["goma"], VERTICAL)
        if i in (0, 2):
            curva(
                col,
                "Latiguillo a instrumentación",
                [(x, FONDO - 0.091, 0.15), (x, 2.03, 0.143), (x - 0.02, 2.02, 0.052), (x + 0.09, 1.88, 0.023)],
                m["negro"],
                0.0045,
            )
    for i, (x, z) in enumerate(((-1.04, 1.65), (-0.82, 1.72), (-0.59, 1.65))):
        curva(
            col,
            "Tubo de distribución visto",
            [
                (-3.03, FONDO - 0.093, z),
                (x, FONDO - 0.093, z),
                (x + 0.1, FONDO - 0.093, z - 0.085),
                (x + 0.1, FONDO - 0.093, 1.44),
            ],
            m["acero"],
            0.012 if i == 1 else 0.009,
        )
    for x in (-2.85, -2.18, -1.48):
        for z in (1.65, 1.72):
            caja(col, "Abrazadera galvanizada", (x, FONDO - 0.076, z), (0.023, 0.055, 0.038), m["inox"])
    x, y = 1.31, FONDO - 0.023
    caja(col, "Protección inferior de puerta", (x, y - 0.002, PISO + 0.10), (0.885, 0.0034, 0.164), m["inox"])
    placa(
        col,
        (("LABORATORIO 02", 0.037), ("ROBÓTICA Y AUTOMATIZACIÓN", 0.014)),
        (x, y - 0.009, 0.69),
        (0.40, 0.115),
        m["estructura"],
        m["papel"],
        "Identificación de acceso",
    )
    caja(col, "Cerradura de acceso", (x - 0.35, y - 0.01, 0.15), (0.039, 0.015, 0.117), m["inox"])
    cilindro(col, "Manilla · eje", (x - 0.35, y - 0.038, 0.17), 0.013, 0.052, m["inox"], VERTICAL)
    caja(col, "Manilla · palanca", (x - 0.307, y - 0.060, 0.17), (0.105, 0.021, 0.022), m["inox"], 0.004)
    placa(col, (("SALIDA", 0.045),), (x, y - 0.015, 1.33), (0.24, 0.082), m["verde"], m["papel"], "Rótulo de salida")
    for xx in (0.66, 0.81):
        caja(col, "Bolardo bajo de protección", (xx, 1.77, PISO + 0.12), (0.052, 0.052, 0.239), m["seguridad"], 0.004)
    # Panel protector y canalización alrededor de la zona de calibración.
    for x, ancho in ((-2.37, 1.39), (-0.94, 1.40), (0.24, 0.91)):
        caja(col, "Panel mural de protección", (x, FONDO - 0.007, -0.505), (ancho, 0.010, 0.577), m["esmalte"], 0.002)
        caja(col, "Tapajuntas sanitario", (x, FONDO - 0.017, -0.211), (ancho, 0.022, 0.022), m["acetal"], 0.002)
    caja(
        col, "Armario mural de calibración", (-2.575, FONDO - 0.126, 0.424), (0.259, 0.248, 0.390), m["esmalte"], 0.012
    )
    placa(
        col,
        (("CALIBRACIÓN", 0.018), ("MULTÍMETROS · PUNTAS", 0.007)),
        (-2.575, FONDO - 0.252, 0.46),
        (0.16, 0.047),
        m["papel"],
        m["tinta"],
        "Identificación del armario",
    )
    caja(col, "Cierre de armario mural", (-2.50, FONDO - 0.254, 0.396), (0.022, 0.014, 0.052), m["inox"], 0.003)
    # Huellas de uso discretas y demarcación con escala industrial.
    for x, y, w, h in (
        (0.40, -0.73, 0.40, 0.021),
        (0.61, -0.54, 0.021, 0.39),
        (1.58, 0.54, 0.74, 0.019),
        (1.94, 0.94, 0.019, 0.78),
        (1.58, 1.33, 0.74, 0.019),
    ):
        caja(col, "Cinta de demarcación de suelo", (x, y, PISO + 0.00061), (w, h, 0.0006), m["seguridad"], 0)
    rng = random.Random(142)
    vertices, faces = [], []
    for _ in range(58):
        x, y = rng.uniform(-2.87, 2.15), rng.uniform(-2.05, 2.00)
        a, d, w = rng.uniform(0, math.tau), rng.uniform(0.016, 0.075), rng.uniform(0.001, 0.004)
        u = Vector((math.cos(a), math.sin(a), 0))
        v = Vector((-u.y, u.x, 0))
        c = Vector((x, y, PISO + 0.00034))
        primer = len(vertices)
        vertices.extend((c - d * u, c + w * v, c + d * u, c - w * v / 2))
        faces.append(tuple(range(primer, primer + 4)))
    huellas = pbr("Transferencia de caucho", (0.159, 0.161, 0.147), 0, 0.59)
    superficie(col, "Marcas dispersas de arrastre y calzado", vertices, faces, huellas)


def contenedor(
    col: bpy.types.Collection,
    m: Materiales,
    xyz: XYZ,
    medida: XYZ,
    color: bpy.types.Material,
    numero: str,
) -> None:
    """Monta una caja conductiva abierta con nervios y etiqueta de inventario."""
    x, y, z = xyz
    w, d, h = medida
    caja(col, "Caja ESD · fondo", (x, y, z + 0.005), (w, d, 0.010), color, 0.004)
    for lado in (-1, 1):
        for xx in (-0.42, -0.23, 0, 0.23, 0.42):
            caja(
                col,
                "Nervio exterior de apilado",
                (x + xx * w, y + lado * d * 0.49, z + h * 0.46),
                (w * 0.042, d * 0.036, h * 0.82),
                color,
                0.002,
            )
        caja(col, "Pared larga de caja ESD", (x, y + lado * d * 0.47, z + h / 2), (w, d * 0.06, h), color, 0.003)
        caja(col, "Pared corta de caja ESD", (x + lado * w * 0.477, y, z + h / 2), (w * 0.046, d, h), color, 0.003)
        caja(col, "Labio de caja ESD", (x, y + lado * d * 0.47, z + h - 0.007), (w + 0.006, 0.016, 0.013), color, 0.002)
    placa(
        col,
        ((numero, w * 0.075),),
        (x, y - d * 0.51, z + h * 0.56),
        (w * 0.49, h * 0.33),
        m["papel"],
        m["tinta"],
        "Tarjeta de inventario",
    )


def instrumento(
    col: bpy.types.Collection,
    m: Materiales,
    xyz: XYZ,
    marca: str,
    ancho: float,
    onda: bool = False,
) -> None:
    """Coloca instrumentación de banco con carcasa, pantalla y mandos."""
    x, y, base = xyz
    alto, largo = (0.196, 0.198) if onda else (0.122, 0.233)
    frente = y - largo / 2
    caja(col, "Carcasa " + marca, (x, y, base + alto / 2), (ancho, largo, alto), m["acetal"], 0.009)
    caja(
        col,
        "Marco de instrumento",
        (x, frente - 0.006, base + alto / 2),
        (ancho - 0.020, 0.014, alto - 0.019),
        m["grafito"],
        0.005,
    )
    pantalla = (x - ancho * 0.12, frente - 0.014, base + alto * 0.56)
    caja(col, "Pantalla de instrumento", pantalla, (ancho * 0.59, 0.004, alto * 0.55), m["display"], 0.002)
    texto(col, marca, (x, frente - 0.0141, base + alto * 0.85), 0.009, m["blanco"], bold=True)
    px, py, pz = pantalla
    if onda:
        for i in range(-4, 5):
            caja(col, "Retícula de medida", (px + 0.017 * i, py - 0.0023, pz), (0.00032, 0.00030, 0.080), m["verde"], 0)
        for i in range(-3, 4):
            caja(col, "Retícula de medida", (px, py - 0.0023, pz + 0.012 * i), (0.145, 0.00030, 0.00034), m["verde"], 0)
        curva(
            col,
            "Traza del osciloscopio",
            [(px - 0.072 + 0.004 * i, py - 0.0042, pz + 0.023 * math.sin(0.37 * i)) for i in range(37)],
            m["verde_led"],
            0.00075,
        )
    else:
        texto(col, "24.03 V    0.28 A", (px, py - 0.0024, pz - 0.006), 0.017, m["verde_led"])
    for i in range(3):
        zz = base + alto * (0.28 + i * 0.22)
        cilindro(
            col, "Encoder de instrumento", (x + ancho * 0.34, frente - 0.021, zz), 0.013, 0.017, m["goma"], VERTICAL
        )
        if onda:
            caja(col, "Pulsador de selección", (x + ancho * 0.21, frente - 0.014, zz), (0.012, 0.008, 0.007), m["gris"])
    for i in range(11):
        caja(
            col,
            "Ventilación",
            (x + ancho * 0.49, y - 0.017 + 0.009 * i, base + alto * 0.65),
            (0.003, 0.003, alto * 0.26),
            m["goma"],
            0.0003,
        )


def equipamiento(s: bpy.types.Scene, m: Materiales) -> None:
    """Distribuye consumibles y aparatos alrededor del puesto de trabajo."""
    col = grupo(s, "Instrumentación, muestras y consumibles")
    for x, y, z, w, d in ((0.003, 0.038, -0.023, 1.302, 0.853), (-1.52, 1.68, -0.014, 2.144, 0.664)):
        for lado in (-1, 1):
            caja(
                col, "Canto visto de tablero fenólico", (x, y + lado * d / 2, z), (w, 0.010, 0.026), m["abedul"], 0.0015
            )
    instrumento(col, m, (-2.30, 1.77, 0.011), "FUENTE DC", 0.245)
    instrumento(col, m, (-1.95, 1.80, 0.011), "OSCILOSCOPIO", 0.316, onda=True)
    contenedor(col, m, (-1.20, 1.78, 0.011), (0.34, 0.27, 0.106), m["bandeja"], "M-03")
    contenedor(col, m, (-0.79, 1.78, 0.011), (0.34, 0.27, 0.106), m["gris"], "ÚTILES")
    contenedor(col, m, (-0.81, 1.75, 0.116), (0.29, 0.247, 0.082), m["bandeja"], "REPUESTOS")
    contenedor(col, m, (1.04, 0.85, PISO + 0.82), (0.389, 0.278, 0.15), m["bandeja"], "MUESTRAS")
    contenedor(col, m, (1.07, 0.86, PISO + 0.505), (0.41, 0.302, 0.12), m["gris"], "CABLES")
    for i, x in enumerate((0.955, 1.028, 1.116)):
        caja(
            col, "Muestra de carcasa", (x, 0.833, PISO + 0.926), (0.061, 0.102, 0.157 - 0.006 * i), m["pieza"], 0.007
        ).rotation_euler.z = 0.07 * i
    for x in (-2.24, -2.20):
        curva(
            col,
            "Puntas de prueba apiladas",
            [
                (x, 1.66, 0.057),
                (x + 0.03, 1.57, 0.03),
                (x + 0.17, 1.50, 0.017),
                (x + 0.22, 1.58, 0.016),
                (x + 0.32, 1.52, 0.016),
            ],
            m["rojo" if x < -2.22 else "negro"],
            0.0035,
        )
    caja(col, "Goma ESD de instrumentación", (-1.81, 1.49, 0.012), (1.09, 0.257, 0.003), m["petroleo"], 0.0012)
    caja(
        col, "Soporte de documento de ensayo", (-0.44, -0.147, 0.005), (0.239, 0.301, 0.010), m["abedul"], 0.005
    ).rotation_euler.z = 0.032
    hoja = caja(col, "Hoja de control", (-0.445, -0.135, 0.01045), (0.207, 0.279, 0.001), m["papel"], 0)
    hoja.rotation_euler.z = 0.034
    texto(col, "HOJA DE ENSAYO", (-0.444, -0.036, 0.0111), 0.015, m["tinta"], bold=True, giro=(0, 0, 0.034))
    texto(col, "DELTA   /   CLASIFICACIÓN", (-0.443, -0.060, 0.0111), 0.0078, m["tinta"], giro=(0, 0, 0.034))
    for i in range(7):
        caja(
            col, "Línea impresa", (-0.444, -0.085 - 0.017 * i, 0.0111), (0.165, 0.0006, 0.00012), m["gris"], 0
        ).rotation_euler.z = 0.034
    caja(col, "Pinza de hoja de control", (-0.444, 0.000, 0.013), (0.087, 0.018, 0.006), m["inox"], 0.001)
    for i in range(3):
        x = -0.48 + i * 0.044
        obj = caja(col, "Piezas de alimentación en espera", (x, 0.193, 0.018), (0.026, 0.026, 0.018), m["pieza"], 0.002)
        obj.rotation_euler.z = 0.24 - i * 0.193
    caja(col, "Base de bandeja de piezas", (-0.433, 0.193, 0.0045), (0.18, 0.103, 0.009), m["bandeja"], 0.003)
    for y in (0.144, 0.242):
        caja(col, "Labio de bandeja de apoyo", (-0.433, y, 0.011), (0.179, 0.008, 0.021), m["bandeja"], 0.002)
    for z in (PISO + 0.15, PISO + 0.282, PISO + 0.416, PISO + 0.549, PISO + 0.682):
        placa(
            col,
            (("ENSAYOS" if z < PISO + 0.2 else "ÚTILES", 0.010),),
            (-0.386, -0.314, z + 0.019),
            (0.073, 0.026),
            m["papel"],
            m["tinta"],
            "Etiqueta de cajón",
        )


def acabados_celula(s: bpy.types.Scene, m: Materiales) -> None:
    """Detalla cableado, tornillería y señales junto al área de transferencia."""
    col = grupo(s, "Cableado, fijaciones y señalización")
    placa(
        col,
        (("BRAVO DELTA", 0.018), ("CÉLULA DE CLASIFICACIÓN", 0.0085)),
        (0.00, -0.301, 0.534),
        (0.213, 0.047),
        m["negro"],
        m["papel"],
        "Placa de la célula",
    )
    placa(col, (("PARO", 0.009),), (0.448, -0.294, 0.059), (0.036, 0.014), m["negro"], m["papel"], "Rótulo de paro")
    placa(col, (("REARME", 0.007),), (0.493, -0.294, 0.059), (0.036, 0.014), m["negro"], m["papel"], "Rótulo de rearme")
    for body, x, y in (("ENTRADA", -0.064, -0.079), ("DESTINO", 0.076, 0.093)):
        texto(col, body, (x, y, 0.1033), 0.0088, m["negro"], bold=True, giro=(0, 0, 0))
    texto(col, "FOTOELÉCTRICO", (0.135, -0.060, 0.1034), 0.0062, m["negro"], giro=(0, 0, 0))
    placa(
        col,
        (("D1", 0.0065),),
        (0.004, -0.0256, 0.144),
        (0.016, 0.011),
        m["seguridad"],
        m["tinta"],
        "Identificación del obstáculo",
    )
    curva(
        col,
        "Sensor M8 a pasamuros",
        [
            (0.143, -0.018, 0.154),
            (0.169, -0.019, 0.148),
            (0.186, -0.041, 0.111),
            (0.230, -0.059, 0.106),
            (0.261, -0.018, 0.106),
            (0.281, 0.120, 0.107),
            (0.285, 0.264, 0.112),
        ],
        m["negro"],
        0.0023,
    )
    curva(
        col,
        "Manguera de botonera a canaleta",
        [
            (0.47, -0.214, 0.099),
            (0.471, -0.156, 0.054),
            (0.427, -0.13, 0.012),
            (0.388, 0.004, 0.008),
            (0.363, 0.174, 0.009),
            (0.353, 0.415, 0.02),
            (0.315, 0.468, -0.12),
        ],
        m["carbono"],
        0.0045,
    )
    for x, y in ((0.234, -0.059), (0.28, 0.11), (0.28, 0.23)):
        caja(col, "Brida adhesiva del sensor", (x, y, 0.106), (0.012, 0.008, 0.006), m["goma"], 0.0006)
    for x in (-0.283, 0.283):
        for y in (-0.253, 0.253):
            cilindro(col, "Tornillo avellanado de placa", (x, y, 0.1032), 0.0038, 0.0013, m["inox"], vertices=24)
            caja(col, "Hexágono de tornillo", (x, y, 0.104), (0.0028, 0.0011, 0.00035), m["negro"], 0)
    cilindro(col, "Indicador de sensor", (0.141, -0.030, 0.157), 0.0022, 0.0011, m["verde_led"], (0, math.pi / 2, 0))
    for yy in (-0.34, -0.24, 0.19, 0.32):
        caja(col, "Tornillo del banco al bastidor", (0.56, yy, 0.0008), (0.010, 0.010, 0.0018), m["inox"], 0.0012)


def fotografiar(s: bpy.types.Scene, m: Materiales) -> Camaras:
    """Ilumina desde luminarias físicas y prepara las cuatro vistas editables."""
    foto = grupo(s, "Iluminación y cámaras")
    s.view_settings.exposure = -0.38
    s.world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.24
    s.cycles.transparent_max_bounces = 10
    s.cycles.transmission_bounces = 8
    for x, y in ((-1.6, 0.42), (-0.05, 0.66), (1.24, 1.23)):
        caja(foto, "Carcasa de luminaria lineal", (x, y, 1.79), (1.18, 0.125, 0.045), m["estructura"], 0.006)
        caja(foto, "Difusor de luminaria", (x, y, 1.762), (1.13, 0.092, 0.014), m["difusor"], 0.004)
        luz(foto, "LED de techo", (x, y, 1.743), (x, y, PISO), 68 if x > 0 else 76, 1.13, (0.95, 0.974, 1.0), 0.12)
    luz(foto, "Claridad de ventana", (-1.68, 2.14, 0.98), (-0.49, 0.12, -0.02), 178, 1.91, (0.77, 0.87, 1), 0.83)
    luz(
        foto,
        "Rebote del pasillo de entrada",
        (-1.47, -1.47, 1.07),
        (0.12, 0.16, 0.18),
        38,
        1.48,
        (1.0, 0.853, 0.70),
        0.79,
    )
    luz(
        foto,
        "Luz de inspección de la célula",
        (0.050, -0.20, 0.502),
        (0, 0, 0.12),
        5.2,
        0.29,
        (1.0, 0.883, 0.728),
        0.024,
    )
    caja(foto, "Difusor de inspección", (0.050, -0.20, 0.51), (0.294, 0.024, 0.008), m["difusor"], 0.0012)
    camaras = {}
    camaras["general"] = camara(foto, "01 · Laboratorio", (1.05, -2.24, 0.87), (0.06, 0.35, -0.20), 28.5)
    camaras["detalle"] = camara(foto, "02 · Ventosa y deflector", (0.355, -0.546, 0.330), (0.023, 0.027, 0.181), 63)
    camaras["cenital"] = camara(foto, "03 · Área de transferencia", (-0.096, -0.133, 0.365), (0.023, 0.003, 0.112), 29)
    camaras["lateral"] = camara(foto, "04 · Frente de la célula", (0.64, -1.04, 0.48), (0.014, -0.025, 0.244), 45)
    s.camera = camaras["general"]
    return camaras


def organizar_cad(s: bpy.types.Scene, piezas: list[dict]) -> None:
    """Agrupa los sólidos por subensamblaje sin alterar su jerarquía animada."""
    principal = next(c for c in s.collection.children if c.name.startswith("Máquina · sólidos del CAD"))
    indices = {pieza["id"]: pieza["grupo"] for pieza in piezas}
    etiquetas = {
        "bancada": "Bastidor de la célula",
        "motores": "Accionamientos",
        "brazos": "Brazos y tirantes",
        "herramienta": "Efector de vacío",
        "tarea": "Pieza y utillaje",
        "utillaje_lab": "Obstáculos y sensor",
        "resguardo": "Resguardos y paro",
        "mobiliario": "Bancos y carro",
        "arquitectura": "Recinto y ventanas",
    }
    colecciones = {k: bpy.data.collections.new(v) for k, v in etiquetas.items()}
    for col in colecciones.values():
        principal.children.link(col)
    for obj in list(principal.objects):
        clave = obj.get("FreeCAD")
        if clave:
            mover(obj, colecciones[indices[clave]])
    for p in ("ParedFondo", "ParedLateral", "SueloLab", "Deflector", "BarreraOptica"):
        for mesh in (obj.data for obj in principal.all_objects if obj.get("FreeCAD") == p):
            mesh.set_sharp_from_angle(angle=math.radians(14))


def construir(
    piezas: list[dict],
    registros: dict[str, dict],
    salida: Path,
) -> dict[str, tuple[bpy.types.Scene, Camaras]]:
    """Construye las dos escenas animadas y guarda el proyecto autónomo."""
    base = bpy.context.scene
    mats = materiales()
    mallas = {p["id"]: entrada_malla(p, mats[p["material"]]) for p in piezas}
    tomas = {}
    primera = None
    for ruta, registro in registros.items():
        s = escena("Laboratorio · " + ("rodeo verificado" if ruta == "rodeo" else "trayectoria recta"), 72)
        s.render.resolution_x, s.render.resolution_y = 1920, 1080
        s.render.fps = 30
        frame = montar(s, piezas, mallas, registro, mats)
        organizar_cad(s, piezas)
        sala(s, mats)
        equipamiento(s, mats)
        acabados_celula(s, mats)
        camaras = fotografiar(s, mats)
        vistos = set()
        for instante, fase, _, _ in registro["animacion"]:
            if fase not in vistos:
                s.timeline_markers.new(fase, frame=round(instante * s.render.fps) + 1)
                vistos.add(fase)
        if registro.get("primer_contacto_obstaculo_s") is not None:
            s.timeline_markers.new(
                "CONTACTO CON DEFLECTOR", frame=round(registro["primer_contacto_obstaculo_s"] * s.render.fps) + 1
            )
        if ruta == "rodeo":
            primera = s
        s.frame_set(frame)
        tomas[ruta] = s, camaras
    bpy.data.scenes.remove(base)
    gpu([s for s, _ in tomas.values()])
    bpy.context.window.scene = primera
    for zona in bpy.context.screen.areas:
        if zona.type == "VIEW_3D":
            espacio = zona.spaces.active
            espacio.region_3d.view_perspective = "CAMERA"
            espacio.shading.type = "MATERIAL"
            espacio.shading.use_scene_lights = True
            espacio.shading.use_scene_world = True
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=str((salida / (NOMBRE + ".blend")).resolve()), compress=True)
    return tomas


def main() -> None:
    """Carga el CAD teselado y guarda la escena y sus imágenes."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("salida", type=Path)
    parser.add_argument("--previsualizar", action="store_true")
    parser.add_argument("--solo-blend", action="store_true")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    salida = args.salida.resolve()
    piezas = json.loads((salida / "mallas.json").read_text(encoding="utf-8"))
    registros = {
        ruta: json.loads((salida / f"movimiento_{ruta}.json").read_text(encoding="utf-8"))
        for ruta in ("rodeo", "recta")
    }
    tomas = construir(piezas, registros, salida)
    if args.solo_blend:
        return
    escena_lab, camaras = tomas["rodeo"]
    bpy.context.window.scene = escena_lab
    if args.previsualizar:
        escena_lab.render.resolution_percentage = 53
        escena_lab.cycles.samples = 18
    traslados = [fila for fila in registros["rodeo"]["animacion"] if fila[1] == "Traslado · rodeo"]
    f = round(traslados[len(traslados) // 2][0] * 30) + 1
    for nombre, cam, frame in (
        ("Laboratorio_Delta", "general", escena_lab.frame_current),
        ("Delta_Obstaculo", "detalle", f),
        ("Delta_Utillaje", "cenital", f),
    ):
        escena_lab.camera = camaras[cam]
        escena_lab.frame_set(frame)
        prefijo = "preview_" if args.previsualizar else ""
        escena_lab.render.filepath = str(salida / f"{prefijo}{nombre}.png")
        bpy.ops.render.render(write_still=True)
    s_recta, cams_recta = tomas["recta"]
    bpy.context.window.scene = s_recta
    s_recta.camera = cams_recta["cenital"]
    s_recta.frame_set(s_recta.frame_end)
    if args.previsualizar:
        s_recta.render.resolution_percentage = 53
        s_recta.cycles.samples = 18
    s_recta.render.filepath = str(salida / f"{prefijo}Delta_Contacto.png")
    bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main()
