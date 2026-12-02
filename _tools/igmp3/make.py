"""IGCSE French Listening MP3s: makes one MP3 per clip listed in _tools/igmp3/manifest.json, into igaudio/<clip id>.mp3,
and keeps igaudio/index.json (the list of clips that exist: the player only uses a clip that is on this list).

Runs on GitHub (.github/workflows/igmp3.yml): it needs the internet to reach Microsoft's French Natural voices (edge-tts package).
Recorded at normal speed; the player slows them (80 %) and adds the pauses. Clips are kept exactly as Microsoft makes them (full quality, 2 Dec 2026). Clips already made are skipped, so it can be re-run after transcripts are edited.

    python3 _tools/igmp3/make.py --max 600      # make up to 600 missing clips; prints "remaining N" at the end
"""
import argparse, asyncio, json, os, subprocess, sys, shutil

import edge_tts

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, 'igaudio')
MAN = os.path.join(ROOT, '_tools', 'igmp3', 'manifest.json')
VOICES = {'F': ['fr-FR-DeniseNeural'], 'M': ['fr-FR-HenriNeural']}   # France French; the page's two speakers: woman, man


def squeeze(src, dest):
    """normal MP3 -> 32 kbit/s mono 24 kHz (clear for speech, about a third smaller)"""
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', src, '-ac', '1', '-ar', '24000', '-b:a', '32k', '-f', 'mp3', dest], check=True)


async def one(cid, clip, sem, stats):
    dest = os.path.join(OUT, cid + '.mp3')
    async with sem:
        last = None
        for voice in VOICES[clip['sp']]:
            for attempt in range(4):
                try:
                    raw = dest + '.raw'
                    await edge_tts.Communicate(clip['text'].replace('ouiquènde', 'week-end'), voice).save(raw)
                    if os.path.getsize(raw) < 1500:
                        raise RuntimeError('clip too small')
                    tmp = dest + '.part'
                    os.replace(raw, tmp)   # full quality: kept exactly as Microsoft makes it
                    os.remove(raw)
                    if os.path.getsize(tmp) < 800:
                        raise RuntimeError('clip too small')
                    os.replace(tmp, dest)
                    stats['done'] += 1
                    return
                except Exception as e:  # network hiccup or voice refused: wait, retry
                    last = e
                    await asyncio.sleep(2 + attempt * 3)
        stats['failed'].append((cid, str(last)[:120]))


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--max', type=int, default=600)
    ap.add_argument('--jobs', type=int, default=4)
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    clips = json.load(open(MAN, encoding='utf-8'))['clips']
    for f in os.listdir(OUT):                      # leftovers from an interrupted run
        if f.endswith('.part') or f.endswith('.raw'):
            os.remove(os.path.join(OUT, f))
    todo = [(k, v) for k, v in clips.items() if not os.path.exists(os.path.join(OUT, k + '.mp3'))]
    batch = todo[:a.max]
    stats = {'done': 0, 'failed': []}
    sem = asyncio.Semaphore(a.jobs)
    await asyncio.gather(*(one(k, v, sem, stats) for k, v in batch))
    have = sorted(k for k in clips if os.path.exists(os.path.join(OUT, k + '.mp3')))
    with open(os.path.join(OUT, 'index.json'), 'w') as fh:
        json.dump(have, fh, separators=(',', ':'))
    remaining = len(clips) - len(have)
    print(f"made {stats['done']}, failed {len(stats['failed'])}, remaining {remaining}")
    for f in stats['failed'][:20]:
        print('  failed', *f)
    with open(os.environ.get('GITHUB_OUTPUT', os.devnull), 'a') as fh:
        fh.write(f"remaining={remaining}\nfailed={len(stats['failed'])}\n")
    if stats['failed'] and stats['done'] == 0:
        sys.exit(1)


asyncio.run(main())
