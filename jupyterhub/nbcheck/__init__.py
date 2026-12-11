"""Server part of nbcheck: POST /nbcheck runs the admin's command on the notebook.

Contract for the command: stdin = notebook JSON, env NBCHECK_PATH = notebook path,
NBCHECK_MODEL = model chosen in the menu (empty = default); stdout = Markdown report;
exit code != 0 -> stderr is shown to the user as the error.
GET /nbcheck runs `command --models`: stdout = {"models": [...], "default": "..."} for the menu.
Runs as the user, like the rest of their Jupyter server.

/nbcheck/gist publishes a notebook as a GitHub gist with the user's own token (scope gist), kept in
~/.config/nbcheck/github-token (0600) and never sent to the browser:
GET -> {"login": str|null}; PUT {"token"} -> verifies and saves it ("" deletes it), {"login"};
POST {"notebook", "name", "public", "id"?, "old"?} -> {"id", "url", "public"}: creates a gist, or with "id" updates
it (file "old" renamed to "name"); a gist that no longer exists (404) is created anew.

GET /nbcheck/seznam -> {"povoleno": bool}: may this user's shares be in the public list of the tljh service verejne.py
(the admin adds the user to the unix group verejne); sharing by link works for everyone.

/nbcheck/odevzdani/<route> forwards GET/POST to the tljh service odevzdani.py (submitting notebooks to teachers)
with this server's hub token, which tells the service who the user is.
"""

import asyncio
import grp
import json
import os
import pwd
import sys
from pathlib import Path

from jupyter_server.base.handlers import APIHandler
from jupyter_server.utils import url_path_join
from tornado import web
from tornado.httpclient import AsyncHTTPClient, HTTPClientError
from traitlets import Int, List, Unicode
from traitlets.config import Configurable


class NbCheck(Configurable):
    command = List(
        Unicode(),
        default_value=["/opt/tljh/user/bin/python3", "/opt/nb_grader/jupyterhub/check.py"],
        help="Command run on 'Zkontrolovat notebook'.",
    ).tag(config=True)
    timeout = Int(300, help="Seconds before the command is killed.").tag(config=True)
    odevzdani_url = Unicode("http://127.0.0.1:10102", help="The tljh service odevzdani.py.").tag(config=True)


async def run(command, timeout, stdin, env):
    """Return (returncode, stdout, stderr) as text."""
    proc = await asyncio.create_subprocess_exec(
        *command,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env=env,
    )
    try:
        out, err = await asyncio.wait_for(proc.communicate(stdin), timeout)
    except TimeoutError:
        proc.kill()
        await proc.wait()
        return 1, "", f"Kontrola nedoběhla do {timeout} s. Zkuste to znovu později."
    return proc.returncode, out.decode(errors="replace"), err.decode(errors="replace")


class CheckHandler(APIHandler):
    async def _respond(self, extra_args, stdin, extra_env, timeout=None):
        cfg = NbCheck(config=self.config)
        command = cfg.command + extra_args
        try:
            code, out, err = await run(command, timeout or cfg.timeout, stdin, {**os.environ, **extra_env})
        except OSError as exc:
            code, out, err = 1, "", f"Nelze spustit {command}: {exc}"
        if code != 0:
            self.log.warning("nbcheck exit %s: %s", code, err[-2000:])
            self.set_status(500)
        self.set_header("Content-Type", "text/plain; charset=utf-8")
        self.finish(out if code == 0 else err.strip() or f"Skript skončil s kódem {code}.")

    @web.authenticated
    async def get(self):
        """Models for the menu: the command with --models prints {"models": [...], "default": "..."}."""
        await self._respond(["--models"], b"", {}, timeout=60)

    @web.authenticated
    async def post(self):
        body = self.get_json_body() or {}
        env = {"NBCHECK_PATH": str(body.get("path") or ""), "NBCHECK_MODEL": str(body.get("model") or "")}
        await self._respond([], json.dumps(body.get("notebook")).encode(), env)


TOKEN = Path.home() / ".config" / "nbcheck" / "github-token"


async def github(method, path, token, body=None):
    """GitHub REST call -> (status, JSON); 599 = no connection."""
    try:
        res = await AsyncHTTPClient().fetch(
            "https://api.github.com" + path, method=method, raise_error=False, request_timeout=60,
            body=None if body is None else json.dumps(body),
            headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                     "User-Agent": "nbcheck", "X-GitHub-Api-Version": "2022-11-28"})
    except (OSError, HTTPClientError) as exc:
        return 599, {"message": str(exc)}
    try:
        return res.code, json.loads(res.body or b"{}")
    except ValueError:
        return res.code, {"message": res.body.decode(errors="replace")[:500]}


async def publish(token, name, body, call=github):
    """Update gist body["id"] (its file body["old"] becomes name), or create one if there is none (any more)."""
    content = json.dumps(body.get("notebook"), ensure_ascii=False, indent=1)
    gid = str(body.get("id") or "")
    status, data = 404, {}
    if gid.isalnum():
        old = str(body.get("old") or name)
        status, data = await call("PATCH", f"/gists/{gid}", token, {"files": {old: {"filename": name, "content": content}}})
    if status == 404:  # new, deleted on GitHub, or someone else's (a downloaded copy)
        status, data = await call("POST", "/gists", token, {"public": bool(body.get("public")), "files": {name: {"content": content}}})
    return status, data


