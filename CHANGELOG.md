# Changelog

## Release v0.0.5 (2025-09-02)

### 🐛 Bug Fixes and Closed Issues

### 🚀 Features

- Added Pytest CI jobs for Windows and macOS across multiple Python versions ([!55](https://gitlab.com/quantify-os/quantify/-/merge_requests/55) by [@Mahmut Cetin](https://gitlab.com/MahmutCetin)).
- Introduced use of a static template for generating compilation files: moved generation logic to `device_element`, enabled child-class template overrides and extensions, improved `transmon_element` to reuse base logic from quantify ([!53](https://gitlab.com/quantify-os/quantify/-/merge_requests/53) by [@Dianto Bosman](https://gitlab.com/DiantoBosman)).
- Integrated Quantify-Core changes for ongoing compatibility: ported Merge Requests 566 and 568 into the `quantify` repository ([!56](https://gitlab.com/quantify-os/quantify/-/merge_requests/56), [!57](https://gitlab.com/quantify-os/quantify/-/merge_requests/57) by [@Mahmut Cetin](https://gitlab.com/MahmutCetin)).
- Expanded CI testing to support Python 3.10, 3.11, and 3.12; added parallel testing, Qt GUI support with ‘screen use’, pip and apt caching strategies ([!51](https://gitlab.com/quantify-os/quantify/-/merge_requests/51) by [@Mahmut Cetin](https://gitlab.com/MahmutCetin)).

### 🔧 Other

- Synced repository with upstream core changes to maintain consistency (#core-sync-july2025) ([!48](https://gitlab.com/quantify-os/quantify/-/merge_requests/48) by [@Olga Lebiga](https://gitlab.com/OlgaLebiga)).
- Resolved type-checking issues flagged by Pyright in the SCQT codebase ([!54](https://gitlab.com/quantify-os/quantify/-/merge_requests/54) by [@Mahmut Cetin](https://gitlab.com/MahmutCetin)).
