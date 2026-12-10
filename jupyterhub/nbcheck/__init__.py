"""Server part of nbcheck: POST /nbcheck runs the admin's command on the notebook.

Contract for the command: stdin = notebook JSON, env NBCHECK_PATH = notebook path,
NBCHECK_MODEL = model chosen in the menu (empty = default); stdout = Markdown report;
exit code != 0 -> stderr is shown to the user as the error.
GET /nbcheck runs `command --models`: stdout = {"models": [...], "default": "..."} for the menu.
Runs as the user, like the rest of their Jupyter server.
"""

import asyncio
import json
import os
import sys

from jupyter_server.base.handlers import APIHandler
from jupyter_server.utils import url_path_join
from tornado import web
from traitlets import Int, List, Unicode
from traitlets.config import Configurable


class NbCheck(Configurable):
    command = List(
        Unicode(),
        default_value=["/opt/tljh/user/bin/python3", "/opt/nb_grader/jupyterhub/check.py"],
        help="Command run on 'Zkontrolovat notebook'.",
    ).tag(config=True)
    timeout = Int(300, help="Seconds before the command is killed.").tag(config=True)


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


def _jupyter_labextension_paths():
    return [{"src": "labextension", "dest": "nbcheck"}]


def _jupyter_server_extension_points():
    return [{"module": "nbcheck"}]


def _load_jupyter_server_extension(app):
    route = url_path_join(app.web_app.settings["base_url"], "nbcheck")
    app.web_app.add_handlers(".*$", [(route, CheckHandler)])


if __name__ == "__main__":
    # Self-check of the subprocess contract: python nbcheck/__init__.py
    py = sys.executable
    ok = asyncio.run(run([py, "-c", "import sys; print(sys.stdin.read().upper())"], 5, b"ab", {}))
    assert ok == (0, "AB\n", ""), ok
    bad = asyncio.run(run([py, "-c", "import sys; sys.exit('chyba')"], 5, b"", {}))
    assert bad[0] == 1 and bad[2].strip() == "chyba", bad
    slow = asyncio.run(run([py, "-c", "import time; time.sleep(5)"], 1, b"", {}))
    assert slow[0] == 1 and "nedoběhla" in slow[2], slow
    print("OK")
