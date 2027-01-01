"""Sucht neue Versionen der Mods und trägt sie ein.

python3 .github/updates.py PACKWIZ TEXTDATEI

PACKWIZ ist der Pfad zum Programm packwiz. In TEXTDATEI kommt die Beschreibung für den Pull Request,
sie wird nur angelegt, wenn es Updates gibt.

- Fertige Mods wechseln nur auf fertige Versionen. Wer schon eine Beta ist, bekommt auch neue Betas
- Sodium bekommt immer genau die Version, die Iris verlangt
- Mods mit `pin = true` bleiben, wie sie sind
- Fehlende Bibliotheken werden nur gemeldet
"""
import json
import re
import subprocess
import sys
import time
import tomllib
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from pruefen import MODRINTH, REPO, SODIUM, lade

STUFEN = {"release": 0, "beta": 1, "alpha": 2}
NAMEN = ["", "Beta", "Alpha"]
TESTADRESSE = "https://raw.githubusercontent.com/trollfaust/js-modpack/updates/pack.toml"


def hole(pfad):
    """Fragt Modrinth ab, bei Störungen bis zu dreimal. None, wenn es den Eintrag nicht gibt."""
    anfrage = urllib.request.Request(f"{MODRINTH}/{pfad}", headers={"User-Agent": "packwiz-pack-check"})
    for versuch in range(3):
        try:
            with urllib.request.urlopen(anfrage, timeout=30) as antwort:
                return json.load(antwort)
        except urllib.error.HTTPError as problem:
            if problem.code == 404:
                return None
            if versuch == 2:
                raise
        except OSError:
            if versuch == 2:
                raise
        time.sleep(10)


def stufe(version):
    return STUFEN.get(version["version_type"], 2)


def text(wert):
    """Macht fremden Text (Namen, Versionen) für die Beschreibung ungefährlich."""
    return re.sub(r"[\r\n|`<>\[\]@*]", " ", str(wert)).strip()


def waehle(mod, versionen, bisher, minecraft):
    """Gibt die Version, die der Mod bekommen soll, und die neueste überhaupt zurück."""

    def rang(version):
        # Wie packwiz: zuerst passend zur genauen Minecraft-Version, dann nach Datum
        return minecraft in version["game_versions"], datetime.fromisoformat(version["date_published"])

    neueste = max(versionen, key=rang)
    if not bisher:
        # Die eingetragene Version gibt es nicht mehr
        fertige = [version for version in versionen if stufe(version) == 0]
        return max(fertige or versionen, key=rang), neueste
    if rang(neueste) <= rang(bisher):
        neueste = bisher
    if mod.get("pin"):
        return bisher, neueste
    erlaubt = [version for version in versionen if stufe(version) <= stufe(bisher) and rang(version) > rang(bisher)]
    return max(erlaubt, key=rang, default=bisher), neueste


def trage_ein(pfad, version):
    """Ändert in der Datei des Mods nur Version und Download. side, pin und optional bleiben so."""
    datei = next((datei for datei in version["files"] if datei["primary"]), version["files"][0])
    if not datei["url"].startswith("https://cdn.modrinth.com/") or re.search(r"[/\\]", datei["filename"]):
        raise ValueError("ungewöhnliche Download-Adresse")
    inhalt = pfad.read_text(encoding="utf-8")
    for feld, wert in {
        "filename": datei["filename"],
        "url": datei["url"],
        "hash-format": "sha512",
        "hash": datei["hashes"]["sha512"],
        "version": version["id"],
    }.items():
        zeile = f"{feld} = {json.dumps(wert, ensure_ascii=False)}"
        inhalt, anzahl = re.subn(rf"^{feld} = .*$", lambda _: zeile, inhalt, flags=re.MULTILINE)
        if anzahl != 1:
            raise ValueError(f"{feld} steht {anzahl}-mal in {pfad.name}")
    tomllib.loads(inhalt)
    pfad.write_text(inhalt, encoding="utf-8", newline="\n")


