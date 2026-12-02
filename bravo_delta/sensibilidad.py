"""Contrasta dos rutas con perturbaciones emparejadas de masa y recogida."""

from collections.abc import Sequence

from bravo_delta.ciclo import ejecutar

SEMILLAS = tuple(range(101, 117))


def comparar(semillas: Sequence[int]) -> dict:
    """Evalúa cada ruta con la misma masa y la misma posición inicial de la pieza."""
    muestras = []
    for semilla in semillas:
        recta = ejecutar(semilla, ruta_laboratorio="recta")
        rodeo = ejecutar(semilla, ruta_laboratorio="rodeo")
        peor_holgura = rodeo["holgura_traslado_m"]
        muestras.append(
            {
                "semilla": semilla,
                "masa_g": rodeo["masa_kg"] * 1000,
                "descentrado_xy_mm": [
                    (a - b) * 1000 for a, b in zip(rodeo["origen_real_m"], rodeo["origen_nominal_m"], strict=True)
                ],
                "recta_contacto_deflector": recta["contactos_obstaculos"] == [("Deflector", "volumen_pieza")],
                "recta_acople_conservado": not recta["liberada"],
                "recta_contacto_s": recta["primer_contacto_obstaculo_s"],
                "rodeo_exito": rodeo["exito"],
                "rodeo_holgura_mm": peor_holgura * 1000 if peor_holgura is not None else None,
                "rodeo_error_deposito_mm": rodeo["error_deposito_m"] * 1000,
                "rodeo_ciclo_s": rodeo["tiempo_s"],
            }
        )
    holguras = [p["rodeo_holgura_mm"] for p in muestras if p["rodeo_holgura_mm"] is not None]
    aceptados = sum(
        p["recta_contacto_deflector"]
        and p["recta_acople_conservado"]
        and p["rodeo_exito"]
        and p["rodeo_holgura_mm"] is not None
        and p["rodeo_holgura_mm"] > 10
        and p["rodeo_error_deposito_mm"] < 1
        for p in muestras
    )
    return {
        "criterios": {"holgura_rodeo_mm_superior_a": 10, "error_deposito_mm_inferior_a": 1},
        "pares_totales": len(muestras),
        "pares_aceptados": aceptados,
        "holgura_minima_mm": min(holguras, default=None),
        "error_deposito_max_mm": max(p["rodeo_error_deposito_mm"] for p in muestras),
        "pares": muestras,
    }
