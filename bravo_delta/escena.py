"""Construye una célula MuJoCo con tres brazos, seis varillas y una ventosa."""

import tomllib
import xml.etree.ElementTree as ET

import numpy as np

from bravo_delta.cinematica import (
    ACIMUT,
    CONFIG,
    GEO,
    HOME,
    MOTORES,
    OFFSET_R,
    RAIZ,
    TANGENTE,
    inversa,
    orientacion_brazo,
)

BANCO = CONFIG["bancada"]
CONTROL = CONFIG["control"]
LABORATORIO = tomllib.loads((RAIZ / "config" / "laboratorio.toml").read_text(encoding="utf-8"))
COLOR_BASTIDOR = (0.18, 0.235, 0.26, 1)
COLOR_BRAZO = (0.07, 0.51, 0.48, 1)
COLOR_VARILLA = (0.14, 0.17, 0.19, 1)
COLOR_PLATAFORMA = (0.67, 0.68, 0.71, 1)
COLOR_PIEZA = (0.90, 0.36, 0.12, 1)
COLOR_BANDEJA = (0.15, 0.38, 0.46, 1)
ORIGEN = (-0.064, -0.034)
DESTINO = (0.076, 0.046)


def texto(valor: object) -> str:
    """Convierte una propiedad escalar o vectorial a un atributo MJCF."""
    if isinstance(valor, (tuple, list, np.ndarray)):
        return " ".join(texto(x) for x in valor)
    if isinstance(valor, (float, np.floating)):
        return f"{valor:.11g}"
    return str(valor)


def nodo(padre: ET.Element, tipo: str, **atributos: object) -> ET.Element:
    """Añade un elemento XML con atributos SI."""
    return ET.SubElement(padre, tipo, {k: texto(v) for k, v in atributos.items()})


def caja(
    padre: ET.Element,
    nombre: str,
    centro: tuple,
    mitad: tuple,
    color: tuple,
    **atributos: object,
) -> ET.Element:
    """Añade una caja local."""
    return nodo(padre, "geom", name=nombre, type="box", pos=centro, size=mitad, rgba=color, **atributos)


def bastidor(mundo: ET.Element, destino: tuple) -> None:
    """Genera la superficie de trabajo, bandejas, perfiles y luminarias."""
    z = BANCO["z_mesa"]
    caja(mundo, "suelo", (0, 0, -0.008), (1.35, 1.2, 0.008), (0.24, 0.26, 0.28, 1))
    caja(mundo, "mesa", (0, 0, z - 0.019), (0.335, 0.315, 0.019), (0.38, 0.41, 0.42, 1))
    for ix, x in enumerate((-0.31, 0.31)):
        for iy, y in enumerate((-0.285, 0.285)):
            caja(mundo, f"perfil_{ix}{iy}", (x, y, 0.27), (0.014, 0.014, 0.27), COLOR_BASTIDOR)
            caja(mundo, f"pie_{ix}{iy}", (x, y, 0.012), (0.033, 0.031, 0.012), (0.08, 0.09, 0.10, 1))
    for i, x in enumerate((-0.31, 0.31)):
        caja(mundo, f"superior_x{i}", (x, 0, 0.526), (0.014, 0.271, 0.014), COLOR_BASTIDOR)
    for i, y in enumerate((-0.285, 0, 0.285)):
        caja(mundo, f"superior_y{i}", (0, y, 0.526), (0.296, 0.014, 0.014), COLOR_BASTIDOR)
    nodo(
        mundo,
        "geom",
        name="placa_fija",
        type="cylinder",
        pos=(0, 0, 0.523),
        size=(0.179, 0.009),
        rgba=(0.59, 0.63, 0.65, 1),
    )
    for i, (x, y, zz) in enumerate(MOTORES):
        caja(
            mundo,
            f"accionamiento_{i}",
            (x, y, zz + 0.041),
            (0.022, 0.034, 0.014),
            (0.15, 0.18, 0.21, 1),
            euler=(0, 0, ACIMUT[i]),
        )
    x, y = destino
    r = BANCO["radio_bandeja"]
    caja(mundo, "marca_deposito", (x, y, z + 0.00015), (r, r, 0.0001), COLOR_BANDEJA, contype=0, conaffinity=0)
    for i, lado in enumerate((-1, 1)):
        caja(mundo, f"guia_deposito_x{i}", (x + lado * r, y, z + 0.004), (0.002, r + 0.002, 0.004), COLOR_BANDEJA)
        caja(mundo, f"guia_deposito_y{i}", (x, y + lado * r, z + 0.004), (r - 0.002, 0.002, 0.004), COLOR_BANDEJA)
    nodo(
        mundo,
        "light",
        name="principal",
        pos=(0.5, -0.45, 0.85),
        dir=(-0.4, 0.45, -0.72),
        diffuse=(0.88, 0.87, 0.82),
        castshadow="true",
    )
    nodo(
        mundo,
        "light",
        name="relleno",
        pos=(-0.7, 0.45, 0.88),
        dir=(0.6, -0.25, -0.75),
        diffuse=(0.42, 0.50, 0.55),
        castshadow="false",
    )
    nodo(mundo, "camera", name="cenital", pos=(0, 0, 0.448), quat=(1, 0, 0, 0), fovy=61)


