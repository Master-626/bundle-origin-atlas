# Bundle Origin Atlas

[中文](README.zh-CN.md) · [Watch a real audit](https://master-626.github.io/bundle-origin-atlas/watch.html) · [Downloads](https://github.com/Master-626/bundle-origin-atlas/releases/latest)

[![A release audit in Bundle Origin Atlas](docs/media/cover.png)](https://master-626.github.io/bundle-origin-atlas/watch.html)

**Which file actually supplies this string in the shipped JAR?** Compare a baseline and a release candidate across explicit requested and host locales. Atlas traces the selected bundle, each key's provider and value, and changes between releases. A green key count can hide a Canadian French string silently inherited from French, even when the visible text stays identical.

- Inspect packaged `.properties` resources without running classes or extracting JARs.
- Review origin changes, value changes, missing keys and packaging warnings in a local web UI or JSON CLI.
- Record a reason for accepted findings, reopen decisions, and export immutable gate evidence bound to the original inputs.
- Verify a downloaded proof using the two original JARs and contract, independently of the workspace.

Python **3.11+**, standard library only at runtime. Audits and the local UI work offline. Java is needed only for the independent development oracle.

## Try it offline

Download the universal wheel and `SHA256SUMS` from the [release](https://github.com/Master-626/bundle-origin-atlas/releases/latest). Compare the digest using `sha256sum` on Linux or `Get-FileHash` in PowerShell. In an activated virtual environment:

```sh
python -m pip install --no-index --no-deps ./bundle_origin_atlas-0.1.0-py3-none-any.whl
bundle-atlas -w atlas-data demo
bundle-atlas -w atlas-data serve --port 8767
```

Open **http://127.0.0.1:8767/**. Follow a request/host pair, inspect its selected chain and the origin of an individual key, then compare an unchanged caption whose **provider moved**. Review packaging warnings before accepting findings.

The CLI and browser share the workspace selected by `-w` / `--workspace`; the default is `local-atlas`. Put this global option **before** the subcommand. The server binds to IPv4 loopback. Keep workspaces private and outside version control: they contain copies of the input JARs, strings and review decisions. See [Privacy](SECURITY.md).

## Audit your own release

Write a UTF-8 JSON contract naming exact dotted bundle families, critical keys and deployment locales:

```json
{
  "families": [
    {
      "base": "com.example.Messages",
      "keys": ["checkout.title", "checkout.confirm"]
    }
  ],
  "requests": ["fr-CA", "en-US"],
  "hosts": ["fr", "root"],
  "encoding": "jdk"
}
```

`com.example.Messages` maps to `com/example/Messages.properties` and its localized siblings, such as `Messages_fr_CA.properties`. Each requested locale is checked against every host locale. Use canonical language tags, an optional script and region, or explicit `root`. The optional encoding is `jdk` (UTF-8, falling back to Latin-1 for the whole file), `utf-8`, or `iso-8859-1`.

```sh
bundle-atlas -w atlas-data audit baseline.jar candidate.jar contract.json
bundle-atlas -w atlas-data show --request fr-CA --host fr --key checkout.title
bundle-atlas -w atlas-data gate
```

**New: `show --host LOCALE`** filters findings by an exact host locale. It combines with `--request`, `--key` and `--audit-id`. Only the top-level `findings` array is filtered; the full report, gate totals, acknowledgements and audit metadata remain available. A host with no matching findings returns an empty array and exit 0. Packaging warnings have no host and therefore do not appear in a host-filtered list. Use unfiltered `show` and `gate` to assess the whole release.

| Command result | Exit code |
| --- | --- |
| Successful operation, including exporting or verifying a blocked proof | `0` |
| Invalid input, invalid operation or argument error | `2` |
| `gate` finds unresolved findings | `3` |

An `audit` command successfully creating a blocked audit still exits 0. Run **`gate` separately** when using Atlas as a CI release check. JSON results go to stdout; operation errors go to stderr. Argument errors use argparse's normal help/error output.

## Reproduce a release handoff

```sh
bundle-atlas fixtures harbor-inputs
bundle-atlas -w atlas-data audit harbor-inputs/old.jar harbor-inputs/new.jar harbor-inputs/contract.json
bundle-atlas -w atlas-data show --key same.caption --request fr-CA --host root
bundle-atlas -w atlas-data gate
# Exit 3: unresolved findings.
bundle-atlas -w atlas-data audit harbor-inputs/old.jar harbor-inputs/corrected.jar harbor-inputs/contract.json
bundle-atlas -w atlas-data gate
# Exit 0: corrected fixture. The original blocked audit is still available.
```

`fixtures` requires a new destination directory. The synthetic JARs are generated locally. All sample strings and JARs were created specifically for this project.

Use the audit and finding IDs printed by `show` in the commands below; replace the uppercase placeholders with those IDs:

```sh
bundle-atlas -w atlas-data show --audit-id AUDIT_ID
bundle-atlas -w atlas-data ack AUDIT_ID FINDING_ID "Release owner approved parent wording."
bundle-atlas -w atlas-data reopen AUDIT_ID FINDING_ID
bundle-atlas -w atlas-data export AUDIT_ID --name review-one
bundle-atlas -w atlas-data verify AUDIT_ID review-one
bundle-atlas -w atlas-data activate AUDIT_ID
```

Acknowledgement records an accepted risk; it does not repair a JAR. Named exports are immutable snapshots, so use a new name for a later review. The `export` result gives the report's workspace-relative path. Copy that `gate.json` to the recipient along with the three original inputs, then verify it without opening a workspace:

```sh
bundle-atlas check-proof gate.json old.jar new.jar contract.json
```

Verification checks consistency with the inputs and recorded decisions; a valid blocked proof is still blocked. A corrected artifact creates a separate audit. Previous decisions and exported proofs remain attached to their original inputs. Run `bundle-atlas --help` or a subcommand's `--help` for the full command syntax.

![Same-text provider change](docs/media/route.png)

## Supported profile and limits

Atlas models one ordinary, properties-only classpath artifact on each side. It supports canonical language, optional script/region, explicit `root`, and Chinese script inference. A host-default search may precede root fallback when no requested non-root bundle is available. Missing keys in a selected bundle inherit through that bundle's parent chain, rather than starting another host search.

Intake is limited to **16 MiB per JAR** and **256 KiB per contract**. The matrix permits up to 192 family scenarios and 4,096 paired key lookups. Unsupported profiles fail explicitly: custom controls/providers, Java class-based bundles, multi-release JARs, external manifest classpaths, nested launcher layouts, modules, locale variants/extensions, Norwegian special cases and Java legacy language aliases are outside the model. [Architecture and limits](docs/architecture.md).

[Maven's plugin guidance](https://maven.apache.org/plugin-developers/common-bugs.html#Creating_Resource_Bundle_Families) describes host-default selection; a [JavaFX packaging report](https://intellij-support.jetbrains.com/hc/en-us/community/posts/4404063063698-Package-JavaFX-applications-with-i18n-not-working?page=1) illustrates the gap between source resources and shipped paths. The [l10n Maven Plugin](https://www.mojohaus.org/l10n-maven-plugin/) is a useful source-bundle completeness check. Atlas traces versioned **packaged** artifacts under a release team's explicit deployment matrix. It is not a translation editor, general JVM emulator or proof of linguistic correctness.

## Develop and verify

From a source checkout, create a virtual environment with `python -m venv .venv`. Activate it with `source .venv/bin/activate` on Linux or `.venv\Scripts\Activate.ps1` in PowerShell. Install the locked build tools and the separate development checks, then build and install the wheel:

```sh
python -m pip install --require-hashes -r requirements-build.lock
python -m pip install ruff==0.11.13 pytest==8.4.2
python -m build --wheel --no-isolation
python -m pip install --no-index --no-deps --force-reinstall --find-links dist bundle-origin-atlas==0.1.0
python -m ruff check .
python -m pytest
python -m unittest discover -s tests -v
```

Install the wheel before running the suites: this `src/` project deliberately tests the installed package, including CLI subprocesses and web assets. Rebuild and reinstall after changing package code. Dependency installation needs package access or a prepared local wheelhouse; the test suites themselves run offline, use temporary workspaces and make only loopback HTTP requests. They use stdlib `unittest` and are collected unchanged by pytest. Release packaging tests use Git when available and skip explicitly when it is absent.

With a JDK providing `java` and `javac` on `PATH`, also run:

```sh
python examples/verify_handoff.py
```

The oracle checks **84** origin/value lookups against actual Java ResourceBundle selection and verifies both the blocked and corrected release gates. CI retains the Ubuntu/Python 3.11 and Windows/Python 3.12 matrix, runs Ruff, both test runners, wheel build/install and the JDK oracle, and keeps the existing Linux Chromium handoff check. Ruff checks syntax and Pyflakes correctness without requiring a formatting rewrite. Each Python/Java command has its own CI step so failures propagate on both operating systems.

To rebuild a release from committed Git `HEAD`, use `python scripts/build_release.py --out fresh-output` with the locked build tools installed. The output directory must be empty. The source ZIP includes this maintenance change manifest when committed. See [rebuilding details](docs/architecture.md#verify-and-rebuild).

## 中文简介

Bundle Origin Atlas 用于比较两个实际发行的 JAR，按明确的请求语言和主机默认语言，追踪每个关键译文最终来自哪个 `.properties` 文件。支持发现“文本不变但来源变化”、缺失键及打包问题，并记录风险接受理由、导出和独立复核发布门禁证据。Python 3.11+，运行时仅依赖标准库，可离线使用；Java 只用于开发阶段的独立对照验证。

新增 `show --host LOCALE`，可与 `--request`、`--key`、`--audit-id` 联合筛选发现列表；完整报告和门禁统计不受影响。请用 `gate` 判断发布状态：通过返回 0，未处置发现返回 3，无效输入返回 2。完整中文说明见 [README.zh-CN.md](README.zh-CN.md)。

MIT. Development assisted by AI; the screenshots, recording and fixture oracle are produced by running the software.
