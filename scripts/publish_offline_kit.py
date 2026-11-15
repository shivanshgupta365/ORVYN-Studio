"""Upload a verified offline kit as resumable, individually checked release assets."""

import argparse
import concurrent.futures
import hashlib
import json
import time
from pathlib import Path

import httpx

from publish_github_update import REPO, ROOT, github_token, request


PART_BYTES = 2_000_000_000
BLOCK_BYTES = 4 * 1024**2


def read_slice(path, offset, length):
    with path.open("rb") as stream:
        stream.seek(offset)
        while length:
            data = stream.read(min(length, BLOCK_BYTES))
            if not data:
                raise OSError("The transfer ZIP ended before the expected byte range.")
            yield data
            length -= len(data)


def split_manifest(report):
    source = Path(report["archive"])
    size = source.stat().st_size
    if size != report["bytes"]:
        raise SystemExit("The verified ZIP changed size.")
    parts = []
    combined = hashlib.sha256()
    for offset in range(0, size, PART_BYTES):
        count = min(PART_BYTES, size - offset)
        checksum = hashlib.sha256()
        for data in read_slice(source, offset, count):
            checksum.update(data)
            combined.update(data)
        parts.append({
            "name": f"{source.name}.part{len(parts)+1:03d}",
            "offset": offset, "bytes": count, "sha256": checksum.hexdigest(),
        })
    if combined.hexdigest() != report["sha256"]:
        raise SystemExit("The transfer ZIP failed its SHA-256 check.")
    return {"name": source.name, "bytes": size, "sha256": report["sha256"], "parts": parts}


def upload_part(client, endpoint, source, part):
    for attempt in range(4):
        try:
            result = client.post(
                endpoint, params={"name": part["name"]},
                headers={"Content-Type": "application/octet-stream", "Content-Length": str(part["bytes"])},
                content=read_slice(source, part["offset"], part["bytes"]),
            )
            result.raise_for_status()
            asset = result.json()
            if asset["size"] != part["bytes"] or asset["digest"] != f"sha256:{part['sha256']}":
                raise ValueError(f"GitHub's checksum did not match {part['name']}.")
            return asset
        except (httpx.TransportError, httpx.HTTPStatusError) as error:
            if isinstance(error, httpx.HTTPStatusError) and error.response.status_code < 500:
                raise
            if attempt == 3:
                raise
            time.sleep(5 * (attempt + 1))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", type=Path, default=ROOT / "reports/offline-kit-archive.json")
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=2)
    args = parser.parse_args()
    report = json.loads(args.report.read_text(encoding="utf-8"))
    source = Path(report["archive"])
    tag = f"v{report['version']}-offline-kit"
    ledger = ROOT / "exports" / f"{source.stem}.parts.json"
    if ledger.is_file():
        manifest = json.loads(ledger.read_text(encoding="utf-8"))
        if manifest["sha256"] != report["sha256"]:
            raise SystemExit("The cached split manifest belongs to a different ZIP.")
    else:
        print(f"Verifying and splitting {source.name}", flush=True)
        manifest = split_manifest(report)
        ledger.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    base = f"https://api.github.com/repos/{REPO}"
    headers = {
        "Authorization": "Bearer " + github_token(),
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "ORVYN-Studio-Release",
    }
    notes = (
        "This ZIP is split because GitHub limits the size of each attachment. "
        "Download every numbered part, the parts manifest and Join-ORVYN-kit.ps1 into one folder. "
        "Run the join script to verify and assemble the ZIP, then extract it and run Install ORVYN.exe.\n\n"
        "By using or redistributing the bundled model weights, you agree to their included "
        "[upstream terms](../../blob/main/docs/THIRD_PARTY_MODELS.md), including the LTXV and SDXL use restrictions.\n"
    )
    with httpx.Client(headers=headers, timeout=httpx.Timeout(180, connect=20), follow_redirects=False) as client:
        releases = request(client, "GET", f"{base}/releases", params={"per_page": 100})
        release = next((item for item in releases if item["tag_name"] == tag), None)
        if release is None:
            release = request(client, "POST", f"{base}/releases", json={
                "tag_name": tag, "target_commitish": "main", "name": f"ORVYN {report['version']} full offline kit",
                "body": notes, "draft": True, "prerelease": True,
            })
        endpoint = release["upload_url"].split("{", 1)[0]
        if httpx.URL(endpoint).host != "uploads.github.com":
            raise SystemExit("Unexpected GitHub upload host.")
        assets = {item["name"]: item for item in release["assets"]}
        remaining = []
        for part in manifest["parts"]:
            asset = assets.get(part["name"])
            if asset and asset["size"] == part["bytes"] and asset["digest"] == f"sha256:{part['sha256']}":
                continue
            if asset:
                raise SystemExit(f"Existing asset {part['name']} did not match. Inspect the draft before retrying.")
            remaining.append(part)
        total = len(manifest["parts"])
        completed = total - len(remaining)
        print(f"GitHub offline kit draft: {completed}/{total} parts verified", flush=True)
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
            futures = {pool.submit(upload_part, client, endpoint, source, part): part for part in remaining}
            for future in concurrent.futures.as_completed(futures):
                asset = future.result()
                completed += 1
                print(f"{completed}/{total} verified: {asset['name']}", flush=True)
        for path, name in ((ledger, "ORVYN-offline-kit-parts.json"), (ROOT / "scripts/Join ORVYN kit.ps1", "Join-ORVYN-kit.ps1")):
            if name not in assets:
                with path.open("rb") as stream:
                    request(client, "POST", endpoint, params={"name": name},
                            headers={"Content-Type": "application/octet-stream"}, content=stream)
        if release["draft"]:
            release = request(client, "PATCH", f"{base}/releases/{release['id']}", json={"draft": False, "make_latest": "false"})
        print(release["html_url"], flush=True)


if __name__ == "__main__":
    main()
