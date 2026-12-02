"""Rango de Solo/Dúo: fotos de liga, división y LP en registro/rango.csv.

`guardar` pide tu entrada de RANKED_SOLO_5x5 a league-v4 (GET /lol/league/v4/entries/by-puuid/{puuid}, en el host
de la plataforma, la1) y agrega una fila. Nunca reescribe las filas anteriores. Si no puede guardar (sin
clasificación, sin red, clave caducada, respuesta inesperada), no escribe nada y dice por qué en una línea, sin la
clave ni la URL (que lleva tu PUUID).
"""
import csv
import http.client
import io
import json
import os
import re
import shutil
import urllib.error
from datetime import datetime
from pathlib import Path

from . import config

COLA = "RANKED_SOLO_5x5"
COLUMNAS = ["fecha", "liga", "division", "lp", "victorias", "derrotas", "match_id"]
LIGAS = ["IRON", "BRONZE", "SILVER", "GOLD", "PLATINUM", "EMERALD", "DIAMOND", "MASTER", "GRANDMASTER", "CHALLENGER"]
NOMBRES = dict(zip(LIGAS, ["Hierro", "Bronce", "Plata", "Oro", "Platino", "Esmeralda", "Diamante", "Maestro",
                           "Gran Maestro", "Retador"]))
APICE = ("MASTER", "GRANDMASTER", "CHALLENGER")        # sin divisiones: comparten la base de Maestro, más sus LP
DIVISIONES = ["IV", "III", "II", "I"]
FORMATO_FECHA = "%Y-%m-%d %H:%M"


class SinFoto(Exception):
    """No se guardó la foto; el mensaje es la razón, en una línea y sin la clave."""


class RangoInvalido(ValueError):
    """rango.csv no tiene la forma esperada; no se escribe nada."""


def puntos(liga: str, division: str, lp: int) -> int:
    """Escala continua: 400 por liga y 100 por división, más los LP. Platino I con 50 LP = 1950 y Esmeralda IV con
    0 LP = 2000: subir de división no parece una caída de LP. Maestro, Gran Maestro y Retador: base de Maestro + LP."""
    if liga in APICE:
        return LIGAS.index("MASTER") * 400 + lp
    return LIGAS.index(liga) * 400 + DIVISIONES.index(division) * 100 + lp


def nombre(foto: dict) -> str:
    liga = NOMBRES[foto["liga"]]
    return f"{liga} {foto['lp']} LP" if foto["liga"] in APICE else f"{liga} {foto['division']}, {foto['lp']} LP"


# ---------- respuesta de la API ----------

def _entero(valor) -> bool:
    return isinstance(valor, int) and not isinstance(valor, bool) and valor >= 0


def entrada_solo_duo(respuesta) -> dict | None:
    """La entrada de Solo/Dúo de la respuesta de league-v4, o None si no tienes clasificación (lista vacía o sin
    esa cola). SinFoto si la respuesta no tiene la forma esperada."""
    if not isinstance(respuesta, list) or not all(isinstance(e, dict) for e in respuesta):
        raise SinFoto("respuesta inesperada de Riot: no es una lista de entradas")
    solo = [e for e in respuesta if e.get("queueType") == COLA]
    if not solo:
        return None
    e = solo[0]
    if e.get("tier") not in LIGAS:
        raise SinFoto(f"respuesta inesperada de Riot: liga desconocida ({str(e.get('tier'))[:20]!r})")
    if e["tier"] not in APICE and e.get("rank") not in DIVISIONES:
        raise SinFoto(f"respuesta inesperada de Riot: división desconocida ({str(e.get('rank'))[:20]!r})")
    for campo in ("leaguePoints", "wins", "losses"):
        if not _entero(e.get(campo)):
            raise SinFoto(f"respuesta inesperada de Riot: {campo} no es un número")
    return {"liga": e["tier"], "division": "" if e["tier"] in APICE else e["rank"], "lp": e["leaguePoints"],
            "victorias": e["wins"], "derrotas": e["losses"]}


_CLAVE = re.compile(r"RGAPI-[0-9A-Za-z-]+")


def _limpio(texto: str) -> str:
    return _CLAVE.sub("RGAPI-***", " ".join(texto.split()))


