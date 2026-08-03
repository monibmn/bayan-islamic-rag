# Validation record

This public package was prepared from the Bayan v7.0 enterprise source plus the v7.1.1 intelligence/translation patch and the tested exact-hadith ranking fix.

Completed in the packaging environment:

- Python syntax compilation for backend application, scripts, evaluations, and tests.
- Three dependency-light public tests for chunking and Arabic/Persian normalization passed.
- Internal `app.*` import-path inventory check.
- Public repository scan for blocked secret files, private keys, common token formats, database dumps, backups, model weights, and files larger than 20 MiB.
- JSON parsing for package manifests and sample data checks.

The frontend was previously built successfully in the original Docker installation. The full phase intelligence tests require the project dependencies and were not rerun in the packaging interpreter. A fresh `npm ci` could not be completed in the packaging sandbox because its internal npm mirror did not contain the referenced Vite tarball. This is an environment registry limitation, not a TypeScript error result. Run `npm ci && npm run typecheck && npm run build` against the public npm registry or through Docker before tagging a GitHub release.

A full Docker Compose boot was not executed in the packaging environment because Docker is unavailable there. The original v7.1.1 local deployment previously passed readiness and smoke checks.

Ruff was not added as a blocking packaging claim because the sandbox package mirror did not provide the requested Ruff distribution.
