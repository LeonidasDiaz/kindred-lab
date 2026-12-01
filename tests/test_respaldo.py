"""respaldo: sin red ni git ni gh reales. Los repositorios son inventados."""
import unittest

from kindred_lab import respaldo


class TestOcultarCredenciales(unittest.TestCase):
    def test_oculta_lo_que_va_antes_de_la_arroba(self):
        casos = {
            "https://usuario:ghp_secreto123@github.com/Dueno/repo-privado.git": "https://***@github.com/Dueno/repo-privado.git",
            "https://ghp_secreto123@github.com/Dueno/repo-privado.git": "https://***@github.com/Dueno/repo-privado.git",
            "ssh://git@github.com/Dueno/repo-privado.git": "ssh://***@github.com/Dueno/repo-privado.git",
            "git@github.com:Dueno/repo-privado.git": "***@github.com:Dueno/repo-privado.git",
            "https://github.com/Dueno/repo-privado.git": "https://github.com/Dueno/repo-privado.git",
            "file:///C:/repos/repo-privado.git": "file:///C:/repos/repo-privado.git",
        }
        for url, esperado in casos.items():
            self.assertEqual(respaldo.ocultar_credenciales(url), esperado, url)

    def test_ningun_resto_del_token(self):
        self.assertNotIn("secreto", respaldo.ocultar_credenciales("https://a:secreto@github.com/x/y"))

    def test_tokens_sueltos_de_github(self):
        for prefijo in ("ghp_", "gho_", "ghu_", "ghs_", "ghr_", "github_pat_"):
            linea = f"error: el token {prefijo}Secreto_123abc no vale (de nuevo: {prefijo}Otro9)"
            oculta = respaldo.ocultar_credenciales(linea)
            self.assertNotIn("Secreto_123abc", oculta, prefijo)
            self.assertNotIn("Otro9", oculta, prefijo)
            self.assertIn("error: el token *** no vale", oculta)
        # Palabras que solo se parecen no se tocan
        self.assertEqual(respaldo.ocultar_credenciales("ghx_algo ghp sin guion"), "ghx_algo ghp sin guion")


PRIV = "https://github.com/Dueno/repo-privado.git"
PUB = "https://github.com/Dueno/repo-publico.git"


class Falso:
    """Simula git y gh. urls: salida de get-url --push --all; gh: (código, salida, error) o una excepción.
    config: {"pushurl": [...], "url": [...]} para git config --get-all remote.origin.X; por defecto, sin pushurl y con
    url = urls. Una clave que falta da código 1, como git; config="error" da código 128."""

    def __init__(self, urls=(PRIV,), gh=(0, "PRIVATE\n", ""), git_codigo=0, config=None):
        self.urls, self.gh, self.git_codigo, self.llamadas = list(urls), gh, git_codigo, []
        self.config = {"url": list(urls)} if config is None else config

    def __call__(self, args):
        self.llamadas.append(args)
        if args[:2] == ["git", "config"]:
            if self.config == "error":
                return 128, "", "fatal: no es un repositorio git"
            valores = self.config.get(args[-1].rsplit(".", 1)[-1])
            return (0, "".join(v + "\n" for v in valores), "") if valores else (1, "", "")
        if args[0] == "git":
            return self.git_codigo, "".join(u + "\n" for u in self.urls), ""
        if isinstance(self.gh, BaseException):
            raise self.gh
        return self.gh


