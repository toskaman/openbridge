# Vendored test-vector provenance

Retrieved 2026-12-13. Both files are committed test data; keep this note with them.

## `matter_tlv_vectors.json` — Matter TLV

Rows are `{"hex": "..."}` wire encodings consumed by `tests/fabric/test_matter_tlv.py`
(`OfficialVectors`): each row must decode, and context-tagged shapes must
re-encode byte-identically.

| Row | Source |
| --- | --- |
| Encoding3 `d5bbaaddcc010088020018` | connectedhomeip `TestTLV.cpp`, `WriteEncoding3` / `AppendEncoding3` |
| AppendedEncoding3 `d5bbaaddcc010088020089020018` | connectedhomeip `TestTLV.cpp`, `AppendEncoding3` |
| Encoding2 element 1 `d5bbaaddcc0100c9bbaaddcc020088020018` | connectedhomeip `TestTLV.cpp`, `WriteEncoding2` (first element) |
| Encoding2 element 2 `950100880200c9bbaaddcc020018` | connectedhomeip `TestTLV.cpp`, `WriteEncoding2` (second element) |
| Encoding5 element 1 (60 bytes) `d5bbaaddcc0100c9...1818` | connectedhomeip `TestTLV.cpp`, `WriteEncoding5` (first element) |
| CSA spec Ch. 5 example `152c000a3132333435363738393018` | Matter Core Specification, Chapter 5 (TLV) worked example: a structure with context tag 1 holding the UTF-8 string "1234567890" |
| Encoding1 (381 bytes) | connectedhomeip `TestTLV.cpp`, the static `Encoding1[]` array (`CHECK_ABI` data, line ~293), extracted by regexing the `0x..` literals to hex |

Source repository: https://github.com/project-chip/connectedhomeip
File: `src/lib/core/tests/TestTLV.cpp`
Pinned commit: `3e201930b3019c69194a6cc46f3505584dffdde0` (master tip at retrieval;
file blob `e8170b6f1385ce996a227d3a4f27ba89148a803b`)
Raw URL at the pin: https://raw.githubusercontent.com/project-chip/connectedhomeip/3e201930b3019c69194a6cc46f3505584dffdde0/src/lib/core/tests/TestTLV.cpp

License: Apache-2.0 (connectedhomeip repository license; `TestTLV.cpp` header:
"Copyright (c) 2020-2023 Project CHIP Authors ... Licensed under the Apache
License, Version 2.0"). The CSA specification example row is a single worked
encoding example from the Matter Core Specification Chapter 5.

## `cpace_draft_vectors.json` — CPace

One row: draft-irtf-cfrg-cpace-21, Appendix B.1 (`transcript_ir` test vector),
fields `prs`, `ci`, `sid`, `ya`, `yb`, `g`, `Ya`, `Yb`, `ad_a`, `ad_b`, `isk`.
Consumed by `tests/fabric/test_cpace_vectors.py` (`DraftVectors`), which checks
`generator()`, both shares, and `isk()` against the row.

Source: IETF Internet-Draft draft-irtf-cfrg-cpace-21, Appendix B.1.

Copyright (c) IETF Trust and the persons identified as the document authors.
All rights reserved. This document is subject to BCP 78 and the IETF Trust's
Legal Provisions Relating to IETF Documents in effect on the date of
publication (the Revised BSD License terms for code components; text excerpts
reproduced for testing under the IETF Trust notice).
