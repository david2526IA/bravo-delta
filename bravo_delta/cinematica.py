"""Cinemática analítica de un delta de tres traslaciones."""

import math
import tomllib
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[1]
CONFIG = tomllib.loads((RAIZ / "config" / "delta.toml").read_text(encoding="utf-8"))
GEO = CONFIG["geometria"]
ACIMUT = np.radians([90.0, 210.0, 330.0])
RADIAL = np.column_stack((np.cos(ACIMUT), np.sin(ACIMUT), np.zeros(3)))
TANGENTE = np.column_stack((-np.sin(ACIMUT), np.cos(ACIMUT), np.zeros(3)))
MOTORES = RADIAL * GEO["radio_base"] + np.array([0, 0, GEO["alt_motor"]])
OFFSET_R = RADIAL * GEO["radio_plataforma"]
ANGULOS = np.radians([GEO["angulo_minimo_deg"], GEO["angulo_maximo_deg"]])
HOME = np.array([0.0, 0.0, CONFIG["bancada"]["z_segura"]])


class FueraDeAlcance(ValueError):
    """Indica que se incumple la longitud rígida o un límite articular."""


def inversa(posicion: np.ndarray) -> np.ndarray:
    """Resuelve los tres servos para una posición XYZ en metros."""
    p = np.asarray(posicion, dtype=float)
    if p.shape != (3,) or not np.isfinite(p).all():
        raise ValueError("Se requiere XYZ finito")
    delta = p + OFFSET_R - MOTORES
    largo, varilla = GEO["brazo"], GEO["varilla"]
    a = np.einsum("ij,ij->i", delta, RADIAL)
    b = -delta[:, 2]
    c = (np.einsum("ij,ij->i", delta, delta) + largo**2 - varilla**2) / (2 * largo)
    r = np.hypot(a, b)
    if np.any(r < 1e-10) or np.any(np.abs(c) > r):
        raise FueraDeAlcance(f"Las varillas no cierran en {p.tolist()}")
    q = np.arctan2(b, a) - np.arccos(np.clip(c / r, -1.0, 1.0))
    if np.any(q < ANGULOS[0]) or np.any(q > ANGULOS[1]):
        raise FueraDeAlcance(f"La posición {p.tolist()} supera un límite articular")
    return q


def codos(q: np.ndarray) -> np.ndarray:
    """Calcula los tres centros de los codos desde sus ángulos absolutos."""
    plano = GEO["brazo"] * np.cos(q)[:, None] * RADIAL
    plano[:, 2] = -GEO["brazo"] * np.sin(q)
    return MOTORES + plano


def directa(q: np.ndarray) -> np.ndarray:
    """Obtiene la intersección inferior de las tres esferas del paralelogramo."""
    a, b, c = codos(np.asarray(q, dtype=float)) - OFFSET_R
    eje = b - a
    d = float(np.linalg.norm(eje))
    if d < 1e-10:
        raise FueraDeAlcance("Centros esféricos coincidentes")
    ex = eje / d
    u = float(np.dot(ex, c - a))
    plano = c - a - u * ex
    v = float(np.linalg.norm(plano))
    if v < 1e-10:
        raise FueraDeAlcance("Centros esféricos colineales")
    ey = plano / v
    ez = np.cross(ex, ey)
    x = d / 2
    y = (u**2 + v**2 - 2 * u * x) / (2 * v)
    z2 = GEO["varilla"] ** 2 - x**2 - y**2
    if z2 < -1e-12:
        raise FueraDeAlcance("Los tres ángulos no definen una plataforma real")
    centro = a + x * ex + y * ey
    desnivel = math.sqrt(max(0.0, z2)) * ez
    return centro - desnivel if desnivel[2] >= 0 else centro + desnivel


def orientacion_brazo(indice: int, q: float) -> np.ndarray:
    """Construye la base rotada del brazo con su eje local X hacia el codo."""
    r, t = RADIAL[indice], TANGENTE[indice]
    z = np.array([0.0, 0.0, 1.0])
    x_local = math.cos(q) * r - math.sin(q) * z
    z_local = math.sin(q) * r + math.cos(q) * z
    return np.column_stack((x_local, t, z_local))
