## Purpose and changes

## Verification

List commands, observed test counts, any skipped checks and why. Include redacted screenshots for visible changes. For release PRs targeting `main`, record the pinned `testing` SHA, candidate SHA and clean/hybrid verification results.

## Review checklist

- [ ] I reviewed the diff and ran the required checks for the target branch (`scripts/check.py`, `scripts/check_docs.py`, `worker/tests` and pipeline validation on `testing`; production checks on `main`).
- [ ] I documented changes to setup, dependencies, manifest paths or behaviour.
- [ ] I checked the impact on feedback ownership and (on `testing`) historical evidence.
- [ ] The changes contain no credentials, personal paths, private runtimes or real student data.
