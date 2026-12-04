# Interop matrix: 100 simulated devices (2026-12-04)

**Verdict: READY**

| Feature | Status |
|---|---|
| adapters_matrix | ready |
| buttons_100 | ready |
| edge_nlu | ready |
| fleet_100 | ready |
| live_llm | model not installed |
| nlu_voice | ready |
| press_latency | ready |
| safety_gate | ready |

Suite fleet: `9 passed, 19 subtests passed in 37.62s`

Suite buttons: `4 passed in 141.24s (0:02:21)`

Suite nlu_voice: `11 passed, 40 subtests passed in 17.99s`

All suites green: True
Press latency: n=20 p50=0.00197489996207878s p95=1.9533388999989256s (budget 5.0s)
Edge NLU: {'status': 'READY', 'accuracy': {'q8_0': 1.0, 'q4_K_M': 1.0}, 'artifact': 'D:\\OpenBridgeAI\\export\\phone_v4\\eval_gguf_compare.json'}

## Notes

- 100 sim devices: 79 Home Assistant + 20 MQTT + 1 Tuya, real adapter code.
- Buttons: every generated control pressed (toggle/slider/button/confirm) + exact undo; color sliders on non-color lights refuse cleanly (BLOCKED).
- NLU: deterministic keyword fallback (0 misroutes required) + spoken name orders + owner-allowed execution + drain screens.
- live_llm MODEL_NOT_FOUND: llama3.2:3b not installed; model-backed NL untested (deterministic paths only).
