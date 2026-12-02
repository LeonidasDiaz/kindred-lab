"""Línea de comandos.

  python -m kindred_lab runas actualizar [--version 16.20.1] [--idioma es_MX] [--archivo runesReforged.json]
  python -m kindred_lab runas comparar 16.19.1 16.20.1
  python -m kindred_lab runas buscar "ultima batalla"
  python -m kindred_lab runas arbol Precision
  python -m kindred_lab runas versiones
  python -m kindred_lab reglas validar
  python -m kindred_lab partidas importar --riot-id "Nombre#TAG" [--cantidad 100]
  python -m kindred_lab partidas calibrar <match_id> --riot-id "Nombre#TAG" PressTheAttack=3545 ...
  python -m kindred_lab partidas recalcular [--simular]   (sin red: columnas automáticas desde la caché)
  python -m kindred_lab partidas resumen
  python -m kindred_lab objetos actualizar [--version 16.22.1]
  python -m kindred_lab objetos verificar 6333
  python -m kindred_lab objetos migrar              (una sola vez: de referencia/ a la capa manual)
  python -m kindred_lab objetos defensivo [--ultima | --partida LA1_...]   (extra: auditoría de tus defensivos)
  python -m kindred_lab temprano [--minuto 10]      (extra: primeros minutos, no afecta las runas)
  python -m kindred_lab objetivos [--minuto 20]     (extra: dragones, Barón, torres... por partida)
  python -m kindred_lab jungla [--ultima]           (extra: visión, muertes caras y dónde mueres)
  python -m kindred_lab momentos                    (extra: en qué tramo de 5 min se tuerce la partida)
  python -m kindred_lab respaldo comprobar --repo dueño/nombre   (usa git y gh: ¿el remoto es privado?)
  python -m kindred_lab rango guardar               (una foto de tu liga, división y LP en registro/rango.csv)
  python -m kindred_lab rango ver                   (fotos y su cambio entre fotos y por semana; sin red)
"""
import argparse
import json
import os
import sys
from pathlib import Path

from . import cdragon, config, partidas, riot, runas


def _imprimir_runa(r: dict, arboles: dict) -> None:
    arbol = arboles.get(r["arbol"], {}).get("nombre", r["arbol"])
    fila = "piedra angular" if r["fila"] == 0 else f"fila {r['fila']}"
    print(f"{r['nombre']}  [{arbol}, {fila}, id {r['id']}]")
    print(f"  {r['larga'] or r['corta']}\n")


def cmd_actualizar(a) -> int:
    res = runas.actualizar(version=a.version, idioma=a.idioma,
                           archivo_local=Path(a.archivo) if a.archivo else None)
    print(f"Parche {res['version']}: guardado en {res['ruta']}")
    c = res["comparacion"]
    if c is None:
        print("Primer parche guardado: no hay nada con qué comparar todavía.")
    elif not runas.hay_cambios(c):
        print(f"Sin cambios respecto a {c['desde']}.")
    else:
        print(f"Cambios respecto a {c['desde']}: {len(c['nuevas'])} nuevas, "
              f"{len(c['quitadas'])} quitadas, {len(c['cambiadas'])} cambiadas.")
        print(f"Reporte: {res['reporte']}")
    return 0


def cmd_comparar(a) -> int:
    viejo, nuevo = runas.cargar(a.desde), runas.cargar(a.hasta)
    print(runas.reporte_markdown(runas.comparar(viejo, nuevo), nuevo["arboles"]))
    return 0


def cmd_buscar(a) -> int:
    datos = runas.cargar(a.version)
    encontradas = runas.buscar(datos, a.texto)
    if not encontradas:
        print(f"Nada coincide con '{a.texto}'.")
        return 1
    for r in encontradas:
        _imprimir_runa(r, datos["arboles"])
    return 0


def cmd_arbol(a) -> int:
    datos = runas.cargar(a.version)
    for fila in runas.arbol_por_filas(datos, a.arbol):
        n = fila[0]["fila"]
        print(f"--- {'Piedras angulares' if n == 0 else f'Fila {n}'} ---")
        for r in fila:
            _imprimir_runa(r, datos["arboles"])
    return 0


def cmd_versiones(_a) -> int:
    vs = runas.versiones_procesadas()
    print("\n".join(vs) if vs else "Todavía no has guardado ningún parche.")
    return 0


def cmd_validar_reglas(a) -> int:
    from . import campeones, objetos, reglas
    datos = runas.cargar(a.version)
    problemas = reglas.validar(reglas.cargar(), datos)
    problemas += reglas.validar_objetos(reglas.cargar_objetos(), objetos.cargar(), campeones.cargar())
    if not problemas:
        print(f"Reglas válidas para el parche {datos['version']}.")
        return 0
    print("\n".join(problemas))
    return 1


def _riot_id(a) -> str:
    rid = a.riot_id or os.environ.get("RIOT_ID") or riot.secretos().get("riot_id", "")
    if not rid or rid.startswith("TuNombre"):
        raise ValueError("Falta tu Riot ID: ponlo en secretos.json (riot_id), en la variable RIOT_ID "
                         "o con --riot-id \"Nombre#TAG\".")
    return rid


