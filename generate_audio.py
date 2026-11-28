
import asyncio
import hashlib
import json
import re
import unicodedata
from pathlib import Path

import edge_tts

# 越南语女声
VOICE = "vi-VN-HoaiMyNeural"

# 建立音频文件夹
OUTPUT = Path("audio")
OUTPUT.mkdir(exist_ok=True)

# 读取课堂网站
html = Path("index.html").read_text(
    encoding="utf-8"
)

# 自动提取课程内容
def extract_array(name):
    pattern = (
        r"const\s+" + re.escape(name)
        + r"\s*=\s*(\[.*?\]);"
    )

    match = re.search(pattern, html, re.S)

    if not match:
        raise ValueError(
            f"找不到课程资料：{name}"
        )

    raw = match.group(1)

    raw = re.sub(
        r'([,{]\s*)([a-zA-Z_]\w*)\s*:',
        r'\1"\2":',
        raw
    )

    return json.loads(raw)


words = extract_array("words")
grammar = extract_array("grammar")
dialogues = extract_array("dialogues")

texts = set()

def add(text):
    text = unicodedata.normalize(
        "NFC", text.strip()
    )

    if text:
        texts.add(text)


# 单字及例句
for word in words:
    add(word[0])
    add(word[3])

# 文法例句
for item in grammar:
    for example in item["examples"]:
        add(example[0])

# 情境对话
for dialogue in dialogues:
    for line in dialogue["lines"]:
        add(line[1])

# 购物文化常用句
for text in [
    "Cái này bao nhiêu tiền ạ?",
    "Bớt cho em một chút được không?",
    "Em chuyển khoản được không ạ?"
]:
    add(text)

manifest = {}

# 自动生成 MP3 音频
async def generate():
    total = len(texts)

    for i, text in enumerate(
        sorted(texts), 1
    ):
        digest = hashlib.sha256(
            (VOICE + "|" + text).encode("utf-8")
        ).hexdigest()[:24]

        filename = digest + ".mp3"
        target = OUTPUT / filename

        manifest[text] = filename

        if target.exists() and target.stat().st_size > 0:
            print(f"[{i}/{total}] 已存在")
            continue

        for attempt in range(3):
            try:
                temp = OUTPUT / (digest + ".tmp")

                communicate = edge_tts.Communicate(
                    text=text,
                    voice=VOICE,
                    rate="+0%",
                    volume="+0%"
                )

                await communicate.save(str(temp))

                if temp.stat().st_size == 0:
                    raise RuntimeError("音频为空")

                temp.replace(target)

                print(f"[{i}/{total}] {text}")

                await asyncio.sleep(0.5)
                break

            except Exception:
                if attempt == 2:
                    raise

                await asyncio.sleep(
                    3 * (attempt + 1)
                )

    (OUTPUT / "manifest.json").write_text(
        json.dumps(
            manifest,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )

    print(f"完成：共 {total} 条越南语音频")


asyncio.run(generate())
