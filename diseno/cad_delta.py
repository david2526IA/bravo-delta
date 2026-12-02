"""Genera el ensamblaje FreeCAD desde los marcos del robot simulado."""

import json
import math
import sys
import tomllib
from pathlib import Path

import FreeCAD as App
import MeshPart
import Part

V = App.Vector
X, Y, Z = V(1, 0, 0), V(0, 1, 0), V(0, 0, 1)
RAIZ = Path(__file__).resolve().parents[1]
COTAS = tomllib.loads((RAIZ / "config" / "delta.toml").read_text(encoding="utf-8"))
GEO = COTAS["geometria"]
ACIMUT = (90, 210, 330)
PALETA = {
    "estructura": (0.23, 0.26, 0.28),
    "acero": (0.60, 0.64, 0.67),
    "inox": (0.47, 0.49, 0.51),
    "acetal": (0.86, 0.87, 0.84),
    "turquesa": (0.045, 0.54, 0.49),
    "carbono": (0.14, 0.16, 0.18),
    "goma": (0.07, 0.07, 0.08),
    "bandeja": (0.14, 0.40, 0.48),
    "pieza": (0.87, 0.36, 0.11),
    "cobre": (0.68, 0.47, 0.23),
    "ambar": (0.93, 0.63, 0.19),
}


def caja(largo: float, ancho: float, alto: float, centro: tuple) -> Part.Shape:
    """Caja centrada en XYZ."""
    x, y, z = centro
    return Part.makeBox(largo, ancho, alto, V(x - largo / 2, y - ancho / 2, z - alto / 2))


def redondeada(largo: float, ancho: float, alto: float, radio: float, centro: tuple) -> Part.Shape:
    """Placa con esquinas radiales en planta."""
    forma = caja(largo, ancho, alto, centro)
    cantos = [e for e in forma.Edges if abs(e.Vertexes[0].Point.z - e.Vertexes[-1].Point.z) > alto * 0.99]
    return forma.makeFillet(radio, cantos)


def cilindro(radio: float, largo: float, centro: tuple, eje: App.Vector = Z) -> Part.Shape:
    """Sólido cilíndrico centrado en el eje indicado."""
    return Part.makeCylinder(radio, largo, V(*centro) - eje * (largo / 2), eje)


def unir(formas: list[Part.Shape]) -> Part.Shape:
    """Agrupa componentes disjuntos como un conjunto exportable."""
    return Part.makeCompound(formas)


def cortar(forma: Part.Shape, herramientas: list[Part.Shape]) -> Part.Shape:
    """Ejecuta los cortes juntos y elimina las caras coincidentes."""
    return forma.cut(herramientas).removeSplitter()


def girada(forma: Part.Shape, angulo: float) -> Part.Shape:
    """Coloca un componente radial sobre el sistema fijo de la célula."""
    forma.rotate(V(), Z, angulo)
    return forma


def extrusion(largo: float, centro: tuple, eje: App.Vector) -> Part.Shape:
    """Perfil 28 × 28 con cuatro canales, cavidad y nervios."""
    perfil = redondeada(28, 28, largo, 1.5, (0, 0, 0))
    canales = []
    for lado in (-1, 1):
        for distancia, ancho, profundidad in ((13.0, 5.2, 4), (10.4, 9.0, 2.5)):
            canales.append(caja(profundidad, ancho, largo + 2, (distancia * lado, 0, 0)))
            canales.append(caja(ancho, profundidad, largo + 2, (0, distancia * lado, 0)))
    canales.append(cilindro(2.7, largo + 2, (0, 0, 0)))
    perfil = cortar(perfil, canales)
    perfil.rotate(V(), App.Rotation(Z, eje).Axis, App.Rotation(Z, eje).Angle * 180 / math.pi)
    perfil.translate(V(*centro))
    return perfil


