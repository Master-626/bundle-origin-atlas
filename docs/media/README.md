# Read the release routes

[Watch the walkthrough](https://master-626.github.io/bundle-origin-atlas/watch.html) · [Download MP4](walkthrough.mp4) · [English captions](walkthrough.vtt) · [Repeat the browser test](../../scripts/browser.md)

The original data-only JARs stage three regressions in `com.quayside.Messages`. A contract covers seven keys, three requested locales and two host defaults.

| View | What changes |
| --- | --- |
| [Regional override](route.png) | The selected Canadian French bundle still exists. Its `departure` key no longer does, so the French parent supplies “Embarquer”. |
| [Host-default fallback](host.png) | The English resource disappears. An `en-US` request on a French host now resolves the same key through French. The expanded search path separates requested and host candidates. |
| [Case mismatch](case.png) | On a root-default host, the mis-cased Chinese resource filename leaves `zh-CN` using “Board now” instead of “现在登船”. |
| [Source-only drift](gate.png) | `same.caption` still reads “Transit” but now comes from a different resource. Acknowledging that change with a reason leaves 23 of 24 findings open. |
| [Independent recheck](recheck.png) | Comparing the original baseline with the corrected candidate passes with zero findings and no inherited acknowledgements. The earlier blocked proof remains in its own audit. |

The tour downloads both blocked and passing JSON evidence. The corrected proof's old and new input digests are checked against the exact sample JARs chosen through the browser. An acknowledgement documents a decision; it does not fix a missing resource.