def herramienta(mundo: ET.Element) -> ET.Element:
    """Define el efector flotante, su ventosa y los seis anclajes."""
    plataforma = nodo(mundo, "body", name="plataforma", pos=HOME)
    nodo(plataforma, "freejoint", name="pose_plataforma")
    nodo(
        plataforma, "geom", name="placa_movil", type="cylinder", size=(0.052, 0.006), mass=0.075, rgba=COLOR_PLATAFORMA
    )
    largo = GEO["longitud_ventosa"]
    nodo(
        plataforma,
        "geom",
        name="cuerpo_ventosa",
        type="cylinder",
        size=(0.008, (largo - 0.012) / 2),
        pos=(0, 0, -(largo - 0.012) / 2),
        mass=0.021,
        rgba=(0.27, 0.29, 0.31, 1),
    )
    nodo(
        plataforma,
        "geom",
        name="labio_ventosa",
        type="cylinder",
        size=(0.011, 0.006),
        pos=(0, 0, -largo + 0.006),
        mass=0.008,
        rgba=(0.10, 0.11, 0.12, 1),
        friction=(0.65, 0.02, 0.001),
    )
    nodo(plataforma, "site", name="labio", pos=(0, 0, -largo), rgba=(0, 0, 0, 0), size=0.003)
    return plataforma


def pieza(mundo: ET.Element, origen: tuple, masa: float) -> None:
    """Añade la pieza libre y su centro de agarre."""
    z = BANCO["z_mesa"] + BANCO["pieza_z"] / 2
    parte = nodo(mundo, "body", name="pieza", pos=(origen[0], origen[1], z))
    nodo(parte, "freejoint", name="pose_pieza")
    caja(
        parte,
        "volumen_pieza",
        (0, 0, 0),
        tuple(BANCO[k] / 2 for k in ("pieza_x", "pieza_y", "pieza_z")),
        COLOR_PIEZA,
        mass=masa,
        friction=(0.62, 0.008, 0.0006),
    )
    nodo(parte, "site", name="centro_succion", pos=(0, 0, BANCO["pieza_z"] / 2), rgba=(0, 0, 0, 0), size=0.002)


