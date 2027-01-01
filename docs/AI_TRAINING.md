# OpenBridge's own command model

> 🇫🇷 [Lire en français](AI_TRAINING.fr.md)

OpenBridge understands requests with a small local model trained for it: **Llama 3.2 3B + a LoRA adapter**,
running on the owner's own GPU. It never acts by itself: every reply goes through the router gate
(`src/runtime/nl_router.py`), a registered skill, the typed primitive, consent, and a read-back.

## The official model, everywhere a request is understood

Since 23 November 2026, `openbridge-intent` ([v6](#v6-1-january-2027-short-prompt-one-line-answer-the-homes-own-devices) since 1 January 2027) is declared in [config/runtime_models.json](../config/runtime_models.json)
as the **official command model** (digest-pinned like the other built-in models, `src/ai/own_model.py`). It is tried
first by every path that turns words into a skill:

| Path | Before | Now |
|---|---|---|
| `openbridge ask`, the app's command box, `/api/v2/command` | Llama 3.2 3B (general) | **openbridge-intent**, then Llama 3.2 3B if absent |
| Voice and text from the Companions (phone, TV, watch) | Llama 3.2 3B | **openbridge-intent**, then Llama 3.2 3B |
| `openbridge ha say` | openbridge-intent | openbridge-intent |
| Planning, advice, generated UI (`propose`, `plan-text`, `compose-text`) | Llama 3.2 3B / Glimmer | unchanged: the command model only maps requests to skills |

Every answer says which model understood it (`understood_by` in `ask`, `provenance.model_id` in the intent). When the
command model is not installed, or answers something unusable, the general model takes over once; nothing is guessed.
`openbridge models list` shows whether it is installed and matches the pinned digest.

## v6 (1 January 2027): short prompt, one-line answer, the home's own devices

v6 is the official model (`openbridge-intent:v6`). v4 keeps its tag `openbridge-intent:latest` and still answers on a PC
where v6 is not installed.

**What was slow.** Writing the answer took about 95 % of a request: a JSON object of some 62 tokens. The prompt carried the whole
skill catalogue, 3 100 tokens, and with 24 to 32 devices it no longer fitted the 4 096-token window.

**What was misunderstood.** v3 to v5 were trained without the list of the home's devices, while production always sent
it. The model had never learned to copy the name of a device.

| | v4 | v6 |
|---|---|---|
| Prompt | catalogue of 47 skills, devices, request (about 3 100 tokens) | devices, last turns, request (typically 60 to 400 tokens) |
| Answer | JSON, about 62 tokens | one line per action, 7 to 16 tokens: `home.set_brightness\|Lampe salon\|value=30` |
| Device names | generic English (`living room lamp`) | the exact name from the home's list |
| Several actions, follow-ups, corrections | not trained | trained ("turn off the lamp and the TV", "and the bedroom one", "no, the kitchen") |
| A skill registered after the training | in the catalogue | one description line in the prompt |
| Skills in the training data | 25 | 47 of 47 |

`src/ai/command_codec.py` writes the prompt and reads the answer back into the reply the router already checks. A line
outside the format is refused, never guessed, and the general Llama 3.2 3B takes over once.

### v4 and v6 on the same requests

Measured on the RTX 4060 Ti through the router's own gate, one model at a time on the GPU. The first three sets were
sealed: nobody looked at them while v6 was being tuned. "Wrong actions" counts an action that is not the right one;
"acted instead of refusing or asking" is the part of it where nothing should have run.

| Test set (requests) | v4 correct | v6 correct | Wrong actions v4 → v6 | Acted instead of refusing or asking |
|---|---|---|---|---|
| Independent requests, no device list (258) | 63.6 % | **88.4 %** | 73 → 26 | 16 → 3 |
| Independent requests in a home with named devices (94) | 38.3 % | **90.4 %** | 46 → 4 | 10 → 1 |
| Real requests typed or spoken to OpenBridge, clear ones only (248) | 59.3 % | **80.6 %** | 90 → 40 | 46 → 9 |
| Older home set (v3) (44) | 86.4 % | **90.9 %** | 5 → 3 | 0 → 0 |
| Older chores set (v4) (17) | 88.2 % | **94.1 %** | 2 → 1 | 0 → 0 |
| Older v5 set (48) | 52.1 % | **83.3 %** | 15 → 8 | 3 → 1 |

Median time per request: **1.04 s → 0.14 s** without a device list, **1.03 s → 0.17 s** with one.

The three older sets were looked at while v6 was tuned (their sentences are kept out of the training data), so they only
show that nothing was lost. They also score the generic English device names v6 no longer needs. The real requests come
from the owner's own logs: they stay on the owner's PC and are not published.

### How v6 was trained

`make_dataset_v6.py` draws a small home (French or English names, rooms, brands, aliases), puts one of 5 400 phrases
written for it by an AI assistant (`bank_v6/`) on one of its devices and asks for the exact name. Words that fit two devices must be answered with
a question, a missing device with nothing. Typing slips and Whisper's real mishearings are mixed in. Any sentence close
to a test request (word Jaccard ≥ 0.7) is dropped.

Two passes: 20 014 rows for 2 epochs (2 514 steps, 75 min, 9.9 GB of VRAM), then 20 148 new rows for 1 epoch (1266 steps,
38 min) aimed at the mistakes seen on the development half: reboot and factory-reset requests, locks named by their
brand, "all the living room lights", orders taken back, and repeated words.

```
python dev/ai_training/make_dataset_v6.py --bank dev/ai_training/bank_v6 --noise dev/ai_training/bank_v6/noise.json \
    --v5 E:/OpenBridgeAI/data_v5 --exclude dev/ai_training/eval_v6/*.jsonl --out E:/OpenBridgeAI/data_v6
python dev/ai_training/train_command.py --base <llama-3.2-3b-instruct> --data E:/OpenBridgeAI/data_v6 --out E:/OpenBridgeAI/v6/run1
python dev/ai_training/export_gguf.py --base <llama-3.2-3b-instruct> --adapter E:/OpenBridgeAI/v6/run1/adapter \
    --out E:/OpenBridgeAI/v6/export --llama-cpp <llama.cpp> --outtype q8_0
ollama create openbridge-intent:v6 -f Modelfile     # num_ctx 2048, SYSTEM "OpenBridge command", Llama 3 template
python dev/ai_training/eval_command.py --model openbridge-intent:v6 --format compact --data dev/ai_training/eval_v6 \
    --split independent.sealed independent_devices.sealed --out result.json
```

### Limits of v6

- The independent sets were written by an AI assistant that had not seen the training data, the real ones come from one home. Another home can give other scores.
- These scores start from text. A badly heard sentence stays hard: v6 was not measured on a real microphone.
- Two actions in one sentence are understood, but approval, receipts and Undo handle one at a time: OpenBridge asks which one
  comes first.
- v6 can still invent a skill that does not exist (`tv_pause` for "pause the TV"): OpenBridge refuses it and nothing runs.
- The speed needs a graphics card. A mini PC without one relies on the deterministic rules: on the ChinaPC W6, v4
  takes 35 to 106 s per request, and v6 was not measured there.
- After an idle hour Ollama unloads the model. Reading it back from a slow disk can take longer than the 30 s a request
  may wait: that request goes to the fallback and the model is loaded in the background for the next one.

## What it understands (v3, 23 November 2026)

- **Three dialects:** French, US English and UK English ("pop the kettle on", "the big light", "lounge", "telly").
- **Every kind of home device:** about 30 kinds (lamps, LED strips, fairy lights, plugs, coffee machine, kettle,
  fans, heaters, AC, speakers, Sonos, soundbars, blinds, shutters, curtains, locks...) in 9 rooms. Device refs are
  canonical English ("la lampe de chevet" → `bedside lamp`), whatever the language of the request.
- **25 skills:** the original 12 plus `home.turn_on/turn_off/set_brightness/set_temperature/media_play/media_pause/
  media_volume/cover_open/cover_close/lock/undo`, `links.create` (new features by voice: "when the TV starts
  playing, dim the kitchen lights to 20 %"), `create.suggest` and `learn.report`.
- **Refusals and questions:** unlocking, garage doors, gates and alarms are refused; "turn it on" asks which device;
  "dim the lamp" asks for a value; things OpenBridge cannot do (pizza, weather, bins) are declined.

## How it was trained

| Step | Detail |
|---|---|
| Data | `dev/ai_training/make_dataset_v3.py`: 2 862 training lines (1 400 v2 commands + 1 462 home lines), typos, missing accents, fillers. 20 % of templates are test-only. |
| Independent test | `home_families.HOME_NOVEL` and `novel_test.py`: requests written by hand, never trained on. |
| Training | LoRA r16 continued from the v1 adapter, 1.2 epochs, lr 1.5e-4, 401 steps, 3 h 10 on an RTX 4060 Ti (9.4 GB VRAM). |
| Scoring | `evaluate.py`: every reply goes through the router's own `_interpret()`; "fully correct" = same decision, skill, params and device refs. |

## v4 (24 November 2026): household chores, the official model until v6

v4 continues the v3 adapter on `make_dataset_v4.py` (3 212 lines: v3 + 185 chore lines + 165 robot-vacuum lines that
name the robot), 1 epoch, lr 1e-4, 402 steps, 3 h 22 on the RTX 4060 Ti. Scores on **exactly the same requests** as v3:

| Test set | v3 | **v4** |
|---|---|---|
| Hand-written chore requests, never trained on (17) | 47.1 % | **88.2 %** (decision 100 %, 0 chore run as a command) |
| Held-out chore templates (24) | 37.5 % | **95.8 %** |
| Home held-out templates (132) | 90.2 % | **93.2 %** |
| Every held-out template (417) | 94.2 % | **94.5 %** |
| All hand-written requests (201) | **96.0 %** | 95.5 % (−1 request) |
| Home requests written by hand (36) | **100 %** | 97.2 % (−1 request) |

New misses: "mets le salon à 20 degrés" (temperature, wrong device ref), "fais sonner le robot" (start instead of
find), "un peu plus de volume" (acts instead of asking which TV). Four v3 misses are fixed. The owner chose v4 for its
gain on chores and home requests; v3 stays installed as `openbridge-intent-v3`.

**Training on Windows: keep PyTorch inside the card's memory.** The first two v4 runs crawled at 100-250 s per step
instead of ~30 s: PyTorch's cache grew to the whole 16 GB card, and Windows silently spilled the rest into shared RAM.
`train_lora.py --vram-fraction 0.72` caps it (9.3 GB used, full speed); use it whenever other apps share the GPU.

## v5 (12 December 2026): every registered skill, discovery, peripherals and sharing

v5 is the **data release** for the next adapter. The installed model stays v4 until the owner runs the
command below: this repository ships the corpus, its guards and its held-out sets, not a new digest.
`make_dataset_v5.py` continues the v4 data and adds the parts of the product the command model did not
know yet, under three hard rules:

| Rule | How it is enforced |
|---|---|
| Every gold reply is executable | `tests/unit/test_ai_training_dataset_v5.py` sends every line through the router's own `_interpret()`; an unknown skill, bad params or a refused target fails the suite |
| Every registered skill is covered | `coverage.json` is built from `src/runtime/skills.py`; `uncovered` must stay empty |
| Nothing held out is trained on | v5 test and novel lines are checked against the whole corpus, v4 included; train lines that echo them (word Jaccard ≥ 0.7) are dropped |

| Family | Skill | What it teaches |
|---|---|---|
| `v5.tv_wake`, `v5.tv_sleep` | `tv_wake`, `tv_sleep` | screen on and screen off, distinct from powering a device |
| `v5.pc_wake` | `pc.wake` | Wake-on-LAN for a computer the owner named |
| `v5.sensors` | `companion_show_sensors` | show measured sensors on a paired Companion |
| `v5.glasses` | `engo_control` | ENGO 3 / ActiveLook status |
| `v5.discover` | `fabric.status` | summary of the fabric: how many devices, what is online (a full rescan stays the deterministic `discover` voice intent; a full list is `device_facts` per device) |
| `v5.device_state` | `device_facts` | is the TV connected, state of the watch, facts of a device |
| `v5.share_link` | `links.create` | cross-device links with both devices named |
| `v5.suggest` | `create.suggest` | which features the devices can share |
| `v5.learn` | `learn.report` | which devices are reliable |
| `v5.ui` | `ui.generate` | a control screen for the Companion, built from the devices found |
| `v5.probe` | `capability_probe` | measure what a TV, phone or watch can do (read-only), distinct from its stored facts |
| `v5.help` | `help.tutorial` | an install or debugging question mapped to one topic id; the answer is read from the guides, never generated |

Corpus built on this machine: **4 738 train (787 new), 640 test (87 new), 275 novel (48 new)** lines,
**44 / 44** registered skills covered (`capability_probe` 65 / 7 / 4, `help.tutorial` 157 / 8 / 5 over 20 topics;
new reporting sets `probe_novel` and `help_novel`). Test and novel lines are deduplicated, links are held out by whole
template (one per dialect) so the sharing family really trains, and the builder removed 12 v4 training
lines that duplicated a v4 test line, so the older leak no longer inflates v4's scores.

### Which component answers which request

The command model maps one request to one registered skill. It does not own the rest of the product:
training it on those requests would teach it to refuse a supported feature or to claim work it never did.

| A user asks | Answered by | Model involved | Proof |
|---|---|---|---|
| "turn off the kitchen light", "dim the TV to 20" | command model → registered skill → typed primitive | openbridge-intent | [evaluation sets](#reproduce), `home_battery.py` |
| "how many devices are connected", "is the watch online" | `fabric.status`, `device_facts` | openbridge-intent | `tests/unit/test_ai_training_dataset_v5.py`, `tests/runtime/test_nl_intent_routing.py` |
| "scan for Bluetooth", "find my peripherals" | `ble_scan_room`; a full rescan is the deterministic `discover` voice intent | openbridge-intent / rules | `src/ai/voice_intent.py`, `tests/unit/test_ai_device_matrix.py` |
| "measure what the TV can do", "teste ce que la TV sait faire" | `capability_probe` (registered skill, route `capability_probe`, primitive `device_capabilities`); also run automatically by `auto_probe`. Read-only, so when no model answers, or the model gives no device, a rule targets the one device the request names by kind (never with two TVs) | openbridge-intent, or rules | `tests/runtime/test_capability_probe_nl.py`, `tests/runtime/test_auto_probe.py`, `tests/runtime/test_routing_media.py` |
| "make me a remote", "build a control screen" | `ui.generate` → route and primitive `ui_generate`, built on `custom_ui.generate` / `control_profiles`: the model asks for a screen (form factor, name, save), the PC picks the paired Companion and builds every control from ready routes | openbridge-intent | `tests/runtime/test_ui_generate_primitive.py`, `tests/runtime/test_ui_generation_matrix.py` |
| "move this feature to my other device" | Capability Forge transplant (`/api/v2/transplant/*`) | planner model, validated deterministically | `tests/forge/test_transplant.py` |
| "what is wrong with the TV" | `/api/v2/diagnose`, `fabric_diagnosis`, `diagnostic_report` | none: evidence-based findings | `src/runtime/fabric_diagnosis.py`, `tests/unit/test_ai_device_matrix.py` |
| "how do I install the Companion / enable ADB", "port already in use" | `help.tutorial` → `src/runtime/tutorial_help.py`: the model names one of 20 topic ids, the PC reads the answer from `docs/tutorials/01..07`, `docs/TROUBLESHOOTING.md` and `INSTALL_FACTS.json` and validates it (section present, French layout matches, links resolve, Python versions match the facts). Without a model, a rule matches the topic | openbridge-intent (topic only), or rules | `tests/runtime/test_help_tutorial.py` |

### Corpus fingerprint and measured token window

Every built corpus folder carries `manifest.json`: per-file SHA-256 and line count, plus an overall
fingerprint computed with normalized line endings so Windows and Linux agree.
`python dev/ai_training/make_dataset_v5.py --check --out <folder>` rebuilds the corpus into a temporary
folder and compares it file by file; on any mismatch or missing manifest it prints `STALE` and exits
with code 1. `--write-manifest` stamps `manifest.json` onto a folder whose files already match. This
exists because of a real incident: the first `data_v5`, built before the `help.tutorial` family was
added, contained no `help.tutorial` lines yet passed for a fresh corpus.

`train_lora.py` now computes its token window from the loaded corpus (longest prompt plus its answer,
rounded up to a multiple of 64) instead of relying on the 3 072 length stated in the guide. Measured on
`data_v5b` with the `llama-3.2-3b-instruct` tokenizer on 12 December 2026:

| Metric (`data_v5b`, `llama-3.2-3b-instruct`, 12 Dec 2026) | Value |
|---|---|
| Training rows | 4 738 |
| Longest row (prompt + answer) | 3 094 tokens |
| p99 length | 3 081 tokens |
| Rows beyond 3 072 tokens | 127 |
| Rows beyond 2 560 tokens | 4 738 / 4 738 (all rows; the old 2 560 default cut every answer) |
| Measured window (rounded up to 64) | 3 136 tokens |

`--max-len` still sets the window manually when a fixed ceiling is wanted, and the `unsupervised` guard
stops the run before step 1 if any answer is truncated.

### Evaluate v5 before replacing the official model

Run the installed v4 on the two new splits first: that is the baseline. Then train, export and evaluate
the candidate on the same splits. Replace `openbridge-intent:latest` only when the candidate beats v4 on
`v5_test` and does not regress `home_novel`, `chores_novel` or `novel`.

Build the corpus, then check the folder against the builder before you trust any score: the check
rebuilds the corpus in a temporary folder, prints `STALE` with every file that differs or is missing,
and exits with code 1. A stale folder stops the path here, before a training run or a score.

```
python dev/ai_training/make_dataset_v5.py --out E:/OpenBridgeAI/data_v5
python dev/ai_training/make_dataset_v5.py --check --out E:/OpenBridgeAI/data_v5   # must match the builder
python dev/ai_training/evaluate.py --backend ollama --model openbridge-intent --data E:/OpenBridgeAI/data_v5 --split v5_test --out E:/OpenBridgeAI/runs/v4_v5_test.json
python dev/ai_training/evaluate.py --backend ollama --model openbridge-intent --data E:/OpenBridgeAI/data_v5 --split v5_novel --out E:/OpenBridgeAI/runs/v4_v5_novel.json
python dev/ai_training/train_lora.py --base <llama-3.2-3b-instruct> --data E:/OpenBridgeAI/data_v5 \
    --out E:/OpenBridgeAI/runs/llama3b_v5 --init-adapter E:/OpenBridgeAI/runs/llama3b_v4c/adapter \
    --epochs 1 --lr 1e-4 --vram-fraction 0.72
```

Then export (merge → GGUF q8_0 → `ollama create`), evaluate the candidate on `v5_test`, `v5_novel`,
`home_novel`, `chores_novel` and `novel`, and record every number in this file. A candidate that only
looks better on `v5_test` is not promoted. `dev/ai_training/promote.py` applies the rule mechanically:

```
python dev/ai_training/promote.py --baseline runs/v4_v5_test.json runs/v4_home_novel.json \
    --candidate runs/v5_v5_test.json runs/v5_home_novel.json --primary v5_test
# exit 0: PROMOTE   exit 1: keep the official model   exit 2: a file is unusable
```

**Honest limit:** no v5 score exists yet. The corpus is built and guarded on this machine; the fine-tune
was lost to a power cut on 13 December and was not run again: its data went into v6.

## Results (v3)

Served by Ollama (GGUF q8_0, 3.4 GB), median **0.94 s** per request on an RTX 4060 Ti. The PyTorch adapter gives
exactly the same scores at 6.5 s.

| Test set | OpenBridge v3 (Llama 3.2 3B) | Llama 3.1 8B (general, 2.7× larger) |
|---|---|---|
| Home requests written by hand (36) | **100 %** | 16.7 % |
| Home held-out templates (141) | **90.8 %** (decision 95.7 %) | 23.4 % |
| All hand-written requests (202) | **96.0 %** (decision 98.5 %) | not run |
| Every held-out template, old and new skills (451) | **94.7 %** (decision 98.0 %; en 96.6 %, fr 92.6 %) | not run |

v1 (12 skills only) on its own test set: 96.6 %. Base Llama 3.2 3B before training: 39.7 %.

### Real test through OpenBridge on Home Assistant

`dev/ai_training/home_battery.py` runs 47 spoken requests through `openbridge ha say` against a real Home Assistant
(demo devices): model → router gate → typed primitive → Home Assistant → read-back.

| | Result |
|---|---|
| Understood (en-US / en-GB / fr) | **47 / 47** (100 % / 100 % / 100 %) |
| Acted and verified by read-back | **30 / 30**. First run 27 / 30: the 3 misses were thermostat requests sent to a heat/cool-range thermostat; fixed (only devices that support the action are matched) |
| Speed, request to read-back confirmed | median 1.1 s for understanding (Ollama) |
| Links created by voice | 3 / 3; one approved and fired for real: `VERIFIED` |
| Refusals | unlock, garage, alarm, pizza: all refused |

## Honest limits

- **French held-out phrasing is the weak spot:** 81.8 % vs 98.7 % in English on the held-out templates. Typical
  misses: rare slang ("boucle la porte"), "son de l'Echo à 32" read as play instead of volume, "sors les poubelles"
  read as emptying the vacuum's dustbin. On 17 hand-written chore requests ("sors les poubelles stp", "take the
  trash out please"), v3 is right only **47.1 %** of the time. Two fixes:
  - **A confirmation when the model hesitates** (in place now, every model): a robot-vacuum or TV skill whose request
    never names the device ("sors les poubelles" → empty the robot's bin) is asked back ("Vous parlez du robot
    aspirateur ?") instead of run. Typos are tolerated; on the training generator, fewer than 1 % of real vacuum and
    TV requests are asked back. Follow-ups ("pause it") keep their device from the conversation.
  - **v4 data** (`make_dataset_v4.py`): about 70 chore phrasings in French, US and UK English (bins, dishes, laundry,
    pets, plants...), all "no registered skill does this", next to every vacuum command that names the robot;
    hand-written chore requests held out (`chores_novel`). Trained into v4: see [v4](#v4-24-november-2026-household-chores-the-official-model-until-v6).
- **Ollama import:** Ollama 0.40 on Windows cannot import merged safetensors without the MLX runtime, so the model
  goes through a GGUF conversion with llama.cpp (`convert_hf_to_gguf.py --outtype q8_0`), then
  `ollama create openbridge-intent`. `dev/ai_training/serve_hf.py` serves the adapter directly when that is not
  possible (same scores, 6.5 s).
- **Demo devices only:** the real test used Home Assistant's demo integration, not physical bulbs or plugs yet.
- **`home.undo` across two separate `ha say` calls** has nothing to undo yet (the Undo snapshot lives in memory).

## Reproduce

```
python dev/ai_training/make_dataset_v3.py --out E:/OpenBridgeAI/data_v3
python dev/ai_training/make_dataset_v4.py --out E:/OpenBridgeAI/data_v4 --v3 E:/OpenBridgeAI/data_v3   # v4: + chores
python dev/ai_training/train_lora.py --base <llama-3.2-3b-instruct> --data E:/OpenBridgeAI/data_v3 \
    --out E:/OpenBridgeAI/runs/llama3b_v3 --init-adapter E:/OpenBridgeAI/runs/llama3b/adapter --epochs 1.2 --lr 1.5e-4
python dev/ai_training/export_ollama.py --base <llama-3.2-3b-instruct> --adapter E:/OpenBridgeAI/runs/llama3b_v3/adapter \
    --name openbridge-intent --out E:/OpenBridgeAI/export   # merges; on Windows its Ollama import step fails (MLX)
python llama.cpp/convert_hf_to_gguf.py <merged dir> --outtype q8_0 --outfile openbridge-intent-v3-q8_0.gguf
ollama create openbridge-intent -f Modelfile      # FROM the .gguf + the Llama 3 chat template
python dev/ai_training/evaluate.py --backend ollama --model openbridge-intent --data E:/OpenBridgeAI/data_v3 \
    --split home_novel --out result.json
openbridge ha say "dim the kitchen lights to 30%" --consent ALLOW
```

## Partner adapters

A partner adapter adds one brand's product names and phrasings to this model, from a partner voice profile:
see [A voice model adapted to each partner](PARTNER_VOICE_MODEL.md).