def cmd_importar(a) -> int:
    datos_runas = runas.cargar()
    valores = partidas.cargar_valores()
    try:
        estad = cdragon.estadisticas(cdragon.descargar())
    except OSError as e:
        estad = {}
        print(f"Aviso: no se pudo bajar perks.json de Community Dragon ({e}); solo se usan valores calibrados.")
    conocidos = {f["match_id"] for f in partidas.leer_registro()}   # también valida el registro antes de bajar nada
    pu = riot.puuid(_riot_id(a), a.region)
    ids, motivo = riot.ids_nuevas(pu, conocidos, a.cantidad, a.cola, a.region, completo=a.completo)
    if a.completo:
        hasta = "todo el historial que da la API" if motivo == "fin" else f"las {a.cantidad} más recientes"
        print(f"Modo completo: revisé {hasta} de la cola, sin detenerme en las ya registradas.")
    elif conocidos and motivo != "conocida":
        hasta = (f"las {a.cantidad} más recientes de la cola" if motivo == "limite"
                 else "todo el historial que da la API")
        print(f"AVISO: revisé {hasta} y ninguna estaba en el registro. Puede haber partidas más viejas sin importar; "
              f"prueba con --cantidad {a.cantidad * 2}.")
    filas, otras = [], 0
    for mid in ids:
        p = riot.partida(mid, region=a.region)
        mia = partidas._participante(p, pu)
        if a.campeon and mia["championName"] != a.campeon:
            otras += 1
            continue
        filas.append(partidas.fila_desde_partida(p, pu, datos_runas, valores,
                                                 riot.timeline(mid, region=a.region), estad))
    nuevas = partidas.agregar(filas)
    registro = partidas.leer_registro()
    completadas = partidas.completar_hechizos(registro, pu, lambda mid: riot.partida(mid, region=a.region))
    if completadas:
        partidas.escribir_registro(registro)
        print(f"Hechizos de invocador completados en {completadas} partidas anteriores.")
    print(f"{len(ids)} partidas de la cola sin registrar: {len(filas)} de {a.campeon or 'cualquier campeón'}, "
          f"{otras} de otros campeones omitidas, {nuevas} nuevas añadidas a {config.REGISTRO_CSV.name}.")
    return 0


def cmd_calibrar(a) -> int:
    esperados = {}
    for par in a.valores:
        clave, _, num = par.partition("=")
        esperados[clave] = float(num)
    pu = riot.puuid(_riot_id(a), a.region)
    p = riot.partida(a.match_id, region=a.region)
    hallado = partidas.calibrar(p, pu, runas.cargar(), esperados)
    for clave in esperados:
        print(f"{clave}: " + (f"{hallado[clave]['var']} / {hallado[clave]['div']}" if clave in hallado else "sin coincidencia"))
    if hallado:
        val = partidas.cargar_valores()
        val["runas"].update(hallado)
        partidas.guardar_valores(val)
        print(f"Guardado en {config.VALORES_RUNAS}")
    return 0 if hallado else 1


def cmd_anotar(a) -> int:
    registro = partidas.leer_registro()
    excluir = True if a.excluir else (False if a.incluir else None)
    antes = {f["match_id"]: f["notas"] for f in registro}
    f = partidas.anotar(registro, a.match_id, a.alcance, a.nota, excluir, reemplazar=a.reemplazar)
    partidas.escribir_registro(registro)
    print(f"{f['match_id']} ({f['fecha']}, {f['resultado']}, {f['kda']})")
    if a.reemplazar and antes[f["match_id"]] != f["notas"]:
        print(f"  notas anteriores (reemplazadas; quedan en el .bak): {antes[f['match_id']] or '(vacío)'}")
    print(f"  alcance_temprano: {f['alcance_temprano'] or '(vacío)'}")
    print(f"  notas: {f['notas'] or '(vacío)'}")
    print(f"  excluir: {f['excluir'] or 'no'}")
    return 0


def cmd_recalcular(a) -> int:
    """Regenera las columnas automáticas desde la caché (sin red): tras calibrar o cambiar cómo se calcula algo."""
    from collections import Counter
    from . import temprano
    perks = config.CDRAGON_RAW / "perks_es_mx.json"
    if not perks.exists():
        print(f"Falta {perks.name} en la caché ({perks.parent}). 'partidas importar' lo baja la primera vez; "
              "sin él, los valores de runa quedarían vacíos. No se cambió nada.", file=sys.stderr)
        return 1
    datos_runas, valores = runas.cargar(), partidas.cargar_valores()
    estad = cdragon.estadisticas(cdragon.descargar())          # lee la caché: ya comprobamos que existe
    rid = _riot_id(a)
    registro = partidas.leer_registro()

    def desde_cache(match_id):
        cache = temprano.cargar_cache(match_id)
        if not cache:
            return None
        partida_, timeline_ = cache
        try:
            yo = temprano.buscar_yo(partida_, riot_id=rid)
        except KeyError:
            return None
        return partidas.fila_desde_partida(partida_, yo["puuid"], datos_runas, valores, timeline_, estad)

    r = partidas.recalcular(registro, desde_cache)
    cambiadas = {mid for mid, *_ in r["cambios"]}
    print(f"{len(registro)} partidas: {len(registro) - len(r['sin_cache'])} recalculadas desde la caché, "
          f"{len(cambiadas)} con algún cambio.")
    for columna, n in Counter(c for _, c, _, _ in r["cambios"]).most_common():
        print(f"  {columna}: {n}")
    if r["sin_cache"]:
        print(f"Sin caché o sin ti en la partida (no se tocan): {', '.join(r['sin_cache'])}")
    if a.simular:
        for mid, c, antes, despues in r["cambios"][:a.ejemplos]:
            print(f"  {mid} {c}: {antes[:60]!r} -> {despues[:60]!r}")
        print("No se escribió nada (--simular).")
    elif r["cambios"]:
        partidas.escribir_registro(registro)
        print(f"Guardado en {config.REGISTRO_CSV.name} (la versión anterior queda en {config.REGISTRO_CSV.name}.bak).")
    print("alcance_temprano, notas, excluir y las columnas que agregaste a mano no se tocan.")
    return 0


