# ORVYN offline updates

Install ORVYN with the complete offline kit once. Open **Settings**, expand
**GitHub update source**, and enter the release repository as `owner/repository`.
For a private repository, each recipient uses a fine-grained GitHub personal
access token scoped to that repository with **Contents: Read**. ORVYN stores it
with Windows encryption. Save the source once.

For future releases, save your work and choose **Check GitHub for updates**.
ORVYN downloads the signed update and restarts after installing it. The same
package can be applied offline with **Install update from file**.

The updater uses ORVYN's registered per-user installation and bundled Python.
It stages and checks app files before replacing them. Running the same update
again is safe, including after an interrupted update. Models, installed runtime
dependencies, projects, imported media and exports stay in place.

## Build the next update

Increment the version in `apps/desktop/src-tauri/tauri.conf.json`. From
`apps/desktop`, build the desktop executable.

```powershell
npm run tauri build -- --no-bundle --ci
```

From the repository root, build the updater against the full kit the receiving
laptop started with.

```powershell
.venv/Scripts/python.exe scripts/build_offline_update.py --base-kit exports/ORVYN-Transfer --minimum 0.1.0
```

Publish a GitHub Release tagged `v<version>` and attach the resulting
`exports/ORVYN Studio Offline Update <version>.zip` under its exact filename.
The
update includes the current app and compatible first-party backend and workflow
files. Recipients can skip earlier app updates within the same supported base.
The builder checks pinned model and dependency definitions against that base.
If those prerequisites change, publish an updated offline kit for that release.

Keep the release signing key at `%LOCALAPPDATA%\ORVYN Release Signing\ed25519.key`
private and backed up. Recipients already have the corresponding public key in
the app. Share the update ZIP as an asset in a private GitHub Release or send it
directly. GitHub Release assets have a 2 GiB per-file limit.
