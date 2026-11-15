"""Create one ZIP64 transfer archive from the staged Windows offline kit."""

import hashlib
import json
import subprocess
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / "exports/ORVYN-Transfer"


def main():
    version = json.loads((ROOT / "apps/desktop/src-tauri/tauri.conf.json").read_text(encoding="utf-8"))["version"]
    output = ROOT / "exports" / f"ORVYN-Offline-Kit-{version}-Windows-x64.zip"
    temporary = output.with_suffix(".zip.partial")
    if not (KIT / "Install ORVYN.exe").is_file() or not (KIT / "engine/models/cache").is_dir():
        raise SystemExit("Stage the full offline kit before making the archive.")
    if (KIT / "engine/data").exists():
        raise SystemExit("Remove private installation data from the staging kit before archiving.")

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
