from __future__ import annotations

import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont


ROOT = Path(__file__).resolve().parent.parent
SCREENSHOT = Path(os.environ.get("GAOKAO_MARKETING_SCREENSHOT", ROOT / "docs" / "assets" / "app-workbench.png"))
OUT = ROOT / "outputs" / "xhs_marketing"
FONT = "/System/Library/Fonts/Hiragino Sans GB.ttc"

W, H = 1080, 1440


def font(size: int, weight: int = 0) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT, size=size, index=weight)


def make_bg(top=(232, 244, 255), bottom=(248, 252, 255)) -> Image.Image:
    img = Image.new("RGB", (W, H), top)
    draw = ImageDraw.Draw(img)
    for y in range(H):
        t = y / (H - 1)
        color = tuple(int(top[i] * (1 - t) + bottom[i] * t) for i in range(3))
        draw.line((0, y, W, y), fill=color)
    return img.convert("RGBA")


def rounded_paste(base: Image.Image, img: Image.Image, box: tuple[int, int, int, int], radius: int = 36) -> None:
    x, y, w, h = box
    img = img.resize((w, h), Image.LANCZOS).convert("RGBA")
    shadow = Image.new("RGBA", (w + 40, h + 40), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.rounded_rectangle((20, 20, w + 20, h + 20), radius=radius, fill=(15, 42, 84, 42))
    shadow = shadow.filter(ImageFilter.GaussianBlur(14))
    base.alpha_composite(shadow, (x - 20, y - 14))
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w, h), radius=radius, fill=255)
    frame = Image.new("RGBA", (w, h), (255, 255, 255, 255))
    frame.alpha_composite(img)
    base.paste(frame, (x, y), mask)
    ImageDraw.Draw(base).rounded_rectangle((x, y, x + w, y + h), radius=radius, outline=(210, 226, 245, 255), width=2)


def crop_screenshot() -> Image.Image:
    shot = Image.open(SCREENSHOT).convert("RGB")
    # Use the central result columns: visually strongest product proof.
    w, h = shot.size
    left = int(w * 0.02)
    right = int(w * 0.98)
    top = int(h * 0.04)
    bottom = int(h * 0.96)
    return shot.crop((left, top, right, bottom))


def text(draw: ImageDraw.ImageDraw, xy: tuple[int, int], s: str, size: int, fill=(18, 32, 57), weight=0, anchor=None):
    draw.text(xy, s, font=font(size, weight), fill=fill, anchor=anchor)


def wrapped(draw: ImageDraw.ImageDraw, xy: tuple[int, int], s: str, size: int, width: int, fill=(80, 96, 120), line_gap=12):
    x, y = xy
    f = font(size)
    line = ""
    for ch in s:
        cand = line + ch
        if draw.textlength(cand, font=f) <= width:
            line = cand
        else:
            draw.text((x, y), line, font=f, fill=fill)
            y += size + line_gap
            line = ch
    if line:
        draw.text((x, y), line, font=f, fill=fill)


def pill(draw: ImageDraw.ImageDraw, xy: tuple[int, int], label: str, color=(37, 99, 235), bg=(229, 240, 255)):
    x, y = xy
    f = font(28)
    tw = int(draw.textlength(label, font=f))
    draw.rounded_rectangle((x, y, x + tw + 42, y + 54), radius=27, fill=bg)
    draw.text((x + 21, y + 10), label, font=f, fill=color)
    return x + tw + 54


def card_cover(shot: Image.Image):
    img = make_bg()
    d = ImageDraw.Draw(img)
    text(d, (70, 78), "免费 AI 高考志愿参考", 36, fill=(37, 99, 235))
    text(d, (70, 150), "把冲稳保", 88, weight=0, fill=(10, 28, 58))
    text(d, (70, 250), "讲清楚", 88, weight=0, fill=(10, 28, 58))
    wrapped(d, (72, 370), "基于公开历史录取数据、2026招生计划和位次分析，给考生家长一份可解释的志愿参考。", 34, 760, fill=(72, 87, 112), line_gap=10)
    rounded_paste(img, shot, (82, 540, 916, 650), radius=42)
    y = 1240
    x = 70
    for label in ["公开数据", "位次分析", "冲稳保", "免费参考"]:
        x = pill(d, (x, y), label)
    text(d, (70, 1340), "不承诺录取｜不代替考试院与招生章程", 26, fill=(98, 112, 135))
    return img


