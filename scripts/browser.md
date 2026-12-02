# Reproduce the browser walkthrough

Use three **new** destinations for the demo workspace, sample archives and browser evidence. The check creates an acknowledgement and a second audit in the workspace; do not point it at a real release review.

1. Install Bundle Origin Atlas from the README. Run `python -m bundle_origin_atlas -w ./atlas-demo demo`, then `python -m bundle_origin_atlas fixtures ./atlas-fixtures`.
2. In one terminal start `python -m bundle_origin_atlas -w ./atlas-demo serve --port 8768`.
3. In another terminal, at the repository root, install the optional UI-test tools: `npm install --no-save --package-lock=false playwright-core@1.63.0` and `npx playwright-core install chromium`.
4. Run `node scripts/browser.cjs http://127.0.0.1:8768 ./atlas-evidence ./atlas-fixtures`. The JSON evidence includes the actual browser-download digest.

Set `CHROME_PATH` to use an existing Chrome installation. For an optional raw WebM capture, install FFmpeg with `npx playwright-core install ffmpeg` and set `RECORD_VIDEO=1`. These are verification tools, not application dependencies.
