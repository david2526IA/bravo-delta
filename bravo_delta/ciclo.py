"""Ejecuta trayectorias cartesianas con contacto y valida la transferencia."""

import math
import os
from collections.abc import Callable

import numpy as np

from bravo_delta.cinematica import ANGULOS, GEO, HOME, inversa
from bravo_delta.escena import BANCO, CONTROL, DESTINO, LABORATORIO, ORIGEN, construir

os.environ.setdefault("MUJOCO_GL", "egl")
import mujoco  # noqa: E402

INTERVALO = 0.02
ALTURA_ENTRADA = 0.023
HOLGURA_RECOGIDA = 0.0009
HOLGURA_ENTREGA = 0.0035
ASIENTO_FINAL_S = 0.45
VELOCIDAD_ACOPLE = 0.055

PUESTOS = (
    (ORIGEN, DESTINO),
    ((-0.072, 0.020), (0.062, -0.058)),
    ((0.018, -0.073), (-0.073, 0.054)),
    ((0.063, 0.028), (-0.060, -0.056)),
)


def minimo_tiron(fase: float) -> float:
    """Interpola con velocidad y aceleración nulas en ambos extremos."""
    return fase**3 * (10 + fase * (-15 + 6 * fase))


def caso(semilla: int) -> tuple[tuple, tuple, float]:
    """Selecciona una pareja de estaciones y un error de registro reproducible."""
    rng = np.random.default_rng(semilla)
    registro, destino = PUESTOS[semilla % len(PUESTOS)]
    xy = tuple(np.asarray(registro) + rng.uniform(-0.0025, 0.0025, 2))
    masa = BANCO["masa_pieza"] * rng.uniform(0.75, 1.25)
    return xy, destino, float(masa)


