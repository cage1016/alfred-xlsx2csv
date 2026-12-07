# Change Log

### 0.2.0
- Replace embedded Go binary (~20 MiB) with lightweight Python 3 stdlib wrapper calling `gridcraft-cli`
- Preserve deterministic sheet ordering and display sheet cell/range metadata
- Support `,`, `;`, and `tab` / `\t` delimiters in both directions
- Fix CSV-to-Excel completion and error notifications
- Update GitHub Actions (`ci.yml` & `release.yml`) and Makefile (retaining `ak`)

### 0.1.1
- Add Quicklook support when choose Excel Sheet
- Update screenshot and README
### 0.1.0
- Initial release