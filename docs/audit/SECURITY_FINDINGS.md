# Security Findings

| ID | Severity | Finding | Status |
| --- | --- | --- | --- |
| SEC-01 | High | Live untrusted-repository container isolation tests not yet executed end-to-end | Open (requires explicit plan approval) |
| SEC-02 | Medium | Windows local Git descriptor snapshot fails closed (Linux-only verified) | Documented |
| SEC-03 | Medium | MPL-2.0 dev dependency `pathspec` redistribution review before public binary/source bundle | Open |
| SEC-04 | Low | `server.py` enforces loopback bind, Host/Origin validation, Bearer auth, and payload caps on every route; verified with live HTTP integration test | Mitigated & Tested |
| SEC-05 | Low | AI cannot self-approve experiments (`experiment.py`, `ai/workflow.py` enforce rejection) | Mitigated & Tested |
| SEC-06 | Low | CSV formula injection & HTML XSS neutralized in `reports.py` | Mitigated & Tested |
| SEC-07 | Low | Non-loopback Ollama URLs rejected in `ai/ollama.py` | Mitigated & Tested |
