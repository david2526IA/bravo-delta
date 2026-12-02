"""Genera los sólidos del laboratorio y el utillaje compartido con MuJoCo."""

import json
import sys
import tomllib
from collections.abc import Iterable
from pathlib import Path

from cad_delta import (
    PALETA,
    RAIZ,
    Ensamblaje,
    X,
    Y,
    Z,
    caja,
    cilindro,
    cortar,
    marco,
    parte_fija,
    partes_moviles,
    redondeada,
    unir,
    utillaje,
)

CONFIG = tomllib.loads((RAIZ / "config" / "laboratorio.toml").read_text(encoding="utf-8"))
SALA = CONFIG["sala"]
PALETA.update(
    {
        "fenolico": (0.18, 0.21, 0.22),
        "ventana": (0.31, 0.45, 0.48),
        "policarbonato": (0.64, 0.82, 0.86),
        "enlucido": (0.65, 0.66, 0.61),
        "epoxi": (0.25, 0.28, 0.27),
        "esmalte": (0.36, 0.46, 0.42),
        "seguridad": (0.95, 0.63, 0.13),
        "boton_rojo": (0.72, 0.05, 0.045),
    }
)

NOMBRE = "Bravo_Delta_Laboratorio"


def milimetros(valores: Iterable[float]) -> tuple[float, ...]:
    """Convierte una secuencia métrica a las unidades de FreeCAD."""
    return tuple(1000 * v for v in valores)


def grupo(modelo: Ensamblaje, clave: str, nombre: str) -> None:
    """Añade un subensamblaje visible en el árbol."""
    objeto = modelo.doc.addObject("App::DocumentObjectGroup", clave)
    objeto.Label = nombre
    modelo.grupos[clave] = objeto


def placa(
    modelo: Ensamblaje,
    clave: str,
    etiqueta: str,
    grupo: str,
    material: str,
    xyz: tuple,
    medida: tuple,
    radio: float = 0.0,
) -> None:
    """Registra una pieza prismática y el radio de sus esquinas en planta."""
    forma = redondeada(*medida, radio, xyz) if radio else caja(*medida, xyz)
    modelo.pieza(clave, etiqueta, grupo, material, forma)


def obstaculos(modelo: Ensamblaje) -> None:
    """Modela el deflector, el fotoeléctrico y el nido de entrada."""
    for clave, datos in CONFIG["obstaculos"].items():
        x, y, z = milimetros(datos["centro"])
        ancho, largo, alto = milimetros(datos["medida"])
        inferior, superior = z - alto / 2, z + alto / 2
        if clave == "Deflector":
            forma = redondeada(ancho, largo, alto, 1.1, (x, y, z))
            lateral = x + ancho / 2
            # Taladros de fijación y rebajes de mecanizado dentro de la envolvente.
            huecos = [cilindro(3.65, 3.8, (lateral - 1.25, y + dy, inferior + 8.5), X) for dy in (-20, 20)]
            huecos += [cilindro(3.2, 7.5, (lateral - 2.5, y + dy, inferior + 41), X) for dy in (-16, 0, 16)]
            modelo.pieza(clave, datos["nombre"], "utillaje_lab", "seguridad", cortar(forma, huecos))
            for i, dy in enumerate((-20, 20)):
                tornillo = cilindro(3.2, 1.9, (lateral - 1.75, y + dy, inferior + 8.5), X)
                ranura = caja(1.0, 3.8, 0.95, (lateral - 0.93, y + dy, inferior + 8.5))
                modelo.pieza(
                    f"TDeflector{i}",
                    "Cabeza ranurada del deflector",
                    "utillaje_lab",
                    "inox",
                    cortar(tornillo, [ranura]),
                )
        else:
            placa(
                modelo,
                "PieSensor",
                "Base de montaje del fotoeléctrico",
                "utillaje_lab",
                "inox",
                (x, y, inferior + 2.5),
                (ancho, largo, 5),
                1.4,
            )
            placa(
                modelo,
                "SoporteSensor",
                "Escuadra del fotoeléctrico",
                "utillaje_lab",
                "estructura",
                (x + 3, y, inferior + 23),
                (22, 16, 41),
                1.1,
            )
            placa(
                modelo,
                clave,
                datos["nombre"],
                "utillaje_lab",
                "bandeja",
                (x, y, superior - 10),
                (ancho, largo, 20),
                1.25,
            )
            modelo.pieza(
                "LenteSensor",
                "Puerto óptico",
                "utillaje_lab",
                "carbono",
                cilindro(4.2, 1.4, (x - ancho / 2 + 0.65, y, superior - 9), X),
            )
            modelo.pieza(
                "RacorSensor",
                "Racor posterior M8",
                "utillaje_lab",
                "inox",
                cilindro(4, 6, (x + ancho / 2, y + 6, superior - 9), X),
            )
    placa(
        modelo,
        "BaseOrigen",
        "Placa de referencia del nido de entrada",
        "utillaje_lab",
        "inox",
        (-64, -34, 102.5),
        (54, 46, 1),
        2,
    )
    for i, xx in enumerate((-86, -42)):
        placa(
            modelo,
            f"GuiaOrigen{i}",
            "Tope de posicionamiento de la pieza",
            "utillaje_lab",
            "bandeja",
            (xx, -34, 107),
            (4, 42, 8),
            0.7,
        )


