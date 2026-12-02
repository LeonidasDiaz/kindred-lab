"""rango: sin red. Las respuestas de Riot, la clave y el PUUID son inventados."""
import contextlib
import io
import json
import os
import tempfile
import unittest
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from unittest import mock

from kindred_lab import __main__ as cli
from kindred_lab import config, rango

CLAVE = "RGAPI-prueba-inventada-no-es-real-0000"     # no tiene la forma de una clave real: publicar.ps1 la bloquearía
PUUID = "puuid-inventado-de-prueba-XYZ"


def entrada(tier="PLATINUM", rank="I", lp=45, wins=30, losses=28, cola="RANKED_SOLO_5x5"):
    return {"queueType": cola, "tier": tier, "rank": rank, "leaguePoints": lp, "wins": wins, "losses": losses,
            "puuid": PUUID, "hotStreak": False, "veteran": False, "freshBlood": False, "inactive": False}


class Base(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.ruta = Path(d.name) / "rango.csv"

    def guardar(self, respuesta=None, error=None, mid="LA1_1234567890", hora=datetime(2026, 12, 1, 21, 5)):
        def get(url):
            self.url = url
            if error:
                raise error
            return respuesta
        return rango.guardar("Alguien#LAN", get, lambda _r: PUUID, lambda: mid, self.ruta, lambda: hora)


class TestEntrada(unittest.TestCase):
    def test_toma_solo_duo_entre_varias_colas(self):
        r = rango.entrada_solo_duo([entrada(cola="RANKED_FLEX_SR", tier="GOLD"), entrada()])
        self.assertEqual(r, {"liga": "PLATINUM", "division": "I", "lp": 45, "victorias": 30, "derrotas": 28})

    def test_sin_clasificacion(self):
        self.assertIsNone(rango.entrada_solo_duo([]))
        self.assertIsNone(rango.entrada_solo_duo([entrada(cola="RANKED_FLEX_SR")]))

    def test_respuestas_inesperadas(self):
        malas = [{"status": {"status_code": 400}}, "texto", [1, 2], [entrada(tier="MADERA")], [entrada(rank="V")],
                 [entrada(lp="45")], [entrada(wins=None)], [entrada(losses=True)], [entrada(lp=-3)]]
        for mala in malas:
            with self.assertRaises(rango.SinFoto, msg=repr(mala)[:60]):
                rango.entrada_solo_duo(mala)

    def test_apice_sin_division(self):
        r = rango.entrada_solo_duo([entrada(tier="MASTER", rank="I", lp=120)])
        self.assertEqual((r["liga"], r["division"], r["lp"]), ("MASTER", "", 120))


class TestPuntos(unittest.TestCase):
    def test_subir_de_division_no_parece_caida(self):
        self.assertEqual(rango.puntos("PLATINUM", "I", 95), 1995)
        self.assertEqual(rango.puntos("EMERALD", "IV", 0), 2000)
        self.assertLess(rango.puntos("PLATINUM", "II", 99), rango.puntos("PLATINUM", "I", 0))

    def test_bajar_de_division(self):
        self.assertEqual(rango.puntos("PLATINUM", "I", 0) - rango.puntos("PLATINUM", "II", 80), 20)

    def test_maestro_y_superiores_comparten_base(self):
        self.assertEqual(rango.puntos("DIAMOND", "I", 100), rango.puntos("MASTER", "", 0))
        self.assertEqual(rango.puntos("CHALLENGER", "", 900), rango.puntos("MASTER", "", 900))


class TestGuardar(Base):
    def test_con_clasificacion_agrega_una_fila(self):
        msg = self.guardar([entrada()])
        self.assertIn("Platino I, 45 LP", msg)
        self.assertIn("la1.api.riotgames.com/lol/league/v4/entries/by-puuid/", self.url)
        self.assertEqual(rango.leer_fotos(self.ruta), [
            {"fecha": "2026-12-01 21:05", "liga": "PLATINUM", "division": "I", "lp": 45, "victorias": 30,
             "derrotas": 28, "match_id": "LA1_1234567890"}])

    def test_solo_agrega_sin_reescribir_las_anteriores(self):
        self.guardar([entrada()])
        antes = self.ruta.read_bytes()
        self.guardar([entrada(tier="EMERALD", rank="IV", lp=10, wins=31)], hora=datetime(2026, 12, 2, 20, 0))
        self.assertTrue(self.ruta.read_bytes().startswith(antes))
        self.assertEqual([f["liga"] for f in rango.leer_fotos(self.ruta)], ["PLATINUM", "EMERALD"])
        self.assertEqual(Path(str(self.ruta) + ".bak").read_bytes(), antes)
        self.assertFalse(Path(str(self.ruta) + ".tmp").exists())

    def test_registro_vacio_deja_match_id_vacio(self):
        self.guardar([entrada()], mid="")
        self.assertEqual(rango.leer_fotos(self.ruta)[0]["match_id"], "")

    def test_no_escribe_nada_si_no_puede(self):
        casos = {
            "clasificación": dict(respuesta=[]),
            "404": dict(error=FileNotFoundError(f"No encontrado en Riot: https://x/{PUUID}")),
            "red": dict(error=urllib.error.URLError("getaddrinfo failed")),
            "500": dict(error=urllib.error.HTTPError("https://x", 500, "Server Error", {}, None)),
            "clave": dict(error=ValueError("Riot rechazó la clave (401/403): probablemente caducó; genera otra.")),
            "JSON": dict(error=json.JSONDecodeError("x", "<html>", 0)),
            "inesperada": dict(respuesta={"status": {"status_code": 400}}),
        }
        for que, kw in casos.items():
            with self.assertRaises(rango.SinFoto) as c:
                self.guardar(**kw)
            self.assertFalse(self.ruta.exists(), que)
            self.assertNotIn(PUUID, str(c.exception), que)
            self.assertNotIn("\n", str(c.exception), que)

    def test_sin_clasificacion_lo_dice(self):
        with self.assertRaises(rango.SinFoto) as c:
            self.guardar([entrada(cola="RANKED_FLEX_SR")])
        self.assertIn("no tienes clasificación", str(c.exception))
        with self.assertRaises(rango.SinFoto) as c:
            self.guardar(error=FileNotFoundError("No encontrado en Riot: https://x"))
        self.assertIn("no tienes clasificación", str(c.exception))

    def test_archivo_danado_no_se_toca(self):
        self.ruta.write_text("fecha;liga\n2026;oro\n", encoding="utf-8")
        with self.assertRaises(rango.SinFoto):
            self.guardar([entrada()])
        self.assertEqual(self.ruta.read_text(encoding="utf-8"), "fecha;liga\n2026;oro\n")

    def test_clave_que_aparece_en_un_error_se_oculta(self):
        with self.assertRaises(rango.SinFoto) as c:
            self.guardar(error=ValueError(f"algo raro con {CLAVE}"))
        self.assertNotIn(CLAVE, str(c.exception))


def foto(fecha, liga, division, lp, v, d, mid=""):
    return {"fecha": fecha, "liga": liga, "division": division, "lp": lp, "victorias": v, "derrotas": d,
            "match_id": mid}


def registro(*partidas):
    """partidas: (match_id, resultado, hora en ms o None, fecha). Devuelve (filas, hora)."""
    horas = {m: h for m, _, h, _ in partidas}
    return [{"match_id": m, "resultado": r, "fecha": f} for m, r, _, f in partidas], horas.get


class TestTramo(unittest.TestCase):
    def setUp(self):
        self.filas, self.hora = registro(("LA1_1", "victoria", 100, "2026-12-01"), ("LA1_2", "victoria", 200, "2026-12-01"),
                                         ("LA1_3", "remake", 250, "2026-12-01"), ("LA1_4", "derrota", 300, "2026-12-02"),
                                         ("LA1_5", "victoria", 400, "2026-12-02"))
        self.k = rango.kindred_entre(self.filas, self.hora)

    def test_una_partida_subiendo_de_division(self):
        a = foto("2026-12-01 20:00", "PLATINUM", "I", 80, 30, 28, "LA1_1")
        b = foto("2026-12-01 21:00", "EMERALD", "IV", 3, 31, 28, "LA1_2")
        t = rango.tramo(a, b, self.k)
        self.assertEqual((t["puntos"], t["partidas"], t["kindred"], t["lp_partida"], t["aproximado"]),
                         (23, 1, 1, 23.0, False))

    def test_bajar_de_division(self):
        a = foto("2026-12-01 20:00", "EMERALD", "IV", 10, 31, 28, "LA1_2")
        b = foto("2026-12-02 20:00", "PLATINUM", "I", 85, 31, 29, "LA1_4")
        t = rango.tramo(a, b, self.k)
        self.assertEqual((t["puntos"], t["lp_partida"]), (-25, -25.0))         # el remake no cuenta

    def test_varias_partidas_es_aproximado(self):
        a = foto("2026-12-01 20:00", "PLATINUM", "I", 10, 30, 28, "LA1_1")
        b = foto("2026-12-02 22:00", "PLATINUM", "I", 50, 32, 29, "LA1_5")
        t = rango.tramo(a, b, self.k)
        self.assertEqual((t["partidas"], t["kindred"], t["aproximado"]), (3, 3, True))
        self.assertAlmostEqual(t["lp_partida"], 40 / 3)
        linea = [x for x in rango.texto([a, b], self.k) if "->" in x and "puntos (" in x][0]
        self.assertIn("+13.3 LP por partida (aproximado)", linea)

    def test_otros_campeones_sin_lp_por_partida(self):
        a = foto("2026-12-01 20:00", "PLATINUM", "I", 10, 30, 28, "LA1_1")
        b = foto("2026-12-01 23:00", "PLATINUM", "I", 30, 33, 29, "LA1_2")       # 4 en la API, 1 de Kindred
        t = rango.tramo(a, b, self.k)
        self.assertIsNone(t["lp_partida"])
        self.assertIn("la API cuenta 3 partidas más que las de Kindred del registro entre esas fotos", t["nota"])

    def test_nueva_temporada(self):
        a = foto("2026-12-01 20:00", "EMERALD", "II", 10, 120, 100, "LA1_1")
        b = foto("2027-01-10 20:00", "GOLD", "I", 0, 2, 3, "LA1_5")
        self.assertTrue(rango.tramo(a, b, self.k)["temporada"])
        self.assertIn("nueva temporada, no comparable", "\n".join(rango.texto([a, b], self.k)))

    def test_sin_cache_no_da_lp_por_partida(self):
        filas, hora = registro(("LA1_1", "victoria", 100, "2026-12-01"), ("LA1_2", "victoria", None, "2026-12-01"))
        a = foto("2026-12-01 20:00", "PLATINUM", "I", 10, 30, 28, "LA1_1")
        b = foto("2026-12-01 21:00", "PLATINUM", "I", 30, 31, 28, "LA1_1")
        t = rango.tramo(a, b, rango.kindred_entre(filas, hora))
        self.assertIsNone(t["lp_partida"])

    def test_sin_partidas(self):
        a = foto("2026-12-01 20:00", "PLATINUM", "I", 10, 30, 28, "LA1_1")
        t = rango.tramo(a, dict(a, fecha="2026-12-02 20:00"), self.k)
        self.assertEqual((t["partidas"], t["lp_partida"]), (0, None))


class TestSemanas(unittest.TestCase):
    def test_lunes_a_domingo_y_semana_sin_fotos(self):
        fotos = [foto("2026-11-30 20:00", "PLATINUM", "I", 10, 30, 28),     # lunes
                 foto("2026-12-06 23:59", "PLATINUM", "I", 60, 33, 29),     # domingo: misma semana
                 foto("2026-12-07 00:01", "PLATINUM", "I", 40, 33, 30),     # lunes siguiente
                 foto("2026-12-22 20:00", "EMERALD", "IV", 20, 36, 31)]     # después de una semana sin fotos
        s = rango.semanas(fotos)
        self.assertEqual([x["estado"] for x in s], ["primera", "cambio", "sin fotos", "cambio"])
        self.assertEqual(s[0]["foto"]["lp"], 60)                            # la última foto de la semana
        self.assertEqual((s[1]["puntos"], s[1]["partidas"], s[1]["seguida"]), (-20, 1, True))
        self.assertEqual((s[3]["puntos"], s[3]["partidas"], s[3]["seguida"]), (80, 4, False))
        texto = "\n".join(rango.texto(fotos, lambda *_: None))
        self.assertIn("semana del 14/12/2026: sin fotos", texto)
        self.assertIn("contra la última foto de la semana del 07/12/2026", texto)

    def test_salida_redirigida_en_windows(self):
        """`rango ver > archivo.txt` en Windows escribe en cp1252: con dos fotos o más no debe fallar."""
        with tempfile.TemporaryDirectory() as d:
            ruta = Path(d) / "rango.csv"
            ruta.write_text("fecha,liga,division,lp,victorias,derrotas,match_id\r\n"
                            "2026-11-30 20:00,PLATINUM,I,80,30,28,\r\n"
                            "2026-12-08 20:00,EMERALD,IV,10,31,28,\r\n", encoding="utf-8")
            crudo = io.BytesIO()
            salida = io.TextIOWrapper(crudo, encoding="cp1252", errors="strict")
            with mock.patch.object(config, "RANGO_CSV", ruta), \
                    mock.patch.object(config, "REGISTRO_CSV", Path(d) / "partidas.csv"), \
                    contextlib.redirect_stdout(salida):
                codigo = cli.main(["rango", "ver"])
            salida.flush()
        texto = crudo.getvalue().decode("cp1252")
        self.assertEqual(codigo, 0, texto)
        self.assertIn("Platino I, 80 LP -> Esmeralda IV, 10 LP", texto)
        self.assertIn("Por semana", texto)

    def test_temporada_dentro_de_la_semana(self):
        fotos = [foto("2026-12-28 20:00", "EMERALD", "II", 10, 120, 100),     # lunes
                 foto("2027-01-08 20:00", "GOLD", "I", 0, 2, 3)]             # viernes de la semana siguiente
        self.assertEqual([x["estado"] for x in rango.semanas(fotos)], ["primera", "temporada"])

    def test_sin_fotos(self):
        self.assertEqual(rango.semanas([]), [])
        self.assertIn("Todavía no hay fotos", rango.texto([], None)[0])


class RedFalsa:
    """urlopen falso: account-v1 da el PUUID; league-v4 da `liga` o lanza `error`."""

    def __init__(self, liga=None, error=None):
        self.liga, self.error, self.urls = liga, error, []

    def __call__(self, req, timeout=None):
        url = req.full_url
        self.urls.append(url)
        if "/riot/account/v1/" in url:
            return io.BytesIO(json.dumps({"puuid": PUUID}).encode())
        if self.error:
            raise self.error
        return io.BytesIO(json.dumps(self.liga).encode())


class TestComandoSinFugas(Base):
    """El comando completo, con el riot._get real y la red simulada: la clave y el PUUID no salen nunca."""

    def correr(self, red, clave=CLAVE):
        d = self.ruta.parent
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, {"RIOT_API_KEY": clave}), \
                mock.patch.object(urllib.request, "urlopen", red), \
                mock.patch.object(config, "RANGO_CSV", self.ruta), \
                mock.patch.object(config, "REGISTRO_CSV", d / "partidas.csv"), \
                mock.patch.object(config, "SECRETOS", d / "no_existe.json"), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            codigo = cli.main(["rango", "guardar", "--riot-id", "Alguien#LAN"])
        return codigo, out.getvalue() + err.getvalue()

    def test_ninguna_salida_lleva_la_clave_ni_el_puuid(self):
        casos = [RedFalsa(liga=[entrada()]), RedFalsa(liga=[]), RedFalsa(liga={"raro": 1}),
                 RedFalsa(error=urllib.error.HTTPError("u", 401, "Unauthorized", {}, None)),
                 RedFalsa(error=urllib.error.HTTPError("u", 403, "Forbidden", {}, None)),
                 RedFalsa(error=urllib.error.HTTPError("u", 404, "Not Found", {}, None)),
                 RedFalsa(error=urllib.error.HTTPError("u", 503, "Unavailable", {}, None)),
                 RedFalsa(error=urllib.error.URLError("sin red"))]
        for red in casos:
            self.ruta.unlink(missing_ok=True)
            codigo, salida = self.correr(red)
            self.assertNotIn(CLAVE, salida)
            self.assertNotIn(PUUID, salida)
            self.assertNotIn("api.riotgames.com", salida)
            self.assertEqual(len(salida.strip().splitlines()), 1, salida)
            self.assertEqual(codigo == 0, self.ruta.exists(), salida)
        self.assertTrue(any("la1.api.riotgames.com" in u for u in casos[0].urls))

    def test_con_clasificacion_guarda(self):
        codigo, salida = self.correr(RedFalsa(liga=[entrada()]))
        self.assertEqual(codigo, 0)
        self.assertIn("Foto guardada: Platino I, 45 LP", salida)

    def test_clave_con_espacios_o_saltos_adentro_no_sale(self):
        for clave in ("RGAPI-prueba-inventada\nCOLA-SECRETA-123", "RGAPI-prueba-inventada\r\nCOLA-SECRETA-123",
                      "RGAPI-prueba inventada COLA-SECRETA-123", "RGAPI-prueba-inventada\tCOLA-SECRETA-123",
                      "RGAPI-prueba-inventada\x07COLA-SECRETA-123"):
            red = RedFalsa(liga=[entrada()])
            codigo, salida = self.correr(red, clave)
            self.assertEqual(codigo, 1, repr(clave))
            self.assertNotIn("COLA-SECRETA", salida)
            self.assertNotIn("prueba-inventada", salida)
            self.assertIn("cópiala de nuevo", salida)
            self.assertEqual(red.urls, [])                      # ni siquiera intenta conectarse
            self.assertFalse(self.ruta.exists())

    def test_clave_con_espacios_en_las_orillas_funciona(self):
        codigo, salida = self.correr(RedFalsa(liga=[entrada()]), f"  {CLAVE}\r\n")
        self.assertEqual(codigo, 0, salida)

    def test_clave_caducada(self):
        codigo, salida = self.correr(RedFalsa(error=urllib.error.HTTPError("u", 401, "Unauthorized", {}, None)))
        self.assertEqual(codigo, 1)
        self.assertIn("caducó", salida)
        self.assertFalse(self.ruta.exists())


if __name__ == "__main__":
    unittest.main()