def _llamar(fn, que: str, si_404=None):
    """Llama a la API y traduce cada error a SinFoto con una línea que no lleva la URL ni la clave."""
    try:
        return fn()
    except FileNotFoundError:                    # riot._get: 404 (su mensaje lleva la URL, con tu PUUID)
        if si_404 is not None:
            return si_404
        raise SinFoto(f"Riot no encontró {que} (404)") from None
    except urllib.error.HTTPError as e:
        raise SinFoto(f"la API de Riot respondió con error {e.code} al pedir {que}") from None
    except json.JSONDecodeError:
        raise SinFoto(f"respuesta inesperada de Riot al pedir {que}: no es JSON") from None
    except ValueError as e:                      # riot.py: clave rechazada (401/403) o falta la clave
        raise SinFoto(_limpio(str(e))) from None
    except (OSError, http.client.HTTPException):                  # sin red, tiempo agotado, conexión cortada
        raise SinFoto(f"sin conexión con la API de Riot al pedir {que}") from None
    except (KeyError, TypeError):
        raise SinFoto(f"respuesta inesperada de Riot al pedir {que}") from None


# ---------- rango.csv ----------

def leer_fotos(ruta: Path | None = None) -> list[dict]:
    """Fotos guardadas, en orden. RangoInvalido si el archivo no tiene la forma esperada."""
    ruta = ruta or config.RANGO_CSV
    if not ruta.exists():
        return []
    with ruta.open(encoding="utf-8-sig", newline="") as f:
        lector = csv.DictReader(f)
        filas = [(lector.line_num, fila) for fila in lector]
        encabezado = lector.fieldnames
    if encabezado != COLUMNAS:
        raise RangoInvalido(f"{ruta.name}: el encabezado no es {','.join(COLUMNAS)}; no se escribió nada.")
    fotos = []
    for linea, fila in filas:
        try:
            datetime.strptime(fila["fecha"], FORMATO_FECHA)
            if None in fila or fila["liga"] not in LIGAS:
                raise ValueError
            if fila["liga"] not in APICE and fila["division"] not in DIVISIONES:
                raise ValueError
            numeros = {c: int(fila[c]) for c in ("lp", "victorias", "derrotas")}
        except (ValueError, TypeError):
            raise RangoInvalido(f"{ruta.name}: la línea {linea} está dañada; no se escribió nada.") from None
        fotos.append({**{c: fila[c] for c in COLUMNAS}, **numeros})
    return fotos


def _linea(foto: dict) -> str:
    buf = io.StringIO()
    csv.writer(buf).writerow([foto[c] for c in COLUMNAS])     # termina en \r\n, como partidas.csv
    return buf.getvalue()


def agregar_foto(foto: dict, ruta: Path | None = None) -> None:
    """Agrega una fila sin reescribir las anteriores: el temporal es el archivo actual byte por byte más la fila
    nueva; se comprueba que empieza igual y se relee igual, se guarda <nombre>.bak y solo entonces os.replace."""
    ruta = ruta or config.RANGO_CSV
    previas = leer_fotos(ruta)
    antes = ruta.read_bytes() if ruta.exists() else b""
    if antes and not antes.endswith(b"\n"):
        antes += b"\r\n"
    nuevo = (antes or _linea(dict(zip(COLUMNAS, COLUMNAS))).encode("utf-8")) + _linea(foto).encode("utf-8")
    ruta.parent.mkdir(parents=True, exist_ok=True)
    temporal = ruta.with_name(ruta.name + ".tmp")
    try:
        with temporal.open("wb") as f:
            f.write(nuevo)
            f.flush()
            os.fsync(f.fileno())
        esperado = previas + [{**{c: str(foto[c]) for c in COLUMNAS},
                               **{c: int(foto[c]) for c in ("lp", "victorias", "derrotas")}}]
        if not temporal.read_bytes().startswith(antes) or leer_fotos(temporal) != esperado:
            raise RangoInvalido(f"{ruta.name}: lo escrito no se relee igual; no se cambió.")
        if ruta.exists():
            shutil.copy2(ruta, ruta.with_name(ruta.name + ".bak"))
        os.replace(temporal, ruta)
    finally:
        temporal.unlink(missing_ok=True)


# ---------- rango ver ----------

def _puntos(foto: dict) -> int:
    return puntos(foto["liga"], foto["division"], foto["lp"])


