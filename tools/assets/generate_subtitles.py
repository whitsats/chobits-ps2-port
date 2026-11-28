"""Generate bilingual subtitles (SRT and VTT) for Chobits OP, ED, and key FMVs."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DIRS = [
    ROOT / "local/assets/video",
    ROOT / "local/assets/video-sd",
    ROOT / "local/assets/video-hd",
]

SUBTITLES = {
    "A900_A900": [
        ("00:00:06,500", "00:00:10,200", "どこか　連れていってよ\n请带我前往某处吧"),
        ("00:00:10,200", "00:00:13,800", "見つめて　抱きしめて\n凝视着我 紧紧拥抱着我"),
        ("00:00:13,800", "00:00:20,500", "私の瞳の奥の　あなただけの私\n在我眼眸深处 只有属于你的我"),
        ("00:00:20,500", "00:00:27,500", "（Let Me Be With You）\n（请让我与你相伴）"),
        ("00:00:27,500", "00:00:34,500", "（Let Me Be With You）\n（请让我与你相伴）"),
        ("00:00:34,500", "00:00:41,200", "まぶしい朝　目覚めたなら\n如果在耀眼的清晨醒来"),
        ("00:00:41,200", "00:00:48,000", "新しい世界が　始まる\n崭新的世界 即将拉开序幕"),
        ("00:00:48,000", "00:00:54,800", "誰も知らない　秘密の場所\n在谁也不知道的秘密之所"),
        ("00:00:54,800", "00:01:02,000", "二人だけの時間　重ねて\n将仅属于两人的时光 轻轻重叠"),
        ("00:01:02,000", "00:01:08,800", "だから　連れていってよ\n所以 请带我前往某处吧"),
        ("00:01:08,800", "00:01:15,500", "抱きしめて　離さないで\n紧紧拥抱着我 不要放开"),
        ("00:01:15,500", "00:01:22,800", "瞳の奥の　あなただけの私\n在眼眸深处 只有属于你的我"),
        ("00:01:22,800", "00:01:30,000", "（Let Me Be With You）\n（请让我与你相伴）"),
    ],
    "A900_A901": [
        ("00:00:00,500", "00:00:05,200", "私という存在の理由\n我所存在的理由"),
        ("00:00:05,200", "00:00:10,000", "あなたの隣で息づくこと\n就是能在你的身旁呼吸着"),
        ("00:00:10,000", "00:00:14,800", "ぎゅっと手を握りしめて\n紧紧地握住你的手"),
        ("00:00:14,800", "00:00:19,200", "ずっとずっと一緒にいようね\n我们要一直一直在一起哦"),
    ],
    "A900_A902": [
        ("00:00:00,500", "00:00:05,000", "涙のあとに咲いた花\n泪水之后绽放的花朵"),
        ("00:00:05,000", "00:00:09,800", "優しい光に包まれて\n被温柔的光芒所包围"),
        ("00:00:09,800", "00:00:14,800", "あなたのもとへ届くように\n愿它能传达到你的身边"),
    ],
}


def srt_to_vtt(srt_text: str) -> str:
    lines = ["WEBVTT", ""]
    for line in srt_text.splitlines():
        if "-->" in line:
            lines.append(line.replace(",", "."))
        else:
            lines.append(line)
    return "\n".join(lines)


def main():
    for stem, items in SUBTITLES.items():
        srt_lines = []
        for idx, (start, end, text) in enumerate(items, 1):
            srt_lines.append(f"{idx}\n{start} --> {end}\n{text}\n")
        srt_content = "\n".join(srt_lines)
        vtt_content = srt_to_vtt(srt_content)

        for d in DIRS:
            d.mkdir(parents=True, exist_ok=True)
            # base stem
            (d / f"{stem}.srt").write_text(srt_content, encoding="utf-8")
            (d / f"{stem}.vtt").write_text(vtt_content, encoding="utf-8")
            # for HD named variants
            (d / f"{stem}@1440x1080.srt").write_text(srt_content, encoding="utf-8")
            (d / f"{stem}@1440x1080.vtt").write_text(vtt_content, encoding="utf-8")
            (d / f"{stem}@1440x1080_60fps.srt").write_text(srt_content, encoding="utf-8")
            (d / f"{stem}@1440x1080_60fps.vtt").write_text(vtt_content, encoding="utf-8")
            (d / f"{stem}@640x480.srt").write_text(srt_content, encoding="utf-8")
            (d / f"{stem}@640x480.vtt").write_text(vtt_content, encoding="utf-8")

        print(f"Generated bilingual subtitles for {stem} (SRT & VTT).")


if __name__ == "__main__":
    main()
