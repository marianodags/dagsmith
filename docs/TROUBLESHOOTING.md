# Troubleshooting

## The browser does not open

- Keep the start.cmd terminal window open.
- Copy the private link printed in that terminal into the browser.
- If the page says Dagsmith is not running, stop the old process and start it again.
- Do not share the private link; it contains the local API token.

## The port is already in use

Another process may already be listening on Dagsmith's configured port (8765 by default). Close the earlier Dagsmith process first. If the port belongs to another application, choose another DAGSMITH_PORT and restart. Do not expose the server port to the public internet.

## Planning says to choose a default model

Open Settings → Providers, add or select a working provider, then configure a model for the default role. A provider entry alone is not enough; the default model role must be set. Test the model from Settings before planning.

## A provider or model cannot be reached

- Check the provider address and network connection.
- For a local gateway, make sure its server is running and listening on the configured address.
- Check whether the selected model is actually available from that provider.
- Do not paste API keys into logs or screenshots. Replace a key if it has been exposed.

## Docker sandbox tests are blocked

- Install and start Docker Desktop, then wait until its engine is ready.
- Check the Docker capability on the Tools page.
- Confirm that the configured sandbox image is available.
- In the automatic local check, Docker sandbox tests skip when Docker or the image is missing. A skipped, blocked or inconclusive run is not a pass. Do not approve a change on the assumption that a blocked run succeeded.

## Firmware or external-tool checks are unavailable

Check the Tools page for the missing program and its expected path. PlatformIO, KiCad/ngspice, FreeCAD/CalculiX and other desktop tools are optional and are not installed by the basic Dagsmith setup. A mocked check is not the same as a real-tool run.

## The first PlatformIO build is slow

The first build may download platform packages, frameworks and libraries. Keep the terminal open and allow the download to finish. If it fails, read the full tool output and check network access and available disk space before retrying.

## A restore refuses the destination

Restore requires a new or empty folder. Choose a different folder; Dagsmith will not overwrite existing files. If the archive is damaged or its database and change bundles do not match, do not try to force the restore. Keep the original archive and current data unchanged.

## A proposed change cannot be applied after restore

Check that the backup contains the corresponding change bundle and that its commit matches the database record. A missing or mismatched bundle is a backup integrity failure; do not manually point the record at another commit.

## Tests fail after an update

- Read the first failing test and its traceback.
- Run the same test on the updated checkout.
- Check that backend dependencies and frontend packages were installed from the repository's locked files.
- Do not delete or weaken a failing test just to make the suite green.
- Keep the pre-update backup until the issue is resolved.

## Where to report a security issue

Do not post exploit details in a public issue. Follow the private reporting instructions in SECURITY.md.
