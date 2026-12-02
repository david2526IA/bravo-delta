"""Compone la demostración reproducible de la célula y su entorno."""

import argparse
import bisect
import json
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

SIZE = (1920, 1080)
FPS = 30
FONDO, TINTA, SUAVE, MENTA = "#132327", "#f2f1e8", "#b6c8c8", "#75e3c4"
FUENTE = Path("/usr/share/fonts/truetype/dejavu")


def letra(puntos: int, peso: bool = False) -> ImageFont.FreeTypeFont:
    """Usa una tipografía disponible sin conexión."""
    archivo = "DejaVuSans-Bold.ttf" if peso else "DejaVuSans.ttf"
    return ImageFont.truetype(str(FUENTE / archivo), puntos)


def foto(archivo: Path) -> Image.Image:
    """Lee un render completo a resolución de salida."""
    with Image.open(archivo) as im:
        return im.convert("RGB").resize(SIZE, Image.Resampling.LANCZOS)


def portada(archivo: Path, titulo: str, detalle: str) -> bytes:
    """Titula el render sin ocultar el robot."""
    imagen = foto(archivo)
    dibujo = ImageDraw.Draw(imagen)
    dibujo.rounded_rectangle((54, 825, 830, 1031), 19, fill=FONDO)
    dibujo.text((81, 851), titulo, font=letra(57, True), fill=TINTA)
    dibujo.text((87, 941), detalle, font=letra(24), fill=MENTA)
    return imagen.tobytes()


def ciclo(fotograma: Path, fase: str, tiempo: float, serie: str) -> bytes:
    """Sitúa la toma CAD en una cartela con el tiempo simulado."""
    imagen = Image.new("RGB", SIZE, FONDO)
    with Image.open(fotograma) as im:
        imagen.paste(im.convert("RGB").resize((1592, 896), Image.Resampling.LANCZOS), (164, 103))
    dibujo = ImageDraw.Draw(imagen)
    dibujo.text((164, 37), serie, font=letra(29, True), fill=TINTA)
    dibujo.text((164, 1020), fase, font=letra(25, True), fill=MENTA)
    texto = f"{tiempo:0.2f} s simulados".replace(".", ",")
    dibujo.text((1756, 1020), texto, font=letra(25), fill=SUAVE, anchor="rt")
    return imagen.tobytes()


def cierre(ensayos: list[dict]) -> bytes:
    """Sintetiza las cifras a partir del banco de pruebas."""
    imagen = Image.new("RGB", SIZE, FONDO)
    dibujo = ImageDraw.Draw(imagen)
    dibujo.text((112, 121), "BRAVO DELTA", font=letra(31, True), fill=MENTA)
    dibujo.text((106, 176), "Transferencia y depósito", font=letra(79, True), fill=TINTA)
    lote = f"{sum(r['exito'] for r in ensayos)} / {len(ensayos)}"
    error = f"{max(r['error_deposito_m'] for r in ensayos) * 1000:.2f} mm".replace(".", ",")
    for x, valor, detalle in ((113, lote, "Ciclos completados"), (1020, error, "Máximo error de depósito")):
        dibujo.text((x, 367), valor, font=letra(105, True), fill=MENTA)
        dibujo.text((x, 508), detalle, font=letra(32), fill=SUAVE)
    dibujo.text((114, 735), "Cinemática paralela y contacto en MuJoCo", font=letra(38, True), fill=TINTA)
    dibujo.text(
        (114, 805), "Ensayos con acople ideal de vacío. Pendiente de validación física.", font=letra(29), fill=SUAVE
    )
    return imagen.tobytes()


def main() -> None:
    """Combina los renders, dos reproducciones y el resultado del ensayo."""
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("entrega", type=Path)
    p.add_argument("cuadros", type=Path)
    p.add_argument("resumen", type=Path)
    args = p.parse_args()
    fotos = sorted(args.cuadros.glob("delta_*.png"))
    datos = json.loads((args.entrega / "movimiento.json").read_text(encoding="utf-8"))["animacion"]
    tiempos = [f[0] for f in datos]
    esperados = round(tiempos[-1] * FPS) + 1
    numeros = [int(f.stem.split("_")[1]) for f in fotos]
    if numeros != list(range(1, esperados + 1)):
        raise SystemExit(f"Secuencia incompleta: {len(fotos)} de {esperados} fotogramas")
    ensayos = json.loads(args.resumen.read_text(encoding="utf-8"))
    destino = args.entrega / "Demostracion_Bravo_Delta.mp4"
    temporal = destino.with_name(".Demostracion_Bravo_Delta.tmp.mp4")
    comando = [
        "ffmpeg",
        "-y",
        "-v",
        "error",
        "-f",
        "rawvideo",
        "-pixel_format",
        "rgb24",
        "-video_size",
        "1920x1080",
        "-framerate",
        str(FPS),
        "-i",
        "-",
        "-c:v",
        "libx264",
        "-preset",
        "fast",
        "-crf",
        "18",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(temporal),
    ]
    with subprocess.Popen(comando, stdin=subprocess.PIPE) as proceso:
        assert proceso.stdin is not None
        with proceso.stdin as video:
            inicio = portada(args.entrega / "Delta_Taller.png", "Bravo Delta", "Célula de clasificación de sobremesa")
            for _ in range(5 * FPS):
                video.write(inicio)
            for rapidez, nombre in ((1.0, "Ciclo registrado"), (0.65, "Repetición lenta · rótulas y ventosa")):
                previo, fotograma = None, b""
                for i in range(round(len(fotos) / rapidez)):
                    indice = min(len(fotos) - 1, int(i * rapidez))
                    if indice != previo:
                        tiempo = indice / FPS
                        fase = datos[max(0, bisect.bisect_right(tiempos, tiempo) - 1)][1]
                        fotograma = ciclo(fotos[indice], fase, tiempo, nombre)
                    video.write(fotograma)
                    previo = indice
            final = cierre(ensayos)
            for _ in range(6 * FPS):
                video.write(final)
            familia = portada(
                args.entrega / "Bravo_Laboratorio.png", "Laboratorio Bravo", "Delta, G11 y Trail 4 a escala"
            )
            for _ in range(6 * FPS):
                video.write(familia)
        if proceso.wait():
            raise SystemExit("FFmpeg no codificó el vídeo")
    temporal.replace(destino)


if __name__ == "__main__":
    main()
