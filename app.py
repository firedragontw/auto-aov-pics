import streamlit as st
from PIL import Image
import io
from pathlib import Path

SKINS_DB = Path("skins_db")
OUTPUT_DIR = Path("output")
OUTPUT_DIR.mkdir(exist_ok=True)

st.set_page_config(page_title="AOV 帳號販賣圖", layout="wide")

# ── CSS：選中的圖片加綠框 ────────────────────────────────────
st.markdown("""
<style>
.skin-selected img { outline: 3px solid #4CAF50; border-radius: 4px; }
.skin-unselected img { outline: 2px solid transparent; border-radius: 4px; }
div[data-testid="stCheckbox"] label { font-size: 11px; }
</style>
""", unsafe_allow_html=True)

st.title("AOV 帳號販賣圖產生器")


# ── 讀取造型資料庫 ─────────────────────────────────────────────
def load_skins():
    skins = {}
    if SKINS_DB.exists():
        for hero_dir in sorted(SKINS_DB.iterdir()):
            if hero_dir.is_dir():
                files = sorted([
                    f for f in hero_dir.iterdir()
                    if f.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")
                ])
                if files:
                    skins[hero_dir.name] = files
    return skins


# ── 圖片合成 ──────────────────────────────────────────────────
def load_full(img_path):
    """載入原尺寸圖片"""
    return Image.open(img_path).convert("RGBA")


def generate_card(screenshot_file, selected_paths, cols, bg_hex, padding, gap):
    bg_color = tuple(int(bg_hex.lstrip("#")[i:i+2], 16) for i in (0, 2, 4)) + (255,)

    # 載入所有造型（原尺寸）
    thumbs = [load_full(p) for p in selected_paths]
    thumb_w = thumbs[0].width
    thumb_h = thumbs[0].height

    card_width = cols * thumb_w + (cols - 1) * gap + padding * 2

    # 上方截圖等比縮放到 card_width
    top_img = Image.open(screenshot_file).convert("RGBA")
    ratio = card_width / top_img.width
    top_h = int(top_img.height * ratio)
    top_img = top_img.resize((card_width, top_h), Image.LANCZOS)

    rows = (len(thumbs) + cols - 1) // cols
    grid_h = rows * thumb_h + (rows - 1) * gap

    total_h = padding + top_h + padding + grid_h + padding
    canvas = Image.new("RGBA", (card_width, total_h), bg_color)
    canvas.paste(top_img, (0, padding))

    y_start = padding + top_h + padding
    for idx, thumb in enumerate(thumbs):
        row = idx // cols
        col = idx % cols
        x = padding + col * (thumb_w + gap)
        y = y_start + row * (thumb_h + gap)
        canvas.paste(thumb, (x, y), thumb)

    return canvas.convert("RGB")


# ── Sidebar ───────────────────────────────────────────────────
st.sidebar.header("① 上傳客戶截圖")
screenshot_file = st.sidebar.file_uploader("帳號截圖", type=["png", "jpg", "jpeg"])

st.sidebar.header("② 版面設定")
cols_per_row = st.sidebar.slider("每行幾個造型", 2, 10, 5)
padding      = st.sidebar.slider("外邊距 (px)", 0, 60, 0)
gap          = st.sidebar.slider("造型間距 (px)", 0, 30, 0)
bg_color     = st.sidebar.color_picker("背景色", "#1a1a2e")

# ── 版面：左選圖 / 右預覽 ─────────────────────────────────────
skins = load_skins()

if not skins:
    st.warning("**skins_db 是空的**，請先建立英雄資料夾並放入造型圖片。")
    st.stop()

left_col, right_col = st.columns([3, 2])

# ── 左：選擇造型 ──────────────────────────────────────────────
with left_col:
    st.subheader("③ 選擇造型")

    btn_a, btn_b = st.columns(2)
    select_all   = btn_a.button("全選", use_container_width=True)
    deselect_all = btn_b.button("全不選", use_container_width=True)

    if "selected" not in st.session_state:
        st.session_state.selected = set()
    if select_all:
        for hero, files in skins.items():
            for f in files:
                st.session_state.selected.add(str(f))
    if deselect_all:
        st.session_state.selected.clear()

    for hero_name, skin_files in skins.items():
        st.markdown(f"**{hero_name}**　`{len(skin_files)} 個`")
        n_cols = min(len(skin_files), 6)
        display_cols = st.columns(n_cols)
        for i, skin_file in enumerate(skin_files):
            key = str(skin_file)
            is_selected = key in st.session_state.selected
            with display_cols[i % n_cols]:
                # 綠框 / 無框 視選取狀態
                css_class = "skin-selected" if is_selected else "skin-unselected"
                st.markdown(f'<div class="{css_class}">', unsafe_allow_html=True)
                st.image(str(skin_file), width=100)
                st.markdown("</div>", unsafe_allow_html=True)
                checked = st.checkbox(
                    skin_file.stem,
                    value=is_selected,
                    key=f"cb_{key}"
                )
                if checked:
                    st.session_state.selected.add(key)
                else:
                    st.session_state.selected.discard(key)
        st.divider()

# ── 右：即時預覽 ──────────────────────────────────────────────
with right_col:
    st.subheader("④ 預覽 & 下載")

    selected_paths = [Path(p) for p in st.session_state.selected]
    st.caption(f"已選 **{len(selected_paths)}** 個造型")

    if not screenshot_file:
        st.info("請先在左側上傳客戶截圖")
    elif not selected_paths:
        st.info("請至少勾選一個造型")

    if screenshot_file and selected_paths:
        if st.button("生成販賣圖", type="primary", use_container_width=True):
            with st.spinner("合成中..."):
                result = generate_card(
                    screenshot_file, selected_paths,
                    cols_per_row, bg_color, padding, gap
                )
            st.session_state.result_img = result

    if "result_img" in st.session_state:
        st.image(st.session_state.result_img, use_container_width=True)
        buf = io.BytesIO()
        st.session_state.result_img.save(buf, format="PNG")
        st.download_button(
            "下載圖片",
            data=buf.getvalue(),
            file_name="aov_card.png",
            mime="image/png",
            use_container_width=True
        )
