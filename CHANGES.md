# Maintenance changes

## Suggested PR title

Fix folded UTF-8 manifests, add host filtering, and enforce Python CI checks

## Suggested one-line repository description

Offline JAR localization audits that trace each key's bundle origin across requested and JVM host locales, with verifiable release gates.

## Scope and application

Extract this changes ZIP over the repository root. It contains only changed or new UTF-8 text files at repository-relative paths, with no wrapper directory. It is not a complete repository archive.

**Files to delete: none.**

No runtime dependencies were added. The package version, existing command syntax, JSON/workspace/proof formats and exit codes are unchanged. The added `show --host` option is optional. `requirements-build.lock` is byte-for-byte unchanged; Ruff and pytest are development tools installed separately. Existing media and documentation links are retained; no binary assets are included or modified.

## One small feature: filter findings by host locale

```sh
bundle-atlas -w atlas-data demo
bundle-atlas -w atlas-data show --request fr-CA --host root --key same.caption
```

`show --host LOCALE` matches a finding's host exactly and combines with `--request`, `--key` and `--audit-id`. Only the top-level `findings` array changes: the complete report, gate, acknowledgements, revision, exports and sessions remain present. It does not activate another audit or alter decisions. An unmatched host returns an empty findings array and exit 0. Packaging warnings have no host, so they are excluded by this filter. Run unfiltered `show` and `gate` to review the whole release.

The two CLI regression methods cover both demo hosts, no matches, warnings without a host, combined filters, an explicitly selected inactive audit, unchanged active selection and unchanged full gate totals. They fail on the original implementation with `unrecognized arguments: --host` and pass with the feature.

## Demonstrated bug fixes

### 1. Valid folded UTF-8 manifest values were rejected

A JAR manifest continuation may split the bytes of a UTF-8 character. The original implementation decoded the physical file before removing continuation boundaries, producing `invalid_manifest` for otherwise valid JARs.

Failing bytes:

```python
b"Manifest-Version: 1.0\r\nComment: caf\xc3\r\n \xa9\r\n\r\n"
```

Java 21's `java.util.jar.Manifest` reads the logical Comment value as `café`. Atlas previously rejected the JAR with `The JAR manifest is not valid UTF-8.`

A complete reproduction, using the installed package:

```python
from io import BytesIO
from zipfile import ZipFile
from bundle_origin_atlas.engine import analyze

buf = BytesIO()
with ZipFile(buf, "w") as jar:
    jar.writestr("META-INF/MANIFEST.MF",
                 b"Manifest-Version: 1.0\r\nComment: caf\xc3\r\n \xa9\r\n\r\n")
    jar.writestr("p/M.properties", "key=ok")
raw = buf.getvalue()
contract = {"families": [{"base": "p.M", "keys": ["key"]}],
            "requests": ["root"], "hosts": ["root"]}
print(analyze(raw, raw, contract)["counts"]["unchanged"])
```

Before: `AuditError` with code `invalid_manifest`. After: prints `1`.

Fix: unfold physical lines as bytes before decoding logical lines. Strict UTF-8 validation remains, including in named sections. Main-section parsing still rejects orphan continuations, duplicate/invalid attributes, continued `Multi-Release: true`, and continued external `Class-Path` values. Named-section attributes do not change the main-section profile.

Three new engine test methods cover 72-byte physical lines splitting a two-byte character and a four-byte character, malformed UTF-8, orphan continuations, forbidden folded attributes and section boundaries. The new regressions were also run against the original uploaded parser and failed as expected; the valid Unicode cases were checked independently against Java 21.

### 2. Windows CI could mask an earlier command's failure

The original verification step placed eight native commands in one script. With the default PowerShell native-command behavior, a later successful command can overwrite `$LASTEXITCODE` from an earlier failure. A minimal reproduction under PowerShell is:

```powershell
python -c "import sys; sys.exit(7)"
python -c "pass"
exit $LASTEXITCODE
```

This exits 0 even though the first command failed. The workflow now gives every original Python/Java command its own step, so each command is a separate blocking gate. Ruff and pytest are blocking steps too. The existing Ubuntu/Python 3.11 and Windows/Python 3.12 matrix, JDK oracle and Linux Chromium handoff remain. Both existing action SHAs are unchanged. No `continue-on-error` or check-skipping fallback was introduced.

## Release compatibility and lint maintenance

