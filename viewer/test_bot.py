import asyncio
import base64

import os
import plistlib
import tempfile
from pathlib import Path

from autostart import plist_content, vbs_content
from types import SimpleNamespace as NS

import aiohttp
import discord
from aiohttp.test_utils import TestClient, TestServer

import bot
from bot import PUBLIC, activity_text, group_members, load_env, matches, password_ok, should_notify


def h(s):
    return "Basic " + base64.b64encode(s.encode()).decode()


assert password_ok(h("x:secret"), "secret")
assert password_ok(h(":a:b"), "a:b")
assert not password_ok(h("x:nope"), "secret")
assert not password_ok(h("x:"), "")  # pas de mot de passe configuré = refus
assert not password_ok("Bearer abc", "secret")
assert not password_ok("Basic !!!", "secret")
msg = {"author": "Alice", "text": "Rendez-vous Demain"}
assert matches(msg, "demain")
assert matches(msg, "ALI")
assert not matches(msg, "bob")
with tempfile.TemporaryDirectory() as d:
    env = Path(d) / ".env"
    env.write_text('# commentaire\nT_A="abc=1"\nT_B = x \nvide\n', encoding="utf-8")
    os.environ["T_B"] = "garde"
    load_env(env)
    assert os.environ["T_A"] == "abc=1"
    assert os.environ["T_B"] == "garde"  # une variable déjà définie n'est pas écrasée
    load_env(Path(d) / "absent")  # fichier manquant : pas d'erreur
vbs = vbs_content(Path(r"C:\Users\a b\Discord-bots"), r"C:\Py 3\python.exe")
# Guillemets doublés pour VBScript, chemins avec espaces protégés, fenêtre cachée (0).
assert vbs == (
    r'CreateObject("WScript.Shell").Run "cmd /c cd /d ""C:\Users\a b\Discord-bots"" && '
    r'""C:\Py 3\python.exe"" -u viewer\bot.py > viewer.log 2>&1", 0' "\r\n"
), vbs
assert "/" not in PUBLIC and not any(p.startswith("/api") for p in PUBLIC)  # les données restent protégées
# Notifications : salon (nom, ID ou salon parent d'un fil) ET mots-clés
n = ["mon-fil", "annonces"], ["11", "22"]
assert should_notify(*n, "Salut", set(), [])
assert should_notify(*n, "Salut", {"annonces"}, [])  # via le salon parent
assert should_notify(*n, "Salut", {"11"}, [])
assert not should_notify(*n, "Salut", {"général"}, [])
assert should_notify(*n, "Soirée DEMAIN", set(), ["demain"])
assert not should_notify(*n, "Salut", set(), ["demain"])
assert not should_notify(*n, "demain", {"général"}, ["demain"])
# Activité : la vraie activité passe avant le statut perso ; Spotify affiche titre — artiste
A = discord.ActivityType
custom = NS(type=A.custom, emoji="🔥", state="En vacances", name="Custom Status")
assert activity_text([custom]) == "🔥 En vacances"
assert activity_text([custom, NS(type=A.playing, name="Minecraft")]) == "Joue à Minecraft"
assert activity_text([NS(type=A.listening, name="Spotify", title="Titre", artist="Artiste")]) == "Écoute Titre — Artiste"
assert activity_text([NS(type=A.custom, emoji=NS(id=1, name="perso"), state="ok", name="")]) == "ok"
assert activity_text([]) == ""

# Groupes : rôles affichés (du plus haut au plus bas) > En ligne > Hors ligne ; tri alphabétique
row = lambda name, status, hoist=None: {"name": name, "status": status, "hoist": hoist}
g = group_members([
    row("zoé", "online"), row("Bob", "offline", (5, "Admin")), row("alice", "idle"),
    row("Max", "dnd", (5, "Admin")), row("Léo", "online", (2, "Modo")), row("Cal", "offline"),
])
assert [(x["name"], x["count"], [m["name"] for m in x["members"]]) for x in g] == [
    ("Admin", 1, ["Max"]), ("Modo", 1, ["Léo"]), ("En ligne", 2, ["alice", "zoé"]), ("Hors ligne", 2, ["Bob", "Cal"]),
], g

plist = plistlib.loads(plist_content(Path("/Users/a b/Discord-bots"), "/Users/a b/Discord-bots/.venv/bin/python"))
assert plist["ProgramArguments"] == ["/Users/a b/Discord-bots/.venv/bin/python", "-u", "/Users/a b/Discord-bots/viewer/bot.py"]
assert plist["RunAtLoad"] is True


