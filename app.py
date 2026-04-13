import streamlit as st
from PIL import Image, ImageOps
import io
import json
from pathlib import Path

SKINS_DB   = Path("skins_db")
OUTPUT_DIR = Path("output")
OUTPUT_DIR.mkdir(exist_ok=True)

st.set_page_config(page_title="AOV 帳號販賣圖", layout="wide")

st.markdown("""
<style>
/* 選中綠框 */
.skin-selected img  { outline: 3px solid #4CAF50 !important; border-radius: 6px; }
.skin-unselected img{ outline: 2px solid #333 !important;    border-radius: 6px; }

/* checkbox 字體縮小 */
div[data-testid="stCheckbox"] label p { font-size: 11px !important; }

/* 搜尋列置頂固定 */
div[data-testid="stTextInput"] input { font-size: 15px; }

/* hero header 橫線樣式 */
.hero-header {
    background: #1e2a3a;
    padding: 4px 10px;
    border-radius: 6px;
    margin-bottom: 4px;
    font-weight: bold;
    font-size: 14px;
    color: #cde;
}
</style>
""", unsafe_allow_html=True)

st.title("AOV 帳號販賣圖產生器")


# ── 讀取造型資料庫 ─────────────────────────────────────────────
@st.cache_data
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


# ── 文字比對自動勾選 ──────────────────────────────────────────
def match_from_text(raw_text: str, skins: dict) -> set:
    """
    把貼入的文字（純文字或 JSON 陣列）與 skins_db 比對，
    回傳匹配到的造型路徑 set。

    支援兩種輸入格式：
      1. 純文字：直接把整段文字拿來做子字串比對
      2. JSON 陣列：["造型A", "造型B", ...]，逐項精確比對
    """
    text = raw_text.strip()
    if not text:
        return set()

    # 嘗試解析為 JSON 陣列
    keywords = []
    if text.startswith("["):
        try:
            parsed = json.loads(text)
            if isinstance(parsed, list):
                keywords = [str(x).strip().lower() for x in parsed if str(x).strip()]
        except json.JSONDecodeError:
            pass

    matched = set()

    if keywords:
        # JSON 模式：逐個 keyword 比對造型名
        for hero_name, skin_files in skins.items():
            for sf in skin_files:
                stem = sf.stem.lower()
                stem_clean = stem.replace(" ", "").replace("：", "").replace(":", "")
                for kw in keywords:
                    kw_clean = kw.replace(" ", "").replace("：", "").replace(":", "")
                    if kw == stem or kw_clean == stem_clean:
                        matched.add(str(sf))
                        break
    else:
        # 純文字模式：整段文字做子字串比對
        joined       = text.lower()
        joined_clean = joined.replace(" ", "").replace("：", "").replace(":", "")

        for hero_name, skin_files in skins.items():
            for sf in skin_files:
                stem       = sf.stem.lower()
                stem_clean = stem.replace(" ", "").replace("：", "").replace(":", "")

                if stem in joined or stem_clean in joined_clean:
                    matched.add(str(sf))
                # 英雄名出現 + 短造型名（≤4字）也算
                elif hero_name.lower() in joined and len(sf.stem) <= 4:
                    if stem in joined:
                        matched.add(str(sf))

    return matched


# ── 圖片合成 ──────────────────────────────────────────────────
def generate_card(screenshot_file, selected_paths, cols, bg_hex, padding, gap):
    bg_color = tuple(int(bg_hex.lstrip("#")[i:i+2], 16) for i in (0, 2, 4)) + (255,)

    thumbs   = [Image.open(p).convert("RGBA") for p in selected_paths]
    thumb_w  = thumbs[0].width
    thumb_h  = thumbs[0].height
    card_w   = cols * thumb_w + (cols - 1) * gap + padding * 2

    top_img  = Image.open(screenshot_file).convert("RGBA")
    ratio    = card_w / top_img.width
    top_h    = int(top_img.height * ratio)
    top_img  = top_img.resize((card_w, top_h), Image.LANCZOS)

    rows     = (len(thumbs) + cols - 1) // cols
    grid_h   = rows * thumb_h + (rows - 1) * gap
    total_h  = padding + top_h + padding + grid_h + padding

    canvas   = Image.new("RGBA", (card_w, total_h), bg_color)
    canvas.paste(top_img, (0, padding))

    y0 = padding + top_h + padding
    for idx, thumb in enumerate(thumbs):
        r, c = idx // cols, idx % cols
        canvas.paste(thumb, (padding + c * (thumb_w + gap), y0 + r * (thumb_h + gap)), thumb)

    return canvas.convert("RGB")


# ═══════════════════════════════════════════════════════════════
# Sidebar
# ═══════════════════════════════════════════════════════════════
st.sidebar.header("① 上傳客戶截圖")
screenshot_file = st.sidebar.file_uploader("帳號截圖", type=["png", "jpg", "jpeg"])

st.sidebar.header("② 版面設定")
cols_per_row = st.sidebar.slider("每行幾個造型", 2, 10, 5)
padding      = st.sidebar.slider("外邊距 (px)",   0, 60,  0)
gap          = st.sidebar.slider("造型間距 (px)",  0, 30,  0)
bg_color     = st.sidebar.color_picker("背景色", "#1a1a2e")

# ═══════════════════════════════════════════════════════════════
skins = load_skins()
if not skins:
    st.warning("**skins_db 是空的**，請先建立英雄資料夾並放入造型圖片。")
    st.stop()

