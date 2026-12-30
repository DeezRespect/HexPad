# Code signing policy

> **Status: HexPad releases are not code-signed yet.** The application to the SignPath Foundation
> open-source program was declined for now because the project is still small; it will be resubmitted once
> HexPad has more users. This page describes the policy that will apply when releases are signed.

## What is signed

Only the official Windows release artifacts of HexPad:

- `HexPad.exe` (inside the installer and the portable zip)
- `HexPad-Setup-X.Y.Z.exe` (installer)

They are built by GitHub Actions ([`.github/workflows/release.yml`](.github/workflows/release.yml)) from the public
source code in this repository, from a tagged commit (`vX.Y.Z`). Nothing built on a personal computer is ever signed.
Third-party libraries bundled in the package (Python, pygame-ce, Pillow, pywebview, pystray) keep their own
authors and licenses and are not represented as HexPad code.

## Team roles

| Role | Members |
|---|---|
| Authors (write code) | [DeezRespect](https://github.com/DeezRespect) and contributors through reviewed pull requests |
| Reviewers (review and merge pull requests) | [DeezRespect](https://github.com/DeezRespect) |
| Approvers (approve each signing request) | [DeezRespect](https://github.com/DeezRespect) |

Every signing request is approved manually. All team members use multi-factor authentication on GitHub and SignPath.

## Privacy

Apart from an update check (one request to the GitHub API when the app opens, to read the latest release number; it can be turned off in Settings), this program will not transfer any information to other networked systems unless specifically requested by the user.
HexPad has no telemetry and no accounts. It only opens a web page (GitHub or Ko-fi) when you click those links.
Settings and logs stay on your computer, in `%APPDATA%\HexPad`.