def cmd_resumen(a) -> int:
    registro = partidas.leer_registro(Path(a.registro) if a.registro else None)
    cortas = sum(1 for f in registro if partidas.es_corta(f, a.duracion_minima))
    excluidas = sum(1 for f in registro if partidas.es_excluida(f) and not partidas.es_corta(f, a.duracion_minima))
    filas = partidas.resumen(registro, a.minimo, a.duracion_minima)
    if cortas:
        print(f"Se ignoran {cortas} partidas de menos de {a.duracion_minima:g} min.")
    if excluidas:
        print(f"Se ignoran {excluidas} partidas marcadas con 'excluir'.")
    if cortas or excluidas:
        print()
    if not filas:
        print("No hay partidas con resultado en el registro.")
        return 1
    print(f"{'campo':<16}{'runa':<22}{'partidas':>9}{'victorias':>10}{'valor medio':>13}{'por minuto':>12}")
    for f in filas:
        vm = "" if f["valor_medio"] is None else f["valor_medio"]
        pm = "" if f["por_minuto"] is None else f["por_minuto"]
        print(f"{f['campo']:<16}{f['runa']:<22}{f['partidas']:>9}{f['victorias']:>10}{vm!s:>13}{pm!s:>12}")
    print("\nCon pocas partidas, esto es anécdota: no cambies una regla por 3 partidas.")
    return 0


def cmd_temprano(a) -> int:
    from . import temprano
    rid = _riot_id(a)
    pu = None
    filas = []
    for f in partidas.leer_registro():
        if not f["match_id"] or f["resultado"] not in ("victoria", "derrota"):
            continue
        if partidas.es_excluida(f) and not a.todas:
            continue
        cache = temprano.cargar_cache(f["match_id"])
        if not cache:
            continue
        partida_, timeline_ = cache
        try:
            yo = temprano.buscar_yo(partida_, riot_id=rid, puuid=pu)
        except KeyError:
            pu = pu or riot.puuid(rid, a.region)        # respaldo: una llamada a la API
            yo = temprano.buscar_yo(partida_, puuid=pu)
        r = temprano.analizar(partida_, timeline_, yo, a.minuto)
        r["fecha"] = f["fecha"]
        filas.append(r)
    if not filas:
        print("No hay partidas importadas con timeline en data/raw/riot/.")
        return 1

    filas.sort(key=lambda r: (r["fecha"], r["match_id"]))
    m = a.minuto
    print(f"{'fecha':<11}{'resultado':<10}{'jungla rival':<14}{'muertes eq.':>12}{'con su jg':>10}"
          f"{'mías':>6}{'bajas eq.':>10}{'participé':>10}{f'oro min {m}':>12}"
          f"{'daño a camp.':>13}")
    for r in filas:
        oro = "" if r["dif_oro"] is None else f"{r['dif_oro']:+d}"
        dano = "" if r["dano_campeones"] is None else r["dano_campeones"]
        print(f"{r['fecha']:<11}{r['resultado']:<10}{r['jungla_enemigo']:<14}{r['muertes_equipo']:>12}"
              f"{r['con_jungla_enemigo']:>10}{r['mias']:>6}{r['bajas_equipo']:>10}"
              f"{r['mis_participaciones']:>10}{oro:>12}{dano!s:>13}")

    t = temprano.totales(filas)
    print(f"\nAntes del minuto {m}, en {t['partidas']} partidas:")
    print(f"- Tu equipo muere {t['muertes_equipo_media']} veces por partida; tú, {t['mias_media']}.")
    print(f"- El jungla enemigo participó en el {t['pct_con_jungla']}% de esas muertes "
          f"(el resto: peleas de carril sin él).")
    print(f"- Participaste en el {t['pct_participacion']}% de las bajas de tu equipo.")
    if t["dif_oro_media"] is not None:
        print(f"- Oro de equipo en el minuto {m}: {t['dif_oro_media']:+d} de media. "
              f"Atrás en {t['atras']} partidas (ganaste {t['victorias_atras']}), "
              f"adelante o igual en {t['adelante']} (ganaste {t['victorias_adelante']}).")
    print(f"\nVictorias contra derrotas (antes del minuto {m}):")
    print(f"{'':<12}{'partidas':>9}{'participé':>11}{'daño a camp.':>14}")
    for res, v in t["por_resultado"].items():
        part = "" if v["participacion"] is None else f"{v['participacion']}%"
        dano = "" if v["dano"] is None else round(v["dano"])
        print(f"{res:<12}{v['partidas']:>9}{part:>11}{dano!s:>14}")
    print("\nDaño alto con pocas bajas = emboscaste y no salió; daño bajo con pocas bajas = no fuiste.")
    return 0


