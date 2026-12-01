"""Respaldo: decide si el repositorio de trabajo puede hacer push a su remoto, que tiene que ser privado.

Solo lo usa la rutina antes de su `git push`. Es la única parte del proyecto que usa la red de GitHub: llama a `git`
y a `gh` por subprocess (no es una dependencia de Python). Los análisis no lo usan.
"""
import re
import subprocess

# Lista blanca: solo esta respuesta de GitHub permite el push. PUBLIC, INTERNAL, vacío o cualquier otra cosa, no.
VISIBILIDAD_PERMITIDA = "PRIVATE"
TIEMPO_MAXIMO_S = 30

# owner/repo de una URL de GitHub: https (con o sin credenciales), ssh:// o git@github.com:
_REPO_GITHUB = re.compile(r"^(?:https://(?:[^/@\s]+@)?github\.com/|ssh://git@github\.com/|git@github\.com:)"
                          r"(?P<owner>[A-Za-z0-9-]+)/(?P<repo>[A-Za-z0-9._-]+?)(?:\.git)?/?$")
_SIN_RED = ("dial tcp", "error connecting", "could not resolve host", "no such host", "timeout", "timed out",
            "connection refused", "actively refused", "network is unreachable")

# Lo que va antes de "@" en una URL (usuario, token o contraseña) nunca se imprime. Hasta el ÚLTIMO @ antes de la
# primera "/": una contraseña con @ sin codificar no deja ver su final.
_CREDENCIAL_CON_ESQUEMA = re.compile(r"(?P<esquema>[A-Za-z][A-Za-z0-9+.-]*://)[^/\s]*@")
_CREDENCIAL_SCP = re.compile(r"^[^/\s]*@(?=[^/@:\s]+:)")
# Tokens de GitHub sueltos, aunque no vayan en una URL: ghp_, gho_, ghu_, ghs_, ghr_ y github_pat_. Sin \b: un "_"
# delante (a_ghp_...) no debe esconderlos.
_TOKEN_GITHUB = re.compile(r"(?<![A-Za-z0-9])(?:gh[pousr]_|github_pat_)[A-Za-z0-9_]+")
# "Lleva credenciales": cualquier @ salvo el usuario "git" de ssh (únicas formas con @ que se aceptan), y cualquier
# ? o # (GitHub no los necesita y pueden llevar un token).
_SSH_GIT = re.compile(r"^(?:git@[^@\s:/]+:|ssh://git@[^@\s/:]+(?::\d+)?/)[^@\s]*$")
_QUERY_O_FRAGMENTO = re.compile(r"[?#]")
# Para rearmar una URL limpia: servidor, dueño y repositorio, sin nada más de la original
_URL_CON_ESQUEMA = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*://(?P<autoridad>[^/\s]*)(?P<ruta>/\S*)?$")
_URL_SCP = re.compile(r"^(?:.*@)?(?P<host>[^@:/\s]+):(?P<ruta>\S+)$")
_HOST = re.compile(r"^[A-Za-z0-9.-]+$")
_PARTE = re.compile(r"^[A-Za-z0-9._-]+$")
LARGO_RESPUESTA = 40


def ocultar_credenciales(texto: str) -> str:
    """'https://usuario:token@github.com/a/b.git' -> 'https://***@github.com/a/b.git'.
    También 'git@github.com:a/b.git' -> '***@github.com:a/b.git': lo que va antes de @ no se muestra nunca.
    Sirve para una URL o una línea de texto: los tokens de GitHub sueltos (ghp_..., github_pat_...) quedan en ***."""
    texto = _CREDENCIAL_CON_ESQUEMA.sub(r"\g<esquema>***@", texto)
    texto = _CREDENCIAL_SCP.sub("***@", texto)
    return _TOKEN_GITHUB.sub("***", texto)