class GistHandler(APIHandler):
    def _token(self):
        return TOKEN.read_text().strip() if TOKEN.exists() else ""

    def _fail(self, status, data):
        msg = {401: "GitHub token je neplatný nebo prošlý. Zadejte nový (MENDELU → GitHub token…).",
               403: "GitHub odmítl požadavek (token bez oprávnění gist, nebo limit). ",
               599: "Nelze se spojit s GitHubem. "}.get(status, f"GitHub vrátil chybu {status}. ")
        self.set_status(400 if status == 401 else 502)
        self.finish({"message": msg + (data.get("message") or "" if status != 401 else "")})

    @web.authenticated
    async def get(self):
        token = self._token()
        status, data = await github("GET", "/user", token) if token else (401, {})
        self.finish({"login": data.get("login") if status == 200 else None})

    @web.authenticated
    async def put(self):
        token = str((self.get_json_body() or {}).get("token") or "").strip()
        if not token:
            TOKEN.unlink(missing_ok=True)
            return self.finish({"login": None})
        status, data = await github("GET", "/user", token)
        if status != 200:
            return self._fail(status, data)
        TOKEN.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(TOKEN, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(token)
        TOKEN.chmod(0o600)  # an older file may have had other permissions
        self.finish({"login": data.get("login")})

    @web.authenticated
    async def post(self):
        body = self.get_json_body() or {}
        token, name = self._token(), str(body.get("name") or "notebook.ipynb")
        if not token:
            self.set_status(400)
            return self.finish({"message": "Chybí GitHub token (MENDELU → GitHub token…)."})
        status, data = await publish(token, name, body)
        if status not in (200, 201):
            return self._fail(status, data)
        self.finish({"id": data["id"], "url": data["html_url"], "public": data["public"]})


def approved(group="verejne") -> bool:
    try:
        return pwd.getpwuid(os.getuid()).pw_name in grp.getgrnam(group).gr_mem
    except KeyError:
        return False


class SeznamHandler(APIHandler):
    @web.authenticated
    def get(self):
        self.finish({"povoleno": approved()})


class OdevzdaniHandler(APIHandler):
    async def _forward(self, route, body=None):
        url = NbCheck(config=self.config).odevzdani_url.rstrip("/") + "/" + route
        try:
            res = await AsyncHTTPClient().fetch(
                url + (f"?{self.request.query}" if self.request.query else ""), method="GET" if body is None else "POST",
                body=body, raise_error=False, request_timeout=120,
                headers={"Authorization": f"token {os.environ.get('JUPYTERHUB_API_TOKEN', '')}"})
        except (OSError, HTTPClientError) as exc:
            self.log.warning("odevzdani: %s", exc)
            self.set_status(503)
            return self.finish({"chyba": "Služba odevzdávání neběží. Zkuste to za chvíli, případně napište správci."})
        self.set_status(res.code)
        self.set_header("Content-Type", "application/json; charset=utf-8")
        self.finish(res.body or b"{}")

    @web.authenticated
    async def get(self, route):
        await self._forward(route)

    @web.authenticated
    async def post(self, route):
        await self._forward(route, self.request.body)


def _jupyter_labextension_paths():
    return [{"src": "labextension", "dest": "nbcheck"}]


def _jupyter_server_extension_points():
    return [{"module": "nbcheck"}]


def _load_jupyter_server_extension(app):
    route = url_path_join(app.web_app.settings["base_url"], "nbcheck")
    app.web_app.add_handlers(".*$", [(route, CheckHandler), (url_path_join(route, "gist"), GistHandler),
                                    (url_path_join(route, "seznam"), SeznamHandler),
                                    (url_path_join(route, "odevzdani", "([a-z]+)"), OdevzdaniHandler)])


if __name__ == "__main__":
    # Self-check of the subprocess contract: python nbcheck/__init__.py
    py = sys.executable
    ok = asyncio.run(run([py, "-c", "import sys; print(sys.stdin.read().upper())"], 5, b"ab", {}))
    assert ok == (0, "AB\n", ""), ok
    bad = asyncio.run(run([py, "-c", "import sys; sys.exit('chyba')"], 5, b"", {}))
    assert bad[0] == 1 and bad[2].strip() == "chyba", bad
    slow = asyncio.run(run([py, "-c", "import time; time.sleep(5)"], 1, b"", {}))
    assert slow[0] == 1 and "nedoběhla" in slow[2], slow
    calls = []

    async def fake(method, path, token, body=None):
        calls.append((method, path, body))
        return (404, {}) if path == "/gists/cizi" else (200, {"id": "g1", "html_url": "u", "public": False})

    nb = {"cells": [], "metadata": {}}
    asyncio.run(publish("t", "a.ipynb", {"notebook": nb, "public": True}, fake))
    assert calls[-1][:2] == ("POST", "/gists") and calls[-1][2]["public"] is True, calls
    asyncio.run(publish("t", "b.ipynb", {"notebook": nb, "id": "g1", "old": "a.ipynb"}, fake))
    assert calls[-1][:2] == ("PATCH", "/gists/g1") and calls[-1][2]["files"]["a.ipynb"]["filename"] == "b.ipynb", calls
    calls.clear()
    asyncio.run(publish("t", "a.ipynb", {"notebook": nb, "id": "cizi"}, fake))
    assert [c[0] for c in calls] == ["PATCH", "POST"], calls  # not mine -> new gist
    asyncio.run(publish("t", "a.ipynb", {"notebook": nb, "id": "../user"}, fake))
    assert calls[-1][1] == "/gists", calls  # no path tricks in the id
    assert approved("skupina-ktera-neni") is False
    print("OK")