def _partidas_en_cache(a, solo_ultima: bool = False, match_id: str | None = None):
    """(fila del registro, partida, timeline, yo) de cada partida válida con caché.
    Con solo_ultima o match_id, solo esa partida, aunque esté marcada con 'excluir'."""
    from . import temprano
    rid = _riot_id(a)
    pu = None
    filas = [f for f in partidas.leer_registro() if f["match_id"] and f["resultado"] in ("victoria", "derrota")]
    if solo_ultima:
        filas = [partidas.mas_reciente(filas)] if filas else []      # la que empezó más tarde, no el id mayor
    if match_id:
        filas = [f for f in filas if f["match_id"] == match_id]
    for f in filas:
        if partidas.es_excluida(f) and not (a.todas or solo_ultima or match_id):
            continue
        cache = temprano.cargar_cache(f["match_id"])
        if not cache:
            continue
        partida_, timeline_ = cache
        try:
            yo = temprano.buscar_yo(partida_, riot_id=rid, puuid=pu)
        except KeyError:
            pu = pu or riot.puuid(rid, a.region)
            yo = temprano.buscar_yo(partida_, puuid=pu)
        yield f, partida_, timeline_, yo


def cmd_objetivos(a) -> int:
    from . import objetivos
    filas = []
    for f, partida_, timeline_, yo in _partidas_en_cache(a):
        r = objetivos.contar(partida_, timeline_, yo, a.minuto)
        r["fecha"], r["duracion"] = f["fecha"], f["duracion_min"]
        filas.append(r)
    if not filas:
        print("No hay partidas importadas con timeline en data/raw/riot/.")
        return 1
    filas.sort(key=lambda r: (r["fecha"], r["match_id"]))
    hasta = f"hasta el minuto {a.minuto}" if a.minuto else "en toda la partida"
    print(f"Objetivos {hasta} (tu equipo-enemigo):\n")
    print(f"{'fecha':<11}{'resultado':<10}{'min':>5}{'dragones':>10}{'larvas':>8}{'heraldo':>9}"
          f"{'barón':>7}{'torres':>8}{'placas':>8}{'1er barón':>12}")

    def par(x):
        return f"{x[0]}-{x[1]}"

    for r in filas:
        pb = f"{r['primer_baron'][0][:3]} {r['primer_baron'][1]}'" if r["primer_baron"] else "-"
        print(f"{r['fecha']:<11}{r['resultado']:<10}{r['duracion']:>5}{par(r['dragones']):>10}"
              f"{par(r['larvas']):>8}{par(r['heraldo']):>9}{par(r['baron']):>7}{par(r['torres']):>8}"
              f"{par(r['placas']):>8}{pb:>12}")

    t = objetivos.totales(filas)
    print(f"\nDiferencia media (tu equipo menos el enemigo):")
    print(f"{'':<12}{'partidas':>9}{'dragones':>10}{'larvas':>8}{'heraldo':>9}{'barón':>7}{'torres':>8}{'placas':>8}")
    for res in ("victoria", "derrota"):
        v = t[res]
        print(f"{res:<12}{v['partidas']:>9}" + "".join(
            f"{'' if v[c] is None else f'{v[c]:+}':>{w}}"
            for c, w in (("dragones", 10), ("larvas", 8), ("heraldo", 9), ("baron", 7), ("torres", 8), ("placas", 8))))
    for obj, nombre in (("primer_dragon", "Primer dragón"), ("primer_baron", "Primer Barón")):
        n_nos, g_nos = t[obj]["nosotros"]
        n_ell, g_ell = t[obj]["ellos"]
        print(f"{nombre}: tu equipo en {n_nos} partidas (ganaste {g_nos}); el enemigo en {n_ell} (ganaste {g_ell}).")
    return 0


def _jungla_ultima(a) -> int:
    from . import jungla
    ultima = next(_partidas_en_cache(a, solo_ultima=True), None)
    if ultima is None:
        print("La partida más reciente del registro no tiene timeline en data/raw/riot/.")
        return 1
    f, partida_, timeline_, yo = ultima
    print(f"Última partida: {f['match_id']} ({f['fecha']}, {f['resultado']}, {f['kda']}, {f['duracion_min']} min)")
    lista = jungla.muertes(partida_, timeline_, yo)
    if not lista:
        print("No moriste en esta partida.")
        return 0
    nombres = {"DRAGON": "dragón", "BARON_NASHOR": "Barón"}
    print(f"{'minuto':>7}  {'zona':<16}{'te mató':<20}cara")
    for m in lista:
        cara = f"sí ({nombres.get(m['cara'], m['cara'])} enemigo)" if m["cara"] else ""
        print(f"{m['minuto']:>7}  {m['zona']:<16}{m['asesino']:<20}{cara}")
    print("\n'cara' = en los 90 s previos a un dragón o Barón que tomó el enemigo. "
          f"'{jungla.SIN_CAMPEON}' = torre, súbditos o monstruo.")
    return 0