The release source builder permits an explicit set of tracked root files. Adding the requested `CHANGES.md` without updating that set reproduces `ValueError: Unexpected tracked member CHANGES.md`. The allowlist now includes this one filename. A real temporary Git checkout regression checks source ZIP contents, wheel build input, SHA-256 output and paths containing spaces; a negative test confirms an unapproved tracked root file still blocks release. Only the wheel-builder subprocess is mocked in these offline packaging tests. They skip explicitly if Git is unavailable; no tests were skipped in the reported local run.

Ruff flagged the intentional public `StoreError` import as unused. It is now an explicit re-export (`StoreError as StoreError`), preserving imports from `bundle_origin_atlas.store`. The minimal Ruff configuration targets Python 3.11 and enables syntax/Pyflakes correctness rules (`E9`, `F`) without broad formatting changes or ignored diagnostics. pytest discovers `tests/` and tests the installed wheel, consistently with unittest.

## Every changed or new file

| File | Status | Reason |
| --- | --- | --- |
| `.github/workflows/ci.yml` | Changed | Add pinned Ruff/pytest development tools and blocking checks; split original commands into independent steps while retaining the matrix, action SHAs, JDK oracle and Chromium gate. |
| `.gitignore` | Changed | Ignore caches created by the newly introduced pytest and Ruff commands. |
| `README.md` | Changed | Explain contract setup, installation, CLI/gate semantics, host filtering, proof handoff, limits, development checks and a short Chinese summary; preserve existing links and media references. |
| `README.zh-CN.md` | Changed | Keep Chinese usage aligned with host filtering, gate exit semantics and the build/test workflow. |
| `pyproject.toml` | Changed | Add minimal Python 3.11 Ruff correctness rules and pytest test discovery; leave build/runtime dependency declarations unchanged. |
| `scripts/build_release.py` | Changed | Permit the requested committed `CHANGES.md` in release source reconstruction. |
| `src/bundle_origin_atlas/_archive.py` | Changed | Join manifest continuation bytes before UTF-8 decoding while preserving validation and profile restrictions. |
| `src/bundle_origin_atlas/cli.py` | Changed | Add the optional exact host filter to `show`, composing with existing filters and retaining full audit/gate data. |
| `src/bundle_origin_atlas/store.py` | Changed | Mark `StoreError` as an intentional public re-export so Ruff passes without changing the import API. |
| `tests/test_build_release.py` | New | Exercise real Git source packaging, manifest inclusion, hashes, paths containing spaces and rejection of unapproved tracked files. |
| `tests/test_cli.py` | Changed | Test host filtering, empty results, filter composition, inactive-audit selection and unchanged gate/workspace state. |
| `tests/test_engine.py` | Changed | Add valid and invalid folded-manifest regressions and preserve unsupported-attribute checks. |
| `CHANGES.md` | New | Provide the complete file inventory, reproducible fixes, feature description, validation, deletion list, PR title and repository description. |

## Validation

Executed on Linux with Python 3.12.16. Package tests imported the built and installed wheel from the task virtual environment, with no source-path override:

| Check | Result |
| --- | --- |
| Install `requirements-build.lock` with `--require-hashes` | Passed; lock unchanged |
| `python -m ruff check .` (Ruff 0.11.13) | Passed |
| `python -m build --wheel --no-isolation` | Passed |
| Offline wheel installation and `bundle-atlas --version` | Passed; version 0.1.0 |
| Wheel runtime dependency metadata | No runtime dependencies |
| `python -m pytest -q` (pytest 8.4.2) | 39 passed, no skips |
| `python -m unittest discover -s tests -v` | 39 passed, no skips |
| `python examples/verify_handoff.py` with Java 21 | 84 JDK comparisons passed; original gate blocked with 24 findings; corrected gate passed |

The local environment provides the real JDK compiler module but no `javac` launcher. For the existing oracle only, a temporary launcher outside the repository invoked `java -m jdk.compiler/com.sun.tools.javac.Main`; the compiler and all oracle comparisons ran normally. No compiler mock or repository workaround is included.

Windows/Python 3.12 and Linux/Python 3.11 remain enforced by CI; these operating-system/interpreter combinations were not executed locally. The unchanged Chromium CI step was preserved, not rerun locally. Added tests use stdlib unittest, portable path/subprocess APIs and temporary workspaces; the suites need no external network, Java or browser. Git is used only for the two release packaging tests.

## Files to delete

None.