if "selected" not in st.session_state:
    st.session_state.selected = set()

# ═══════════════════════════════════════════════════════════════
# 版面：左選圖 ／ 右預覽
# ═══════════════════════════════════════════════════════════════
left_col, right_col = st.columns([3, 2])

# ───────────────────────────────────────────────────────────────
# 左：文字自動偵測 + 搜尋 + 選擇造型
# ───────────────────────────────────────────────────────────────
with left_col:
    st.subheader("③ 文字自動偵測")

    with st.expander("📋 貼上文字 / JSON 自動勾選造型", expanded=False):
        st.caption(
            "支援兩種格式：\n"
            "・**純文字**：直接貼上任何包含造型名的文字（OCR 結果、遊戲帳號資訊等）\n"
            "・**JSON 陣列**：`[\"碎雪\", \"霸王\", \"暗夜獵手\"]`"
        )
        detect_text = st.text_area(
            "貼上內容",
            height=140,
            placeholder='範例（純文字）：\n蘇烈 碎雪 血月武者\n劉邦 霸王\n\n範例（JSON）：\n["碎雪", "霸王", "暗夜獵手"]',
            label_visibility="collapsed"
        )

        d_col1, d_col2 = st.columns(2)
        do_detect = d_col1.button("🔍 自動勾選", type="primary", use_container_width=True)
        do_clear  = d_col2.button("清除文字框", use_container_width=True)

        if do_detect and detect_text.strip():
            matched = match_from_text(detect_text, skins)
            before  = len(st.session_state.selected)
            for k in matched:
                st.session_state.selected.add(k)
            added = len(st.session_state.selected) - before

            if matched:
                st.success(f"比對到 **{len(matched)}** 個造型，新增 **{added}** 個勾選")
            else:
                st.warning("沒有比對到任何造型，請確認文字內容是否包含正確的造型名稱。")
            st.rerun()

        if do_detect and not detect_text.strip():
            st.warning("請先貼上文字內容。")

    st.subheader("④ 選擇造型")

    # 搜尋列
    search = st.text_input("🔍 搜尋英雄或造型名稱", placeholder="例：蘇、碎雪、限定…")
    kw = search.strip()

    # 全選 / 全不選（只針對目前搜尋結果）
    ca_col, cd_col, info_col = st.columns([1, 1, 2])
    do_select_all   = ca_col.button("全選",   use_container_width=True)
    do_deselect_all = cd_col.button("全不選", use_container_width=True)
    info_col.markdown(f"<div style='padding-top:8px'>已選 <b>{len(st.session_state.selected)}</b> 個</div>",
                      unsafe_allow_html=True)

    # 過濾邏輯
    def hero_matches(hero_name, skin_files):
        if not kw:
            return True, skin_files
        kw_lower = kw.lower()
        if kw_lower in hero_name.lower():
            return True, skin_files
        matched = [f for f in skin_files if kw_lower in f.stem.lower()]
        return bool(matched), matched

    filtered = {h: (ok, sf) for h, sf in skins.items()
                for ok, sf in [hero_matches(h, sf)] if ok}

    if do_select_all:
        for _, (_, sf) in filtered.items():
            for f in sf:
                st.session_state.selected.add(str(f))
        st.rerun()
    if do_deselect_all:
        for _, (_, sf) in filtered.items():
            for f in sf:
                st.session_state.selected.discard(str(f))
        st.rerun()

    if not filtered:
        st.info("找不到符合的英雄或造型。")
    else:
        for hero_name, (_, skin_files) in filtered.items():
            n_sel = sum(1 for f in skin_files if str(f) in st.session_state.selected)
            label = f"{hero_name}  {len(skin_files)} 個造型" + (f"  ✓{n_sel}" if n_sel else "")

            auto_open = bool(kw) or n_sel > 0
            with st.expander(label, expanded=auto_open):
                n_cols = min(len(skin_files), 6)
                cols_ui = st.columns(n_cols)
                for i, skin_file in enumerate(skin_files):
                    key        = str(skin_file)
                    is_sel     = key in st.session_state.selected
                    css_class  = "skin-selected" if is_sel else "skin-unselected"
                    with cols_ui[i % n_cols]:
                        st.markdown(f'<div class="{css_class}">', unsafe_allow_html=True)
                        st.image(str(skin_file), width=95)
                        st.markdown("</div>", unsafe_allow_html=True)
                        checked = st.checkbox(skin_file.stem, value=is_sel, key=f"cb_{key}")
                        if checked:
                            st.session_state.selected.add(key)
                        else:
                            st.session_state.selected.discard(key)


# ───────────────────────────────────────────────────────────────
# 右：預覽 & 下載
# ───────────────────────────────────────────────────────────────
with right_col:
    st.subheader("⑤ 預覽 & 下載")

    selected_paths = [Path(p) for p in st.session_state.selected if Path(p).exists()]
    st.caption(f"已選 **{len(selected_paths)}** 個造型")

    if not screenshot_file:
        st.info("請先在左側上傳客戶截圖")
    elif not selected_paths:
        st.info("請至少勾選一個造型")

    if screenshot_file and selected_paths:
        if st.button("🎨 生成販賣圖", type="primary", use_container_width=True):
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
            "⬇ 下載圖片",
            data=buf.getvalue(),
            file_name="aov_card.png",
            mime="image/png",
            use_container_width=True
        )
