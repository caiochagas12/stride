# Release inventory

This export is the reviewed local portfolio candidate. It contains application source, tests, synthetic evaluation fixtures, public documentation, third-party notices, and reviewed demonstration assets.

It excludes the private repository's Git history, local environments, package caches, build output, local databases and backups, model or webhook credentials, Tailscale settings, and the unlicensed original background image.

The machine-generated path inventory is stored in the ignored `.audit` directory for local review. Regenerate the tracked file list from the repository root with:

```powershell
git ls-files | Sort-Object | Set-Content .audit/release-path-inventory.txt
```

Before publication, compare the result with the documented exclusions and rerun the repository content checker and Gitleaks against both the staged content and this repository's history.
