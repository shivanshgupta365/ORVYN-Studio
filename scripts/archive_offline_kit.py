"""Create one ZIP64 transfer archive from the staged Windows offline kit."""

import argparse
import hashlib
import json
import subprocess
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / "exports/ORVYN-Transfer"


def refresh_app_members(archive_path):
    """Reuse the verified immutable payload and replace app members in the ZIP directory."""
    paths = [KIT / "Install ORVYN.exe", KIT / "README.txt", KIT / "Setup ORVYN.ps1"]
    for directory in ("backend", "docs", "scripts", "workflows"):
        paths.extend(
            file for file in (KIT / "engine" / directory).rglob("*")
            if file.is_file() and "__pycache__" not in file.parts and file.suffix != ".pyc"
        )
    with zipfile.ZipFile(archive_path, "a", compression=zipfile.ZIP_STORED) as archive:
        for source in paths:
            name = source.relative_to(KIT.parent).as_posix()
            previous = archive.NameToInfo.pop(name, None)
            if previous is not None:
                archive.filelist.remove(previous)
            archive.write(source, name)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--refresh-from", type=Path, help="Reuse a previously verified compatible kit ZIP")
    args = parser.parse_args()
    version = json.loads((ROOT / "apps/desktop/src-tauri/tauri.conf.json").read_text(encoding="utf-8"))["version"]
    output = ROOT / "exports" / f"ORVYN-Offline-Kit-{version}-Windows-x64.zip"
    temporary = output.with_suffix(".zip.partial")
    if not (KIT / "Install ORVYN.exe").is_file() or not (KIT / "engine/models/cache").is_dir():
        raise SystemExit("Stage the full offline kit before making the archive.")
    if (KIT / "engine/data").exists():
        raise SystemExit("Remove private installation data from the staging kit before archiving.")

    if args.refresh_from:
        source = args.refresh_from.resolve(strict=True)
        verified = json.loads((ROOT / "reports/offline-kit-archive.json").read_text(encoding="utf-8"))
        if source != Path(verified["archive"]).resolve() or not verified["zip_crc_all_entries_passed"]:
            raise SystemExit("Select the previously verified archive before refreshing app files.")
        if source.parent != output.parent or source == output or source.stat().st_size != verified["bytes"]:
            raise SystemExit("The previous archive must remain in the exports folder.")
        source.rename(temporary)
        refresh_app_members(temporary)
    else:
        subprocess.run(
            ["tar.exe", "--format", "zip", "--options", "zip:compression=store",
             "-cf", str(temporary), "-C", str(KIT.parent), KIT.name],
            check=True,
        )
    print("Checking the complete ZIP contents", flush=True)
    with zipfile.ZipFile(temporary) as archive:
        entries = [item for item in archive.infolist() if not item.is_dir()]
        if any((item.external_attr >> 16) & 0o170000 == 0o120000 for item in entries):
            raise SystemExit("A linked file entered the kit. Replace it with the corresponding file before packaging.")
        files = len(entries)
        content_bytes = sum(item.file_size for item in entries)
        bad_file = archive.testzip()
        if bad_file:
            raise SystemExit(f"Archive verification failed at {bad_file}")
    with temporary.open("rb") as stream:
        checksum = hashlib.file_digest(stream, "sha256").hexdigest()
    temporary.replace(output)
    output.with_suffix(".zip.sha256").write_text(f"{checksum}  {output.name}\n", encoding="ascii")
    report = {
        "archive": str(output), "version": version, "bytes": output.stat().st_size,
        "files": files, "content_bytes": content_bytes, "sha256": checksum,
        "zip_crc_all_entries_passed": True,
    }
    (ROOT / "reports/offline-kit-archive.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2), flush=True)


if __name__ == "__main__":
    main()
