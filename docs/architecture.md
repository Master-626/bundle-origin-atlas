# How the atlas draws a route

1. Read two ZIP directories without extraction. Match exact archive paths to each named family. Inspect resources and manifest constraints; surface case/candidate mistakes rather than normalizing actual paths.
2. Derive the Java candidate chain for each requested locale. If the request has no eligible non-root bundle, a host-default search can precede the root fallback. Key lookup follows the parents of the selected bundle, not a second independent fallback search. Track the provider, value and digest separately.
3. Compare both sides; a provider change with equal text is significant. Package warnings and route/key changes are reviewable findings. A gate decision records a reason, not a patch. Changed artifact bytes or a changed contract do not inherit an old decision. Inspect the prior audit separately.
4. Serve the same desk to the local browser and CLI. Guard mutations by IDs and revisions, stage writes, and verify named exports before download. The gate JSON is evidence, not a digital signature: anyone with the complete workspace can replace it.
5. The integration oracle compiles only the repository's own Java source. JAR entries are read as data; a restricted ResourceBundle.Control delegates candidate selection and parent management to the JDK. A second lookup with provider markers distinguishes identical text. No user-supplied class, initializer or external archive dependency is run.

## Bounds

The desk admits at most 16 MiB per JAR and 256 KiB per contract. The engine limits directory entries (4,096), selected resource size (1 MiB) and total selected bytes (12 MiB); the matrix has at most 192 family scenarios or 4,096 paired key lookups. The profile excludes custom controls, Java class-based bundles, multi-release semantics, external manifest classpaths, arbitrary classpaths/modules, locale variants/extensions, Norwegian special cases and JDK legacy language aliases. It is not a universal locale fallback model. Values can be private. Acknowledgment is deliberately local policy. There is no key-management service.

## Verify and rebuild

With the wheel installed, run `python -m unittest discover -s tests -v` and `python examples/verify_handoff.py` from the checked-out tag (JDK required only for that oracle). See the Linux/Windows workflow for the browser test. To rebuild from the Git tag, make a fresh environment, install `requirements-build.lock` using pip's `--require-hashes`, then run `python scripts/build_release.py --out fresh-output`. Use the exact Python/build toolchain for byte-comparing wheel and source ZIP hashes; the source archive contains no VCS database, runtime cache or personal audit data.

[Oracle candidate rules](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/util/ResourceBundle.Control.html) · [PropertyResourceBundle encoding](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/util/PropertyResourceBundle.html).

A recipient with the three original files can verify a downloaded gate without opening a workspace: `bundle-atlas check-proof gate.json old.jar new.jar contract.json`. A valid **blocked** report is still blocked; successful proof verification certifies consistency, not release approval.

## One measured workload

`python scripts/benchmark.py` generates two small, highly compressible synthetic JARs (3,502 and 3,610 bytes in the measured run). It traces 128 keys over 8 requested locales and 3 hosts: 3,072 paired lookups. The Windows CPython 3.12.10 run took a median **32.0 ms** over seven runs, range **25.70–34.87 ms**. This is in-memory engine time including archive parsing, not a promise about disk I/O, server response, export verification or large real-world JARs.
