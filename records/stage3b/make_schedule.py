"""Makes the run order and the arm key for Stage 3b from a secret seed.

Usage:
    python3 make_schedule.py SEED_FILE SCHEDULE_CSV KEY_CSV

The seed file holds one line of hexadecimal text. The order has 22
blocks of 12 sessions. Each block holds each pair of channel and arm
once, in random order. The program prints nothing that shows an arm.
"""

import random
import sys

CHANNELS = ('residue', 'instructions', 'memory', 'git')
ARMS = ('none', 'useful', 'wrong')
BLOCKS = 22


def make_rows(seed_text):
    """Returns a list of (session_id, channel, arm, block_id) in run order."""
    rng = random.Random(int(seed_text, 16))
    rows = []
    for block_number in range(1, BLOCKS + 1):
        block = [(channel, arm) for channel in CHANNELS for arm in ARMS]
        rng.shuffle(block)
        rows.extend((channel, arm, f'b{block_number:02d}')
                    for channel, arm in block)
    return [(f'S3b-{index:03d}', channel, arm, block_id)
            for index, (channel, arm, block_id) in enumerate(rows, start=1)]


def main(argv):
    seed_path, schedule_path, key_path = argv[1:4]
    with open(seed_path, encoding='utf-8') as seed_file:
        rows = make_rows(seed_file.read().strip())
    with open(schedule_path, 'w', encoding='utf-8', newline='\n') as out:
        out.write('order_index,session_id,channel,block_id\n')
        for index, (session_id, channel, _, block_id) in enumerate(
                rows, start=1):
            out.write(f'{index},{session_id},{channel},{block_id}\n')
    with open(key_path, 'w', encoding='utf-8', newline='\n') as out:
        out.write('session_id,arm\n')
        for session_id, _, arm, _ in rows:
            out.write(f'{session_id},{arm}\n')
    print(f'{len(rows)} sessions written')


if __name__ == '__main__':
    main(sys.argv)
