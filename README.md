# alfred-xlsx2csv

Bidirectional Excel (`.xlsx`) ↔ CSV converter for Alfred, powered by [`gridcraft-cli`](https://github.com/storytold/gridcraft).

[![CI](https://github.com/cage1016/alfred-xlsx2csv/actions/workflows/ci.yml/badge.svg)](https://github.com/cage1016/alfred-xlsx2csv/actions/workflows/ci.yml)
[![Release](https://github.com/cage1016/alfred-xlsx2csv/actions/workflows/release.yml/badge.svg)](https://github.com/cage1016/alfred-xlsx2csv/actions/workflows/release.yml)
[![MIT license](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
![GitHub all releases](https://img.shields.io/github/downloads/cage1016/alfred-xlsx2csv/total)
![](https://img.shields.io/badge/Alfred-5%20%7C%206-blueviolet)

## Prerequisites

1. **Alfred 5 or Alfred 6** (Powerpack)
2. **macOS built-in `/usr/bin/python3`** (standard library only, no `pip`/`uv` install required)
3. **[`gridcraft-cli`](https://github.com/storytold/gridcraft/releases)** (v0.20.0+ recommended)
   - Download the macOS binary from [GridCraft Releases](https://github.com/storytold/gridcraft/releases) (or build via `cargo install --path apps/gridcraft-cli`), and place `gridcraft-cli` in one of:
     - `~/.local/bin/gridcraft-cli`
     - `/opt/homebrew/bin/gridcraft-cli`
     - `/usr/local/bin/gridcraft-cli`
     - `~/.cargo/bin/gridcraft-cli`
   - Or specify a custom location via **GridCraft CLI Path** (`GRIDCRAFT_CLI`) in Alfred's Workflow Configuration.
   - If `gridcraft-cli` is missing, the workflow displays a clear notification / Alfred item with the download URL.

## Usage

Search Excel or CSV files via `xlsx2csv` keyword
![](screenshots/1.png)

Choose a sheet if an Excel workbook has multiple sheets (supports Quick Look via `⇧` and sheet-name filtering)
![](screenshots/2.png)

Search File Action via `csv` / `excel` keyword
![](screenshots/3.png)

## Configuration

| Variable | Default | Description |
| :--- | :--- | :--- |
| `DELIMITER` | `auto` | Dropdown: `Auto` (auto-detects `,` / `;` / Tab on CSV → Excel; exports `,` from Excel), `Comma (,)`, `Semicolon (;)`, `Tab (\t)`, or `Custom`. |
| `CUSTOM_DELIMITER` | *(empty)* | Custom single-character delimiter (e.g., `|`), used only when `DELIMITER` is set to `Custom`. |
| `GRIDCRAFT_CLI` | *(auto)* | Optional explicit path to `gridcraft-cli`. |

## Features

- Convert `.xlsx` → `.csv`
  - Converts directly when the workbook has a single sheet
  - Prompts sheet selection (in workbook order, with Quick Look and used range info) when multiple sheets exist
- Convert `.csv` → `.xlsx`
  - Handles UTF-8 (with or without BOM), Traditional Chinese, quoted delimiters, and custom `,` / `;` / Tab delimiters
- Alfred File Filter (`xlsx2csv`) and File Actions

## Development

Uses [`ak`](https://github.com/cage1016/ak) for workflow linking/packing and Python `unittest` for testing:

```bash
make lint   # Check Python syntax & info.plist
make test   # Run unit tests
make link   # Symlink .workflow into Alfred Preferences
make pack   # Package .alfredworkflow
```

## Change Log

Visit [CHANGELOG.md](CHANGELOG.md) for detailed release notes.

## License

This project is licensed under the MIT License. See [LICENSE](LICENSE) for details.