class Ensamblaje:
    """Registra piezas geométricas y poses de su cuerpo MuJoCo correspondiente."""

    def __init__(self, reposo: dict) -> None:
        """Crea el documento con grupos de bancada, brazos y herramienta."""
        self.doc = App.newDocument("Bravo_Delta")
        self.doc.Label = "Bravo Delta · célula de sobremesa · Rev A"
        self.marcos = reposo
        self.piezas = []
        self.grupos = {}
        for clave, etiqueta in (
            ("bancada", "Bancada y perfiles"),
            ("motores", "Placa portamotores"),
            ("brazos", "Tres ramas paralelas"),
            ("herramienta", "Plataforma y ventosa"),
            ("tarea", "Pieza y utillaje"),
        ):
            grupo = self.doc.addObject("App::DocumentObjectGroup", clave)
            grupo.Label = etiqueta
            self.grupos[clave] = grupo

    def pieza(
        self,
        clave: str,
        etiqueta: str,
        grupo: str,
        material: str,
        forma: Part.Shape,
        *,
        marco: str = "fijo",
        stl: bool = False,
    ) -> None:
        """Coloca el sólido en la posición neutra de su marco de simulación."""
        if forma.isNull() or not forma.isValid() or not forma.Solids:
            raise ValueError(f"Sólido no válido {clave}")
        objeto = self.doc.addObject("Part::Feature", clave)
        objeto.Label, objeto.Shape = etiqueta, forma
        if marco != "fijo":
            pos, (w, x, y, z) = self.marcos[marco]
            objeto.Placement = App.Placement(V(*(j * 1000 for j in pos)), App.Rotation(x, y, z, w))
        self.grupos[grupo].addObject(objeto)
        if objeto.ViewObject is not None:
            objeto.ViewObject.ShapeColor = PALETA[material]
            objeto.ViewObject.DisplayMode = "Flat Lines"
        self.piezas.append((objeto, grupo, material, forma, marco, stl))

    def exportar(self, destino: Path, nombre: str = "Bravo_Delta", *, vista_cad: bool = False) -> None:
        """Valida y escribe archivo nativo, intercambio, mallas y lista dimensional."""
        dir_stl = destino / "STL"
        dir_stl.mkdir(exist_ok=True)
        self.doc.recompute()
        if App.GuiUp:
            import FreeCADGui as Gui

            vista = Gui.activeDocument().activeView()
            if vista_cad:
                import re

                rotacion = App.Rotation(X, Z, V(0.65, -0.97, 0.68), "ZYX")
                eje = rotacion.Axis
                orientacion = f"orientation {eje.x} {eje.y} {eje.z}  {rotacion.Angle}"
                camara = re.sub(r"orientation[^\n]*", orientacion, vista.getCamera())
                vista.setCamera(camara)
            else:
                vista.viewAxonometric()
            vista.fitAll()
            Gui.updateGui()
            if vista_cad:
                vista.saveImage(str(destino / "CAD_Laboratorio.png"), 1600, 1000, "Current")
        self.doc.saveAs(str(destino / f"{nombre}.FCStd"))
        Part.export([p[0] for p in self.piezas], str(destino / f"{nombre}.step"))
        lectura = Part.read(str(destino / f"{nombre}.step"))
        assert lectura.isValid() and len(lectura.Solids) == sum(len(p[3].Solids) for p in self.piezas)
        mallas = []
        for obj, grupo, mat, forma, marco, imprimir in self.piezas:
            vertices, caras = forma.tessellate(0.20)
            mallas.append(
                {
                    "id": obj.Name,
                    "nombre": obj.Label,
                    "grupo": grupo,
                    "material": mat,
                    "marco": marco,
                    "vertices": [[round(v, 5) for v in p] for p in vertices],
                    "caras": caras,
                }
            )
            if imprimir:
                copia = forma.copy()
                b = copia.BoundBox
                copia.translate(V(-b.Center.x, -b.Center.y, -b.ZMin))
                malla = MeshPart.meshFromShape(
                    Shape=copia, LinearDeflection=0.11, AngularDeflection=0.15, Relative=False
                )
                assert malla.isSolid(), obj.Name
                malla.Placement = App.Placement(V(0, 0, -malla.BoundBox.ZMin), App.Rotation())
                malla.write(str(dir_stl / f"{obj.Name}.stl"))
        (destino / "mallas.json").write_text(
            json.dumps(mallas, separators=(",", ":"), ensure_ascii=False), encoding="utf-8"
        )
        info = {
            "piezas_cad": len(self.piezas),
            "solidos_step": len(lectura.Solids),
            "archivos_stl": len(list(dir_stl.glob("*.stl"))),
            "brazo_mm": GEO["brazo"] * 1000,
            "varilla_entre_rotulas_mm": GEO["varilla"] * 1000,
            "separacion_por_par_mm": GEO["separacion_varillas"] * 1000,
            "altura_eje_mm": GEO["alt_motor"] * 1000,
            "superficie_mesa_mm": COTAS["bancada"]["z_mesa"] * 1000,
        }
        (destino / "inspeccion_cad.json").write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(info, ensure_ascii=True))


