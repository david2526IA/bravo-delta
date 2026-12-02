"""Ejecuta y exporta los ensayos del robot paralelo Bravo Delta."""

import argparse
import json
from pathlib import Path

import numpy as np

from bravo_delta.ciclo import ejecutar, mujoco
from bravo_delta.escena import LABORATORIO, construir
from bravo_delta.sensibilidad import SEMILLAS, comparar


def guardar(ruta: Path, datos: object) -> None:
    """Escribe JSON estricto con formato estable."""
    ruta.write_text(
        json.dumps(datos, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n", encoding="utf-8"
    )


def exportar_animacion(archivo: Path, salida: Path) -> None:
    """Convierte qpos de MuJoCo en poses para los sólidos vinculados."""
    r = json.loads(archivo.read_text(encoding="utf-8"))
    modelo = mujoco.MjModel.from_xml_string(
        construir(r["origen_real_m"], r["destino_m"], r["masa_kg"], laboratorio="ruta_laboratorio" in r)
    )
    datos = mujoco.MjData(modelo)
    muebles = [modelo.body(i).name for i in range(1, modelo.nbody)]
    ids = [modelo.body(n).id for n in muebles]
    mujoco.mj_forward(modelo, datos)
    neutro = {n: [datos.xpos[i].tolist(), datos.xquat[i].tolist()] for n, i in zip(muebles, ids, strict=True)}
    cuadros = []
    for instante in r["traza"]:
        datos.qpos[:] = np.asarray(instante["qpos"])
        mujoco.mj_forward(modelo, datos)
        poses = [[datos.xpos[i].tolist(), datos.xquat[i].tolist()] for i in ids]
        cuadros.append([instante["t_s"], instante["fase"], instante["vacio"], poses])
    guardar(
        salida,
        {
            "neutro": neutro,
            "nombres": muebles,
            "animacion": cuadros,
            "origen_m": r["origen_real_m"],
            "destino_m": r["destino_m"],
            "resultado": r["exito"],
            **{
                k: r[k]
                for k in (
                    "ruta_laboratorio",
                    "contactos_obstaculos",
                    "primer_contacto_obstaculo_s",
                    "holgura_traslado_m",
                    "tiempo_s",
                )
                if k in r
            },
        },
    )


def main() -> None:
    """Lee la operación y entrega resultados y escenas en rutas explícitas."""
    cli = argparse.ArgumentParser(description=__doc__)
    opciones = cli.add_subparsers(dest="orden", required=True)
    banco = opciones.add_parser("evaluar", help="Ejecutar misiones y generar telemetría")
    banco.add_argument("--semillas", type=int, nargs="+", default=range(16))
    banco.add_argument("--salida", type=Path, required=True)
    banco.add_argument("--offset-recogida-mm", type=float, default=0.0)
    lab = opciones.add_parser("laboratorio", help="Comparar la recta y el rodeo con obstáculos reales en el modelo")
    lab.add_argument("--salida", type=Path, required=True)
    sensibilidad = opciones.add_parser("sensibilidad", help="Comparación emparejada de rutas con variaciones de carga")
    sensibilidad.add_argument("--salida", type=Path, required=True)
    sensibilidad.add_argument("--semillas", type=int, nargs="+", default=SEMILLAS)
    modelos = opciones.add_parser("exportar", help="Exportar el MJCF y la animación de un ensayo")
    modelos.add_argument("--ensayo", type=Path, required=True)
    modelos.add_argument("--salida", type=Path, required=True)
    args = cli.parse_args()
    if args.orden == "sensibilidad":
        if any(s < 0 for s in args.semillas) or len(set(args.semillas)) != len(args.semillas):
            sensibilidad.error("Las semillas deben ser no negativas y únicas")
        args.salida.mkdir(parents=True, exist_ok=True)
        resultado = comparar(args.semillas)
        guardar(args.salida / "sensibilidad.json", resultado)
        total, aprobadas = resultado["pares_totales"], resultado["pares_aceptados"]
        print(f"{aprobadas}/{total} pares cumplen los criterios")
        raise SystemExit(0 if total == aprobadas else 1)
    args.salida.mkdir(parents=True, exist_ok=True)
    if args.orden == "laboratorio":
        resumen = {}
        semilla = LABORATORIO["ensayo"]["semilla"]
        for ruta in ("recta", "rodeo"):
            resultado = ejecutar(semilla, ruta_laboratorio=ruta)
            ensayo = args.salida / f"ensayo_{ruta}.json"
            guardar(ensayo, resultado)
            exportar_animacion(ensayo, args.salida / f"movimiento_{ruta}.json")
            resumen[ruta] = {k: v for k, v in resultado.items() if k != "traza"}
        guardar(args.salida / "ensayos.json", resumen)
        ciclo = resumen["rodeo"]
        args.salida.joinpath("Bravo_Delta_Lab.xml").write_text(
            construir(ciclo["origen_real_m"], ciclo["destino_m"], ciclo["masa_kg"], laboratorio=True), encoding="utf-8"
        )
        print(f"Recta: {resumen['recta']['contactos_obstaculos']} · Rodeo: {ciclo['holgura_traslado_m']} m")
        if not ciclo["exito"] or not resumen["recta"]["contactos_obstaculos"]:
            raise SystemExit(1)
        return
    if args.orden == "exportar":
        datos = json.loads(args.ensayo.read_text(encoding="utf-8"))
        args.salida.joinpath("Bravo_Delta.xml").write_text(
            construir(
                datos["origen_real_m"], datos["destino_m"], datos["masa_kg"], laboratorio="ruta_laboratorio" in datos
            ),
            encoding="utf-8",
        )
        exportar_animacion(args.ensayo, args.salida / "movimiento.json")
        return
    filas = []
    for semilla in args.semillas:
        resultado = ejecutar(semilla, offset_recogida=args.offset_recogida_mm / 1000)
        guardar(args.salida / f"ciclo_{semilla:03d}.json", resultado)
        resultado.pop("traza")
        filas.append(resultado)
        error = resultado["error_deposito_m"] * 1000
        print(f"Semilla {semilla} · {'completa' if resultado['exito'] else 'fallida'} · error {error:.3f} mm")
    guardar(args.salida / "resumen.json", filas)
    if not all(r["exito"] for r in filas):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
