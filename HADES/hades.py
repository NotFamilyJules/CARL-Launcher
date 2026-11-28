import hashlib
import os
import shutil
import subprocess
from filecmp import cmp
from pathlib import Path
from tempfile import TemporaryDirectory, mkdtemp
from tkinter import filedialog
from zipfile import ZipFile, is_zipfile


def find_hades():
    steamapps = Path("C:/Program Files (x86)/Steam/steamapps")
    manifest = steamapps / "appmanifest_1145360.acf"

    if not manifest.is_file():
        return None

    for line in manifest.read_text(encoding="utf-8-sig").splitlines():
        if '"installdir"' in line:
            folder = line.split('"')[-2]
            path = steamapps / "common" / folder

            if (path / "Content").is_dir():
                return path

    return None


def configure_client(source):
    source = source.replace(
        "args = parser.parse_args()",
        'args = parser.parse_args([] if sys.argv[1:] == ["Hades Client"] else None)',
    )
    source = source.replace(
        'styx_scribe_path = settings.get_settings()',
        'styx_scribe_path = os.getenv("CARL_STYX_SCRIBE") or settings.get_settings()',
    )
    source = source.replace(
        '    thr.start()',
        '    if os.getenv("CARL_SERVER"):\n'
        '        subsume.args.extend(["/FullScreen=false", "/NoBorder=false", "/X=1280", "/Y=720"])\n'
        '    thr.start()',
    )
    return source.replace(
        '        ctx.server_task =',
        '        if os.getenv("CARL_SERVER"):\n'
        '            ctx.username = os.environ["CARL_SLOT"]\n'
        '            ctx.server_address = os.environ["CARL_SERVER"]\n'
        '        ctx.server_task =',
    )


def install_client(archipelago):
    original = Path(__file__).with_name("hades.apworld")
    installed = archipelago / "custom_worlds/hades.apworld"
    for other in installed.parent.glob("*.apworld"):
        if other != installed and is_zipfile(other):
            with ZipFile(other) as archive:
                if "hades/__init__.py" in archive.namelist():
                    raise ValueError(f"Move the extra Hades APWorld outside custom_worlds and retry: {other}")
    release_hash = "bbf210a05d6f8cce322db23dc50befda2b0ee7b432e65c8380777e62ae3b050f"
    if installed.is_file():
        installed_hash = hashlib.sha256(installed.read_bytes()).hexdigest()
        if installed_hash == "b4346e96d34a72548572d248136f7b6794e74ff6933f1b9a7a9feeee461ae423":
            return
    if hashlib.sha256(original.read_bytes()).hexdigest() != release_hash:
        raise ValueError("CARL needs Polycosmos 0.16.3")

    installed.parent.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=installed.parent) as folder:
        updated = Path(folder) / original.name
        with ZipFile(original) as src, ZipFile(updated, "w") as dst:
            for entry in src.infolist():
                data = src.read(entry)
                if entry.filename == "hades/Client.py":
                    data = configure_client(data.decode("utf-8")).encode("utf-8")
                dst.writestr(entry, data)

        if installed.is_file():
            backups = archipelago / "CARL-backups"
            backups.mkdir(exist_ok=True)
            backup = Path(mkdtemp(prefix="Hades-", dir=backups))
            shutil.copy2(installed, backup / installed.name)
        updated.replace(installed)


def install(hades_path, archipelago):
    source = Path(__file__).resolve().parent
    content = hades_path / "Content"
    main_script = content / "Scripts/Main.lua"
    if not main_script.is_file() or not (hades_path / "x64/Hades.exe").is_file():
        raise ValueError("CARL couldn't verify Hades.")
    if not (archipelago / "ArchipelagoLauncher.exe").is_file():
        raise ValueError("CARL couldn't find Archipelago.")
    mods = content / "Mods"
    scribe = source / "StyxScribeWTREPL"
    packages = {
        "Polycosmos": source / "Polycosmos",
        "ModUtil": source / "SGG_Modding-ModUtil-2.10.1",
        "StyxScribe": scribe / "Content/Mods/StyxScribe",
        "StyxScribeShared": scribe / "Content/Mods/StyxScribeShared",
    }
    for manifest in mods.rglob("modfile.txt"):
        for name, package in packages.items():
            if manifest.parent == mods / name:
                continue
            if manifest.parent.name.lower() == name.lower() or cmp(manifest, package / "modfile.txt", shallow=False):
                raise ValueError(f"Move the extra {name} folder outside Content/Mods and retry: {manifest.parent}")

    install_client(archipelago)
    files = [(scribe / "StyxScribe.py", hades_path / "StyxScribe.py"),
             (source / "modimporter.exe", content / "modimporter.exe")]
    for name, package in packages.items():
        for file in package.rglob("*"):
            if file.is_file():
                files.append((file, mods / name / file.relative_to(package)))

    pending = content / ".carl-import-pending"
    backup = None
    for file, destination in files:
        if destination.is_file():
            if cmp(file, destination, shallow=False):
                continue
            if backup is None:
                backups = hades_path / "CARL-backups"
                backups.mkdir(exist_ok=True)
                backup = Path(mkdtemp(prefix="Mods-", dir=backups))
            saved = backup / destination.relative_to(hades_path)
            saved.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(destination, saved)
        pending.touch()
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(file, destination)

    if pending.exists() or "Polycosmos" not in main_script.read_text(encoding="utf-8-sig"):
        subprocess.run([content / "modimporter.exe"], cwd=content, input=b"\n", check=True)
        pending.unlink(missing_ok=True)


def play(address, name, archipelago):
    hades_path = find_hades()
    if hades_path is None:
        folder = filedialog.askdirectory(title="Where is Hades?")
        if not folder:
            return "CARL couldn't verify Hades."
        hades_path = Path(folder)

    install(hades_path, archipelago)
    env = os.environ.copy()
    env["CARL_SERVER"] = address
    env["CARL_SLOT"] = name
    env["CARL_STYX_SCRIBE"] = (hades_path / "StyxScribe.py").as_posix()
    subprocess.Popen([archipelago / "ArchipelagoLauncher.exe", "Hades Client"], cwd=archipelago, env=env)
    return "CARL is connecting to Hades..."