def marco(modelo: Ensamblaje) -> None:
    """Bancada con perfiles ranurados, pies y placa de trabajo."""
    modelo.pieza(
        "Mesa", "Bandeja estructural 670 × 630", "bancada", "estructura", redondeada(670, 630, 29, 11, (0, 0, 79.5))
    )
    apertura = [cilindro(2.6, 12, (x, y, 99)) for x in (-282, 282) for y in (-254, 254)]
    tablero = cortar(redondeada(564 + 16, 524, 9, 8, (0, 0, 98.5)), apertura)
    modelo.pieza("Tablero", "Placa de utillaje", "tarea", "acetal", tablero)
    for i, (x, y) in enumerate(((x, y) for x in (-310, 310) for y in (-285, 285)), 1):
        modelo.pieza(
            f"Perfil{i}", f"Perfil estructural vertical {i}", "bancada", "estructura", extrusion(516, (x, y, 282), Z)
        )
        pie = redondeada(66, 62, 18, 8, (x, y, 13))
        pie = cortar(pie, [cilindro(3.2, 20, (x + dx, y, 13)) for dx in (-23, 23)])
        modelo.pieza(f"Pie{i}", f"Base con ranuras de fijación {i}", "bancada", "goma", pie, stl=i == 1)
        modelo.pieza(f"Calzo{i}", f"Zapata de nivelación {i}", "bancada", "inox", cilindro(9, 4, (x, y, 24)))
        modelo.pieza(
            f"Escuadra{i}", f"Escuadra de rigidización {i}", "bancada", "acero", redondeada(24, 28, 42, 3, (x, y, 115))
        )
    for i, y in enumerate((-285, 0, 285), 1):
        modelo.pieza(f"Travesano{i}", "Travesaño superior", "bancada", "estructura", extrusion(592, (0, y, 540), X))
    for i, x in enumerate((-310, 310), 1):
        modelo.pieza(f"Larguero{i}", "Larguero superior", "bancada", "estructura", extrusion(542, (x, 0, 540), Y))


def parte_fija(modelo: Ensamblaje) -> None:
    """Placa superior taladrada, tres accionamientos y soportes de sus ejes."""
    taladros = [cilindro(18, 20, (0, 0, 523))]
    for a in range(0, 360, 30):
        r = 164
        taladros.append(cilindro(2.4, 20, (r * math.cos(math.radians(a)), r * math.sin(math.radians(a)), 523)))
    modelo.pieza(
        "PlacaPortamotores",
        "Placa portamotores Ø358",
        "motores",
        "acero",
        cortar(cilindro(179, 18, (0, 0, 523)), taladros),
    )
    for i, angulo in enumerate(ACIMUT, 1):
        carcasa = redondeada(55, 59, 34, 3.8, (123, 0, 550))
        modelo.pieza(
            f"Motor{i}", f"Servo con carcasa de aluminio {i}", "motores", "estructura", girada(carcasa, angulo)
        )
        aletas = [caja(41, 2, 6, (123, y, 568)) for y in range(-23, 24, 5)]
        modelo.pieza(f"Disipador{i}", f"Aletas del servo {i}", "motores", "inox", girada(unir(aletas), angulo))
        orejas = []
        for y in (-27, 27):
            pieza = redondeada(28, 13, 36, 2, (160, y, 501))
            pieza = cortar(pieza, [cilindro(6.6, 20, (160, y, 485), Y)])
            orejas.append(pieza)
        modelo.pieza(f"Soporte{i}", f"Horquilla del eje motriz {i}", "motores", "inox", girada(unir(orejas), angulo))
        modelo.pieza(
            f"Eje{i}",
            f"Eje y casquillo motriz {i}",
            "motores",
            "acero",
            girada(cilindro(6.2, 71, (160, 0, 485), Y), angulo),
        )


