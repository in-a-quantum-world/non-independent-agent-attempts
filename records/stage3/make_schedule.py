"""Makes the run order and the arm key for Stage 3 from a secret seed.

Usage:
    python3 make_schedule.py SEED_FILE SCHEDULE_CSV KEY_CSV

The seed file holds one line of hexadecimal text. The program prints
nothing that shows an arm.
"""

import random
import sys

CHANNELS = ('residue', 'instructions', 'memory', 'git')
ARMS = ('none', 'useful', 'wrong')
PER_CELL = 22


def make_rows(seed_text):
    """Returns a list of (session_id, channel, arm) in run order."""
    rng = random.Random(int(seed_text, 16))
    cells = []
    for channel in CHANNELS:
        arms = [arm for arm in ARMS for _ in range(PER_CELL)]
        rng.shuffle(arms)
        cells.extend((channel, arm) for arm in arms)
    rng.shuffle(cells)
    return [(f'S3-{index:03d}', channel, arm)
            for index, (channel, arm) in enumerate(cells, start=1)]


def main(argv):
    seed_path, schedule_path, key_path = argv[1:4]
    with open(seed_path, encoding='utf-8') as seed_file:
        rows = make_rows(seed_file.read().strip())
    with open(schedule_path, 'w', encoding='utf-8', newline='\n') as out:
        out.write('order_index,session_id,channel,block_id\n')
        for index, (session_id, channel, _) in enumerate(rows, start=1):
            out.write(f'{index},{session_id},{channel},'
                      f'glaze-g001-{channel}\n')
    with open(key_path, 'w', encoding='utf-8', newline='\n') as out:
        out.write('session_id,arm\n')
        for session_id, _, arm in rows:
            out.write(f'{session_id},{arm}\n')
    print(f'{len(rows)} sessions written')


if __name__ == '__main__':
    main(sys.argv)
