# Artifact restoration

This scoped package uses local Technique 1 `.pt` checkpoints. The expected path, size, SHA256, purpose, consumers, and status of each file are in `artifacts/manifest.json`.

Technique 3 `.joblib` and `.parquet` artifacts are excluded from this package.

## Bundle layout

Place artifacts in a local directory whose paths match the project:

```
<bundle>/
  backend/models/checkpoints/...
  reports/technique1/...
```

## Restore

From the package root:

```powershell
python scripts/restore_artifacts.py --bundle <local-bundle-path>
```

Verify without copying:

```powershell
python scripts/restore_artifacts.py --bundle <local-bundle-path> --verify-only
```

The script restores files to the expected paths, then checks existence, size, and SHA256. A non-zero exit means restore or verification failed.