class TestComprobar(unittest.TestCase):
    def comprobar(self, falso, esperado="Dueno/repo-privado"):
        return respaldo.comprobar("origin", esperado, falso)

    def test_privado_empuja_y_consulta_el_repo_de_la_url(self):
        falso = Falso()
        ok, razon = self.comprobar(falso)
        self.assertTrue(ok, razon)
        self.assertEqual(falso.llamadas[0], ["git", "remote", "get-url", "--push", "--all", "origin"])
        self.assertEqual(falso.llamadas[1][:3], ["gh", "repo", "view"])
        # Host explícito: GH_HOST no puede desviar la consulta a otro servidor
        self.assertEqual(falso.llamadas[1][3], "github.com/Dueno/repo-privado")

    def test_mayusculas_y_formas_de_url_del_mismo_repo(self):
        for url in ("https://github.com/dueno/REPO-privado", "git@github.com:Dueno/repo-privado.git",
                    "ssh://git@github.com/Dueno/repo-privado.git"):
            self.assertTrue(self.comprobar(Falso(urls=[url]))[0], url)

    def test_url_con_credenciales_se_rechaza_sin_mostrarlas(self):
        for urls in (["https://tok@github.com/Dueno/repo-privado.git"],
                     ["https://usuario:ghp_Secreto1@github.com/Dueno/repo-privado.git"],   # o por pushInsteadOf
                     [PRIV, "https://x-access-token:Secreto2@github.com/Dueno/repo-privado.git"],
                     ["ssh://git:Secreto3@github.com/Dueno/repo-privado.git"]):
            falso = Falso(urls=urls)
            ok, razon = self.comprobar(falso)
            self.assertFalse(ok, urls)
            self.assertFalse(any(a[0] == "gh" for a in falso.llamadas), "no debe consultar gh")
            self.assertIn("lleva credenciales", razon)
            self.assertIn("git remote set-url origin https://github.com/Dueno/repo-privado.git", razon)
            for secreto in ("tok@", "Secreto", "usuario"):
                self.assertNotIn(secreto, razon, urls)

    def test_la_instruccion_depende_de_donde_sale_la_url(self):
        CON = "https://usuario:ghp_Secreto@github.com/Dueno/repo-privado.git"
        LIMPIA = "https://github.com/Dueno/repo-privado.git"
        casos = [
            # (config, lo que tiene que decir, lo que no)
            ({"url": [CON]}, f"git remote set-url origin {LIMPIA} (si siguen, revisa pushurl e insteadOf", "--push"),
            ({"url": [PRIV], "pushurl": [CON]}, f"git remote set-url --push origin {LIMPIA}", "insteadOf"),
            ({"url": [PRIV]}, "regla insteadOf o pushInsteadOf", "set-url"),             # url limpia: insteadOf
            ({"url": [PRIV], "pushurl": [PRIV]}, "regla insteadOf o pushInsteadOf", "set-url"),   # pushInsteadOf
            ("error", f"git remote set-url origin {LIMPIA} (si siguen, revisa pushurl e insteadOf", "--push"),
        ]
        for config, dice, no_dice in casos:
            falso = Falso(urls=[CON], config=config)
            ok, razon = self.comprobar(falso)
            self.assertFalse(ok, config)
            self.assertIn(dice, razon, config)
            self.assertNotIn(no_dice, razon, config)
            self.assertNotIn("Secreto", razon, config)
            self.assertFalse(any(a[0] == "gh" for a in falso.llamadas), "no debe consultar gh")
        # Las consultas a git config son de solo lectura
        llamadas = Falso(urls=[CON], config={"url": [PRIV], "pushurl": [CON]})
        self.comprobar(llamadas)
        self.assertIn(["git", "config", "--get-all", "remote.origin.pushurl"], llamadas.llamadas)

    def test_credenciales_raras_se_rechazan_sin_ningun_pedazo(self):
        """Los casos de J2 (revisión del 30/11): la razón solo lleva la URL rearmada."""
        casos = {
            "https://usuario:cl@ve@github.com/Dueno/repo-privado.git": "https://github.com/Dueno/repo-privado.git",
            "usuario:Secreto@github.com:Dueno/repo-privado.git": "https://github.com/Dueno/repo-privado.git",
            "https://github.com/Dueno/repo-privado.git?access_token=Secreto": "https://github.com/Dueno/repo-privado.git",
            "https://github.com/Dueno/repo-privado.git#Secreto": "https://github.com/Dueno/repo-privado.git",
            "https://github.com/Dueno/repo-privado.git?t=a_ghp_Secreto": "https://github.com/Dueno/repo-privado.git",
        }
        for url, limpia in casos.items():
            falso = Falso(urls=[url])
            ok, razon = self.comprobar(falso)
            self.assertFalse(ok, url)
            self.assertFalse(any(a[0] == "gh" for a in falso.llamadas), "no debe consultar gh")
            self.assertIn(f"lleva credenciales ({limpia})", razon)
            self.assertNotIn("administrador", razon)          # no dice cómo se autentica el push
            self.assertIn("git remote set-url origin https://github.com/Dueno/repo-privado.git", razon)
            for pedazo in ("Secreto", "ve@", "cl@", "usuario", "access_token", "***"):
                self.assertNotIn(pedazo, razon, url)

    def test_url_limpia(self):
        self.assertEqual(respaldo.url_limpia("ssh://git:clave@GitHub.com:22/Dueno/repo.git"),
                         "https://github.com/Dueno/repo.git")
        for url in ("https://u:a/b@github.com/x/y", "sin-forma", "https://github.com/solo-dueno", "file:///C:/r"):
            self.assertIsNone(respaldo.url_limpia(url), url)
        ok, razon = respaldo.comprobar("origin", "Dueno/repo-privado", Falso(urls=["https://u:a/b@github.com/x/y"]))
        self.assertFalse(ok)
        self.assertIn("(una URL que no se puede mostrar)", razon)
        self.assertNotIn("a/b", razon)

    def test_ocultar_hasta_el_ultimo_arroba_y_scp_con_clave(self):
        self.assertEqual(respaldo.ocultar_credenciales("https://usuario:cl@ve@github.com/a/b"),
                         "https://***@github.com/a/b")
        self.assertEqual(respaldo.ocultar_credenciales("usuario:Secreto@github.com:a/b.git"), "***@github.com:a/b.git")
        self.assertEqual(respaldo.ocultar_credenciales("t=a_ghp_Secreto"), "t=a_***")

    def test_lleva_credenciales(self):
        self.assertTrue(respaldo.lleva_credenciales("usuario:clave@github.com:a/b.git"))
        self.assertTrue(respaldo.lleva_credenciales("https://u:a/b@github.com/x/y"))      # contraseña con /
        self.assertTrue(respaldo.lleva_credenciales("ssh://otro@github.com/a/b.git"))
        self.assertTrue(respaldo.lleva_credenciales("https://github.com/a/b.git#x"))
        self.assertTrue(respaldo.lleva_credenciales("http://u@github.com/a/b"))
        self.assertTrue(respaldo.lleva_credenciales("https://github.com/a/b?t=ghp_abc123"))
        for url in (PRIV, "git@github.com:a/b.git", "ssh://git@github.com/a/b.git", "file:///C:/r/b.git"):
            self.assertFalse(respaldo.lleva_credenciales(url), url)

    def test_lista_blanca_de_visibilidad(self):
        for salida in ("PUBLIC\n", "INTERNAL\n", "", "\n", "private\n", "Privado\n", "PRIVATE extra\n"):
            ok, razon = self.comprobar(Falso(gh=(0, salida, "")))
            self.assertFalse(ok, salida)
            self.assertIn("no PRIVATE", razon)
        self.assertIn("(respuesta vacía)", self.comprobar(Falso(gh=(0, "", "")))[1])
        self.assertIn("es PUBLIC", self.comprobar(Falso(gh=(0, "PUBLIC\n", "")))[1])

    def test_respuesta_inesperada_sale_limpia_y_recortada(self):
        ok, razon = self.comprobar(Falso(gh=(0, "ghp_Secreto\nPRIVATE\n", "")))
        self.assertFalse(ok)                                      # PRIVATE en la 2ª línea no cuenta
        self.assertNotIn("Secreto", razon)
        self.assertNotIn("\n", razon)
        self.assertIn("es ***, no PRIVATE", razon)
        ok, razon = self.comprobar(Falso(gh=(0, "X" * 100 + "\n", "")))
        self.assertFalse(ok)
        self.assertIn("es " + "X" * 40 + "…, no PRIVATE", razon)
        self.assertNotIn("X" * 41, razon)

    def test_gh_sin_instalar(self):
        ok, razon = self.comprobar(Falso(gh=FileNotFoundError()))
        self.assertEqual((ok, razon), (False, "gh no está instalado"))

    def test_error_de_sistema_da_razon_corta_y_no_empuja(self):
        errores = (PermissionError(13, "Acceso denegado", r"C:\ruta\local\gh.exe"), OSError(8, "Sin memoria"),
                   OSError("sin errno"))
        for error in errores:
            ok, razon = self.comprobar(Falso(gh=error))
            self.assertFalse(ok, error)
            self.assertTrue(razon.startswith("no pude ejecutar gh ("), razon)
            self.assertNotIn("ruta", razon)
        self.assertIn("PermissionError: Acceso denegado", self.comprobar(Falso(gh=errores[0]))[1])
        self.assertIn("OSError: sin detalle", self.comprobar(Falso(gh=errores[2]))[1])

        def git_bloqueado(args):
            raise PermissionError(13, "Acceso denegado", "git.exe")

        ok, razon = respaldo.comprobar("origin", "Dueno/repo-privado", git_bloqueado)
        self.assertEqual((ok, razon), (False, "no pude ejecutar git (PermissionError: Acceso denegado)"))

    def test_gh_sin_sesion(self):
        ok, razon = self.comprobar(Falso(gh=(4, "", "To get started with GitHub CLI, please run:  gh auth login\n")))
        self.assertFalse(ok)
        self.assertIn("gh no tiene sesión iniciada", razon)

    def test_sin_red(self):
        for error in ('Post "https://api.github.com/graphql": dial tcp: connectex: No connection could be made',
                      "error connecting to api.github.com"):
            ok, razon = self.comprobar(Falso(gh=(1, "", error)))
            self.assertFalse(ok)
            self.assertIn("no hay conexión", razon)
        ok, razon = self.comprobar(Falso(gh=__import__("subprocess").TimeoutExpired("gh", 30)))
        self.assertFalse(ok)
        self.assertIn("no respondió", razon)

    def test_otro_error_de_gh(self):
        ok, razon = self.comprobar(Falso(gh=(1, "", "GraphQL: Could not resolve to a Repository with the name 'x'.")))
        self.assertFalse(ok)
        self.assertIn("gh devolvió un error: GraphQL", razon)

    def test_el_error_de_gh_sale_sin_credenciales(self):
        for error in ("error raro: https://u:ghp_Secreto1@github.com/Dueno/repo-privado.git\n",
                      "token github_pat_Secreto2_abc rechazado\nsegunda línea\n"):
            ok, razon = self.comprobar(Falso(gh=(1, "", error)))
            self.assertFalse(ok)
            self.assertIn("gh devolvió un error:", razon)
            self.assertNotIn("Secreto", razon)
            self.assertIn("***", razon)

    def test_remoto_que_no_existe_o_git_sin_instalar(self):
        self.assertEqual(self.comprobar(Falso(urls=[], git_codigo=2)), (False, "el remoto origin no existe"))

        def sin_git(args):
            raise FileNotFoundError

        self.assertEqual(respaldo.comprobar("origin", "Dueno/repo-privado", sin_git), (False, "git no está instalado"))

    def test_se_empuja_a_otro_repo_que_el_que_pasa_la_rutina(self):
        casos = [[PUB],                                                    # pushurl o pushInsteadOf al público
                 [PRIV, PUB],                                              # segunda URL de push
                 ["https://github.com/OtraPersona/repo-privado.git"],      # mismo nombre, otro dueño
                 ["https://gitlab.com/Dueno/repo-privado.git"],            # otro servidor
                 ["https://github.com/Dueno/repo-privado-2.git"]]          # nombre parecido
        for urls in casos:
            falso = Falso(urls=urls)
            ok, razon = self.comprobar(falso)
            self.assertFalse(ok, urls)
            self.assertEqual(len(falso.llamadas), 1, "no debe consultar gh si el repo no coincide")

    def test_la_razon_no_muestra_credenciales(self):
        ok, razon = self.comprobar(Falso(urls=["https://usuario:ghp_secreto@github.com/Dueno/repo-publico.git"]))
        self.assertFalse(ok)
        self.assertNotIn("secreto", razon)
        self.assertNotIn("usuario", razon)
        self.assertIn("(https://github.com/Dueno/repo-publico.git)", razon)


class TestComando(unittest.TestCase):
    def test_codigo_de_salida_y_razon(self):
        import contextlib, io
        from unittest import mock
        from kindred_lab.__main__ import main
        for resultado, codigo in (((True, "sí"), 0), ((False, "GitHub dice que x es PUBLIC"), 1)):
            salida = io.StringIO()
            with mock.patch.object(respaldo, "comprobar", return_value=resultado) as comprobar, \
                    contextlib.redirect_stdout(salida):
                self.assertEqual(main(["respaldo", "comprobar", "--repo", "Dueno/repo-privado"]), codigo)
            comprobar.assert_called_once_with("origin", "Dueno/repo-privado")
            self.assertIn(resultado[1], salida.getvalue())


if __name__ == "__main__":
    unittest.main()