def lleva_credenciales(url: str) -> bool:
    """¿La URL lleva usuario o token en https/http, una contraseña en cualquier esquema o un token de GitHub?
    'git@github.com:' y 'ssh://git@github.com/' no cuentan: 'git' es el usuario de ssh, no una credencial."""
    url = url.strip()
    # Cualquier @ cuenta, salvo el usuario "git" de ssh. Así no importa dónde corte una contraseña con @ o con /.
    if "@" in url and not _SSH_GIT.match(url):
        return True
    if _QUERY_O_FRAGMENTO.search(url):
        return True
    return bool(_TOKEN_GITHUB.search(url))


def url_limpia(url: str) -> str | None:
    """Servidor, dueño y repositorio de la URL, rearmados como 'https://servidor/dueño/repo.git' y nada más: ni
    usuario, ni contraseña, ni puerto, ni lo que va tras ? o #. None si no se pueden sacar con seguridad.
    Sirve para mostrar una URL con credenciales sin enseñar ningún pedazo de la original."""
    u = url.strip()
    m = _URL_CON_ESQUEMA.match(u)
    if m:
        host, ruta = m["autoridad"].rsplit("@", 1)[-1], m["ruta"] or ""
    else:
        m = _URL_SCP.match(u)
        if not m:
            return None
        host, ruta = m["host"], m["ruta"]
    host = host.split(":")[0].lower()
    partes = _QUERY_O_FRAGMENTO.split(ruta, 1)[0].strip("/").split("/")
    if len(partes) < 2:
        return None
    dueno, repo = partes[0], partes[1].removesuffix(".git")
    if not (_HOST.match(host) and _PARTE.match(dueno) and _PARTE.match(repo)):
        return None
    return f"https://{host}/{dueno}/{repo}.git"


def _resumen(respuesta: str) -> str:
    """Primera línea de una respuesta inesperada, sin credenciales y recortada."""
    if not respuesta:
        return "(respuesta vacía)"
    linea = ocultar_credenciales(respuesta.splitlines()[0].strip())
    return linea if len(linea) <= LARGO_RESPUESTA else linea[:LARGO_RESPUESTA] + "…"


def repo_de_url(url: str) -> str | None:
    """'https://github.com/Dueno/repo.git' -> 'Dueno/repo'; None si no es una URL de GitHub."""
    m = _REPO_GITHUB.match(url.strip())
    return f"{m['owner']}/{m['repo']}" if m else None


def _ejecutar(args: list[str]) -> tuple[int, str, str]:
    r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=TIEMPO_MAXIMO_S)
    return r.returncode, r.stdout, r.stderr


def _error_de_sistema(e: OSError) -> str:
    """'PermissionError: Acceso denegado', sin la ruta ni la traza (no aportan y llevan rutas locales)."""
    return f"{type(e).__name__}: {ocultar_credenciales(e.strerror or 'sin detalle')}"


def _razon_de_gh(codigo: int, salida: str) -> str:
    texto = salida.strip().lower()
    if codigo == 4 or "gh auth login" in texto:
        return "gh no tiene sesión iniciada (gh auth login)"
    if any(x in texto for x in _SIN_RED):
        return "no hay conexión con GitHub"
    primera = salida.strip().splitlines()[0] if salida.strip() else f"código {codigo}"
    return f"gh devolvió un error: {ocultar_credenciales(primera)}"


def _origen_credenciales(remoto: str, ejecutar) -> str | None:
    """De dónde sale una URL de push con credenciales, leyendo git config (sin red): 'pushurl' (remote.X.pushurl),
    'url' (remote.X.url, cuando no hay pushurl) o 'reescritura' (esas URL están limpias, así que la credencial la pone
    una regla insteadOf o pushInsteadOf). None si no se puede leer la configuración."""
    def valores(clave):
        try:
            codigo, salida, _ = ejecutar(["git", "config", "--get-all", f"remote.{remoto}.{clave}"])
        except (OSError, subprocess.TimeoutExpired):
            return None
        if codigo == 1:                       # git config devuelve 1 cuando la clave no existe
            return []
        return [v.strip() for v in salida.splitlines() if v.strip()] if codigo == 0 else None

    push = valores("pushurl")
    if push is None:
        return None
    if push:                                  # con pushurl, git push usa esa URL y no la de url
        return "pushurl" if any(lleva_credenciales(v) for v in push) else "reescritura"
    url = valores("url")
    if not url:
        return None
    return "url" if any(lleva_credenciales(v) for v in url) else "reescritura"


