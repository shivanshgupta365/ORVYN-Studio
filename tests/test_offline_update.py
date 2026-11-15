import hashlib
import json
import os
import sqlite3
import zipfile

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from scripts import apply_offline_update as update


@pytest.fixture
def installation(tmp_path):
    app = tmp_path / "ORVYN Studio"
    original = {
        "orvyn-studio.exe": b"original desktop",
        "runtime-location.json": b'{"workspace":"engine"}',
        "engine/runtime-ready.json": b'{"installed":true,"offline":true}',
        "engine/backend/main.py": b"old engine",
        "engine/data/orvyn.db": b"private project database",
        "engine/data/exports/film.mp4": b"rendered film",
        "engine/models/cache/weight.safetensors": b"reused model weights",
        **{name: b"pinned model metadata" for name in update.METADATA},
    }
    for name, content in original.items():
        path = app / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    return app, original


def package(app, files, *, incorrect_hash=None, signing_key=None, tamper=False):
    manifest = {
        "format": 1,
        "minimum": "0.1.0",
        "version": "0.1.1",
        "engine": {name: update.digest(app / name) for name in update.METADATA},
        "files": {name: hashlib.sha256(content).hexdigest() for name, content in files.items()},
    }
    if incorrect_hash:
        manifest["files"][incorrect_hash] = "0" * 64
    path = app.parent / "update.zip"
    with zipfile.ZipFile(path, "w") as archive:
        metadata = json.dumps(manifest).encode()
        archive.writestr("update.json", metadata + (b" " if tamper else b""))
        if signing_key:
            archive.writestr("update.sig", signing_key.sign(metadata))
        for name, content in files.items():
            archive.writestr(name, content)
    return path


PAYLOAD = {
    "orvyn-studio.exe": b"updated desktop",
    "engine/backend/main.py": b"updated engine",
    "engine/backend/new_stage.py": b"new engine module",
}


def assert_files(app, expected):
    for name, content in expected.items():
        assert (app / name).read_bytes() == content, name


def test_applies_and_reapplies_without_replacing_project_or_model_files(installation):
    app, original = installation
    model = app / "engine/models/cache/weight.safetensors"
    external = app.parent / "original-weight.safetensors"
    os.link(model, external)
    bundle = package(app, PAYLOAD)
    assert "Update complete" in update.apply_update(app, bundle, "0.1.0")
    assert_files(app, {**original, **PAYLOAD})
    assert os.path.samefile(model, external)
    assert "already installed" in update.apply_update(app, bundle, "0.1.1")
    assert not (app / update.UPDATE_DIR).exists()


def test_invalid_package_cannot_change_data_or_app(installation):
    app, original = installation
    forbidden = "engine/data/orvyn.db"
    bundle = package(app, {**PAYLOAD, forbidden: b"replacement database"})
    with pytest.raises(update.UpdateError, match="outside"):
        update.apply_update(app, bundle, "0.1.0")
    bundle = package(app, PAYLOAD, incorrect_hash="engine/backend/main.py")
    with pytest.raises(update.UpdateError, match="failed verification"):
        update.apply_update(app, bundle, "0.1.0")
    assert_files(app, original)


def test_incompatible_engine_and_downgrade_refused(installation):
    app, original = installation
    bundle = package(app, PAYLOAD)
    with pytest.raises(update.UpdateError, match="different ORVYN release"):
        update.apply_update(app, bundle, "0.1.2")
    changed = update.METADATA[0]
    (app / changed).write_bytes(b"different engine")
    with pytest.raises(update.UpdateError, match="engine differs"):
        update.apply_update(app, bundle, "0.1.0")
    assert_files(app, {**original, changed: b"different engine"})


def test_locked_file_rolls_back_and_retry_works(installation, monkeypatch):
    app, original = installation
    bundle = package(app, PAYLOAD)
    replace = os.replace

    def fail_new_stage(source, destination):
        if source.name == "new_stage.py":
            raise PermissionError("Test held file")
        return replace(source, destination)

    with monkeypatch.context() as patch:
        patch.setattr(update.os, "replace", fail_new_stage)
        with pytest.raises(update.UpdateError, match="could not replace"):
            update.apply_update(app, bundle, "0.1.0")
    assert_files(app, original)
    assert not (app / "engine/backend/new_stage.py").exists()
    assert "Update complete" in update.apply_update(app, bundle, "0.1.0")


def test_recovers_interrupted_file_set_before_applying_again(installation, monkeypatch):
    app, original = installation
    bundle = package(app, PAYLOAD)
    replace = os.replace

    def stop_during_update(source, destination):
        if source.name == "new_stage.py":
            raise KeyboardInterrupt()
        return replace(source, destination)

    with monkeypatch.context() as patch:
        patch.setattr(update.os, "replace", stop_during_update)
        with pytest.raises(KeyboardInterrupt):
            update.apply_update(app, bundle, "0.1.0")
    assert not (app / "orvyn-studio.exe").exists()
    assert (app / update.UPDATE_DIR / "journal.json").is_file()
    assert "Update complete" in update.apply_update(app, bundle, "0.1.0")
    assert_files(app, {**original, **PAYLOAD})
    assert not (app / update.UPDATE_DIR).exists()


def test_signed_desktop_update_ignores_launcher_and_rejects_tampering(installation):
    app, original = installation
    private = Ed25519PrivateKey.generate()
    pin = private.public_key().public_bytes_raw().hex()
    outer = app.parent / "desktop.zip"

    untrusted = package(app, PAYLOAD, signing_key=private, tamper=True)
    with pytest.raises(update.UpdateError, match="signature"):
        update.apply_update(app, untrusted, "0.1.0", pin)
    assert_files(app, original)

    inner = package(app, PAYLOAD, signing_key=private)
    with zipfile.ZipFile(outer, "w") as archive:
        archive.write(inner, "update.zip")
        archive.writestr("apply.py", 'raise RuntimeError("must never run")')
    assert "Update complete" in update.apply_update(app, outer, "0.1.0", pin)
    assert_files(app, {**original, **PAYLOAD})


def test_update_preflight_blocks_active_jobs(installation):
    app, _ = installation
    database = app / "engine/data/orvyn.db"
    database.unlink()
    with sqlite3.connect(database) as connection:
        connection.execute("CREATE TABLE jobs (body TEXT)")
        connection.execute("INSERT INTO jobs VALUES (?)", ('{"state":"completed"}',))
    update.check_jobs(app)
    with sqlite3.connect(database) as connection:
        connection.execute("INSERT INTO jobs VALUES (?)", ('{"state":"running"}',))
    with pytest.raises(update.UpdateError, match="Render Queue"):
        update.check_jobs(app)