def suche():
    """Trägt alle Updates ein. Gibt Zeilen für die Tabelle, Probleme und Hinweise zurück."""
    pack = lade("pack.toml")
    minecraft = pack["versions"]["minecraft"]
    erlaubt = [minecraft, *pack.get("options", {}).get("acceptable-game-versions", [])]
    filter_ = urllib.parse.urlencode({"loaders": '["fabric"]', "game_versions": json.dumps(erlaubt)})
    zeilen, probleme, hinweise = [], [], []

    mods = {}
    for pfad in sorted((REPO / "mods").glob("*.pw.toml")):
        mod = tomllib.loads(pfad.read_text(encoding="utf-8"))
        quelle = mod.get("update", {}).get("modrinth")
        if quelle:
            mods[quelle["mod-id"]] = {**mod, "pfad": pfad, "version": quelle["version"]}
        else:
            hinweise.append(f"**{text(mod['name'])}** kommt nicht von Modrinth, Updates bitte von Hand suchen")

    def frage(projekt):
        try:
            versionen = hole(f"project/{projekt}/version?{filter_}")
            bisher = next((v for v in versionen or [] if v["id"] == mods[projekt]["version"]), None)
            return versionen, bisher or hole(f"version/{mods[projekt]['version']}")
        except OSError as problem:
            return problem, None

    with ThreadPoolExecutor(4) as gleichzeitig:
        antworten = dict(zip(mods, gleichzeitig.map(frage, mods)))
    if mods and all(isinstance(versionen, Exception) for versionen, _ in antworten.values()):
        sys.exit("Modrinth ist nicht erreichbar, bitte später neu starten")

    ziele = {}
    for projekt, (versionen, bisher) in antworten.items():
        mod, name = mods[projekt], text(mods[projekt]["name"])
        if isinstance(versionen, Exception):
            probleme.append(f"**{name}** ließ sich nicht abfragen, Updates können fehlen")
        elif not versionen:
            probleme.append(f"**{name}** hat auf Modrinth keine Version für {' oder '.join(erlaubt)}")
        else:
            ziele[projekt] = (bisher, *waehle(mod, versionen, bisher, minecraft))

    # Sodium richtet sich nach Iris
    if SODIUM in ziele and not mods[SODIUM].get("pin"):
        bisher, _, neueste = ziele[SODIUM]
        for projekt, (_, ziel, _) in list(ziele.items()):
            for braucht in ziel["dependencies"]:
                verlangt = braucht["version_id"]
                if braucht["project_id"] != SODIUM or braucht["dependency_type"] != "required" or not verlangt:
                    continue
                version = next((v for v in antworten[SODIUM][0] if v["id"] == verlangt), None) or hole(f"version/{verlangt}")
                if version:
                    ziele[SODIUM] = (bisher, version, version)
                    if neueste["id"] != verlangt:
                        hinweise.append(
                            f"**Sodium** steht auf {text(version['version_number'])}, weil {text(mods[projekt]['name'])} "
                            f"genau diese Version verlangt. Neueste ist {text(neueste['version_number'])}"
                        )

    for projekt, (bisher, ziel, neueste) in ziele.items():
        mod, name = mods[projekt], text(mods[projekt]["name"])
        if neueste["id"] != ziel["id"]:
            grund = "festgehalten mit `pin = true`" if mod.get("pin") else "nicht übernommen"
            art = NAMEN[stufe(neueste)] or "fertige Version"
            hinweise.append(f"**{name}** {text(neueste['version_number'])} ({art}) ist da, {grund}")
        if ziel["id"] == mod["version"]:
            continue
        try:
            trage_ein(mod["pfad"], ziel)
        except (ValueError, KeyError, IndexError) as problem:
            probleme.append(f"**{name}** ließ sich nicht aktualisieren: {text(problem)}")
            continue
        alt = text(bisher["version_number"]) if bisher else "nicht mehr verfügbar"
        neu = text(ziel["version_number"]) + (f" ({NAMEN[stufe(ziel)]})" if stufe(ziel) else "")
        zeilen.append(f"| {name} | {alt} | {neu} | [ansehen](https://modrinth.com/mod/{projekt}/version/{ziel['id']}) |")

    return sorted(zeilen, key=str.lower), probleme, hinweise


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    packwiz, textdatei = sys.argv[1], Path(sys.argv[2])

    zeilen, probleme, hinweise = suche()
    if not zeilen:
        for zeile in probleme:
            print(f"::warning::{zeile}")
        for zeile in hinweise:
            print(f"::notice::{zeile}")
        print("Keine Updates gefunden")
        return

    subprocess.run([packwiz, "refresh"], cwd=REPO, check=True)
    pruefung = subprocess.run(
        [sys.executable, str(REPO / ".github" / "pruefen.py")], cwd=REPO, capture_output=True, text=True, encoding="utf-8"
    )
    gemeldet = re.findall(r"^::error::(.*)$", pruefung.stdout, re.MULTILINE)
    if pruefung.returncode and not gemeldet:
        gemeldet = ["Die Prüfung ist abgebrochen: " + (pruefung.stderr.strip().splitlines() or ["ohne Meldung"])[-1]]
    probleme += map(text, gemeldet)
    hinweise += map(text, re.findall(r"^::notice::(.*)$", pruefung.stdout, re.MULTILINE))

    teile = []
    if probleme:
        teile += ["## ⚠️ Probleme", "Vor dem Mergen klären:", "\n".join(f"- {zeile}" for zeile in probleme)]
    else:
        teile.append("✅ Die Prüfung hat keine Probleme gefunden.")
    teile += ["## Updates", "| Mod | Bisher | Neu | Änderungen |\n| --- | --- | --- | --- |\n" + "\n".join(zeilen)]
    if hinweise:
        teile += ["## Hinweise", "\n".join(f"- {zeile}" for zeile in hinweise)]
    teile += [
        "## Testen",
        f"Testinstanz in Prism mit dieser Adresse starten:\n```\n{TESTADRESSE}\n```",
        "Nach dem Mergen geht der neue Stand in der Nacht auf Montag live, oder sofort über den Workflow „Veröffentlichen“.",
        "Ein Update nicht gewollt: in der Datei des Mods `pin = true` eintragen und über `dev` nach `main` bringen.",
    ]
    textdatei.write_text("\n\n".join(teile) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(zeilen)} Updates, {len(probleme)} Probleme")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
