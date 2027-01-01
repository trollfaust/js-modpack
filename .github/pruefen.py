"""Prüft das Modpack.

python3 .github/pruefen.py                   Dateien und Mods prüfen
python3 .github/pruefen.py --kopieren ZIEL   Nur Dateien prüfen und alles, was veröffentlicht wird, nach ZIEL kopieren
"""
import hashlib
import json
import shutil
import subprocess
import sys
import time
import tomllib
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
MODRINTH = "https://api.modrinth.com/v2"
SODIUM = "AANobbMI"

fehler = []
hinweise = []


def lade(pfad):
    return tomllib.loads((REPO / pfad).read_text(encoding="utf-8"))


def pruefsumme(pfad, verfahren):
    return hashlib.new(verfahren, (REPO / pfad).read_bytes()).hexdigest()


def pruefe_dateien():
    """Passen pack.toml und index.toml zu den Dateien? Gibt die Liste der Dateien im Pack zurück."""
    pack = lade("pack.toml")
    index_datei = pack["index"]["file"]
    if pruefsumme(index_datei, pack["index"]["hash-format"]) != pack["index"]["hash"]:
        fehler.append(f"Die Prüfsumme von {index_datei} stimmt nicht, bitte `packwiz refresh` ausführen")

    index = lade(index_datei)
    dateien = []
    for eintrag in index["files"]:
        datei = eintrag["file"]
        dateien.append(datei)
        if not (REPO / datei).is_file():
            fehler.append(f"{datei} steht in {index_datei}, fehlt aber im Repo, bitte `packwiz refresh` ausführen")
        elif pruefsumme(datei, eintrag.get("hash-format", index["hash-format"])) != eintrag["hash"]:
            fehler.append(f"{datei} wurde geändert, bitte `packwiz refresh` ausführen")

    for ordner in ("mods", "config"):
        for pfad in sorted((REPO / ordner).rglob("*")):
            datei = pfad.relative_to(REPO).as_posix()
            if pfad.is_file() and datei not in dateien:
                fehler.append(f"{datei} fehlt in {index_datei}, bitte `packwiz refresh` ausführen")

    im_repo = subprocess.run(
        ["git", "ls-files", "-z"], cwd=REPO, capture_output=True, text=True, encoding="utf-8", check=True
    ).stdout.split("\0")
    for datei in im_repo:
        if datei.lower().endswith(".jar"):
            fehler.append(f"{datei} ist eine Mod-Datei und gehört nicht ins Repo")

    return [index_datei, *dateien]


def modrinth(pfad, ids):
    """Fragt mehrere Einträge auf einmal ab, bei Störungen bis zu dreimal."""
    adresse = f"{MODRINTH}/{pfad}?ids={urllib.parse.quote(json.dumps(sorted(ids)))}"
    anfrage = urllib.request.Request(adresse, headers={"User-Agent": "packwiz-pack-check"})
    for versuch in range(3):
        try:
            with urllib.request.urlopen(anfrage, timeout=30) as antwort:
                return {eintrag["id"]: eintrag for eintrag in json.load(antwort)}
        except (urllib.error.URLError, TimeoutError) as problem:
            if versuch == 2:
                sys.exit(f"Modrinth ist nicht erreichbar, bitte später neu starten: {problem}")
            time.sleep(10)


def pruefe_mods():
    """Passen Minecraft-Version, Bibliotheken und Sodium zusammen?"""
    pack = lade("pack.toml")
    erlaubt = {pack["versions"]["minecraft"], *pack.get("options", {}).get("acceptable-game-versions", [])}

    mods = {}
    for pfad in sorted((REPO / "mods").glob("*.pw.toml")):
        mod = tomllib.loads(pfad.read_text(encoding="utf-8"))
        if mod.get("side") not in ("both", "client", "server"):
            fehler.append(f"{mod['name']}: side muss both, client oder server sein")
        quelle = mod.get("update", {}).get("modrinth")
        if quelle:
            mods[quelle["mod-id"]] = {**mod, "version": quelle["version"]}
        else:
            hinweise.append(f"{mod['name']} kommt nicht von Modrinth und wird nicht weiter geprüft")

    versionen = modrinth("versions", {mod["version"] for mod in mods.values()})
    fehlend = []
    for mod in mods.values():
        name = mod["name"]
        version = versionen.get(mod["version"])
        if not version:
            fehler.append(f"{name}: Diese Version gibt es auf Modrinth nicht mehr")
            continue
        if not erlaubt & set(version["game_versions"]):
            fehler.append(f"{name}: {version['version_number']} ist nicht für {' oder '.join(sorted(erlaubt))}")

        for braucht in version["dependencies"]:
            projekt = braucht["project_id"]
            anderer = mods.get(projekt)
            if braucht["dependency_type"] == "incompatible" and anderer and not braucht["version_id"]:
                fehler.append(f"{name} verträgt sich nicht mit {anderer['name']}")
            if braucht["dependency_type"] != "required" or not projekt:
                continue
            if not anderer:
                fehlend.append((name, projekt))
                continue
            if anderer["side"] not in ("both", mod["side"]):
                fehler.append(f"{name} ({mod['side']}) braucht {anderer['name']}, das ist aber nur für {anderer['side']}")
            if anderer.get("option", {}).get("optional") and not mod.get("option", {}).get("optional"):
                fehler.append(f"{name} ist immer dabei und braucht {anderer['name']}, das ist aber optional")
            if braucht["version_id"] and braucht["version_id"] != anderer["version"]:
                text = f"{name} verlangt eine andere Version von {anderer['name']}"
                (fehler if projekt == SODIUM else hinweise).append(text)

    if fehlend:
        projekte = modrinth("projects", {projekt for _, projekt in fehlend})
        for name, projekt in fehlend:
            fehler.append(f"{name} braucht {projekte.get(projekt, {}).get('title', projekt)}, das fehlt im Pack")

    return len(mods)


def main():
    kopieren = len(sys.argv) == 3 and sys.argv[1] == "--kopieren"
    if len(sys.argv) > 1 and not kopieren:
        sys.exit(__doc__)

    dateien = pruefe_dateien()
    anzahl = None if kopieren else pruefe_mods()

    for text in hinweise:
        print(f"::notice::{text}")
    for text in fehler:
        print(f"::error::{text}")
    if fehler:
        sys.exit(1)

    if kopieren:
        ziel = Path(sys.argv[2])
        for datei in ["pack.toml", *dateien]:
            (ziel / datei).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(REPO / datei, ziel / datei)
        print(f"Alles in Ordnung, {len(dateien) + 1} Dateien kopiert")
    else:
        print(f"Alles in Ordnung, {anzahl} Mods geprüft")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