def cmd_jungla(a) -> int:
    from . import jungla
    if a.ultima:
        return _jungla_ultima(a)
    filas = []
    for f, partida_, timeline_, yo in _partidas_en_cache(a):
        try:
            dur = float(f["duracion_min"])
        except ValueError:
            dur = None
        r = jungla.analizar(partida_, timeline_, yo, dur)
        r["fecha"] = f["fecha"]
        filas.append(r)
    if not filas:
        print("No hay partidas importadas con timeline en data/raw/riot/.")
        return 1
    filas.sort(key=lambda r: (r["fecha"], r["match_id"]))

    def v(x):
        return "" if x is None else x

    print(f"{'fecha':<11}{'resultado':<10}{'visión/min':>11}{'balizas':>8}{'destruidos':>11}"
          f"{'cent. antes obj.':>17}{'muertes':>8}{'caras':>6}  dónde moriste")
    for r in filas:
        donde = ", ".join(f"{z} {n}" for z, n in r["donde"].items() if n)
        cent = f"{r['centinelas_antes']}/{r['objetivos']} obj."
        print(f"{r['fecha']:<11}{r['resultado']:<10}{v(r['vision_min'])!s:>11}{v(r['balizas'])!s:>8}"
              f"{v(r['destruidos'])!s:>11}{cent:>17}{r['muertes']:>8}{r['muertes_caras']:>6}  {donde}")

    t = jungla.totales(filas)
    print("\nVictorias contra derrotas (promedio por partida):")
    print(f"{'':<12}{'partidas':>9}{'visión/min':>11}{'balizas':>8}{'destruidos':>11}"
          f"{'cent./objetivo':>15}{'muertes':>8}{'caras':>7}")
    for res in ("victoria", "derrota"):
        x = t[res]
        print(f"{res:<12}{x['partidas']:>9}{v(x['vision_min'])!s:>11}{v(x['balizas'])!s:>8}{v(x['destruidos'])!s:>11}"
              f"{v(x['centinelas_por_objetivo'])!s:>15}{v(x['muertes'])!s:>8}{v(x['muertes_caras'])!s:>7}")
    print("\nDónde moriste (total):")
    for res in ("victoria", "derrota"):
        d = t[res]["donde"]
        tot = sum(d.values()) or 1
        print(f"  {res}: " + ", ".join(f"{z} {n} ({round(100 * n / tot)}%)" for z, n in d.items()))
    print("\n'cent. antes obj.' = centinelas tuyos en los 90 s previos a cada dragón o Barón (de cualquier equipo).")
    print("'caras' = tus muertes en los 90 s previos a un dragón o Barón que tomó el enemigo.")
    return 0


def cmd_momentos(a) -> int:
    from . import momentos
    filas = [momentos.analizar(p_, t_, yo) for _, p_, t_, yo in _partidas_en_cache(a)]
    if not filas:
        print("No hay partidas importadas con timeline en data/raw/riot/.")
        return 1
    t = momentos.totales(filas)

    def v(x):
        return "-" if x is None else x

    print("Por tramo de 5 minutos, promedio por partida (victorias | derrotas):\n")
    print(f"{'tramo':<8}{'partidas':>12}{'tus muertes':>15}{'en tu jungla':>16}{'participas':>15}"
          f"{'oro ganado en el tramo':>26}{'oro al final':>18}")
    for ini, fin in momentos.TRAMOS:
        x = t[f"{ini}-{fin}"]
        g, d = x["victoria"], x["derrota"]
        if not g["partidas"] and not d["partidas"]:
            continue
        def par(campo):
            a_, b_ = g[campo], d[campo]
            if campo in ("cambio_oro", "oro_fin"):
                a_, b_ = (None if x is None else round(x) for x in (a_, b_))
            return f"{v(a_)!s:>6} | {v(b_)!s:<6}"
        print(f"{f'{ini}-{fin}':<8}{g['partidas']:>5} | {d['partidas']:<4}{par('muertes'):>15}{par('en_mi_jungla'):>16}"
              f"{par('participaciones'):>15}{par('cambio_oro'):>26}{par('oro_fin'):>18}")
    print("\nTramo en el que cada derrota quedó atrás en oro para ya no recuperarse:")
    print("  " + ", ".join(f"{k}: {n}" for k, n in t["volteo_derrotas"].items() if n)
          + f"; nunca atrás hasta el minuto 35: {t['derrotas_sin_volteo']}")
    print("\n'oro ganado en el tramo' = cuánto creció (o bajó) la diferencia de oro de tu equipo en esos 5 minutos.")
    print("'participas' = bajas de tu equipo en las que mataste o asististe.")
    return 0


def cmd_objetos_migrar(a) -> int:
    from . import ddragon, objetos
    if config.OBJETOS_MECANICAS.exists():
        print(f"Ya existe {config.OBJETOS_MECANICAS.name}: es la capa manual y no se sobrescribe.", file=sys.stderr)
        return 1
    manual = json.loads(config.OBJETOS_REFERENCIA.read_text(encoding="utf-8"))
    version = config.OBJETOS_VERSION_REFERENCIA
    dd = ddragon.descargar(version, config.IDIOMA, objetos.ARCHIVO_DDRAGON)["data"]
    capa, informe = objetos.migrar(manual, dd, version)
    objetos.guardar_capa(capa)
    config.OBJETOS_INFORME.write_text(objetos.informe_markdown(informe), encoding="utf-8")
    print(f"{informe['total']} objetos migrados a {config.OBJETOS_MECANICAS.name} "
          f"({informe['con_mecanicas']} con mecánicas).")
    print(f"{len(informe['discrepancias'])} no coinciden con Data Dragon {version}: "
          f"lista en {config.OBJETOS_INFORME.name}.")
    return 0


