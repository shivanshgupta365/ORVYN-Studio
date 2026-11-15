"""Build a small, offline Windows updater against a previously shipped ORVYN kit."""

import argparse
import json
import os
import subprocess
import tempfile
import zipfile
from pathlib import Path
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from apply_offline_update import DESKTOP, METADATA, digest, target, version


ROOT = Path(__file__).resolve().parents[1]
TAURI = ROOT / "apps/desktop/src-tauri"
RUNTIME_SCRIPTS = (
    "audio_worker",
    "apply_offline_update",
    "download_models",
    "install_continuity",
    "install_editor_runtime",
    "install_lipsync",
    "install_upscaler",
    "musetalk_worker",
    "ranged_download",
    "reference_worker",
)


def signing_key(initialize=False):
    stored = Path(os.environ["LOCALAPPDATA"]) / "ORVYN Release Signing" / "ed25519.key"
    pin = TAURI / "update-public-key.hex"
    if initialize and not stored.exists():
        if pin.exists():
            raise SystemExit("Restore the existing ORVYN release signing key before signing updates.")
        stored.parent.mkdir(parents=True, exist_ok=True)
        with stored.open("xb") as output:
            output.write(Ed25519PrivateKey.generate().private_bytes_raw())
    if not stored.is_file():
        raise SystemExit("The ORVYN release signing key is missing. Restore it or initialize a new release before building.")
    key = Ed25519PrivateKey.from_private_bytes(stored.read_bytes())
    public = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
    if initialize and not pin.exists():
        pin.write_text(public + "\n", encoding="ascii")
    if pin.read_text(encoding="ascii").strip() != public:
        raise SystemExit("The ORVYN release signing key does not match the app's public key.")
    return key


def check_base(base):
    locks = sorted(ROOT.glob("requirements-*.lock"))
    paths = [file.name for file in locks] + [name.removeprefix("engine/") for name in METADATA]
    for name in paths:
        previous, source = base / "engine" / name, ROOT / name
        if not previous.is_file() or digest(previous) != digest(source):
            raise SystemExit(f"{name} changed. Build a new offline kit for these engine dependencies.")


def sources():
    for folder, pattern in (("backend", "*.py"), ("workflows", "*.json")):
        for path in sorted((ROOT / folder).glob(pattern)):
            yield f"engine/{folder}/{path.name}", path
    for name in RUNTIME_SCRIPTS:
        yield f"engine/scripts/{name}.py", ROOT / "scripts" / f"{name}.py"
    yield "engine/docs/USING_ORVYN.md", ROOT / "docs/USING_ORVYN.md"


def bundle_binary(source, destination):
    marker = b"__TAURI_BUNDLE_TYPE_VAR_"
    contents = source.read_bytes()
    if contents.count(marker + b"UNK") == 1:
        contents = contents.replace(marker + b"UNK", marker + b"NSS")
    elif contents.count(marker + b"NSS") != 1:
        raise SystemExit("Build the ORVYN desktop executable before packaging the update.")
    destination.write_bytes(contents)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-kit", type=Path, default=ROOT / "exports/ORVYN-Transfer")
    parser.add_argument("--minimum", default="0.1.0")
    parser.add_argument("--init-signing", action="store_true")
    args = parser.parse_args()
    signing = signing_key(args.init_signing)
    if args.init_signing:
        return
    check_base(args.base_kit)
    release = json.loads((TAURI / "tauri.conf.json").read_text(encoding="utf-8"))["version"]
    if version(release) <= version(args.minimum):
        raise SystemExit("Give the update a version newer than the supported base installation.")
    executable = TAURI / "target/release" / DESKTOP
    if not executable.is_file():
        raise SystemExit("Build the desktop executable with npm run tauri build -- --no-bundle --ci.")
    # Verify the executable's version resource so a stale release build cannot get a new label.
    script = "(Get-Item -LiteralPath $env:ORVYN_BUILD_EXE).VersionInfo.ProductVersion"
    product_version = subprocess.check_output(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
        env={**os.environ, "ORVYN_BUILD_EXE": str(executable)}, text=True,
    ).strip()
    if product_version not in (release, release + ".0"):
        raise SystemExit(f"Desktop executable version {product_version} does not match {release}. Rebuild it first.")

    output = ROOT / "exports" / f"ORVYN Studio Offline Update {release}.zip"
    with tempfile.TemporaryDirectory(prefix="orvyn-update-build-") as temporary:
        stage = Path(temporary).resolve()
        desktop = stage / DESKTOP
        bundle_binary(executable, desktop)
        files = {DESKTOP: desktop, **dict(sources())}
        manifest = {
            "format": 1,
            "version": release,
            "minimum": args.minimum,
            "engine": {name: digest(args.base_kit / name) for name in METADATA},
            "files": {name: digest(file) for name, file in files.items()},
        }
        payload = stage / "update.zip"
        with zipfile.ZipFile(payload, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name, file in files.items():
                target(stage, name)
                archive.write(file, name)
            metadata = json.dumps(manifest, indent=2).encode("utf-8")
            archive.writestr("update.json", metadata)
            archive.writestr("update.sig", signing.sign(metadata))
        with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_STORED) as archive:
            archive.write(payload, "update.zip")
            archive.write(ROOT / "scripts/apply_offline_update.py", "apply.py")
            launcher = (ROOT / "scripts/Update ORVYN.cmd").read_text(encoding="utf-8")
            archive.writestr("Update ORVYN.cmd", launcher.replace("\n", "\r\n"))
    summary = {
        "path": str(output), "version": release, "minimum": args.minimum,
        "bytes": output.stat().st_size, "sha256": digest(output),
        "payload_files": len(files), "contains_model_weights": False, "signed": True,
    }
    (ROOT / "reports/offline-update-build.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