def _momento(foto: dict) -> datetime:
    return datetime.strptime(foto["fecha"], FORMATO_FECHA)


def kindred_entre(filas: list[dict], hora):
    """Función (a, b) -> cuántas partidas de Kindred del registro (victorias y derrotas, sin remakes; las excluidas
    también cuentan porque se jugaron) empezaron después del match_id de la foto a y hasta el de la foto b, según la
    hora de inicio de la caché (hora(match_id), en ms). None si no se puede saber: una foto apunta a una partida
    sin caché, o una partida de esos días no tiene caché."""
    jugadas = [f for f in filas if f.get("resultado") in ("victoria", "derrota")]

    def contar(a: dict, b: dict):
        desde = hora(a["match_id"]) if a["match_id"] else float("-inf")
        hasta = hora(b["match_id"]) if b["match_id"] else float("-inf")
        if desde is None or hasta is None:
            return None
        dias = (a["fecha"][:10], b["fecha"][:10])
        n = 0
        for f in jugadas:
            h = hora(f["match_id"])
            if h is None:
                if dias[0] <= f.get("fecha", "") <= dias[1]:
                    return None
                continue
            n += desde < h <= hasta
        return n
    return contar


def tramo(a: dict, b: dict, kindred) -> dict:
    """Cambio entre dos fotos seguidas. Las partidas salen del cambio en victorias y derrotas de la temporada; el LP
    por partida solo se da si coinciden con las de Kindred del registro, y es aproximado con más de una partida."""
    dv, dd = b["victorias"] - a["victorias"], b["derrotas"] - a["derrotas"]
    if dv < 0 or dd < 0:
        return {"temporada": True}
    n, cambio = dv + dd, _puntos(b) - _puntos(a)
    t = {"temporada": False, "puntos": cambio, "partidas": n, "victorias": dv, "derrotas": dd,
         "kindred": None, "lp_partida": None, "aproximado": n > 1, "nota": ""}
    if n == 0:
        t["nota"] = "sin partidas entre las dos fotos"
        return t
    k = kindred(a, b)
    t["kindred"] = k
    if k is None:
        t["nota"] = "no se pudo comparar con el registro (falta la caché de alguna partida); sin LP por partida"
    elif k < n:
        t["nota"] = (f"la API cuenta {n - k} partida{'s' if n - k > 1 else ''} más que las de Kindred del registro "
                     "entre esas fotos; sin LP por partida")
    elif k > n:
        t["nota"] = f"el registro tiene {k - n} partida{'s' if k - n > 1 else ''} de Kindred más que la API; sin LP por partida"
    else:
        t["lp_partida"] = cambio / n
    return t


def _lunes(foto: dict):
    d = _momento(foto).date()
    return d.toordinal() - d.weekday()


def semanas(fotos: list[dict]) -> list[dict]:
    """De lunes a domingo, de la semana de la primera foto a la de la última. Cada semana con fotos compara su última
    foto con la última de la semana anterior que tenga fotos; una semana sin fotos no calcula nada."""
    if not fotos:
        return []
    por_semana: dict[int, list[int]] = {}
    for i, f in enumerate(fotos):
        por_semana.setdefault(_lunes(f), []).append(i)
    salida, i = [], None                       # i: índice de la última foto de la semana anterior con fotos
    for lunes in range(min(por_semana), max(por_semana) + 1, 7):
        s = {"lunes": datetime.fromordinal(lunes).date()}
        if lunes not in por_semana:
            salida.append({**s, "estado": "sin fotos"})
            continue
        j = por_semana[lunes][-1]
        ultima = fotos[j]
        if i is None:
            salida.append({**s, "estado": "primera", "foto": ultima})
        else:
            previa = fotos[i]
            reinicio = any(tramo(x, y, lambda *_: None)["temporada"] for x, y in zip(fotos[i:j], fotos[i + 1:j + 1]))
            if reinicio:
                salida.append({**s, "estado": "temporada", "foto": ultima})
            else:
                salida.append({**s, "estado": "cambio", "desde": previa, "foto": ultima,
                               "puntos": _puntos(ultima) - _puntos(previa),
                               "partidas": (ultima["victorias"] + ultima["derrotas"])
                                           - (previa["victorias"] + previa["derrotas"]),
                               "contra": datetime.fromordinal(_lunes(previa)).date(),
                               "seguida": _lunes(previa) == lunes - 7})
        i = j
    return salida