def resguardos(modelo: Ensamblaje) -> None:
    """Monta las protecciones parciales y el frontal de parada."""
    for i, (xyz, medida) in enumerate(
        (
            ((0, 283, 320), (584, 5, 358)),
            ((-311, 0, 320), (5, 530, 358)),
        )
    ):
        placa(modelo, f"Guarda{i}", "Pantalla de policarbonato", "resguardo", "policarbonato", xyz, medida)
        obj = modelo.doc.getObject(f"Guarda{i}")
        if obj.ViewObject is not None:
            obj.ViewObject.Transparency = 78
    for eje, centro in (("x", (-303, 278)), ("y", (302, 278)), ("z", (-306, -263))):
        for altura in (170, 470):
            placa(
                modelo,
                f"Grapa{eje}{altura}",
                "Grapa de resguardo",
                "resguardo",
                "inox",
                (*centro, altura),
                (22, 18, 27),
                2,
            )
    placa(modelo, "Control", "Caja de paro y rearme", "resguardo", "estructura", (468, -252, 86), (138, 72, 136), 6)
    placa(modelo, "FrontalControl", "Frontal de parada", "resguardo", "seguridad", (468, -290, 90), (125, 6, 116), 2)
    for clave, etiqueta, mat, xx, radio in (
        ("Paro", "Seta de parada", "boton_rojo", 448, 18),
        ("Rearme", "Pulsador de rearme", "bandeja", 493, 10),
    ):
        modelo.pieza(clave, etiqueta, "resguardo", mat, cilindro(radio, 12, (xx, -298, 100), Y))


