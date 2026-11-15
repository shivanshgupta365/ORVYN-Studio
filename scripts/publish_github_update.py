"""Publish the signed ORVYN update ZIP using the authenticated GitHub account."""

import argparse
import json
import subprocess
from pathlib import Path

import httpx

from apply_offline_update import digest, version


ROOT = Path(__file__).resolve().parents[1]
REPO = "shivanshgupta365/ORVYN-Studio"


def github_token():
    result = subprocess.run(
        ["git", "credential", "fill"],
        input="protocol=https\nhost=github.com\nusername=shivanshgupta365\n\n",
        text=True, capture_output=True, check=True,
    )
    credentials = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)
    return credentials["password"]


def request(client, method, url, **options):
    response = client.request(method, url, **options)
    if not response.is_success:
        detail = response.json().get("message", "GitHub rejected the request.") if "application/json" in response.headers.get("content-type", "") else "GitHub rejected the request."
        raise SystemExit(f"GitHub HTTP {response.status_code}: {detail}")
    return response.json()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("version")
    args = parser.parse_args()
    version(args.version)
    source = ROOT / "exports" / f"ORVYN-Studio-Offline-Update-{args.version}.zip"
    checksum = digest(source)
    local = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    base = f"https://api.github.com/repos/{REPO}"
    tag = f"v{args.version}"
    headers = {
        "Authorization": "Bearer " + github_token(),
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "ORVYN-Studio-Release",
    }
    with httpx.Client(headers=headers, timeout=90, follow_redirects=False) as client:
        if request(client, "GET", f"{base}/branches/main")["commit"]["sha"] != local:
            raise SystemExit("Push the exact release commit to main first.")
        existing = client.get(f"{base}/releases/tags/{tag}")
        if existing.status_code == 404:
            release = request(client, "POST", f"{base}/releases", json={
                "tag_name": tag,
                "target_commitish": local,
                "name": f"ORVYN Studio {args.version}",
                "draft": True,
                "prerelease": False,
                "body": (
                    "## App update\n\n"
                    "In ORVYN Settings, choose **Check GitHub for updates**. "
                    "For a previous build, download the signed ZIP and use **Install update from file**, "
                    "or extract it and run **Update ORVYN.cmd** after closing the app.\n\n"
                    "The app update preserves projects and reuses the installed models. "
                    "The first installation requires the complete offline Windows kit.\n\n"
                    f"Update ZIP SHA-256: `{checksum}`\n"
                ),
            })
        else:
            existing.raise_for_status()
            release = existing.json()
        uploaded = next((asset for asset in release["assets"] if asset["name"] == source.name), None)
        if uploaded is None:
            url = release["upload_url"].split("{", 1)[0]
            if httpx.URL(url).host != "uploads.github.com":
                raise SystemExit("GitHub returned an unexpected upload host.")
            with source.open("rb") as stream:
                uploaded = request(client, "POST", url, params={"name": source.name},
                                   headers={"Content-Type": "application/zip"}, content=stream)
        if uploaded["size"] != source.stat().st_size or uploaded["digest"] != f"sha256:{checksum}":
            raise SystemExit("The GitHub update ZIP does not match the local release.")
        if release["draft"]:
            release = request(client, "PATCH", f"{base}/releases/{release['id']}", json={"draft": False, "make_latest": "true"})
        uploaded = request(client, "GET", f"{base}/releases/assets/{uploaded['id']}")
        print(json.dumps({"release": release["html_url"], "asset": uploaded["browser_download_url"], "sha256": checksum}, indent=2))


if __name__ == "__main__":
    main()
