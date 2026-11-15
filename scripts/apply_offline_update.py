"""Apply an ORVYN update with the installed Python and standard library."""

import argparse
import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import sqlite3
import sys
import zipfile
from pathlib import Path


DESKTOP = "orvyn-studio.exe"
METADATA = (
    "engine/models/manifest.json",
    "engine/models/downloadable-models.json",
    "engine/models/editor-runtime.json",
)
UPDATE_DIR = ".orvyn-update"
MAX_PAYLOAD = 96 * 1024**2


class UpdateError(Exception):
    pass


def version(value):
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", value):
        raise UpdateError("This ORVYN version is unsupported by the update installer.")
    return tuple(map(int, value.split(".")))


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def target(root, name):
    allowed = name == DESKTOP or re.fullmatch(
        r"engine/(?:(?:backend|scripts)/[A-Za-z0-9_]+\.py|"
        r"workflows/[A-Za-z0-9_-]+\.json|docs/[A-Za-z0-9_-]+\.md)", name
    )
    if not allowed:
        raise UpdateError("The package contains a path outside the updateable app files.")
    path = root / name
    if path.resolve() != path:
        raise UpdateError("An app path points outside its expected location.")
    return path


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def check_installation(app, old_version, manifest):
    if manifest["format"] != 1 or not version(manifest["minimum"]) <= version(old_version) <= version(manifest["version"]):
        raise UpdateError("This update is for a different ORVYN release. Use the matching update or full offline installer.")
    config = load_json(app / "runtime-location.json")
    ready = load_json(app / "engine/runtime-ready.json")
    if config.get("workspace") != "engine" or not ready.get("installed") or not ready.get("offline"):
        raise UpdateError("Install ORVYN with the complete offline kit before applying this update.")
    for name in METADATA:
        if digest(app / name) != manifest["engine"][name]:
            raise UpdateError("The installed engine differs from this update. Use the matching full offline kit.")


@contextlib.contextmanager
def open_update(bundle):
    with zipfile.ZipFile(bundle) as outer:
        if "update.zip" not in outer.namelist():
            yield outer
            return
        if outer.getinfo("update.zip").file_size > MAX_PAYLOAD:
            raise UpdateError("This file is too large for an ORVYN app update.")
        # The desktop reads only the payload; it never launches scripts from the selected ZIP.
        with zipfile.ZipFile(io.BytesIO(outer.read("update.zip"))) as archive:
            yield archive


def read_manifest(app, archive, key=None):
    if archive.getinfo("update.json").file_size > 64 * 1024:
        raise UpdateError("The update manifest is too large.")
    metadata = archive.read("update.json")
    if key:
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

        try:
            if archive.getinfo("update.sig").file_size != 64:
                raise InvalidSignature()
            Ed25519PublicKey.from_public_bytes(bytes.fromhex(key)).verify(archive.read("update.sig"), metadata)
        except (InvalidSignature, KeyError, ValueError) as error:
            raise UpdateError("ORVYN could not verify the update signature. Use the ZIP sent by the release owner.") from error
    manifest = json.loads(metadata)
    files = manifest["files"]
    expected = {"update.json", *files}
    if "update.sig" in archive.namelist():
        expected.add("update.sig")
    if DESKTOP not in files or sorted(archive.namelist()) != sorted(expected):
        raise UpdateError("The update package is incomplete.")
    for name in files:
        target(app, name)
    if sum(archive.getinfo(name).file_size for name in files) > MAX_PAYLOAD:
        raise UpdateError("This file contains more data than an ORVYN app update can install.")
    return manifest


def check_jobs(app):
    database = app / "engine/data/orvyn.db"
    if not database.is_file():
        return
    with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True, timeout=2) as connection:
        active = connection.execute(
            "SELECT 1 FROM jobs WHERE json_extract(body, '$.state') "
            "IN ('running', 'queued', 'preparing', 'cancelling') LIMIT 1"
        ).fetchone()
    if active:
        raise UpdateError("Finish or cancel the active jobs in Render Queue before updating.")


@contextlib.contextmanager
def update_lock(app):
    import msvcrt

    path = app / ".orvyn-update.lock"
    if path.resolve() != path:
        raise UpdateError("The updater lock path is invalid.")
    with path.open("a+b") as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as error:
            raise UpdateError("Another ORVYN update is already running.") from error
        try:
            yield
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


def check_idle(app):
    # Use the dependency shipped with the installed engine. No system Python or pip is needed.
    sys.path.insert(0, str(app / "engine/.venv/Lib/site-packages"))
    import psutil

    engine = app / "engine"
    executables = {app / DESKTOP, app / UPDATE_DIR / "held.exe"}
    for process in psutil.process_iter(["exe"]):
        executable = process.info["exe"]
        if process.pid == os.getpid() or not executable:
            continue
        path = Path(executable)
        if path in executables or path.is_relative_to(engine):
            raise UpdateError("Finish any renders, quit ORVYN (including its tray icon), then run this update again.")


def write_journal(path, entries):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(entries, stream)
        stream.flush()
        os.fsync(stream.fileno())


def clean_stage(stage):
    if stage.name != UPDATE_DIR or stage.resolve() != stage:
        raise UpdateError("The update staging directory is invalid.")
    if stage.exists():
        shutil.rmtree(stage)


def restore(app, stage, journal):
    entries = load_json(journal)
    if (stage / "held.exe").is_file():
        for name in sorted(entries, key=lambda name: name == DESKTOP):
            path = target(app, name)
            if entries[name]:
                restored = stage / "restore.tmp"
                shutil.copy2(stage / "backup" / name, restored)
                os.replace(restored, path)
            else:
                path.unlink(missing_ok=True)
    journal.unlink()


