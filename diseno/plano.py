"""Proyecta el ensamblaje en una lámina acotada de referencia."""

import re
import sys
from pathlib import Path

import FreeCAD as App
import Part
import TechDraw

V = App.Vector


def proyeccion(forma: Part.Shape, direccion: tuple, centro: tuple, giro: int, escala: float) -> str:
    """Convierte una proyección ortográfica BREP a líneas SVG."""
    svg = TechDraw.projectToSVG(forma, V(*direccion))
    svg = re.sub(r' id=\s*"[^"]+"', "", svg)
    svg = svg.replace('stroke-width="1.0"', 'stroke-width="0.66"')
    return f'<g transform="translate({centro[0]} {centro[1]}) rotate({giro}) scale({escala})">{svg}</g>'


def main() -> None:
    """Escribe frontal, planta y cotas principales de la célula a escala."""
    entrada, salida = map(Path, sys.argv[-2:])
    documento = App.openDocument(str(entrada.resolve()))
    objetos = [o for o in documento.Objects if o.TypeId == "Part::Feature"]
    montaje = Part.makeCompound([o.Shape for o in objetos])
    frontal = proyeccion(montaje, (0, -1, 0), (111, 213), 90, 0.254)
    planta = proyeccion(montaje, (0, 0, 1), (315, 132), 0, 0.242)
    base = 111 - 335 * 0.254
    borde = 111 + 335 * 0.254
    eje = 213 - 485 * 0.254
    mesa = 213 - 103 * 0.254
    xml = f'''<svg xmlns="http://www.w3.org/2000/svg" width="420mm" height="297mm" viewBox="0 0 420 297">
      <title>Bravo Delta — referencias de la célula</title>
      <defs>
        <style>
          text {{ font-family: "DejaVu Sans", sans-serif; fill:#152f33 }}
          .nota {{font-size:4px}} .seccion {{font-size:4.5px;font-weight:bold;letter-spacing:.5px}}
          .cota {{fill:none;stroke:#0b7b70;stroke-width:.3;marker-start:url(#a);marker-end:url(#a)}}
          .guia {{fill:none;stroke:#629b99;stroke-width:.24;stroke-dasharray:1.75 1}}
          .medida {{font-weight:bold;font-size:4.3px;fill:#0c7469}}
        </style>
        <marker id="a" viewBox="0 0 6 6" refX="5" refY="3" markerWidth="7" markerHeight="7"
          orient="auto-start-reverse"><path d="M0 0L6 3L0 6Z" fill="#0b7b70"/></marker>
      </defs>
      <rect width="420" height="297" fill="white"/>
      <rect x="8" y="8" width="404" height="281" fill="none" stroke="#bfd0d0" stroke-width=".28"/>
      <rect x="18" y="17" width="2.8" height="16" fill="#068878"/>
      <text x="27" y="25" font-size="8" font-weight="bold">Bravo Delta</text>
      <text class="nota" x="27" y="33">Célula de sobremesa · revisión mecánica A · cotas en mm</text>
      <text class="seccion" x="29" y="57">FRONTAL</text>
      <text class="seccion" x="236" y="51">PLANTA</text>
      {frontal}
      {planta}
      <path class="guia" d="M{base} 191V229M{borde} 191V229M17 {eje}H154M17 213H27M196 {mesa}H210M195 213H210"/>
      <path class="cota" d="M{base} 230H{borde}"/>
      <path class="cota" d="M17 {eje}V213"/>
      <path class="cota" d="M209 {mesa}V213"/>
      <text class="medida" x="111" y="227" text-anchor="middle">670</text>
      <text class="medida" x="14" y="{eje - 4}">485</text>
      <text class="medida" x="208" y="{mesa - 4}">103</text>
      <path d="M221 224H398" fill="none" stroke="#bfd0d0" stroke-width=".30"/>
      <text class="seccion" x="224" y="237">REFERENCIAS DE MONTAJE</text>
      <text class="nota" x="224" y="248">Tres brazos de 130 · seis varillas de 320 entre rótulas.</text>
      <text class="nota" x="224" y="257">Separación por pareja de varillas 33 · plataforma Ø104.</text>
      <text class="nota" x="224" y="266">Recorrido de los motores entre −12° y 77° en el modelo.</text>
      <text class="nota" x="224" y="275">Vistas proyectadas desde el CAD, escaladas por separado.</text>
    </svg>'''
    salida.write_text(xml, encoding="utf-8")
    App.closeDocument(documento.Name)


if __name__ == "__main__":
    main()