class Celula:
    """Controla solo los servos y el acople conmutable de la pieza."""

    def __init__(self, origen: tuple, destino: tuple, masa: float, *, laboratorio: bool = False) -> None:
        """Compila el escenario para las coordenadas y masa elegidas."""
        self.xml = construir(origen, destino, masa, laboratorio=laboratorio)
        self.m = mujoco.MjModel.from_xml_string(self.xml)
        self.d = mujoco.MjData(self.m)
        self.acople = self.m.equality("vacio").id
        self.d.ctrl[:] = inversa(HOME)
        mujoco.mj_forward(self.m, self.d)
        self.consiga = HOME.copy()
        self.registro: list[dict] = []
        self.proxima_muestra = 0.0
        self.max_cierre_m = 0.0
        self.max_error_m = 0.0
        self.max_inclinacion_deg = 0.0
        self.max_par_nm = 0.0
        self.max_altura_pieza = 0.0
        self.contactos: set[tuple[str, str]] = set()
        self.topologia = self.m.geom_bodyid
        self.obstaculos = {self.m.geom(n).id for n in LABORATORIO["obstaculos"]} if laboratorio else set()
        self.geom_pieza = self.m.geom("volumen_pieza").id
        self.primer_contacto_obstaculo_s = None
        self.contactos_obstaculos: set[tuple[str, str]] = set()
        self.holgura_traslado = math.inf
        self.plataforma = self.m.body("plataforma").id
        self.pieza = self.m.body("pieza").id
        self.uniones = [
            (self.m.site(f"extremo_{i}_{j}").id, self.m.site(f"anclaje_{i}_{j}").id) for i in range(3) for j in range(2)
        ]

    def medir(self, fase: str, *, forzar: bool = False) -> None:
        """Registra estado y límites de error en el simulador iniciado."""
        if self.d.time + 1e-10 >= self.proxima_muestra:
            self.proxima_muestra += INTERVALO
        elif not forzar:
            return
        p = self.d.xpos[self.plataforma]
        z_pieza = self.d.xpos[self.pieza, 2]
        error = float(np.linalg.norm(p - self.consiga))
        self.max_error_m = max(self.max_error_m, error)
        cierre = max(float(np.linalg.norm(self.d.site_xpos[a] - self.d.site_xpos[b])) for a, b in self.uniones)
        self.max_cierre_m = max(self.max_cierre_m, cierre)
        matriz = self.d.xmat[self.plataforma].reshape(3, 3)
        inclinacion = math.degrees(math.acos(float(np.clip(matriz[2, 2], -1, 1))))
        self.max_inclinacion_deg = max(self.max_inclinacion_deg, inclinacion)
        self.max_altura_pieza = max(self.max_altura_pieza, float(z_pieza))
        self.max_par_nm = max(self.max_par_nm, float(np.abs(self.d.actuator_force).max()))
        self.registro.append(
            {
                "t_s": round(self.d.time, 4),
                "fase": fase,
                "qpos": self.d.qpos.tolist(),
                "plataforma": p.tolist(),
                "pieza": self.d.xpos[self.pieza].tolist(),
                "consigna": self.consiga.tolist(),
                "cierre_m": cierre,
                "error_m": error,
                "vacio": bool(self.d.eq_active[self.acople]),
            }
        )

    def paso(self, fase: str) -> None:
        """Da un paso dinámico y distingue contacto de herramienta y bastidor."""
        mujoco.mj_step(self.m, self.d)
        for contacto in self.d.contact:
            a, b = int(contacto.geom1), int(contacto.geom2)
            if a in self.obstaculos or b in self.obstaculos:
                self.contactos_obstaculos.add(tuple(sorted((self.m.geom(a).name, self.m.geom(b).name))))
                if self.primer_contacto_obstaculo_s is None:
                    self.primer_contacto_obstaculo_s = float(self.d.time)
            cuerpos = set(self.topologia[[a, b]])
            if 0 not in cuerpos or self.pieza in cuerpos:
                continue
            self.contactos.add(tuple(sorted((self.m.geom(a).name, self.m.geom(b).name))))
        if self.obstaculos and fase.startswith("Traslado"):
            # Separación conservadora entre la caja envolvente de la pieza y cada obstáculo.
            pieza = self.geom_pieza
            radio = np.abs(self.d.geom_xmat[pieza].reshape(3, 3)) @ self.m.geom_size[pieza]
            for obstaculo in self.obstaculos:
                delta = np.abs(self.d.geom_xpos[pieza] - self.d.geom_xpos[obstaculo])
                separacion = delta - radio - self.m.geom_size[obstaculo]
                holgura = float(np.linalg.norm(np.maximum(separacion, 0)))
                self.holgura_traslado = min(self.holgura_traslado, holgura)
        self.medir(fase, forzar=self.primer_contacto_obstaculo_s == self.d.time)

    def esperar(self, fase: str, tiempo: float, *, vigilar: bool = False) -> bool:
        """Deja estabilizar el servo y las restricciones activas."""
        for _ in range(round(tiempo / CONTROL["paso"])):
            self.paso(fase)
            if vigilar and self.contactos_obstaculos:
                return False
        return True

    def mover(self, fase: str, hasta: tuple | np.ndarray, *, vigilar: bool = False) -> bool:
        """Verifica y ejecuta todos los puntos de una trayectoria polinómica."""
        punto = np.asarray(hasta, dtype=float)
        origen = self.consiga.copy()
        recorrido = punto - origen
        duracion = max(0.26, 1.875 * float(np.linalg.norm(recorrido)) / CONTROL["velocidad_m_s"])
        n = math.ceil(duracion / CONTROL["paso"])
        trayectoria = [origen + minimo_tiron(i / n) * recorrido for i in range(1, n + 1)]
        mandos = np.array([inversa(origen), *(inversa(p) for p in trayectoria)])
        velocidad = np.gradient(mandos, CONTROL["paso"], axis=0)
        velocidad[[0, -1]] = 0.0
        # Compensa el término viscoso contra la velocidad real del servo durante el movimiento.
        compensa = CONTROL["kd_motor"] / CONTROL["kp_motor"] * velocidad
        referencias = np.clip(mandos + compensa, *ANGULOS)
        for p, q in zip(trayectoria, referencias[1:], strict=True):
            self.consiga, self.d.ctrl[:] = p, q
            self.paso(fase)
            if vigilar and self.contactos_obstaculos:
                return False
        return self.esperar(fase, CONTROL["retardo_minimo_s"], vigilar=vigilar)

    def conectar(self) -> float:
        """Activa el vacío solo si el labio llegó cerca del centro de la pieza."""
        distancia = float(np.linalg.norm(self.d.site("labio").xpos - self.d.site("centro_succion").xpos))
        velocidad = np.zeros(6)
        mujoco.mj_objectVelocity(self.m, self.d, mujoco.mjtObj.mjOBJ_SITE, self.m.site("labio").id, velocidad, 0)
        if distancia <= CONTROL["tolerancia_acople_m"] and np.linalg.norm(velocidad[3:]) < VELOCIDAD_ACOPLE:
            self.d.eq_active[self.acople] = True
        return distancia


