"""Active / désactive le lancement du bot à l'ouverture de session (Windows et Mac, sans fenêtre)."""
import os
import plistlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAME = "discord-viewer.vbs"
LABEL = "discord-viewer"


def vbs_content(root: Path, python: str) -> str:
    # Fenêtre cachée (0) ; la sortie va dans viewer.log, réécrit à chaque démarrage.
    cmd = f'cmd /c cd /d "{root}" && "{python}" -u viewer\\bot.py > viewer.log 2>&1'
    return 'CreateObject("WScript.Shell").Run "' + cmd.replace('"', '""') + '", 0\r\n'


def plist_content(root: Path, python: str) -> bytes:
    log = str(root / "viewer.log")
    return plistlib.dumps({
        "Label": LABEL,
        "ProgramArguments": [python, "-u", str(root / "viewer" / "bot.py")],
        "WorkingDirectory": str(root),
        "RunAtLoad": True,
        # Relance en cas d'erreur (ex. Wi-Fi pas encore prêt à l'ouverture de session), au plus une fois par minute.
        "KeepAlive": {"SuccessfulExit": False},
        "ThrottleInterval": 60,
        "StandardOutPath": log,
        "StandardErrorPath": log,
    })


def check_env():
    if not (ROOT / ".env").exists():
        raise SystemExit("Crée d'abord le fichier .env (voir .env.example).")


def windows():
    vbs = Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs/Startup" / NAME
    if vbs.exists():
        vbs.unlink()
        print("Démarrage automatique DÉSACTIVÉ.")
        print("Si le bot tourne encore en arrière-plan : taskkill /IM python.exe /F")
        return
    check_env()
    vbs.write_text(vbs_content(ROOT, sys.executable), encoding="utf-8")
    subprocess.Popen(["wscript", str(vbs)])  # lance le bot tout de suite
    print("Démarrage automatique ACTIVÉ : le bot tourne maintenant en arrière-plan")
    print("et se relancera à chaque démarrage de Windows.")
    print("Erreurs éventuelles : fichier viewer.log. Relance ce fichier pour désactiver.")


def mac():
    plist = Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"
    domain = f"gui/{os.getuid()}"
    if plist.exists():
        subprocess.run(["launchctl", "bootout", f"{domain}/{LABEL}"], capture_output=True)  # échoue s'il ne tournait pas
        plist.unlink()
        print("Démarrage automatique DÉSACTIVÉ, bot en arrière-plan arrêté.")
        return
    check_env()
    if any(ROOT.is_relative_to(Path.home() / d) for d in ("Desktop", "Documents", "Downloads")):
        raise SystemExit(
            "macOS bloque les programmes d'arrière-plan dans Bureau, Documents et Téléchargements.\n"
            f"Déplace le dossier {ROOT.name} dans {Path.home()}, lance lancer.command, puis relance ce fichier."
        )
    plist.parent.mkdir(parents=True, exist_ok=True)
    plist.write_bytes(plist_content(ROOT, sys.executable))
    result = subprocess.run(["launchctl", "bootstrap", domain, str(plist)], capture_output=True, text=True)
    if result.returncode:
        plist.unlink()
        raise SystemExit(f"Échec de l'activation : {result.stderr.strip()}")
    print("Démarrage automatique ACTIVÉ : le bot tourne maintenant en arrière-plan")
    print("et se relancera à chaque ouverture de session. Ferme l'autre fenêtre du bot s'il y en a une.")
    print("Erreurs éventuelles : fichier viewer.log. Relance ce fichier pour désactiver.")


if __name__ == "__main__":
    if os.name == "nt":
        windows()
    elif sys.platform == "darwin":
        mac()
    else:
        raise SystemExit("Uniquement pour Windows et Mac.")
