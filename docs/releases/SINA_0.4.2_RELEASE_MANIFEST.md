# SINA 0.4.2 Windows Release Candidate Manifest

**Status:** Built and acceptance-tested locally; not published or approved for
distribution.

## Build identity

| Field | Verified value |
|---|---|
| Product version | 0.4.2 |
| Platform / payload architecture | Windows x64 |
| Build date | 2026-12-01 (local workstation time) |
| Build command | `cd frontend; npm run dist` |
| Builder | electron-builder 26.18.0; Electron 34.5.8 |
| Source branch | `barnorris05-bond-web-simulator-acceptance` |
| Source HEAD | `9a8bdccab890541049366c0d4c3e5dc20676a939` |
| Source state | Modified, uncommitted worktree; the HEAD alone does not reproduce these artifacts |
| Local output directory | `frontend/release/` (gitignored; binaries are not tracked) |

Build output confirmed that Electron packaged the application for `win32/x64`.
The NSIS and portable bootstrap executables are PE32 launchers; the packaged
`SINA.exe` and bundled Python interpreter are PE32+ x64. `app.asar` contains
the renderer, main process and preload, with no generated simulator/API/
geometry test bundles. The engine is packaged as Python source with the
bundled Python 3.13.9 runtime; the app was launched from isolated install and
portable locations without the repository checkout.

## Verified artifacts

| Distribution | Filename | Size | SHA-256 | Verification |
|---|---|---:|---|---|
| NSIS installer | `SINA Setup 0.4.2.exe` | 155,868,074 bytes (148.6 MiB) | `1E230FB6E36773BC94E8F1A397629FB86EC2570A39E0DFC075B792CC5ACF941A` | Silent install and uninstall succeeded in an isolated temporary directory. Installed app relaunched; renderer loaded; bundled engine returned healthy status and simulated telemetry; close stopped the bridge. User logs remained outside the install directory. |
| Portable launcher | `SINA 0.4.2.exe` | 140,245,855 bytes (133.8 MiB) | `0777AC6E1ECA88127CCAD3548ADCD78BC21D3AD384F8170DB2492CAF09713956` | Launched without installation from a path with spaces, then moved to a different path with spaces and relaunched. Renderer, bundled Python engine and simulated telemetry worked; close stopped the bridge. |

Both files are non-zero, and SHA-256 values were computed from the final
generated files. Authenticode reports **NotSigned** for both. No antivirus
scan, code-signing, SmartScreen reputation, or public download URL is claimed.

The package includes the Python runtime, NumPy, OpenCV, `pyttsx3`, and engine
source. It does **not** contain ONNX model weights. The verified startup uses
the synthetic scenario and simulated depth; the physical camera and OAK-D
paths have not been tested.

## Public release and download state

- Current published release: [v0.4.0](https://github.com/barnorris05-bond/SINA-Smart-Indoor-Navigation-Assistant/releases/tag/v0.4.0), published 2026-07-09; it has no assets.
- The remote repository exposes only the `v0.4.0` tag; no `v0.4.2` tag or release exists.
- There are no verified public installer or portable-EXE asset URLs. The website correctly directs users to the official release page and states that downloads are unavailable.
- No tag, release, upload, push, or deployment was created as part of this work.

### Suggested release draft (not published)

**Title:** `SINA 0.4.2 — Windows x64`

**Draft description:**

> SINA 0.4.2 Windows x64 release candidate.
>
> Includes an NSIS installer and a portable launcher with a bundled Python
> runtime. The default experience uses a synthetic scenario and simulated
> depth. This is an assistive development build, not a certified mobility or
> safety device. Camera/OAK-D hardware has not been validated; ONNX model
> weights are not included. The executables are unsigned.
>
> Verify downloaded files against the SHA-256 values in the release manifest.

## Publication checklist

Before any public release:

1. Review the uncommitted source diff and establish an approved, clean source
   revision; this manifest records the HEAD used as build base but the source
   worktree was dirty.
2. Resolve or formally accept the outstanding Electron security findings
   described in the final acceptance report. The current package uses Electron
   34.5.8 and is not a security-cleared release.
3. Decide whether to sign the Windows executables; do not imply signature or
   SmartScreen status without verification.
4. With explicit release approval, create the approved tag/release and upload
   the two verified files and this manifest/checksum data. Recompute hashes
   after any rebuild.
5. After the official asset URLs are live and verified, update the web download
   links and deploy only with separate approval.

Do not publish the current local paths as download URLs. The generated
executables remain ignored local build outputs and are intentionally absent
from GitHub.