def cmd_objetos_actualizar(a) -> int:
    from . import campeones, objetos
    res = objetos.actualizar(version=a.version, idioma=a.idioma)
    objs = list(res["datos"]["objetos"].values())
    disponibles = sum(1 for o in objs if o["metadata"]["disponible"])
    print(f"Parche {res['version']}: {len(objs)} objetos en {res['ruta']}")
    print(f"  {disponibles} comprables en la Grieta; {len(objs) - disponibles} con disponible: false.")
    try:
        print(f"Tipos de campeón en {campeones.actualizar(res['version'], a.idioma)}")
    except OSError as e:
        print(f"Aviso: no se pudieron bajar los campeones ({e}); se conservan los últimos guardados.")
    c = res["comparacion"]
    if c is None:
        print("Primer parche guardado: no hay nada con qué comparar todavía.")
    else:
        print(f"Cambios respecto a {c['desde']}: {len(c['stats'])} de estadísticas, {len(c['precio'])} de precio, "
              f"{len(c['nuevos'])} objetos nuevos, {len(c['quitados'])} quitados.")
        print(f"Reporte: {res['reporte']}")
    if res["avisos"]:
        print(f"\nAVISO: cambió la descripción oficial de {len(res['avisos'])} objetos con mecánicas:")
        for x in res["avisos"]:
            print(f"  {x['id']} {x['nombre']} (verificada en {x['parche_verificado']})")
        print("Revísalos y después: python -m kindred_lab objetos verificar <id>")
    if res["error_juego"]:
        print(f"\nAviso: no se pudieron bajar los archivos del juego ({res['error_juego']}); "
              "esta vez no se comparan sus valores.")
    if res["avisos_valores"]:
        print(f"\nAVISO: cambiaron valores del juego de {len(res['avisos_valores'])} objetos con mecánicas:")
        for x in res["avisos_valores"]:
            igual = " [descripción oficial igual]" if x["descripcion_igual"] else ""
            primeros = dict(list(x["cambios"].items())[:4])
            resto = f" y {len(x['cambios']) - 4} más" if len(x["cambios"]) > 4 else ""
            print(f"  {x['id']} {x['nombre']} (verificada en {x['parche_verificado']}){igual}: "
                  f"{objetos.detalle_cambios(primeros)}{resto}")
        print("Revísalos y después: python -m kindred_lab objetos verificar <id>")
    atrasadas = sum(1 for o in objs if o["mecanicas"] and not o["revisar"] and not o["valores_cambiados"]
                    and o["parche_verificado"] != res["version"])
    if atrasadas:
        print(f"\n{atrasadas} mecánicas más siguen verificadas en un parche anterior. Sin aviso no significa vigentes: "
              "la lógica de cada pasiva no está en los archivos del juego.")
    return 0


def cmd_objetos_base_valores(a) -> int:
    from . import objetos
    n = objetos.fijar_base_valores(a.version)
    print(f"{n} objetos con mecánicas verificadas en {a.version} tienen ahora sus valores del juego como base.")
    return 0


def cmd_objetos_verificar(a) -> int:
    from . import objetos
    r = objetos.verificar(a.id, a.version)
    print(f"{r['nombre']}: mecánicas verificadas en el parche {r['version']}.")
    return 0


def cmd_objetos_defensivo(a) -> int:
    from . import campeones, defensivo, objetos, reglas
    objs = objetos.cargar()["objetos"]
    situaciones = reglas.cargar_objetos()["situaciones"]
    camps = campeones.cargar()

    def analizar(partida_, timeline_, yo):
        return defensivo.analizar(partida_, timeline_, yo, objs, situaciones, camps)

    todas = [analizar(p_, t_, yo) for _, p_, t_, yo in _partidas_en_cache(a)]
    tabla = defensivo.tabla_base(todas)
    if a.ultima or a.partida:
        una = next(_partidas_en_cache(a, solo_ultima=a.ultima, match_id=a.partida), None)
        if una is None:
            print("Esa partida no está en el registro con timeline en data/raw/riot/.")
            return 1
        f, partida_, timeline_, yo = una
        print(f"Partida {f['match_id']} ({f['fecha']}, {f['resultado']}, {f['kda']}, {f['duracion_min']} min)\n")
        print("\n".join(defensivo.texto_partida(analizar(partida_, timeline_, yo), tabla)))
        return 0
    if not todas:
        print("No hay partidas importadas con timeline en data/raw/riot/.")
        return 1
    print("\n".join(defensivo.texto_resumen(defensivo.resumen(todas, tabla))))
    return 0


def _match_id_reciente() -> str:
    filas = partidas.leer_registro()
    return partidas.mas_reciente(filas)["match_id"] if filas else ""


def cmd_rango_guardar(a) -> int:
    """Una foto de tu rango de Solo/Dúo en registro/rango.csv. Si no la guarda, dice por qué en una línea."""
    from . import rango
    try:
        rid = _riot_id(a)
        print(rango.guardar(rid, riot._get, lambda r: riot.puuid(r, a.region), _match_id_reciente))
        return 0
    except (rango.SinFoto, ValueError) as e:
        print(f"No se guardó la foto de rango: {e}")
        return 1


