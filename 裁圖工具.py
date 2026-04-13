"""
裁圖工具 — 把商城截圖裡的造型卡片裁出來存進 skins_db
使用方式：
  1. 把截圖存到這個資料夾，改成 input.png（或任何名字）
  2. 修改下方 CONFIG 區的路徑和要裁的造型
  3. python 裁圖工具.py
"""

from PIL import Image
from pathlib import Path

# ─── CONFIG ──────────────────────────────────────────────────────
INPUT_IMAGE = "input.png"   # 截圖檔名（放在同一資料夾）

# 要裁的卡片清單：(英雄名, 造型名, 左, 上, 右, 下)
# 座標單位是像素，用小畫家開圖後把滑鼠移到邊角就能看到座標
CROPS = [
    ("霧己",   "幽淵魔影",   393, 240, 582, 530),
    ("瑟斐斯", "脫逃玩偶",   590, 240, 779, 530),
    ("芽芽",   "氣象大冒險", 787, 240, 976, 530),
    ("艾瑞",   "楓計畫",     984, 240, 1173, 530),
    ("艾瑞",   "激情燃奏",  1181, 240, 1370, 530),
]
# ─────────────────────────────────────────────────────────────────

SKINS_DB = Path("skins_db")

def crop_all():
    img_path = Path(INPUT_IMAGE)
    if not img_path.exists():
        print(f"❌ 找不到 {INPUT_IMAGE}，請把截圖放在同一資料夾並改名")
        return

    img = Image.open(img_path)
    print(f"✅ 開啟圖片：{img.size[0]} x {img.size[1]} px")

    for hero, skin, l, t, r, b in CROPS:
        out_dir = SKINS_DB / hero
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / f"{skin}.png"

        cropped = img.crop((l, t, r, b))
        cropped.save(out_path)
        print(f"  ✂ {hero} / {skin}  →  {out_path}")

    print("\n完成！可以啟動 app.py 確認造型圖了。")

if __name__ == "__main__":
    crop_all()
    input("\n按 Enter 關閉...")