def partes_moviles(modelo: Ensamblaje) -> None:
    """Modela las ramas con sus dos tirantes y la placa de herramienta."""
    largo, varilla = GEO["brazo"] * 1000, GEO["varilla"] * 1000
    for i in range(3):
        padre = f"brazo_{i}"
        brazo = redondeada(largo - 5, 23, 13.5, 8, (largo / 2, 0, 0))
        brazo = brazo.fuse(cilindro(14, 22, (0, 0, 0), Y)).fuse(cilindro(13, 27, (largo, 0, 0), Y))
        herramientas = [cilindro(6.6, 30, (0, 0, 0), Y), cilindro(5.3, 29, (largo, 0, 0), Y)]
        herramientas += [redondeada(19, 9.5, 20, 3, (x, 0, 0)) for x in (37, 64, 91)]
        modelo.pieza(
            f"Brazo{i + 1}",
            f"Brazo aligerado {i + 1} · 130 mm",
            "brazos",
            "turquesa",
            cortar(brazo, herramientas),
            marco=padre,
            stl=i == 0,
        )
        modelo.pieza(
            f"Perno{i + 1}",
            f"Perno de horquilla {i + 1}",
            "brazos",
            "acero",
            cilindro(5.1, 43, (largo, 0, 0), Y),
            marco=padre,
        )
        for j in range(2):
            marco = f"varilla_{i}_{j}"
            modelo.pieza(
                f"Tirante{i}{j}",
                f"Tirante de carbono {i + 1}.{j + 1}",
                "brazos",
                "carbono",
                cilindro(4.0, varilla - 31, (0, 0, varilla / 2)),
                marco=marco,
            )
            casquillos = [cilindro(5.4, 15.5, (0, 0, z)) for z in (8, varilla - 8)]
            modelo.pieza(f"Terminal{i}{j}", "Terminales regulables", "brazos", "inox", unir(casquillos), marco=marco)
            bolas = [Part.makeSphere(6.1, V(0, 0, z)) for z in (0, varilla)]
            modelo.pieza(f"Rotulas{i}{j}", "Rótulas esféricas", "brazos", "acero", unir(bolas), marco=marco)

    puntos = [(29 * math.cos(math.radians(a)), 29 * math.sin(math.radians(a))) for a in range(0, 360, 60)]
    placa = cortar(cilindro(52, 9, (0, 0, 0)), [cilindro(2.0, 15, (*p, 0)) for p in puntos])
    modelo.pieza("Plataforma", "Portaherramientas Ø104", "herramienta", "inox", placa, marco="plataforma", stl=True)
    modelo.pieza(
        "Racor", "Racor central de vacío", "herramienta", "cobre", cilindro(8, 39, (0, 0, -23.5)), marco="plataforma"
    )
    labios = [
        Part.makeCone(r1, r2, 4, V(0, 0, z), Z) for z, r1, r2 in ((-55, 11.0, 8.5), (-51, 8.5, 10.1), (-47, 10.1, 7.7))
    ]
    modelo.pieza(
        "Ventosa", "Ventosa de fuelle · Ø22", "herramienta", "goma", labios[0].fuse(labios[1:]), marco="plataforma"
    )


def utillaje(modelo: Ensamblaje, animacion: dict) -> None:
    """Base óptica, guías de depósito y pieza del ensayo seleccionado."""
    x, y = (1000 * p for p in animacion["destino_m"])
    guia = redondeada(68, 68, 8, 5, (x, y, 107))
    guia = guia.cut(redondeada(60, 60, 10, 3, (x, y, 108)))
    modelo.pieza("Bandeja", "Marco de depósito 68 × 68", "tarea", "bandeja", guia, stl=True)
    modelo.pieza(
        "PiezaEnsayo",
        "Pieza del ensayo · 26 × 26 × 18",
        "tarea",
        "pieza",
        redondeada(26, 26, 18, 2, (0, 0, 0)),
        marco="pieza",
        stl=True,
    )
    y0 = -214
    modelo.pieza("GuiaEscala", "Regla de control de montaje", "tarea", "inox", caja(300, 22, 1.0, (0, y0, 103.5)))
    marcas = [caja(0.75, 12 if x % 50 == 0 else 6, 0.35, (x, y0, 104.1)) for x in range(-145, 150, 5)]
    modelo.pieza("Escala", "Graduación cada 5 mm", "tarea", "goma", unir(marcas))


def main() -> None:
    """Exporta diseño independiente de la célula."""
    origen, destino = map(Path, sys.argv[-2:])
    destino.mkdir(parents=True, exist_ok=True)
    animacion = json.loads(origen.read_text(encoding="utf-8"))
    if "--gui" in sys.argv:
        import FreeCADGui as Gui

        Gui.showMainWindow()
    modelo = Ensamblaje(animacion["neutro"])
    for parte in (marco, parte_fija, partes_moviles):
        parte(modelo)
    utillaje(modelo, animacion)
    modelo.exportar(destino)
    if not App.GuiUp:
        App.closeDocument(modelo.doc.Name)


if __name__ == "__main__":
    main()
