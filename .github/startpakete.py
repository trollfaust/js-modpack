"""Baut die Startpakete für die Launcher und die Webseite mit der Anleitung.

python3 .github/startpakete.py ZIEL

ZIEL/download/ bekommt die Startpakete, ZIEL die Webseite aus website/.
Minecraft- und Fabric-Version, Name und Mod-Liste kommen aus dem Pack. In den Startpaketen sind keine Mods,
die lädt packwiz beim ersten Start.
"""
import hashlib
import html
import json
import re
import shutil
import sys
import time
import tomllib
import urllib.request
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ADRESSE = "https://trollfaust.github.io/js-modpack/pack.toml"
BOOTSTRAP = "packwiz-installer-bootstrap.jar"
BOOTSTRAP_ADRESSE = f"https://github.com/packwiz/packwiz-installer-bootstrap/releases/download/v0.0.3/{BOOTSTRAP}"
BOOTSTRAP_SHA256 = "a8fbb24dc604278e97f4688e82d3d91a318b98efc08d5dbfcbcbcab6443d116c"
# So viele Sekunden wartet packwiz beim Start, falls man die optionalen Mods ändern will
WARTEZEIT = 5
STARTBEFEHL = f'"$INST_JAVA" -jar {BOOTSTRAP} -t {WARTEZEIT} {ADRESSE}'

# Die Namen stehen in den Download-Links und bleiben die ganze Season gleich
PRISM = "Just-Survival-S4-Prism-ATLauncher.zip"
MODRINTH = "Just-Survival-S4-Modrinth.mrpack"
CURSEFORGE = "Just-Survival-S4-CurseForge.zip"


def lade_bootstrap():
    """Lädt das kleine Startprogramm von packwiz und vergleicht die Prüfsumme."""
    for versuch in range(3):
        try:
            with urllib.request.urlopen(BOOTSTRAP_ADRESSE, timeout=30) as antwort:
                inhalt = antwort.read()
            break
        except OSError as problem:
            if versuch == 2:
                sys.exit(f"{BOOTSTRAP} ließ sich nicht laden: {problem}")
            time.sleep(10)
    if hashlib.sha256(inhalt).hexdigest() != BOOTSTRAP_SHA256:
        sys.exit(f"Die Prüfsumme von {BOOTSTRAP} stimmt nicht")
    return inhalt


def packe(ziel, dateien):
    """Schreibt eine ZIP. Mit festem Datum, damit gleicher Inhalt immer die gleiche Datei ergibt."""
    with zipfile.ZipFile(ziel, "w") as archiv:
        for name, inhalt in dateien.items():
            if not isinstance(inhalt, (bytes, str)):
                inhalt = json.dumps(inhalt, indent=2, ensure_ascii=False) + "\n"
            eintrag = zipfile.ZipInfo(name, (2027, 1, 1, 0, 0, 0))
            eintrag.external_attr = 0o644 << 16
            archiv.writestr(eintrag, inhalt, zipfile.ZIP_DEFLATED)


def baue_pakete(pack, ordner):
    name, version = pack["name"], pack["version"]
    minecraft, fabric = pack["versions"]["minecraft"], pack["versions"]["fabric"]
    bootstrap = lade_bootstrap()
    # Batch-Dateien brauchen die Zeilenenden von Windows
    update = (REPO / "startpakete" / "Modpack-Update.bat").read_text(encoding="ascii")
    update = update.replace("{{OPTIONEN}}", f"-t {WARTEZEIT} {ADRESSE}").replace("\n", "\r\n").encode("ascii")
    ordner.mkdir(parents=True, exist_ok=True)

    # instance.cfg im alten Format, sonst kommt der Startbefehl im ATLauncher kaputt an
    packe(ordner / PRISM, {
        "instance.cfg": f"InstanceType=OneSix\nname={name}\niconKey=default\n"
                        f"OverrideCommands=true\nPreLaunchCommand={STARTBEFEHL}\n",
        "mmc-pack.json": {
            "components": [
                {"uid": "net.minecraft", "version": minecraft, "important": True},
                {"uid": "net.fabricmc.intermediary", "version": minecraft, "dependencyOnly": True},
                {"uid": "net.fabricmc.fabric-loader", "version": fabric},
            ],
            "formatVersion": 1,
        },
        f".minecraft/{BOOTSTRAP}": bootstrap,
    })
    packe(ordner / MODRINTH, {
        "modrinth.index.json": {
            "formatVersion": 1,
            "game": "minecraft",
            "versionId": version,
            "name": name,
            "files": [],
            "dependencies": {"minecraft": minecraft, "fabric-loader": fabric},
        },
        f"overrides/{BOOTSTRAP}": bootstrap,
        "overrides/Modpack-Update.bat": update,
    })
    packe(ordner / CURSEFORGE, {
        "manifest.json": {
            "minecraft": {"version": minecraft, "modLoaders": [{"id": f"fabric-{fabric}", "primary": True}]},
            "manifestType": "minecraftModpack",
            "manifestVersion": 1,
            "name": name,
            "version": version,
            "author": pack["author"],
            "files": [],
            "overrides": "overrides",
        },
        f"overrides/{BOOTSTRAP}": bootstrap,
        "overrides/Modpack-Update.bat": update,
    })


def baue_webseite(pack, ziel):
    texte = tomllib.loads((REPO / "website" / "mods.toml").read_text(encoding="utf-8"))
    fest, optional, bibliotheken = [], [], []
    for pfad in (REPO / "mods").glob("*.pw.toml"):
        mod = tomllib.loads(pfad.read_text(encoding="utf-8"))
        if mod["side"] == "server":
            continue
        name, wahl = mod["name"], mod.get("option", {})
        if wahl.get("optional"):
            optional.append((name, wahl.get("description", "")))
        elif text := texte.get(pfad.name.removesuffix(".pw.toml")):
            fest.append((name, text))
        else:
            bibliotheken.append(name)

    def liste(mods):
        zeilen = [f"<div><dt>{html.escape(name)}</dt><dd>{html.escape(text)}</dd></div>" for name, text in mods]
        return "\n".join(sorted(zeilen, key=str.lower))

    werte = {
        "MINECRAFT": html.escape(pack["versions"]["minecraft"]),
        "NAME": html.escape(pack["name"]),
        "WARTEZEIT": str(WARTEZEIT),
        "STARTBEFEHL": html.escape(STARTBEFEHL),
        "PRISM": PRISM,
        "MODRINTH": MODRINTH,
        "CURSEFORGE": CURSEFORGE,
        "FESTE_MODS": liste(fest),
        "OPTIONALE_MODS": liste(optional),
        "BIBLIOTHEKEN": html.escape(", ".join(sorted(bibliotheken, key=str.lower))),
    }
    quelle = REPO / "website"
    shutil.copytree(quelle, ziel, dirs_exist_ok=True, ignore=shutil.ignore_patterns("mods.toml"))
    for pfad in quelle.rglob("*.html"):
        seite = re.sub(r"\{\{(\w+)\}\}", lambda treffer: werte[treffer[1]], pfad.read_text(encoding="utf-8"))
        (ziel / pfad.relative_to(quelle)).write_text(seite, encoding="utf-8", newline="\n")


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    ziel = Path(sys.argv[1])
    pack = tomllib.loads((REPO / "pack.toml").read_text(encoding="utf-8"))
    baue_pakete(pack, ziel / "download")
    baue_webseite(pack, ziel)
    print(f"Startpakete und Webseite für Minecraft {pack['versions']['minecraft']} gebaut")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