def banco(
    modelo: Ensamblaje,
    prefijo: str,
    centro: tuple,
    medida: tuple,
    fondo: float,
    almacen: bool,
) -> None:
    """Construye el banco elevado y una cajonera de servicio."""
    x, y, z = centro
    ancho, largo, alto = medida
    placa(modelo, prefijo + "Cubierta", "Encimera fenólica", "mobiliario", "fenolico", centro, medida, 9)
    z_bajo = z - alto / 2
    patas = [(x + dx, y + dy) for dx in (-ancho / 2 + 63, ancho / 2 - 63) for dy in (-largo / 2 + 62, largo / 2 - 62)]
    h = z_bajo - fondo - 29
    modelo.pieza(
        prefijo + "Patas",
        "Bastidor de tubo lacado",
        "mobiliario",
        "estructura",
        unir([redondeada(48, 48, h, 3, (xx, yy, z_bajo - h / 2)) for xx, yy in patas]),
    )
    modelo.pieza(
        prefijo + "Niveladores",
        "Pies metálicos nivelables",
        "mobiliario",
        "goma",
        unir([cilindro(27, 24, (xx, yy, fondo + 12)) for xx, yy in patas]),
    )
    placa(
        modelo,
        prefijo + "Refuerzo",
        "Travesaño trasero",
        "mobiliario",
        "estructura",
        (x, y + largo / 2 - 63, fondo + 240),
        (ancho - 100, 38, 42),
        2,
    )
    sx = x - ancho * 0.22 if almacen else x + ancho * 0.28
    placa(
        modelo,
        prefijo + "Cajonera",
        "Armario de banco",
        "mobiliario",
        "esmalte",
        (sx, y + 24, fondo + 412),
        (382, largo - 165, 707),
        8,
    )
    frente = y - largo / 2 + 100
    for i in range(5):
        zz = fondo + 150 + 133 * i
        placa(
            modelo,
            f"{prefijo}Cajon{i}",
            "Frente de cajón",
            "mobiliario",
            "esmalte",
            (sx, frente, zz),
            (361, 24, 117),
            4,
        )
        placa(
            modelo,
            f"{prefijo}Tirador{i}",
            "Tirador inox",
            "mobiliario",
            "inox",
            (sx, frente - 16, zz + 28),
            (122, 18, 16),
            3,
        )