# Écriture : envoi, réponse, fichiers, modification et suppression, avec un faux salon Discord
def refused(status, error=discord.HTTPException):
    return error(NS(status=status, reason=""), {"code": 0, "message": "motif"})


class FakeChannel:
    def __init__(self):
        self.sent, self.log, self.fail = [], [], None

    def get_partial_message(self, mid):
        return mid

    async def send(self, content, reference=None, files=()):
        if self.fail:
            raise self.fail
        self.sent.append((content, reference, [(f.filename, f.fp.read()) for f in files]))

    async def fetch_message(self, mid):
        async def edit(content):
            self.log.append(("edit", mid, content))

        async def delete():
            self.log.append(("delete", mid))

        if mid == 404:
            raise refused(404, discord.NotFound)
        return NS(author=bot.client.user if mid == 1 else "quelqu'un d'autre", edit=edit, delete=delete)


async def test_write():
    ch = FakeChannel()

    async def fake_text_channel(_request):
        return ch

    bot.text_channel, bot.PASSWORD = fake_text_channel, "secret"
    url = "/api/channels/5/messages"
    good = {"Authorization": h("x:secret"), "X-Viewer": "1"}
    async with TestClient(TestServer(bot.make_app())) as c:
        async def status(method, path, headers=good, **data):
            async with c.request(method, path, data=data, headers=headers) as r:
                return r.status

        assert await status("POST", url, content="x", headers={"X-Viewer": "1"}) == 401
        for method, path in (("POST", url), ("PATCH", url + "/1"), ("DELETE", url + "/1")):  # requête d'un autre site
            assert await status(method, path, content="x", headers={"Authorization": good["Authorization"]}) == 403
        assert await status("POST", url, content="  ") == 400
        assert await status("POST", url, content="é" * 2001) == 400
        assert await status("POST", url, content="x", reply="abc") == 400
        assert not ch.sent and not ch.log  # rien n'est parti

        assert await status("POST", url, content=" salut\nça va ") == 204
        assert await status("POST", url, content="é" * 2000, reply="7") == 204
        form = aiohttp.FormData({"content": ""}, quote_fields=False)  # nom de fichier brut, comme un navigateur
        form.add_field("files", b"\x00" * 2_000_000, filename="été.png")  # au-delà de la limite aiohttp par défaut (1 Mo)
        async with c.post(url, data=form, headers=good) as r:
            assert r.status == 204, await r.text()
        assert ch.sent == [("salut\nça va", None, []), ("é" * 2000, 7, []), (None, None, [("été.png", b"\x00" * 2_000_000)])]
        form = aiohttp.FormData()
        for i in range(11):
            form.add_field("files", b"x", filename=f"{i}.txt")
        async with c.post(url, data=form, headers=good) as r:
            assert r.status == 400

        for error, expected in ((refused(403, discord.Forbidden), 403), (refused(413), 400), (refused(500), 502),
                                (aiohttp.ClientConnectionError(), 503)):
            ch.fail = error
            assert await status("POST", url, content="x") == expected

        assert await status("PATCH", url + "/1", content="corrigé") == 204
        assert await status("PATCH", url + "/1", content="") == 400
        assert await status("DELETE", url + "/1") == 204
        assert await status("PATCH", url + "/2", content="x") == 403  # message de quelqu'un d'autre
        assert await status("DELETE", url + "/2") == 403
        assert await status("DELETE", url + "/404") == 404
        assert ch.log == [("edit", 1, "corrigé"), ("delete", 1)]

        # Trop de mots de passe faux : même le bon est refusé, pendant une minute
        assert not bot.failures  # l'absence de mot de passe ne compte pas
        for _ in range(bot.MAX_FAILURES):
            assert await status("GET", "/", headers={"Authorization": h("x:faux")}) == 401
        assert await status("GET", "/") == 429
        bot.failures.update({ip: [t - 61 for t in ts] for ip, ts in bot.failures.items()})
        assert await status("GET", "/") == 200 and not bot.failures

    bot.MAX_UPLOAD = 1000
    async with TestClient(TestServer(bot.make_app())) as c:
        async with c.post(url, data={"content": "x" * 5000}, headers=good) as r:
            assert (r.status, await r.text()) == (400, bot.TOO_BIG)


asyncio.run(test_write())
bot.TOKEN = ""
try:
    asyncio.run(bot.main())
    raise AssertionError("aurait dû s'arrêter")
except SystemExit as e:
    assert e.code == 0  # erreur de configuration : launchd ne relance pas en boucle
mentions = bot.client.allowed_mentions.to_dict()["parse"]
assert "everyone" not in mentions and "roles" not in mentions and "users" in mentions
print("ok")
