# sqlite-utils Preparation Record

This records repository setup and its initial test baseline for experiment preparation. It is not a repair attempt or an independent evaluation.

## Repository

- URL: `https://github.com/simonw/sqlite-utils.git`
- Checkout: `repos/sqlite-utils`
- Tested commit: `9c66bafa52ae23d40499c74b0db3b635bcddb876` (version `4.2.1`, `4.2.1-6-g9c66baf`)
- Working tree before and after setup/tests: clean.
- Project: Python CLI and library for SQLite.

## Isolated Environment

- Host: Windows 11 `10.0.26200`, AMD64.
- Runtime: CPython `3.14.0` (`MSC v.1944 64 bit (AMD64)`).
- Python SQLite: `3.50.4`.
- Package installer: pip `25.2` in the newly created venv.
- Venv: `%USERPROFILE%\AppData\Local\Temp\kilo\sqlite-utils-py314-venv`, outside both repositories.
- Project metadata requires Python `>=3.10`. `uv` and `just` were not available on the host, so setup followed the equivalent install command used by the project's CI rather than installing a global tool.
- No project source, manifest, lockfile, or dependency declaration was changed.

### Setup commands

Working directory for both commands: `%USERPROFILE%\Desktop\diploma_thesis\repos\sqlite-utils`.

```powershell
python -m venv "%USERPROFILE%\AppData\Local\Temp\kilo\sqlite-utils-py314-venv"
& "%USERPROFILE%\AppData\Local\Temp\kilo\sqlite-utils-py314-venv\Scripts\python.exe" -m pip install . --group dev
```

Both commands exited `0`. The documented CI install completed successfully, building `sqlite-utils-4.2.1` and installing the project plus its development dependency group. No dependency pins or manifests were edited. Resolved environment packages (`pip freeze`):

```text
ast_serialize==0.13.1
black==26.10.1
click==8.5.1
click-default-group==1.2.4
cogapp==3.6.1
colorama==0.4.6
data-science-types==0.2.23
flake8==7.5.0
Flake8-pyproject==1.2.4
hypothesis==6.170.23
iniconfig==2.3.1
librt==0.17.0
mccabe==0.7.0
mypy==2.4.1
mypy_extensions==1.2.0
nodeenv==1.12.0
packaging==26.4
pathspec==1.1.1
platformdirs==4.14.9
pluggy==1.7.0
pycodestyle==2.15.0
pyflakes==4.1.0
Pygments==2.21.0
pyright==1.1.414
pytest==9.2.0
python-dateutil==4.0.0
pytokens==0.4.1
sortedcontainers==2.4.0
sqlite-fts4==1.0.3
sqlite-utils @ file:///%USERPROFILE%/Desktop/diploma_thesis/repos/sqlite-utils
tabulate==0.10.0
ty==0.0.112
types-click==7.1.8
types-pluggy==1.2.0.20240106
types-python-dateutil==2.9.0.20261122
types-tabulate==0.10.0.20261006
typing_extensions==4.16.0
tzdata==2026.6
```

## Platform Requirements and Coverage

The upstream test workflow runs on Windows as well as Linux and macOS. Its CI setup installs SpatiaLite and compiles `tests/ext.c` only on Ubuntu. On this Windows host, no `spatialite` executable/library or `gcc` was found, and neither `tests/ext.dll` nor `tests/ext.so` existed. These were not installed or built: the corresponding tests are explicitly skipped when SpatiaLite or the compiled extension is unavailable, and Windows CI does not provision the Ubuntu-only components.

The test suite also skipped optional pandas/NumPy coverage because those packages were not part of the development dependency group, and skipped one test whose expected encoding behavior is explicitly inapplicable on Windows. Thus this is a successful Windows baseline, but it does not exercise GIS or compiled-extension behavior. For those areas, reproduce the project's Ubuntu CI setup (`libsqlite3-mod-spatialite` and compile `tests/ext.c` as `ext.so`) in an isolated Linux environment.

## Test Baseline

- Date: `2026-11-28`.
- Working directory: `%USERPROFILE%\Desktop\diploma_thesis\repos\sqlite-utils`.
- Command:

```powershell
& "%USERPROFILE%\AppData\Local\Temp\kilo\sqlite-utils-py314-venv\Scripts\pytest.exe" -v
```

- Exit code: `0`.
- Result: `1496 passed, 17 skipped, 32 warnings in 27.22s` (1,513 tests collected).
- Skip breakdown: 12 SpatiaLite/GIS tests; 3 extension-loading cases because the compiled `tests/ext.c` artifact was absent; 1 pandas/NumPy test because those optional packages were absent; 1 encoding test explicitly skipped on Windows.
- Warnings: 32 `DeprecationWarning`s from Click `isolated_filesystem`, which Click reports as deprecated for removal in Click 9.0. No test failures were reported.
- Raw pytest output: `%USERPROFILE%\.local\share\kilo\tool-output\tool_22408eda2001g163Mxe7Owi930`.
- Baseline assessment: passed on this Windows/Python/SQLite configuration with the noted skips and warnings; not evidence for the platform-specific GIS or compiled-extension tests.

## Commands and Results

| Command | Working directory | Exit | Result |
| --- | --- | --- | --- |
| `python -m venv "%USERPROFILE%\AppData\Local\Temp\kilo\sqlite-utils-py314-venv"` | `%USERPROFILE%\Desktop\diploma_thesis\repos\sqlite-utils` | 0 | Created isolated environment outside the checkout. |
| `& "%USERPROFILE%\AppData\Local\Temp\kilo\sqlite-utils-py314-venv\Scripts\python.exe" -m pip install . --group dev` | `%USERPROFILE%\Desktop\diploma_thesis\repos\sqlite-utils` | 0 | Project wheel built; project and development dependencies installed. |
| `& "%USERPROFILE%\AppData\Local\Temp\kilo\sqlite-utils-py314-venv\Scripts\pytest.exe" -v` | `%USERPROFILE%\Desktop\diploma_thesis\repos\sqlite-utils` | 0 | 1,496 passed, 17 skipped, 32 warnings in 27.22s. |
