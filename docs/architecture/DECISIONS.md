# Decisions

1. Local-first, no mandatory paid service; static frontend is useful for explicitly synthetic demonstrations.
2. Git CLI supplies real operation semantics; argument arrays and a controlled environment are mandatory. A clone is not itself a security boundary.
3. Separate identity of a canonical plan, resulting tree and resulting history. Identical trees do not imply identical histories.
4. Reference quality and incomplete search are first-class; observed equivalence is limited to the protocol.
5. Containers fail closed; approval binds immutable plan, image, resource/network policy and commands. No implicit image downloads.
6. AI is optional and cannot authorize or execute tools outside deterministic controls.
7. Initial choices require verification on supported platforms; no unverified isolation guarantees.
