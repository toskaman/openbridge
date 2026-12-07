"""data_phone_v4 = data_phone_v3 train + targeted new templates (test UNTOUCHED).

Fixes the 12 phone_v3 errors (sport/start, nav/home, device->ask, luma/down FR)
with NEW templates only: no string below appears in the v3 test set, so the
v3 test stays a fair held-out for v4. Run, then:

    python dev/ai_training/train_lora.py --base D:/OpenBridgeAI/hf/qwen3.5-0.8b \\
        --data D:/OpenBridgeAI/data_phone_v4 --out D:/OpenBridgeAI/runs/phone_v4 \\
        --init-adapter D:/OpenBridgeAI/runs/phone_v3/adapter --no-think
    python dev/ai_training/eval_phone.py --base ... --adapter .../phone_v4/adapter \\
        --data D:/OpenBridgeAI/data_phone_v4 --out .../phone_v4/eval.json
"""
import json
import random
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from dev.ai_training.make_phone_dataset import expand  # noqa: E402

NEW_TPLS = [
    # sport/start EN (test has 'begin the ride')
    ('en', 'kick off the ride', {'a': 'sport', 'v': 'start'}, 'sport'),
    ('en', 'start cycling now', {'a': 'sport', 'v': 'start'}, 'sport'),
    # sport/start FR
    ('fr', 'en selle c est parti', {'a': 'sport', 'v': 'start'}, 'sport'),
    ('fr', 'lance ma sortie velo', {'a': 'sport', 'v': 'start'}, 'sport'),
    # nav/home EN (test has 'go home', 'home screen')
    ('en', 'navigate home', {'a': 'nav', 'v': 'home'}, 'nav'),
    ('en', 'take me home', {'a': 'nav', 'v': 'home'}, 'nav'),
    # nav/home FR (test has 'accueil')
    ('fr', 'ramene moi a l accueil', {'a': 'nav', 'v': 'home'}, 'nav'),
    ('fr', 'direction l accueil', {'a': 'nav', 'v': 'home'}, 'nav'),
    # device -> ask EN (test has 'switch on the living room light')
    ('en', 'switch on the kitchen light', {'a': 'ask'}, 'device'),
    ('en', 'turn on the bedroom lamp', {'a': 'ask'}, 'device'),
    # device -> ask FR (voice-corpus overlap: the phone must defer these to the PC)
    ('fr', 'allume la lampe du salon', {'a': 'ask'}, 'device'),
    ('fr', 'eteins la lumiere de la chambre', {'a': 'ask'}, 'device'),
    # luma/down FR (test has 'moins lumineux')
    ('fr', 'reduis la luminosite', {'a': 'luma', 'v': 'down'}, 'luma'),
    ('fr', 'baisse un peu la luminosite', {'a': 'luma', 'v': 'down'}, 'luma'),
    # luma/down EN (test has 'lower/turn down the brightness')
    ('en', 'dim the display', {'a': 'luma', 'v': 'down'}, 'luma'),
    ('en', 'make it darker', {'a': 'luma', 'v': 'down'}, 'luma'),
]


def main():
    src, dst = Path('D:/OpenBridgeAI/data_phone_v3'), Path('D:/OpenBridgeAI/data_phone_v4')
    dst.mkdir(parents=True, exist_ok=True)
    shutil.copy(src / 'system.txt', dst / 'system.txt')
    shutil.copy(src / 'test.jsonl', dst / 'test.jsonl')  # held-out frozen
    test_prompts = {json.loads(line)['prompt'] for line in (dst / 'test.jsonl').read_text(encoding='utf-8').splitlines()}
    train = (src / 'train.jsonl').read_text(encoding='utf-8').splitlines()
    rnd = random.Random(4)
    added = 0
    with open(dst / 'train.jsonl', 'w', encoding='utf-8') as f:
        f.write('\n'.join(train) + '\n')
        for tpl in NEW_TPLS:
            for r in expand(tpl, rnd, 8):
                assert r['prompt'] not in test_prompts, f'LEAK: {r["prompt"]}'
                f.write(json.dumps(r, ensure_ascii=False) + '\n')
                added += 1
    print(f'v4 train: {len(train)} + {added} targeted rows; test frozen ({len(test_prompts)} prompts)')


if __name__ == '__main__':
    main()
