# Getting started (foundation)

Python 3.11+; no runtime Python dependencies. From the repository root:
```sh
python -m archsonde --help
python -m archsonde doctor
python -m archsonde scan . > graph.json
python -m archsonde neighbors graph.json project
python -m unittest discover -s tests -v
```
Use `python3` on systems where needed, or `py -3` on Windows. Optional installation: `python -m pip install -e .`.

For a trusted remote repository, install Git and configure its credential helper/SSH agent. Explicit checkout:
```sh
python -m archsonde clone https://github.com/owner/repo.git checkout --branch main
python -m archsonde scan checkout
```
Only https:// and ssh:// URLs are currently accepted. No embedded credentials, automatic updates or push. The checkout uses your trusted local Git configuration; filters/credential helpers may run, so review local configuration and trust the remote. Submodules are not initialized and LFS smudge is requested to be skipped. Branch/tag via Git --branch; commit snapshots and provider-specific integrations are future work.

Install official Android platform-tools and [scrcpy](https://github.com/Genymobile/scrcpy) separately; authorize ADB on the device first:
```sh
python -m archsonde devices
python -m archsonde mirror --serial DEVICE_SERIAL
```
Read-only input by default; add --control only with explicit approval. scrcpy starts an external window and device-side server, may wake the device, and does not yet embed the screen or correlate it to code. Audio disabled. Use a current scrcpy version with --no-clipboard-autosync.

The scanner reads names and filesystem structure, not file contents. It recognizes source extensions and build descriptors; Gradle module candidates are inferred from build files, not resolved Gradle projects. No class or method graph, GUI, MCP server, runtime or mobile app yet. Graph JSON may include private filenames; do not publish it. Save output as UTF-8 on Windows (PowerShell 7 recommended for redirection).

Git clone is restricted to HTTPS/SSH via GIT_ALLOW_PROTOCOL and uses a temporary empty hooks directory during checkout. These controls do not sandbox trusted local helpers and filters.

## Validation
Linux x86_64, Python 3.13.5: all 7 unit tests passed; CLI version, scan and neighbors smoke checks passed. External processes in clone/mirror tests are mocked. Real remote checkout, ADB/scrcpy, Windows/macOS, mobile and Android runtime remain unverified. No GitHub Actions were run.
