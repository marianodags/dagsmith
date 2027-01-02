# User guide

This guide describes a safe first pass through Dagsmith. The exact tools shown depend on which local programs and model providers are installed.

## 1. Start and configure a model

1. Install the requirements in the README.
2. Start Dagsmith with start.cmd and open the private local link printed in the terminal.
3. Open Settings and add a provider. Use a local model gateway if you want model requests to stay on your computer.
4. Choose a model for the default role. Planning needs a default model.
5. Check the Tools page. A listed tool may be missing or only mocked; read its status before relying on it.

Do not paste passwords, access tokens or confidential source material into an untrusted model provider.

## 2. Create a project

Create a project and choose the correct lifecycle:
- **Engineering:** hardware and multidisciplinary engineering work.
- **Software:** a software product workflow.
- **Hybrid:** a software workflow connected to one or more engineering disciplines.

The lifecycle type is fixed when the project is created. Read the project description and classification carefully before proceeding.

## 3. Work through software lifecycle records

For software and hybrid projects:
1. Review the product brief and write down the problem, scope, non-goals, outcomes and assumptions.
2. Record requirements and acceptance criteria. Keep requirements specific enough to verify.
3. Record risks with an owner and mitigation, plus architecture decisions and milestones where relevant.
4. Use the lifecycle tab to review stage records and evidence. Gates exist for INCEPTION, PLANNING, DEVELOPMENT, QA and BUILD_RELEASE. CI/CD, deployment, operations, maintenance and feedback are records only and cannot pass a gate yet. A passed gate records your review evidence; it is not a production certification.
5. Keep trace links between requirements, decisions, changes and test evidence.

## 4. Link a local repository and propose a change

1. Create or open a normal local Git repository on the same computer.
2. Add its folder in the project's Repositories tab. Dagsmith reads the repository; it does not take over your checkout.
3. Propose a change by supplying complete text for each file or selecting a text file with the file picker.
4. Read the exact diff and commit shown by Dagsmith.
5. Run the tests in the sandbox. A blocked or inconclusive run is not a pass.
6. Decide whether to approve or reject the exact commit. Approval without passed tests requires an explicit reason.
7. Applying an approved change adds a new branch to your repository. It does not check out the branch, merge it, push it or deploy it.

The test runner shares its process with some test code, so a malicious test could attempt to forge its own result. Read the proposed code as well as the test report.

## 5. Test evidence and releases

Open a test run to inspect the exact commit, test cases, output and sandbox details. Download its generated JUnit XML when you need an external test report. Link passing tests to requirements only when the test genuinely verifies the requirement. Retire an obsolete link with a reason.

A release is a local record and folder. It is not a deployment or publication. Keep your original repository and backup until you have checked the result.

## 6. Backups and recovery

Make backups before major changes and before updating Dagsmith. Backups include project data and the recorded proposed-change history. They do not include provider keys in the Windows credential vault or the local API token. Restore only into a new or empty folder, then configure provider credentials again.

## 7. Physical engineering safety

Generated calculations, simulations, circuit layouts and firmware are not proof that a physical system is safe. Inspect designs, verify component datasheets, perform independent review and controlled bench testing. Physical actions remain subject to explicit approval.

## 8. Use Embedded Studio

Open **Electronics → Embedded studio** and select a project. Choose the board and pins, then review the digital checks. Save a passing design to create a project version. Download its ZIP for the source, wiring table, bill of materials and design record.

For a saved version, choose **Prepare DC simulation** to inspect the model and assumptions. **Run DC simulation** records the result in the project. The model covers an ideal LED in the on state. It omits the button and physical effects. The Studio does not compile or upload the generated firmware. See [Embedded Studio](electronics/EMBEDDED_STUDIO.md).

## 9. Find and reuse project evidence

Use **Search project artifacts** in the project workspace to find saved versions by content, type or version. In Knowledge, save project research notes with the source and your confidence. A local passage match confirms the excerpt exists in the saved text. It does not verify the claim.

Open Academic and select a portfolio project to view its stored evidence and study guide. The guide reports existing records and gaps. It does not run new tests. For a saved PCB, the workspace **Case** view can export an enclosure handoff using the dimensions you enter. Check physical fit independently.
