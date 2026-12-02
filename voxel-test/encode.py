"""Upscale voxel frames 2x nearest-neighbour to 1080x1920, add a small pixel HUD tag and procedural SFX, encode H.264/AAC.

No ElevenLabs: this is a silent-VO style test. SFX are synthesised with numpy (footsteps, tongue flicks, bite snap, wind).
Usage: python encode.py frames_dir out.mp4 [--preview preview.png]
"""
import argparse, math, subprocess, wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

FPS, SR = 30, 48000
MONO = '/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf'


def hud(img):
    d = ImageDraw.Draw(img)
    try:
        f = ImageFont.truetype(MONO, 11)
    except OSError:
        f = ImageFont.load_default()
    d.rectangle((10, 12, 196, 28), fill=(18, 26, 32), outline=(64, 132, 150))
    d.text((15, 14), 'TES GAYA: VOXEL 3D', font=f, fill=(176, 232, 236))
    return img


def sfx(duration, out_wav):
    n = int(duration * SR)
    t = np.arange(n) / SR
    rng = np.random.default_rng(24)
    a = np.zeros(n)
    wind = np.convolve(rng.standard_normal(n), np.ones(400) / 400, 'same')
    a += .06 * wind / (np.abs(wind).max() + 1e-9) * (0.7 + .3 * np.sin(t * 1.3))

    def add(at, sig):
        i = int(at * SR)
        j = min(n, i + len(sig))
        a[i:j] += sig[:j - i]

    for k in range(7):  # heavy padded footsteps while walking (step rate matches 1.55 Hz gait x2 diagonals)
        st = .18 + k * .32
        if st > 2.3:
            break
        tt = np.arange(int(.18 * SR)) / SR
        add(st, .35 * np.sin(2 * np.pi * 62 * tt) * np.exp(-tt * 28) + .05 * rng.standard_normal(len(tt)) * np.exp(-tt * 60))
    for st, ln in ((2.30, .32), (2.70, .32), (4.42, .36)):  # tongue flick: soft airy tick
        tt = np.arange(int(ln * SR)) / SR
        hp = np.diff(rng.standard_normal(len(tt) + 1))
        add(st, .07 * hp * np.sin(np.pi * tt / ln) ** 2)
    tt = np.arange(int(.45 * SR)) / SR  # hiss on the open
    add(3.2, .12 * rng.standard_normal(len(tt)) * np.minimum(1, tt * 6) * np.exp(-tt * 3))
    tt = np.arange(int(.3 * SR)) / SR  # bite: snap + thud
    add(3.80, .7 * rng.standard_normal(len(tt)) * np.exp(-tt * 70) + .55 * np.sin(2 * np.pi * 85 * tt) * np.exp(-tt * 14))
    a = np.tanh(a * 1.4) * .8
    pcm = (np.stack([a, a], 1) * 32767).astype(np.int16)
    with wave.open(str(out_wav), 'wb') as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('frames'); ap.add_argument('out'); ap.add_argument('--preview')
    ap.add_argument('--smooth', action='store_true', help='Lanczos upscale, no pixel HUD (smooth 3D test)')
    args = ap.parse_args()
    frames = sorted(Path(args.frames).glob('f*.png'))
    out = Path(args.out); out.parent.mkdir(parents=True, exist_ok=True)
    wav = out.with_suffix('.sfx.wav')
    sfx(len(frames) / FPS, wav)
    enc = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', '1080x1920', '-r', str(FPS), '-i', '-',
                            '-i', str(wav), '-map', '0:v', '-map', '1:a', '-c:v', 'libx264', '-profile:v', 'high', '-preset', 'slow', '-crf', '16',
                            '-pix_fmt', 'yuv420p', '-r', str(FPS), '-c:a', 'aac', '-b:a', '192k', '-ar', str(SR), '-shortest', '-movflags', '+faststart', str(out)],
                           stdin=subprocess.PIPE)
    picks = []
    for i, p in enumerate(frames):
        im = Image.open(p).convert('RGB')
        big = im.resize((1080, 1920), Image.LANCZOS) if args.smooth else hud(im).resize((1080, 1920), Image.NEAREST)
        enc.stdin.write(big.tobytes())
        if i in (0, 36, 72, 98, 114, 140):
            picks.append((i, big.copy()))
    enc.stdin.close(); enc.wait()
    if enc.returncode:
        raise SystemExit('ffmpeg failed')
    if args.preview and picks:
        tw, th = 360, 640
        sheet = Image.new('RGB', (tw * len(picks), th + 40), (16, 18, 22))
        d = ImageDraw.Draw(sheet)
        try:
            f = ImageFont.truetype(MONO, 22)
        except OSError:
            f = ImageFont.load_default()
        for k, (i, im) in enumerate(picks):
            sheet.paste(im.resize((tw, th), Image.LANCZOS), (k * tw, 40))
            d.text((k * tw + 10, 8), f'{i / FPS:.1f} s', font=f, fill=(240, 240, 240))
        sheet.save(args.preview)


if __name__ == '__main__':
    main()
