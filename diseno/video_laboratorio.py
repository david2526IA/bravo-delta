"""Monta la demostración y dibuja en planta el recorrido medido de la carga."""

import argparse
import json
import math
import subprocess
import tomllib
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

SIZE = (1280, 720)
FPS = 24
INICIO_TRASLADO = 0.63
FONT = Path("/usr/share/fonts/truetype/lato")
CONFIG = tomllib.loads((Path(__file__).resolve().parents[1] / "config/laboratorio.toml").read_text(encoding="utf-8"))
PAPEL = "#f3eee1"
NEUTRO = "#adb8ae"
LIMPIO = "#8ee2bb"
CONTACTO = "#ffb48e"


def letra(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    """Usa los mismos tipos que la señalización de la escena."""
    return ImageFont.truetype(str(FONT / ("Lato-Bold.ttf" if bold else "Lato-Regular.ttf")), size)


def num(valor: float, decimales: int) -> str:
    """Escribe resultados con separador decimal español."""
    return f"{valor:.{decimales}f}".replace(".", ",")


def comparar(salida: Path, trazas: dict, ensayos: dict) -> Image.Image:
    """Representa la posición XY real de la carga a la misma escala en ambas pruebas."""
    img = Image.new("RGB", SIZE, "#172421")
    d = ImageDraw.Draw(img)
    d.text((61, 43), "La pieza frente al obstáculo", font=letra(44, True), fill=PAPEL)
    d.text((62, 99), "Posición XY de la carga registrada en MuJoCo", font=letra(22), fill=NEUTRO)

    for x, ruta, titulo, color in (
        (62, "recta", "Transferencia recta", CONTACTO),
        (658, "rodeo", "Rodeo del deflector", LIMPIO),
    ):
        y = 168
        d.rounded_rectangle((x, y, x + 559, y + 482), 21, fill="#22332f")
        d.text((x + 23, y + 21), titulo, font=letra(28, True), fill=PAPEL)
        caso = ensayos[ruta]

        def planta(x_m: float, y_m: float, origen_x: int = x + 244, origen_y: int = y + 249) -> tuple[float, float]:
            return (origen_x + x_m * 1700, origen_y - y_m * 1700)

        def huella(x_m: float, y_m: float, w: float, h: float, fill: str | None, outline: str | None = None) -> None:
            d.rounded_rectangle(
                (planta(x_m - w / 2, y_m + h / 2), planta(x_m + w / 2, y_m - h / 2)),
                3,
                fill=fill,
                outline=outline,
                width=2,
            )

        for mm in range(-100, 161, 20):
            xx = mm / 1000
            d.line((planta(xx, -0.084), planta(xx, 0.100)), fill="#31453e", width=1)
        for mm in range(-80, 101, 20):
            yy = mm / 1000
            d.line((planta(-0.109, yy), planta(0.165, yy)), fill="#31453e", width=1)

        for clave, datos in CONFIG["obstaculos"].items():
            xx, yy = datos["centro"][:2]
            w, h = datos["medida"][:2]
            huella(xx, yy, w, h, "#a6753b" if clave == "Deflector" else "#58808d")
        origen = caso["origen_real_m"]
        destino = caso["destino_m"]
        huella(*origen, 0.035, 0.035, "#304a41", "#67837b")
        huella(*destino, 0.068, 0.068, "#304a41", "#67837b")
        for etiqueta, (xx, yy) in (("Entrada", origen), ("Destino", destino)):
            d.text(
                planta(xx, yy - (0.03 if etiqueta == "Entrada" else 0.043)),
                etiqueta,
                font=letra(15, True),
                fill=NEUTRO,
                anchor="mt",
            )

        xy = [planta(*p["pieza"][:2]) for p in trazas[ruta]["traza"] if p["fase"].startswith("Traslado")]
        d.line(xy, fill=color, width=5, joint="curve")
        for (u, v), radio in ((xy[0], 5), (xy[-1], 7)):
            d.ellipse((u - radio, v - radio, u + radio, v + radio), fill=color)
        if ruta == "recta":
            huella(*caso["posicion_final_m"][:2], 0.026, 0.026, None, CONTACTO)
            u, v = xy[-1]
            d.line((u - 7, v - 7, u + 7, v + 7), fill="#32251d", width=3)
            d.line((u - 7, v + 7, u + 7, v - 7), fill="#32251d", width=3)
            resultado = f"Contacto a los {num(caso['primer_contacto_obstaculo_s'], 2)} s"
            subtitulo = "La prueba termina al tocar el deflector."
        else:
            resultado = f"{num(caso['holgura_traslado_m'] * 1000, 1)} mm de holgura de la pieza"
            subtitulo = f"Ciclo completo en {num(caso['tiempo_s'], 2)} s · sin contactos"
        d.text((x + 23, y + 404), resultado, font=letra(27, True), fill=color)
        d.text((x + 24, y + 442), subtitulo, font=letra(19), fill=NEUTRO)

    d.text(
        (64, 678),
        "Ámbar  Deflector de aluminio     ·     Azul  Sensor fotoeléctrico",
        font=letra(17),
        fill=NEUTRO,
        anchor="lm",
    )
    d.line((1116, 681, 1201, 681), fill=NEUTRO, width=2)
    d.line((1116, 676, 1116, 686), fill=NEUTRO, width=2)
    d.line((1201, 676, 1201, 686), fill=NEUTRO, width=2)
    d.text((1106, 680), "50 mm", font=letra(17), fill=NEUTRO, anchor="rm")
    img.save(salida / "Comparativa_Delta.png")
    return img


def portada(salida: Path) -> Image.Image:
    """Crea un rótulo discreto sobre la vista de conjunto real del laboratorio."""
    base = Image.open(salida / "Laboratorio_Delta.png").convert("RGBA").resize(SIZE, Image.Resampling.LANCZOS)
    cortina = Image.new("RGBA", SIZE)
    plano = ImageDraw.Draw(cortina)
    for y in range(491, SIZE[1]):
        fuerza = (y - 491) / (SIZE[1] - 491)
        plano.line((0, y, SIZE[0], y), fill=(15, 25, 22, round(190 * fuerza**1.3)))
    img = Image.alpha_composite(base, cortina)
    d = ImageDraw.Draw(img)
    d.text((58, 584), "Bravo Delta", font=letra(52, True), fill=PAPEL)
    d.text((60, 646), "Laboratorio de clasificación · transferencia con obstáculos", font=letra(23), fill=PAPEL)
    return img.convert("RGB")


def corte(path: Path, instante: float, fase: str) -> Image.Image:
    """Superpone el tiempo de simulación y tres fases legibles durante el plano continuo."""
    img = Image.open(path).convert("RGB")
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((37, 633, 273, 687), 8, fill="#1d2b27")
    d.text((53, 660), fase, font=letra(20, True), fill=PAPEL, anchor="lm")
    d.text((258, 660), f"{num(instante, 2)} s", font=letra(19), fill=LIMPIO, anchor="rm")
    return img


def main() -> None:
    """Combina los renders Cycles y la comparativa técnica en un MP4 sin dependencias de escena."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("salida", type=Path)
    parser.add_argument("fotogramas", type=Path)
    parser.add_argument("--solo-comparativa", action="store_true")
    args = parser.parse_args()
    salida = args.salida
    trazas = {
        ruta: json.loads((salida / f"ensayo_{ruta}.json").read_text(encoding="utf-8")) for ruta in ("recta", "rodeo")
    }
    ensayos = json.loads((salida / "ensayos.json").read_text(encoding="utf-8"))
    grafico = comparar(salida, trazas, ensayos)
    if args.solo_comparativa:
        return
    hero = portada(salida).tobytes()
    cierre = grafico.tobytes()
    comando = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{SIZE[0]}x{SIZE[1]}",
        "-r",
        str(FPS),
        "-i",
        "-",
        "-c:v",
        "libx264",
        "-crf",
        "18",
        "-preset",
        "medium",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(salida / "Ensayo_Bravo_Delta.mp4"),
    ]
    archivos = sorted(args.fotogramas.glob("traslado_*.png"))
    if len(archivos) != math.ceil((5.86 - INICIO_TRASLADO) * FPS):
        raise ValueError(f"Secuencia incompleta: {len(archivos)} fotogramas")
    registro = trazas["rodeo"]["traza"]
    primer_traslado = next(p["t_s"] for p in registro if p["fase"].startswith("Traslado"))
    primer_deposito = next(p["t_s"] for p in registro if p["fase"] == "Depósito")
    with subprocess.Popen(comando, stdin=subprocess.PIPE) as ffmpeg:
        flujo = ffmpeg.stdin
        if flujo is None:
            raise RuntimeError("FFmpeg no abrió la entrada de vídeo")
        with flujo:
            for _ in range(round(2.4 * FPS)):
                flujo.write(hero)
            for i, fotograma in enumerate(archivos):
                t = INICIO_TRASLADO + i / FPS
                fase = "Recogida" if t < primer_traslado else ("Rodeo" if t < primer_deposito else "Depósito")
                flujo.write(corte(fotograma, t, fase).tobytes())
            for _ in range(round(4.0 * FPS)):
                flujo.write(cierre)
        if ffmpeg.wait():
            raise RuntimeError("FFmpeg no llegó a codificar la demostración")


if __name__ == "__main__":
    main()
