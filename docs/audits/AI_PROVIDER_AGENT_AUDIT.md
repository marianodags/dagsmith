# AI provider and agent reliability

Selected mocked tests passed for Anthropic and OpenAI formats, cost accounting, retries and malformed responses in [backup-provider output](results/backup-provider.txt). Model health and discipline tests passed in [engineering output](results/backend-engineering.txt).

Core tests cover scripted planning, retries, cancellation and restart recovery. See [core output](results/backend-core.txt). No real provider requests or billing checks occurred.

## Proposed live validation

Obtain owner approval for one named provider and model, a maximum spend and the exact synthetic prompt. Send no project data. Record model ID, input/output token counts, latency and response status. Estimate cost from the provider's current rates before requesting approval. No estimate is available without a model and rates. No live request was made.
