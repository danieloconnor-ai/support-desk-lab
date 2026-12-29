# Verification · 29 December 2026

## Scope

Local fictional support demonstration. Source fingerprint `2aaf907a9f9c35111e36df3635cd57c3f86f883f4d3abfc02d3b90121e47de9a`.

The fingerprint is SHA-256 over each sorted relative path, NUL, file bytes and NUL. It covers root Python files, Python files in tests, style.css and test-agent.json. Documentation and screenshots are excluded.

## Results

- PASS · Test Agent full run, all six suites. CI, unit, integration, end-to-end HTTP, performance and security passed. The discovered graceful-shutdown check also passed.
- PASS · Python unittest discovery, 19 tests. The checks include all 25 status pairs, concurrent edits, duplicate creation, rollback on event failure, immutable history, privacy filtering, queue filtering and restart.
- PASS · Chrome headless at 320, 390, 768 and 1440 CSS pixels. Queue, agent and customer pages had no horizontal overflow, unlabelled form controls or empty buttons. Tab moved focus off the document body. The guide was included. At 320 pixels, 200% root text sizing passed the overflow check after a wrapping fix.
- PASS · Local security baseline reported zero findings. The OWASP/CWE source check passed. Dependency inspection identified no third-party application packages. The threat model contains hypotheses for review.
- PASS · The local read performance test completed 100 queue reads within its 3-second budget. This is a local fixture measurement.

Python 3.12.10 was used. The raw Test Agent report is `test-report.json`, generated locally and excluded from Git because it contains machine paths.

## Review and limits

Codex reviewed the implementation and screenshots during this build. A dynamic SQL statement was replaced with fixed parameterised SQL. A seed transition defect and fixture import issue were corrected before the fresh full run. The browser harness uses a temporary profile and database.

Independent human review, full keyboard journey, screen-reader testing, measured contrast, 400% zoom and real-device testing remain NOT RUN. The flagship 98+ score has not been awarded. The security runner reported no supported deployed web-control input. Identity, tenant isolation, production controls and hosted CI remain NOT RUN. The simulated views provide no authentication or access control.

## Next owner

Daniel can reproduce the commands in the README and review the demo before deciding whether to publish. A separate reviewer should repeat the walkthrough and accessibility checks before any stronger quality claim.