def _como_quitarlas(remoto: str, limpia: str, origen: str | None) -> str:
    """Instrucción para quitar las credenciales, según de dónde salgan (ayuda genérica de git)."""
    if origen == "pushurl":
        return f"quítalas: git remote set-url --push {remoto} {limpia}"
    if origen == "reescritura":
        return ("no están en la URL del remoto: las pone una regla insteadOf o pushInsteadOf de git config "
                "(git config --get-regexp insteadof); quita esa regla")
    return f"quítalas: git remote set-url {remoto} {limpia} (si siguen, revisa pushurl e insteadOf en git config)"


def comprobar(remoto: str, repo_esperado: str, ejecutar=_ejecutar) -> tuple[bool, str]:
    """¿Se puede hacer push a `remoto`? Devuelve (sí o no, razón). Solo dice que sí si:
    1. todas las URL de push del remoto (las que de verdad usa `git push`, con pushurl e insteadOf ya aplicados)
       son de GitHub y del mismo owner/repo que `repo_esperado` (sin distinguir mayúsculas),
    2. ninguna lleva credenciales incrustadas (usuario o token antes de @), y
    3. `gh` dice que ese repositorio es exactamente PRIVATE.
    Cualquier otra cosa (otro repositorio, PUBLIC, INTERNAL, vacío, gh sin instalar, sin sesión, sin red, un error)
    es un no, con su razón. Las URL de la razón van sin credenciales."""
    try:
        codigo, salida, error = ejecutar(["git", "remote", "get-url", "--push", "--all", remoto])
    except FileNotFoundError:
        return False, "git no está instalado"
    except subprocess.TimeoutExpired:
        return False, "git no respondió"
    except OSError as e:
        return False, f"no pude ejecutar git ({_error_de_sistema(e)})"
    urls = [u.strip() for u in salida.splitlines() if u.strip()]
    if codigo != 0 or not urls:
        return False, f"el remoto {remoto} no existe"
    # Nunca un pedazo de la URL original: solo la rearmada (servidor, dueño y repositorio)
    con_credenciales = [url_limpia(u) or "(una URL que no se puede mostrar)" for u in urls if lleva_credenciales(u)]
    if con_credenciales:
        return False, (f"la URL de push de {remoto} lleva credenciales ({', '.join(con_credenciales)}); "
                       + _como_quitarlas(remoto, f"https://github.com/{repo_esperado}.git",
                                         _origen_credenciales(remoto, ejecutar)))
    repos = [repo_de_url(u) for u in urls]
    ajenas = [ocultar_credenciales(u) for u, r in zip(urls, repos) if r is None or r.lower() != repo_esperado.lower()]
    if ajenas:
        return False, f"el remoto {remoto} sube a {', '.join(ajenas)}, no solo a {repo_esperado}"
    repo = repos[0]
    try:
        # Con el host explícito: así GH_HOST no desvía la consulta a otro servidor que el que recibe el push
        codigo, salida, error = ejecutar(["gh", "repo", "view", f"github.com/{repo}", "--json", "visibility",
                                          "--jq", ".visibility"])
    except FileNotFoundError:
        return False, "gh no está instalado"
    except subprocess.TimeoutExpired:
        return False, "gh no respondió a tiempo (¿sin conexión?)"
    except OSError as e:
        return False, f"no pude ejecutar gh ({_error_de_sistema(e)})"
    if codigo != 0:
        return False, f"no pude comprobar que {repo} sea privado: {_razon_de_gh(codigo, error or salida)}"
    visibilidad = salida.strip()
    if visibilidad != VISIBILIDAD_PERMITIDA:
        # La comparación es con la salida completa; lo que se muestra, solo su primera línea, limpia y recortada
        return False, f"GitHub dice que {repo} es {_resumen(visibilidad)}, no {VISIBILIDAD_PERMITIDA}"
    return True, f"{remoto} sube solo a {repo} y GitHub dice que es {VISIBILIDAD_PERMITIDA}"