def cmd_rango_ver(_a) -> int:
    """Fotos guardadas, cambio entre fotos y por semana, en la escala continua. Sin red."""
    from . import rango
    fotos = rango.leer_fotos()
    print("\n".join(rango.texto(fotos, rango.kindred_entre(partidas.leer_registro(), partidas.hora_inicio))))
    return 0 if fotos else 1


def cmd_respaldo_comprobar(a) -> int:
    """Código 0 solo si se puede hacer push: el remoto sube solo a --repo y GitHub dice que es PRIVATE."""
    from . import respaldo
    ok, razon = respaldo.comprobar(a.remoto, a.repo)
    print(razon)
    return 0 if ok else 1


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="kindred_lab")
    sub = p.add_subparsers(dest="grupo", required=True)
    r = sub.add_parser("runas", help="Datos de runas").add_subparsers(dest="cmd", required=True)

    s = r.add_parser("actualizar", help="Descarga el parche y lo compara con el anterior")
    s.add_argument("--version", help="Por defecto, la última publicada")
    s.add_argument("--idioma", default=config.IDIOMA)
    s.add_argument("--archivo", help="runesReforged.json local (sin red)")
    s.set_defaults(fn=cmd_actualizar)

    s = r.add_parser("comparar", help="Reporte de cambios entre dos parches guardados")
    s.add_argument("desde"); s.add_argument("hasta")
    s.set_defaults(fn=cmd_comparar)

    s = r.add_parser("buscar", help="Busca runas por nombre (sin importar acentos)")
    s.add_argument("texto"); s.add_argument("--version", default="latest")
    s.set_defaults(fn=cmd_buscar)

    s = r.add_parser("arbol", help="Muestra un árbol completo por filas")
    s.add_argument("arbol", help="Precision, Domination, Resolve, Sorcery, Inspiration (o su nombre en español)")
    s.add_argument("--version", default="latest")
    s.set_defaults(fn=cmd_arbol)

    s = r.add_parser("versiones", help="Parches que ya tienes guardados")
    s.set_defaults(fn=cmd_versiones)

    g = sub.add_parser("reglas", help="Reglas de runas de Kindred").add_subparsers(dest="cmd", required=True)
    s = g.add_parser("validar", help="Comprueba que las runas de las reglas existan en el parche")
    s.add_argument("--version", default="latest")
    s.set_defaults(fn=cmd_validar_reglas)

    g = sub.add_parser("partidas", help="Importar y resumir tus partidas").add_subparsers(dest="cmd", required=True)
    s = g.add_parser("importar", help="Baja tus últimas partidas de la API de Riot y las añade al registro")
    s.add_argument("--riot-id", help="Nombre#TAG (o variable RIOT_ID)")
    s.add_argument("--cantidad", type=int, default=100,
                   help="Máximo de partidas de la cola a revisar; se detiene antes, en la primera ya registrada")
    s.add_argument("--completo", action="store_true",
                   help="Revisa las --cantidad más recientes sin detenerse en las registradas: rellena huecos")
    s.add_argument("--cola", type=int, default=config.COLA_SOLO_DUO)
    s.add_argument("--campeon", default=config.CAMPEON, help="Solo este campeón ('' para todos)")
    s.add_argument("--region", default=config.RIOT_REGION)
    s.set_defaults(fn=cmd_importar)

    s = g.add_parser("calibrar", help="Aprende qué campo de la API es cada valor de runa, con una captura")
    s.add_argument("match_id"); s.add_argument("valores", nargs="+", help="Clave=número visto en pantalla")
    s.add_argument("--riot-id"); s.add_argument("--region", default=config.RIOT_REGION)
    s.set_defaults(fn=cmd_calibrar)

    s = g.add_parser("anotar", help="Llena alcance_temprano y notas sin abrir el CSV")
    s.add_argument("match_id", help="LA1_... o 'ultima' para la que empezó más tarde (hora de inicio de la caché)")
    s.add_argument("--alcance", choices=["si", "no"], help="Lo que decidiste en la selección: ¿alguien me puede alcanzar sin fallar "
                        "en los primeros 5 minutos? (no lo que pasó)")
    s.add_argument("--nota", help="Texto que se añade a notas")
    s.add_argument("--reemplazar", action="store_true",
                   help="Con --nota, reemplaza las notas en vez de agregar (--nota \"\" las deja vacías)")
    x = s.add_mutually_exclusive_group()
    x.add_argument("--excluir", action="store_true", help="El resumen ignora esta partida")
    x.add_argument("--incluir", action="store_true", help="Quita la marca de excluir")
    s.set_defaults(fn=cmd_anotar)

    s = g.add_parser("recalcular", help="Regenera las columnas automáticas desde la caché sin tocar tus anotaciones")
    s.add_argument("--simular", action="store_true", help="Muestra qué cambiaría, sin escribir")
    s.add_argument("--ejemplos", type=int, default=15, help="Con --simular, cuántos cambios mostrar")
    s.add_argument("--riot-id")
    s.set_defaults(fn=cmd_recalcular)

    s = g.add_parser("resumen", help="Partidas, victorias y valor medio por runa")
    s.add_argument("--minimo", type=int, default=1)
    s.add_argument("--duracion-minima", type=float, default=20,
                   help="Ignora partidas más cortas (rendiciones tempranas). 0 = no ignorar ninguna")
    s.add_argument("--registro", help="Otro CSV en vez de registro/partidas.csv "
                                      "(p. ej. ejemplos/partidas_ejemplo.csv, sin clave de Riot)")
    s.set_defaults(fn=cmd_resumen)

    o = sub.add_parser("objetos", help="Objetos: Data Dragon más la capa manual de mecánicas") \
        .add_subparsers(dest="cmd", required=True)
    s = o.add_parser("migrar", help="Crea la capa manual desde referencia/ (una sola vez)")
    s.set_defaults(fn=cmd_objetos_migrar)

    s = o.add_parser("actualizar", help="Genera los objetos del parche y avisa de las mecánicas por revisar")
    s.add_argument("--version", help="Por defecto, la última publicada")
    s.add_argument("--idioma", default=config.IDIOMA)
    s.set_defaults(fn=cmd_objetos_actualizar)

    s = o.add_parser("base-valores", help="Una sola vez: valores del juego del parche como base de lo ya verificado")
    s.add_argument("--version", default=config.OBJETOS_VERSION_REFERENCIA)
    s.set_defaults(fn=cmd_objetos_base_valores)

    s = o.add_parser("verificar", help="Marca las mecánicas de un objeto como revisadas en el parche")
    s.add_argument("id", help="Id del objeto, p. ej. 6333")
    s.add_argument("--version", default="latest")
    s.set_defaults(fn=cmd_objetos_verificar)

    s = o.add_parser("defensivo", help="Extra: auditoría de tus defensivos (qué te mató, qué compraste, cuándo y qué cambió)")
    x = s.add_mutually_exclusive_group()
    x.add_argument("--ultima", action="store_true", help="Solo la última partida, muerte por muerte")
    x.add_argument("--partida", help="Solo esta partida (LA1_...)")
    s.add_argument("--todas", action="store_true", help="Incluye las partidas marcadas con 'excluir'")
    s.add_argument("--riot-id"); s.add_argument("--region", default=config.RIOT_REGION)
    s.set_defaults(fn=cmd_objetos_defensivo)

    r = sub.add_parser("rango", help="Tu rango de Solo/Dúo: fotos de liga, división y LP (registro/rango.csv)") \
        .add_subparsers(dest="cmd", required=True)
    s = r.add_parser("guardar", help="Pide tu rango a la API de Riot y agrega una foto a registro/rango.csv")
    s.add_argument("--riot-id"); s.add_argument("--region", default=config.RIOT_REGION)
    s.set_defaults(fn=cmd_rango_guardar)
    s = r.add_parser("ver", help="Fotos guardadas y su cambio entre fotos y por semana (sin red)")
    s.set_defaults(fn=cmd_rango_ver)

    r = sub.add_parser("respaldo", help="Respaldo: comprobar que el remoto es privado antes de un push (usa git y gh)") \
        .add_subparsers(dest="cmd", required=True)
    s = r.add_parser("comprobar", help="Código 0 solo si el remoto sube solo a --repo y GitHub dice que es PRIVATE")
    s.add_argument("--repo", required=True, help="dueño/nombre del repositorio privado de GitHub")
    s.add_argument("--remoto", default="origin")
    s.set_defaults(fn=cmd_respaldo_comprobar)

    s = sub.add_parser("jungla", help="Extra: visión, centinelas antes de objetivos, muertes caras y dónde mueres")
    s.add_argument("--ultima", action="store_true",
                   help="Solo la última partida: cada muerte con minuto, zona, quién te mató y si fue cara")
    s.add_argument("--todas", action="store_true", help="Incluye las partidas marcadas con 'excluir'")
    s.add_argument("--riot-id"); s.add_argument("--region", default=config.RIOT_REGION)
    s.set_defaults(fn=cmd_jungla)

    s = sub.add_parser("momentos", help="Extra: en qué tramo de 5 minutos se tuerce la partida")
    s.add_argument("--todas", action="store_true", help="Incluye las partidas marcadas con 'excluir'")
    s.add_argument("--riot-id"); s.add_argument("--region", default=config.RIOT_REGION)
    s.set_defaults(fn=cmd_momentos)

    s = sub.add_parser("objetivos", help="Extra: dragones, larvas, heraldo, Barón, torres y placas por partida")
    s.add_argument("--minuto", type=int, default=None, help="Contar solo hasta este minuto (por defecto, toda la partida)")
    s.add_argument("--todas", action="store_true", help="Incluye las partidas marcadas con 'excluir'")
    s.add_argument("--riot-id"); s.add_argument("--region", default=config.RIOT_REGION)
    s.set_defaults(fn=cmd_objetivos)

    s = sub.add_parser("temprano", help="Extra: muertes y oro de tu equipo en los primeros minutos")
    s.add_argument("--minuto", type=int, default=10)
    s.add_argument("--todas", action="store_true", help="Incluye las partidas marcadas con 'excluir'")
    s.add_argument("--riot-id"); s.add_argument("--region", default=config.RIOT_REGION)
    s.set_defaults(fn=cmd_temprano)

    a = p.parse_args(argv)
    try:
        return a.fn(a)
    except (FileNotFoundError, KeyError, ValueError, OSError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