def ejecutar(
    semilla: int,
    al_terminar: Callable[[Celula], None] | None = None,
    *,
    offset_recogida: float = 0.0,
    ruta_laboratorio: str | None = None,
) -> dict:
    """Recoge, levanta y deposita una pieza; mide el resultado después de liberar."""
    if ruta_laboratorio is not None and (
        ruta_laboratorio not in ("recta", "rodeo") or semilla != LABORATORIO["ensayo"]["semilla"]
    ):
        raise ValueError("El laboratorio usa sus estaciones fijas y una ruta recta o con rodeo")
    origen_real, destino, masa = caso(semilla)
    # La consigna usa la estación nominal. El simulador introduce un descentrado desconocido de hasta 2,5 mm.
    origen = PUESTOS[semilla % len(PUESTOS)][0]
    x, y = origen[0] + offset_recogida, origen[1]
    contacto = BANCO["z_mesa"] + BANCO["pieza_z"] + GEO["longitud_ventosa"]
    z_segura = BANCO["z_segura"]
    c = Celula(origen_real, destino, masa, laboratorio=ruta_laboratorio is not None)
    c.esperar("Preparación", 0.36)
    c.mover("Aproximación", (x, y, z_segura))
    c.mover("Bajada", (x, y, contacto + ALTURA_ENTRADA))
    c.mover("Recogida", (x, y, contacto + HOLGURA_RECOGIDA))
    separacion = c.conectar()
    agarre = bool(c.d.eq_active[c.acople])
    c.esperar("Acople" if agarre else "Acople fuera de tolerancia", 0.16)
    abortada = False
    if agarre:
        c.mover("Elevación", (x, y, z_segura))
        if ruta_laboratorio == "rodeo":
            y_rodeo = LABORATORIO["ensayo"]["y_rodeo"]
            c.mover("Traslado · salida", (x, y_rodeo, z_segura))
            c.mover("Traslado · rodeo", (destino[0], y_rodeo, z_segura))
        abortada = not c.mover("Traslado", (*destino, z_segura), vigilar=ruta_laboratorio == "recta")
        if not abortada:
            c.mover("Depósito", (*destino, contacto + HOLGURA_ENTREGA))
            c.d.eq_active[c.acople] = False
            c.esperar("Liberación", 0.17)
            c.mover("Retirada", (*destino, z_segura))
    if not abortada:
        c.mover("Inicio", HOME)
        c.esperar("Pieza asentada", ASIENTO_FINAL_S)
    centro = c.d.xpos[c.pieza].copy()
    deposito_error = float(np.linalg.norm(centro[:2] - destino))
    elevacion = c.max_altura_pieza - BANCO["z_mesa"] - BANCO["pieza_z"] / 2
    en_mesa = abs(centro[2] - (BANCO["z_mesa"] + BANCO["pieza_z"] / 2)) <= 0.002
    resultado = {
        "semilla": semilla,
        "origen_nominal_m": origen,
        "origen_real_m": origen_real,
        "destino_m": destino,
        "masa_kg": masa,
        "acople": agarre,
        "distancia_acople_m": separacion,
        "liberada": not bool(c.d.eq_active[c.acople]),
        "elevacion_pieza_m": elevacion,
        "posicion_final_m": centro.tolist(),
        "error_deposito_m": deposito_error,
        "error_seguimiento_max_m": c.max_error_m,
        "error_cierre_max_m": c.max_cierre_m,
        "inclinacion_max_deg": c.max_inclinacion_deg,
        "par_max_nm": c.max_par_nm,
        "tiempo_s": float(c.d.time),
        "contactos_bastidor": sorted(c.contactos),
        "exito": bool(
            agarre
            and elevacion > 0.05
            and en_mesa
            and deposito_error <= CONTROL["tolerancia_deposito_m"]
            and not c.contactos
            and not c.contactos_obstaculos
        ),
        "traza": c.registro,
    }
    if ruta_laboratorio is not None:
        resultado.update(
            ruta_laboratorio=ruta_laboratorio,
            contactos_obstaculos=sorted(c.contactos_obstaculos),
            primer_contacto_obstaculo_s=c.primer_contacto_obstaculo_s,
            holgura_traslado_m=c.holgura_traslado if math.isfinite(c.holgura_traslado) else None,
        )
    if al_terminar is not None:
        al_terminar(c)
    return resultado