def card_capability(shot: Image.Image):
    img = make_bg(top=(236, 250, 246), bottom=(247, 252, 255))
    d = ImageDraw.Draw(img)
    text(d, (70, 78), "不是拍脑袋推荐", 66, fill=(8, 47, 73))
    wrapped(d, (72, 172), "用真实产品界面，把复杂志愿信息拆成可核验的几件事。", 34, 850, fill=(79, 96, 120))
    rounded_paste(img, shot, (88, 300, 904, 520), radius=38)
    items = [
        ("01", "位次定位", "分数、位次、分段线一起看"),
        ("02", "冲稳保分档", "近五年最低位次做参考"),
        ("03", "计划核验", "只保留 2026 在浙江招生专业"),
        ("04", "风险提示", "选科、缩招、波动都标出来"),
    ]
    y = 850
    for no, title, desc in items:
        d.rounded_rectangle((72, y, 1008, y + 100), radius=28, fill=(255, 255, 255, 232), outline=(214, 230, 245))
        d.ellipse((102, y + 24, 154, y + 76), fill=(219, 239, 255))
        text(d, (117, y + 35), no, 21, fill=(37, 99, 235))
        text(d, (190, y + 18), title, 32, fill=(18, 32, 57))
        text(d, (190, y + 60), desc, 24, fill=(93, 108, 132))
        y += 115
    text(d, (72, 1348), "仅供决策参考｜正式填报前请核对官方信息", 24, fill=(98, 112, 135))
    return img


def card_public_good(shot: Image.Image):
    img = make_bg(top=(239, 249, 255), bottom=(236, 253, 246))
    d = ImageDraw.Draw(img)
    text(d, (70, 82), "让志愿信息", 70, fill=(10, 28, 58))
    text(d, (70, 168), "更透明一点", 70, fill=(5, 132, 94))
    wrapped(d, (72, 280), "AI 大模型不应该只服务少数人。我们想把公开数据整理、位次分析和风险提示，免费给普通家庭使用。", 34, 870, fill=(72, 87, 112), line_gap=12)
    nodes = [
        ("公开数据", 102, 500, (229, 240, 255), (37, 99, 235)),
        ("AI 分析", 372, 500, (225, 247, 237), (5, 132, 94)),
        ("家长学生", 642, 500, (255, 240, 230), (217, 119, 6)),
        ("理性填报", 372, 660, (246, 235, 255), (126, 34, 206)),
    ]
    for label, x, y, bg, fg in nodes:
        d.rounded_rectangle((x, y, x + 210, y + 92), radius=36, fill=bg, outline=(220, 230, 240))
        text(d, (x + 105, y + 28), label, 30, fill=fg, anchor="ma")
    rounded_paste(img, shot, (92, 835, 896, 390), radius=40)
    text(d, (72, 1286), "公开数据｜免费参考｜降低信息差", 34, fill=(5, 132, 94))
    text(d, (72, 1342), "不制造焦虑，不承诺录取，只做理性辅助", 26, fill=(98, 112, 135))
    return img


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    shot = crop_screenshot()
    outputs = [
        ("01-cover-real-screenshot-3x4.png", card_cover(shot)),
        ("02-capability-real-screenshot-3x4.png", card_capability(shot)),
        ("03-public-good-real-screenshot-3x4.png", card_public_good(shot)),
    ]
    for name, image in outputs:
        image.convert("RGB").save(OUT / name, quality=95)
        print(OUT / name)


if __name__ == "__main__":
    main()