def sala(modelo: Ensamblaje) -> None:
    """Coloca el laboratorio con su hueco de acceso y su mobiliario."""
    fondo = SALA["piso_z"] * 1000
    izquierda, derecha, frente, fondo_y = milimetros(SALA["limites_xy"])
    techo = SALA["techo_z"] * 1000
    ancho, profundidad, altura = derecha - izquierda, fondo_y - frente, techo - fondo
    cx, cy = (derecha + izquierda) / 2, (frente + fondo_y) / 2
    placa(
        modelo,
        "SueloLab",
        "Losa y pavimento epoxi",
        "arquitectura",
        "epoxi",
        (cx, cy, fondo - 60),
        (ancho, profundidad, 120),
    )
    placa(
        modelo,
        "ParedLateral",
        "Pared lateral",
        "arquitectura",
        "enlucido",
        (izquierda - 64, cy, fondo + altura / 2),
        (128, profundidad, altura),
    )
    pared = caja(ancho, 128, altura, (cx, fondo_y + 64, fondo + altura / 2))
    hueco = caja(2130, 134, 1010, (-1560, fondo_y + 64, 828))
    puerta = caja(990, 134, 2115, (1310, fondo_y + 64, fondo + 1057))
    modelo.pieza(
        "ParedFondo",
        "Pared con huecos para puerta y ventana",
        "arquitectura",
        "enlucido",
        cortar(pared, [hueco, puerta]),
    )
    placa(
        modelo,
        "VidrioFondo",
        "Vidrio laminado de observación",
        "arquitectura",
        "ventana",
        (-1560, fondo_y + 9, 828),
        (2110, 24, 995),
    )
    for i, x in enumerate((-2617, -1915, -1205, -503)):
        placa(
            modelo,
            f"MontanteVentana{i}",
            "Montante de ventana",
            "arquitectura",
            "estructura",
            (x, fondo_y - 15, 828),
            (47, 76, 1040),
        )
    for i, z in enumerate((320, 1337)):
        placa(
            modelo,
            f"TravesanoVentana{i}",
            "Travesaño de ventana",
            "arquitectura",
            "estructura",
            (-1560, fondo_y - 15, z),
            (2160, 79, 45),
        )
    placa(
        modelo,
        "Puerta",
        "Puerta de acceso al laboratorio",
        "arquitectura",
        "esmalte",
        (1310, fondo_y + 9, fondo + 1045),
        (931, 54, 2085),
    )
    for i, x in enumerate((812, 1808)):
        placa(
            modelo,
            f"Jamba{i}",
            "Jamba de acceso",
            "arquitectura",
            "estructura",
            (x, fondo_y - 10, fondo + 1058),
            (49, 88, 2116),
        )
    placa(
        modelo,
        "Dintel",
        "Dintel de la puerta",
        "arquitectura",
        "estructura",
        (1310, fondo_y - 10, fondo + 2115),
        (1038, 88, 48),
    )
    for clave, pos, medida in (
        ("RodapieLateral", (izquierda + 8, cy, fondo + 57), (16, profundidad, 114)),
        ("RodapieFondo1", ((izquierda + 790) / 2, fondo_y - 9, fondo + 57), (790 - izquierda, 18, 114)),
        ("RodapieFondo2", ((1833 + derecha) / 2, fondo_y - 9, fondo + 57), (derecha - 1833, 18, 114)),
    ):
        placa(modelo, clave, "Rodapié sanitario", "arquitectura", "estructura", pos, medida)
    for clave, tag, cajonera in (("delta", "BancoDelta", True), ("instrumentos", "BancoInstrumentos", False)):
        banco(
            modelo,
            tag,
            milimetros(SALA[f"banco_{clave}_centro"]),
            milimetros(SALA[f"banco_{clave}_medida"]),
            fondo,
            cajonera,
        )
    x, y = milimetros(SALA["carro_centro"])
    for i, z in enumerate((fondo + 160, fondo + 482, fondo + 798)):
        placa(
            modelo, f"BandejaCarro{i}", "Bandeja de carro móvil", "mobiliario", "esmalte", (x, y, z), (494, 370, 39), 11
        )
    for i, (dx, dy) in enumerate((dx, dy) for dx in (-229, 229) for dy in (-165, 165)):
        placa(
            modelo,
            f"PosteCarro{i}",
            "Montante del carro",
            "mobiliario",
            "inox",
            (x + dx, y + dy, fondo + 463),
            (24, 24, 708),
            2,
        )
        modelo.pieza(
            f"RuedaCarro{i}", "Rueda de goma", "mobiliario", "goma", cilindro(38, 24, (x + dx, y + dy, fondo + 38), X)
        )
        modelo.pieza(
            f"HorquillaCarro{i}",
            "Soporte de rueda giratoria",
            "mobiliario",
            "inox",
            cilindro(13, 66, (x + dx, y + dy, fondo + 106), Z),
        )
    x, y = milimetros(SALA["protector_cables_centro"])
    for clave, dy in (("A", -56), ("B", 56)):
        placa(
            modelo,
            "Pasacable" + clave,
            "Rampa de canaleta pasacables",
            "mobiliario",
            "goma",
            (x, y + dy, fondo + 6),
            (790, 112, 12),
            4,
        )
    placa(
        modelo,
        "TapaPasacable",
        "Tapa visible de la canaleta",
        "mobiliario",
        "seguridad",
        (x, y, fondo + 14),
        (790, 82, 12),
        3,
    )


def main() -> None:
    """Abre el ensayo y exporta el laboratorio desde su posición neutra."""
    origen, destino = map(Path, sys.argv[-2:])
    registro = json.loads(origen.read_text(encoding="utf-8"))
    if "--gui" in sys.argv:
        import FreeCADGui as Gui

        Gui.showMainWindow()
    modelo = Ensamblaje(registro["neutro"])
    modelo.doc.Label = "Bravo Delta · laboratorio de clasificación"
    for clave, nombre in (
        ("utillaje_lab", "Montaje de obstáculos y sensores"),
        ("resguardo", "Resguardos y botonera"),
        ("mobiliario", "Bancos, carro y canaleta"),
        ("arquitectura", "Recinto y huecos"),
    ):
        grupo(modelo, clave, nombre)
    for parte in (marco, parte_fija, partes_moviles):
        parte(modelo)
    utillaje(modelo, registro)
    obstaculos(modelo)
    resguardos(modelo)
    sala(modelo)
    modelo.exportar(destino, NOMBRE, vista_cad="--vista-cad" in sys.argv)


if __name__ == "__main__":
    main()