def _corta(foto: dict) -> str:
    return _momento(foto).strftime("%d/%m %H:%M")


def texto(fotos: list[dict], kindred) -> list[str]:
    """Las fotos, el cambio entre cada par seguido y el cambio por semana. Solo la tendencia: sin conclusiones."""
    if not fotos:
        return ["Todavía no hay fotos de rango: corre `rango guardar` (la rutina lo hace después de cada partida)."]
    lineas = [f"Fotos de rango de Solo/Dúo ({len(fotos)}). Puntos: 400 por liga, 100 por división, más los LP.", ""]
    for f in fotos:
        lineas.append(f"  {f['fecha']}  {nombre(f):<24} {_puntos(f):>5} puntos   {f['victorias']} V, {f['derrotas']} D")
    if len(fotos) > 1:
        lineas += ["", "Entre fotos:"]
        for a, b in zip(fotos, fotos[1:]):
            t = tramo(a, b, kindred)
            inicio = f"  {_corta(a)} -> {_corta(b)}: "
            if t["temporada"]:
                lineas.append(inicio + "nueva temporada, no comparable")
                continue
            partes = [f"{t['puntos']:+d} puntos ({nombre(a)} -> {nombre(b)})"]
            if t["partidas"]:
                partes.append(f"{t['partidas']} partida{'s' if t['partidas'] > 1 else ''} "
                              f"({t['victorias']} V, {t['derrotas']} D)")
            if t["lp_partida"] is not None:
                partes.append(f"{t['lp_partida']:+.1f} LP por partida" + (" (aproximado)" if t["aproximado"] else ""))
            if t["nota"]:
                partes.append(t["nota"])
            lineas.append(inicio + "; ".join(partes))
    lineas += ["", "Por semana (lunes a domingo; última foto de la semana contra la última de la semana anterior):"]
    for s in semanas(fotos):
        inicio = f"  semana del {s['lunes']:%d/%m/%Y}: "
        if s["estado"] == "sin fotos":
            lineas.append(inicio + "sin fotos")
        elif s["estado"] == "primera":
            lineas.append(inicio + f"primera semana con fotos ({nombre(s['foto'])})")
        elif s["estado"] == "temporada":
            lineas.append(inicio + "nueva temporada, no comparable")
        else:
            contra = "" if s["seguida"] else f"; contra la última foto de la semana del {s['contra']:%d/%m/%Y}"
            lineas.append(inicio + f"{s['puntos']:+d} puntos ({nombre(s['desde'])} -> {nombre(s['foto'])}), "
                                   f"{s['partidas']} partida{'' if s['partidas'] == 1 else 's'}{contra}")
    return lineas


# ---------- rango guardar ----------

def guardar(riot_id: str, get, puuid_de, match_id_reciente, ruta: Path | None = None, ahora=None) -> str:
    """Pide tu entrada de Solo/Dúo y agrega la foto. Devuelve una línea con lo guardado; SinFoto si no guardó.

    get(url) y puuid_de(riot_id) son las llamadas a la API (riot._get y riot.puuid); match_id_reciente() da el
    match_id más reciente del registro ("" si está vacío)."""
    pu = _llamar(lambda: puuid_de(riot_id), "tu Riot ID")
    url = f"https://{config.RIOT_PLATAFORMA}.api.riotgames.com/lol/league/v4/entries/by-puuid/{pu}"
    entrada = entrada_solo_duo(_llamar(lambda: get(url), "tu rango", si_404=[]))
    if entrada is None:
        raise SinFoto("no tienes clasificación de Solo/Dúo en esta temporada; no se guardó nada")
    try:
        mid = match_id_reciente()
    except ValueError as e:
        raise SinFoto(f"no se pudo leer el registro de partidas: {_limpio(str(e))}") from None
    foto = {"fecha": (ahora or datetime.now)().strftime(FORMATO_FECHA), **entrada, "match_id": mid}
    try:
        agregar_foto(foto, ruta)
    except (RangoInvalido, OSError) as e:
        raise SinFoto(_limpio(str(e))) from None
    return (f"Foto guardada: {nombre(foto)} ({foto['victorias']} V, {foto['derrotas']} D en la temporada; "
            f"{puntos(foto['liga'], foto['division'], foto['lp'])} puntos).")
