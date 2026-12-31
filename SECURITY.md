# Security policy

## Reporting a vulnerability

Please do not publish an exploitable security issue in a public issue or pull request.

Use GitHub's private vulnerability reporting for this repository: open the repository's **Security** tab and choose **Report a vulnerability**. Include:
- the affected version or commit;
- the conditions needed to reproduce the issue;
- the security impact and any practical mitigation;
- a minimal proof of concept that does not access another person's data.

Do not include API keys, access tokens, private project files or personal data in the report. If private vulnerability reporting is unavailable, contact the repository owner privately rather than posting exploit details publicly.

## Deployment and data boundaries

Dagsmith is designed for local use by one operator on a Windows computer. Do not expose its local API or browser port directly to the public internet. The access token is a local access control, not a substitute for a hardened multi-user deployment.

Provider API keys are stored in the Windows credential vault. The local API token is stored separately under the Dagsmith data folder unless overridden by an environment variable. Backups omit the credential vault and API token, but may contain project content, documents, logs and source code. Treat backups as sensitive.

Dagsmith requires explicit approval for supported physical operations. Do not bypass approval checks or use generated designs as evidence of physical safety.

## Supported versions

Security fixes are developed on the current default branch. There is no published support or patch schedule yet.