def brazos(mundo: ET.Element, plataforma: ET.Element, motor: ET.Element, cierres: ET.Element) -> None:
    """Monta las cadenas cinemáticas mediante rótulas y restricciones punto a punto."""
    qs = inversa(HOME)
    for i, q in enumerate(qs):
        matriz = orientacion_brazo(i, q)
        brazo = nodo(mundo, "body", name=f"brazo_{i}", pos=MOTORES[i], xyaxes=(*matriz[:, 0], *matriz[:, 1]))
        nodo(
            brazo,
            "joint",
            name=f"servo_{i}",
            type="hinge",
            axis=(0, 1, 0),
            damping=0.15,
            armature=0.004,
            ref=q,
            range=np.radians([GEO["angulo_minimo_deg"], GEO["angulo_maximo_deg"]]),
        )
        nodo(
            brazo,
            "geom",
            name=f"perfil_brazo_{i}",
            type="capsule",
            fromto=(0, 0, 0, GEO["brazo"], 0, 0),
            size=0.012,
            mass=0.092,
            rgba=COLOR_BRAZO,
        )
        nodo(
            brazo,
            "geom",
            name=f"horquilla_{i}",
            type="cylinder",
            zaxis=(0, 1, 0),
            pos=(GEO["brazo"], 0, 0),
            size=(0.011, 0.022),
            mass=0.027,
            rgba=COLOR_PLATAFORMA,
        )
        par = CONTROL["limite_par"]
        nodo(
            motor,
            "position",
            name=f"m_{i}",
            joint=f"servo_{i}",
            kp=CONTROL["kp_motor"],
            kv=CONTROL["kd_motor"],
            forcerange=(-par, par),
        )
        for j, signo in enumerate((-1, 1)):
            nombre = f"{i}_{j}"
            offset = signo * GEO["separacion_varillas"] / 2
            inicio = np.array([GEO["brazo"], offset, 0.0])
            p = OFFSET_R[i] + offset * TANGENTE[i]
            vector = matriz.T @ (HOME + p - MOTORES[i]) - inicio
            barra = nodo(brazo, "body", name=f"varilla_{nombre}", pos=inicio, zaxis=vector / np.linalg.norm(vector))
            nodo(barra, "joint", name=f"rotula_{nombre}", type="ball", damping=0.001, armature=0.000001)
            nodo(
                barra,
                "geom",
                name=f"tubo_{nombre}",
                type="capsule",
                fromto=(0, 0, 0, 0, 0, GEO["varilla"]),
                size=0.004,
                mass=0.020,
                rgba=COLOR_VARILLA,
            )
            nodo(barra, "site", name=f"extremo_{nombre}", pos=(0, 0, GEO["varilla"]), rgba=(0, 0, 0, 0), size=0.002)
            nodo(plataforma, "site", name=f"anclaje_{nombre}", pos=p, rgba=(0, 0, 0, 0), size=0.002)
            nodo(
                cierres,
                "connect",
                name=f"lazo_{nombre}",
                site1=f"extremo_{nombre}",
                site2=f"anclaje_{nombre}",
                solref=(0.004, 1),
                solimp=(0.95, 0.99, 0.001),
            )


def construir(
    origen: tuple = ORIGEN, destino: tuple = DESTINO, masa: float = BANCO["masa_pieza"], *, laboratorio: bool = False
) -> str:
    """Compila la geometría, seis lazos y un acople de vacío conmutable."""
    raiz = ET.Element("mujoco", model="Bravo_Delta")
    nodo(raiz, "compiler", angle="radian", autolimits="true")
    nodo(raiz, "option", timestep=CONTROL["paso"], integrator="implicitfast", iterations=80, tolerance=1e-10)
    visual = nodo(raiz, "visual")
    nodo(visual, "global", offwidth=1440, offheight=1080)
    nodo(visual, "map", znear=0.01, zfar=9)
    mundo = nodo(raiz, "worldbody")
    bastidor(mundo, destino)
    if laboratorio:
        for clave, datos in LABORATORIO["obstaculos"].items():
            caja(mundo, clave, datos["centro"], tuple(ancho / 2 for ancho in datos["medida"]), datos["color"])
    plataforma = herramienta(mundo)
    pieza(mundo, origen, masa)
    motor, cierres = nodo(raiz, "actuator"), nodo(raiz, "equality")
    brazos(mundo, plataforma, motor, cierres)
    exclusion = nodo(raiz, "contact")
    for i in range(3):
        for j in range(2):
            nodo(exclusion, "exclude", body1=f"varilla_{i}_{j}", body2="plataforma")
    nodo(
        cierres,
        "weld",
        name="vacio",
        site1="labio",
        site2="centro_succion",
        active="false",
        solref=(0.008, 1),
        torquescale=0.012,
    )
    return ET.tostring(raiz, encoding="unicode")