def apply_update(app, bundle, old_version, key=None):
    app = app.resolve(strict=True)
    stage = app / UPDATE_DIR
    journal = stage / "journal.json"
    if stage.resolve() != stage:
        raise UpdateError("The update staging directory is invalid.")
    with open_update(bundle) as archive:
        manifest = read_manifest(app, archive, key)
        check_installation(app, old_version, manifest)
        check_idle(app)
        if journal.exists():
            restore(app, stage, journal)
        clean_stage(stage)
        if not (app / DESKTOP).is_file():
            raise UpdateError("ORVYN Studio was not found. Run the full offline installer first.")

        files = manifest["files"]
        changed = {}
        for name, checksum in files.items():
            path = target(app, name)
            if not path.is_file() or digest(path) != checksum:
                changed[name] = path.is_file()
        if not changed:
            return "This update is already installed."
        # Keep the entry point unavailable until all changed engine files are ready.
        changed[DESKTOP] = True
        required = sum(archive.getinfo(name).file_size for name in changed)
        required += sum((app / name).stat().st_size for name, exists in changed.items() if exists)
        if shutil.disk_usage(app).free < required + 16 * 1024**2:
            raise UpdateError("Free some disk space and run the update again.")

        stage.mkdir()
        try:
            for name in changed:
                incoming = stage / "incoming" / name
                incoming.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(name) as source, incoming.open("wb") as output:
                    shutil.copyfileobj(source, output)
                if digest(incoming) != files[name]:
                    raise UpdateError("An update file failed verification. Get a fresh copy of the update.")
                if changed[name]:
                    backup = stage / "backup" / name
                    backup.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(app / name, backup)
            # Publish a complete recovery record before changing anything.
            write_journal(stage / "pending.json", changed)
            os.replace(stage / "pending.json", journal)
            os.replace(app / DESKTOP, stage / "held.exe")
            try:
                check_idle(app)
            except UpdateError:
                os.replace(stage / "held.exe", app / DESKTOP)
                journal.unlink()
                raise
            for name in sorted(changed, key=lambda name: name == DESKTOP):
                path = target(app, name)
                path.parent.mkdir(parents=True, exist_ok=True)
                os.replace(stage / "incoming" / name, path)
            journal.unlink()
        except Exception as error:
            if journal.exists():
                try:
                    restore(app, stage, journal)
                except OSError as recovery_error:
                    raise UpdateError("The update was interrupted. Close ORVYN and rerun this updater to recover.") from recovery_error
            if isinstance(error, OSError):
                raise UpdateError("Windows could not replace an ORVYN file. Quit ORVYN and rerun the updater.") from error
            raise
        finally:
            if not journal.exists():
                clean_stage(stage)
        return "Update complete. Open ORVYN Studio from Start."


def main():
    import winreg

    parser = argparse.ArgumentParser()
    parser.add_argument("app", type=Path)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("--key")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--wait-for", type=int)
    args = parser.parse_args()
    app = args.app.resolve()

    def report(message, failed=False):
        print(message)
        if args.wait_for:
            (app / "offline-update.log").write_text(message + "\n", encoding="utf-8")
            if failed:
                import ctypes
                ctypes.windll.user32.MessageBoxW(None, message, "ORVYN Studio Update", 0x10)
            if (app / DESKTOP).is_file():
                os.startfile(app / DESKTOP)

    try:
        key_path = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\ORVYN Studio"
        access = winreg.KEY_QUERY_VALUE | winreg.KEY_SET_VALUE | winreg.KEY_WOW64_64KEY
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, access) as key:
            registered = Path(winreg.QueryValueEx(key, "InstallLocation")[0].strip('"')).resolve()
            if not registered.samefile(app):
                raise UpdateError("ORVYN's registered installation differs from the selected location.")
            app = registered
            sys.path.insert(0, str(app / "engine/.venv/Lib/site-packages"))
            if args.wait_for:
                import psutil
                try:
                    process = psutil.Process(args.wait_for)
                    if Path(process.exe()) == app / DESKTOP:
                        process.wait(timeout=25)
                except psutil.NoSuchProcess:
                    pass
                except psutil.TimeoutExpired as error:
                    raise UpdateError("ORVYN is still open. Close it and try the update file again.") from error
            with update_lock(registered):
                installed = winreg.QueryValueEx(key, "DisplayVersion")[0]
                with open_update(args.bundle) as archive:
                    manifest = read_manifest(app, archive, args.key)
                    release = manifest["version"]
                    if args.check:
                        check_installation(app, installed, manifest)
                        check_jobs(app)
                        for name, checksum in manifest["files"].items():
                            with archive.open(name) as item:
                                if hashlib.file_digest(item, "sha256").hexdigest() != checksum:
                                    raise UpdateError("An update file failed verification. Get a fresh copy of the update.")
                        return
                if args.wait_for:
                    check_jobs(app)
                message = apply_update(registered, args.bundle, installed, args.key)
                winreg.SetValueEx(key, "DisplayVersion", 0, winreg.REG_SZ, release)
        report(message)
    except UpdateError as error:
        report(str(error), failed=True)
        sys.exit(1)
    except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile, sqlite3.Error) as error:
        if isinstance(error, FileNotFoundError):
            report("An ORVYN installation or update file is missing. Check both files and try again.", failed=True)
        else:
            report("The update package or installed engine could not be read. Get a fresh copy of the update.", failed=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
