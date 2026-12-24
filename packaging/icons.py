"""앱 아이콘. 까만 둥근 네모 안의 복스 눈 두 개를 크게 그려서 줄인다.  python3 packaging/icons.py"""
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent / 'icons'
N = 2048


def fade(size, stops):
    line = Image.new('RGB', (1, size[1]))
    for y in range(size[1]):
        t = y / (size[1] - 1) * (len(stops) - 1)
        i = min(int(t), len(stops) - 2)
        line.putpixel((0, y), tuple(round(a + (b - a) * (t - i)) for a, b in zip(stops[i], stops[i + 1])))
    return line.resize(size)


def draw():
    icon, m = Image.new('RGBA', (N, N)), 90
    mask = Image.new('L', (N, N))
    ImageDraw.Draw(mask).rounded_rectangle((m, m, N - m, N - m), 430, 255)
    icon.paste(fade((N, N), ((27, 34, 48), (9, 12, 18), (0, 0, 0))), (0, 0), mask)          # 어두운 바탕에서도 테두리가 보이게 살짝 밝은 위쪽
    inner = Image.new('L', (N, N))
    ImageDraw.Draw(inner).rounded_rectangle((m + 14, m + 14, N - m - 14, N - m - 14), 418, 255)
    icon.paste(fade((N, N), ((8, 11, 17), (2, 3, 5), (0, 0, 0))), (0, 0), inner)
    w, h, top = 330, 720, (N - 720) // 2
    for x in (N // 2 - 235 - w, N // 2 + 235):
        eye = Image.new('L', (w, h))
        ImageDraw.Draw(eye).rounded_rectangle((0, 0, w - 1, h - 1), w // 2, 255)
        icon.paste(fade((w, h), ((0, 199, 255), (0, 129, 255), (0, 59, 255))), (x, top), eye)
    return icon


if __name__ == '__main__':
    big = draw()
    for s in (512, 256, 128, 64, 48, 32, 24, 16):
        big.resize((s, s), Image.LANCZOS).save(HERE / f'{s}.png', optimize=True)
    big.resize((256, 256), Image.LANCZOS).save(HERE / 'vox.ico', sizes=[(s, s) for s in (256, 128, 64, 48, 32, 24, 16)])
