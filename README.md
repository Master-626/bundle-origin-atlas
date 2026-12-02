# Bundle Origin Atlas

[中文](README.zh-CN.md) · [Watch a real audit](https://master-626.github.io/bundle-origin-atlas/watch.html) · [Downloads](https://github.com/Master-626/bundle-origin-atlas/releases/latest)

[![A release audit in Bundle Origin Atlas](docs/media/cover.png)](https://master-626.github.io/bundle-origin-atlas/watch.html)

**Which file actually supplies this string in the shipped JAR?** Compare a baseline and a release candidate with an explicit set of requested and host locales. A green key count can hide a Canadian French string silently inherited from French — even when the visible text stays identical.

### Try it offline

Python 3.11+; no Java, server account or network connection needed at runtime. Download the universal wheel and SHA256SUMS from the release. Compare the digest using `sha256sum` or PowerShell's `Get-FileHash`. In a new virtual environment:

```sh
python -m pip install --no-index --no-deps ./bundle_origin_atlas-0.1.0-py3-none-any.whl
bundle-atlas -w atlas-data demo
bundle-atlas -w atlas-data serve --port 8767
```

Open **http://127.0.0.1:8767/**. Follow a request/host pair, inspect the selected chain and the origin of an individual key, then compare an unchanged caption whose **provider moved**. Review packaging warnings. Acknowledge a finding only if the release owner accepts it; export the resulting gate evidence. Acknowledgment doesn't change a JAR. Comparing a corrected artifact creates a separate audit, not a new coat of paint on an old pass.

### Reproduce a handoff

```sh
bundle-atlas fixtures harbor-inputs
bundle-atlas -w atlas-data audit harbor-inputs/old.jar harbor-inputs/new.jar harbor-inputs/contract.json
bundle-atlas -w atlas-data show --key same.caption --request fr-CA
bundle-atlas -w atlas-data gate
# Exit 3: open findings. For an invalid input or operation, exit 2.
bundle-atlas -w atlas-data audit harbor-inputs/old.jar harbor-inputs/corrected.jar harbor-inputs/contract.json
bundle-atlas -w atlas-data gate
# Exit 0: corrected fixture. The original blocked audit is still available.
```

Use the audit and finding IDs printed by `show` for `ack`, `reopen`, `activate`, `export` and `verify`. Named exports are snapshots; download or read back an existing one rather than overwriting it. In a source checkout with the wheel installed and a JDK available, `python examples/verify_handoff.py` checks **84** origin/value lookups against Java's actual ResourceBundle selection and proves both release gates. All sample strings and JARs are generated specifically for this project.

![Same-text provider change](docs/media/route.png)

### What it models

One ordinary, properties-only classpath artifact on each side. The contract names exact bundle families and critical keys; no guessing which labels matter. Canonical language, optional script and region, and explicit `root` are supported; Chinese script inference is covered. JDK mode tries UTF-8 then falls back to Latin-1. Unsupported profiles fail rather than imitating custom controls or arbitrary application classes. [Architecture and limits](docs/architecture.md) · [Privacy](SECURITY.md).

[Maven's plugin guidance](https://maven.apache.org/plugin-developers/common-bugs.html#Creating_Resource_Bundle_Families) describes host-default selection; a [JavaFX packaging report](https://intellij-support.jetbrains.com/hc/en-us/community/posts/4404063063698-Package-JavaFX-applications-with-i18n-not-working?page=1) illustrates the gap between source resources and shipped paths. The [l10n Maven Plugin](https://www.mojohaus.org/l10n-maven-plugin/) is a useful source-bundle completeness check. Atlas instead traces versioned **packaged** artifacts under a release team's explicit deployment matrix. It is not a translation editor, general JVM emulator or proof of linguistic correctness.

MIT. Development assisted by AI; the screenshots, recording and fixture oracle are produced by running the software.
