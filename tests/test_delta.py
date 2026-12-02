"""Regresiones de cinemática, cierre mecánico y acople de piezas."""

import unittest

import numpy as np

from bravo_delta.ciclo import PUESTOS, ejecutar
from bravo_delta.cinematica import CONFIG, HOME, FueraDeAlcance, directa, inversa
from bravo_delta.sensibilidad import comparar


class CinematicaTests(unittest.TestCase):
    """Prueba el alcance y la rama inferior de las ecuaciones."""

    def test_inversa_directa(self) -> None:
        """Reproduce la posición cartesiana en las ocho estaciones y en reposo."""
        np.testing.assert_allclose(directa(inversa(HOME)), HOME, atol=1e-10)
        for estaciones in PUESTOS:
            for x, y in estaciones:
                for z in (0.176, CONFIG["bancada"]["z_segura"]):
                    p = (x, y, z)
                    np.testing.assert_allclose(directa(inversa(p)), p, atol=1e-10)

    def test_fuera_de_alcance(self) -> None:
        """Bloquea un objetivo que las varillas rígidas no pueden cubrir."""
        with self.assertRaises(FueraDeAlcance):
            inversa((0.55, 0.0, 0.13))


class CicloTests(unittest.TestCase):
    """Verifica el ciclo dinámico con el cuerpo objeto libre tras soltarlo."""

    def test_transferencia(self) -> None:
        """La pieza recorre más de 50 mm de elevación y se deposita."""
        r = ejecutar(0)
        self.assertTrue(r["exito"])
        self.assertTrue(r["liberada"])
        self.assertGreater(r["elevacion_pieza_m"], 0.05)
        self.assertLess(r["error_cierre_max_m"], 0.001)
        self.assertEqual(r["contactos_bastidor"], [])

    def test_rechaza_acople_lejano(self) -> None:
        """Un desplazamiento biased impide activar el acople y marcar éxito."""
        r = ejecutar(0, offset_recogida=0.01)
        self.assertFalse(r["acople"])
        self.assertFalse(r["exito"])
        self.assertTrue(r["liberada"])

    def test_deflector_detiene_recta_y_deja_pasar_rodeo(self) -> None:
        """El mismo obstáculo impide la orden directa y valida la alternativa."""
        recta = ejecutar(0, ruta_laboratorio="recta")
        rodeo = ejecutar(0, ruta_laboratorio="rodeo")
        self.assertFalse(recta["exito"])
        self.assertFalse(recta["liberada"])
        self.assertEqual(recta["contactos_obstaculos"], [("Deflector", "volumen_pieza")])
        self.assertAlmostEqual(recta["tiempo_s"], recta["primer_contacto_obstaculo_s"])
        self.assertAlmostEqual(recta["traza"][-1]["t_s"], recta["tiempo_s"])
        self.assertTrue(rodeo["exito"])
        self.assertEqual(rodeo["contactos_obstaculos"], [])
        self.assertEqual(rodeo["contactos_bastidor"], [])
        self.assertGreater(rodeo["holgura_traslado_m"], 0.01)

    def test_sensibilidad_pareada(self) -> None:
        """Las semillas de laboratorio conservan las estaciones y comparten perturbaciones."""
        recta = ejecutar(101, ruta_laboratorio="recta")
        rodeo = ejecutar(101, ruta_laboratorio="rodeo")
        self.assertEqual(recta["masa_kg"], rodeo["masa_kg"])
        self.assertEqual(recta["origen_real_m"], rodeo["origen_real_m"])
        self.assertEqual(recta["destino_m"], ejecutar(0, ruta_laboratorio="recta")["destino_m"])
        self.assertEqual(comparar([101])["pares_aceptados"], 1)
