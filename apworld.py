import hashlib
import json
import shutil
from filecmp import cmp
from http.client import HTTPException
from pathlib import Path
from tempfile import TemporaryDirectory, mkdtemp
from tkinter import messagebox
from urllib.request import urlopen


CACHE = Path(__file__).resolve().parent / "data/APWorlds"


def latest_release(repo, bundled, *names):
    cache = CACHE / repo.split("/")[-1]
    current = cache / "current.txt"
    try:
        with urlopen(f"https://api.github.com/repos/{repo}/releases/latest", timeout=10) as response:
            assets = {a["name"]: a for a in json.load(response)["assets"]}
        if any(name not in assets for name in names):
            raise ValueError(f"The latest {repo} release is missing a required download.")
        folder = cache / "-".join(str(assets[name]["id"]) for name in names)
        folder.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=cache) as temp:
            for name in names:
                asset = assets[name]
                target = folder / name
                digest = asset["digest"]
                if target.is_file() and "sha256:" + hashlib.sha256(target.read_bytes()).hexdigest() == digest:
                    continue
                with urlopen(asset["browser_download_url"], timeout=30) as response:
                    data = response.read()
                if "sha256:" + hashlib.sha256(data).hexdigest() != digest:
                    raise ValueError(f"Download verification failed for {name}.")
                (Path(temp) / name).write_bytes(data)
            for download in Path(temp).iterdir():
                download.replace(folder / download.name)
            marker = Path(temp) / current.name
            marker.write_text(folder.name)
            marker.replace(current)
        return folder
    except (OSError, HTTPException) as error:
        fallback = cache / current.read_text() if current.is_file() else bundled
        kind = "bundled" if fallback == bundled else "cached"
        if not messagebox.askyesno("APWorld update", f"Could not update {names[0]}: {error}\nUse the {kind} release?"):
            raise ValueError("APWorld update cancelled.") from error
        return fallback


def install_world(source, archipelago):
    world = archipelago / "custom_worlds" / source.name
    if world.is_file() and cmp(source, world, shallow=False):
        return
    world.parent.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=world.parent) as temp:
        updated = Path(temp) / world.name
        shutil.copy2(source, updated)
        if world.exists():
            backups = archipelago / "CARL-backups"
            backups.mkdir(exist_ok=True)
            backup = Path(mkdtemp(prefix=world.stem + "-", dir=backups))
            shutil.copy2(world, backup / world.name)
        updated.replace(world)
