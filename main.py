from contextlib import closing
import html
import json
import os
from pathlib import Path
import re
import sqlite3
import time
import streamlit as st
import streamlit.components.v1 as components

# ==========================================
# SAYFA YAPILANDIRMASI (MOBİL UYUMLU)
# ==========================================
st.set_page_config(
    page_title="Tefekkür-ü Mevt | Kabir ve Ötesi",
    page_icon="⏳",
    layout="centered",
    initial_sidebar_state="collapsed",
)

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = str(BASE_DIR / "tefekkur_mevt.db")


def get_author_password() -> str:
    try:
        if "AUTHOR_PASSWORD" in st.secrets:
            return str(st.secrets["AUTHOR_PASSWORD"])
    except Exception:
        pass
    return os.environ.get("AUTHOR_PASSWORD", "1234")


AUTHOR_PASSWORD = get_author_password()
MAX_FAILED_ATTEMPTS = 5
LOCKOUT_SECONDS = 60

CATEGORIES = [
    "Ayet-i Kerime",
    "Hadis-i Şerif",
    "Veli Görüşü",
    "Dua Metni",
    "Hikmetli Söz",
    "Özel İçerik",
]

DEFAULT_QUOTES = [
    (
        "Ayet-i Kerime",
        "Her nefis ölümü tadacaktır; sonra mutlaka bize döndürüleceksiniz.",
        "Ankebût Suresi, 57. Ayet",
    ),
    (
        "Ayet-i Kerime",
        "O ki, hanginizin daha güzel davranışlarda bulunacağını sınamak için ölümü ve hayatı yaratmıştır.",
        "Mülk Suresi, 2. Ayet",
    ),
    (
        "Hadis-i Şerif",
        "Lezzetleri kökünden kesip yok eden ölümü çokça anınız.",
        "Tirmizî, Zühd, 4",
    ),
    (
        "Hadis-i Şerif",
        "Kabir, ya cennet bahçelerinden bir bahçe yahut cehennem çukurlarından bir çukurdur.",
        "Tirmizî, Kıyâmet, 26",
    ),
    (
        "Veli Görüşü",
        "Ölüm bir yokluk ve sönüş değil; bir âlemden diğerine, darlıktan genişliğe ve asıl vatana intikaldir.",
        "Muhyiddin İbnü'l-Arabî Hz. Atfı",
    ),
    (
        "Veli Görüşü",
        "Ölüm idam değil, hiçlik değil, fena değil; belki tebdil-i mekan, vazife-i hayattan terhis ve dostlara kavuşma köprüsüdür.",
        "Bediüzzaman Said Nursî Hz. Atfı",
    ),
    (
        "Dua Metni",
        "Allah'ım, kabir azabından, cehennem azabından, hayat ve ölüm fitnesinden sana sığınırım; akıbetimizi hayır eyle.",
        "Me'sûr Dua Derlemesi",
    ),
]

LEGAL_TEXT = (
    "Bu platform yalnızca manevi farkındalık ve bilgi paylaşımı amacıyla sunulmaktadır; "
    "Mevcut yasal istisnalar saklı kalmak kaydıyla, platformdaki arayüz, yazılım kodu ve özgün "
    "derlemeler izinsiz kopyalanamaz, çoğaltılamaz, dağıtılamaz veya ticari amaçla kullanılamaz. "
    "Belirtilen kaynak adresleri yalnızca referans niteliğindedir. "
    "Metinlerin ve kaynak atıflarının bir kısmı yapay zeka destekli derleme niteliğinde olabilir; "
    "bu süreçte ifade, bağlam veya kaynak kaymaları oluşabilir. Temel metinlerin aslını ve "
    "doğruluğunu ilgili ilk kaynaktan kontrol etmek kullanıcının sorumluluğundadır. "
    "Sunulan bilgilerin kullanımından ve yorumlanmasından doğabilecek sonuçlarda "
    "platform ve geliştirici tarafının hukuki, idari veya manevi sorumluluğu bulunmamaktadır."
)


# ==========================================
# GÜVENLİ VE ÇAKIŞMASIZ VERİTABANI KATMANI
# ==========================================
def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=15.0, isolation_level=None)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute("PRAGMA busy_timeout=15000;")
    return conn


def init_db() -> None:
    with closing(get_conn()) as conn:
        conn.execute("BEGIN IMMEDIATE;")
        try:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS sozler (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    kategori TEXT NOT NULL,
                    metin TEXT NOT NULL,
                    kaynak TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS meta_durum (
                    anahtar TEXT PRIMARY KEY,
                    deger TEXT NOT NULL
                )
                """
            )
            conn.execute("COMMIT;")
        except Exception:
            conn.execute("ROLLBACK;")
            raise


def is_db_explicitly_wiped() -> bool:
    with closing(get_conn()) as conn:
        row = conn.execute(
            "SELECT deger FROM meta_durum WHERE anahtar = 'db_wiped'"
        ).fetchone()
    return bool(row and row[0] == "1")


def seed_default_quotes_if_empty() -> None:
    if is_db_explicitly_wiped():
        return
    with closing(get_conn()) as conn:
        conn.execute("BEGIN IMMEDIATE;")
        try:
            count = conn.execute("SELECT COUNT(*) FROM sozler").fetchone()[0]
            if count == 0:
                conn.executemany(
                    "INSERT INTO sozler (kategori, metin, kaynak) VALUES (?, ?, ?)",
                    DEFAULT_QUOTES,
                )
            conn.execute("COMMIT;")
        except Exception:
            conn.execute("ROLLBACK;")
            raise


def get_all_quotes() -> list[tuple[int, str, str, str]]:
    with closing(get_conn()) as conn:
        return conn.execute(
            "SELECT id, kategori, metin, kaynak FROM sozler ORDER BY id ASC"
        ).fetchall()


def add_quote(kategori: str, metin: str, kaynak: str) -> None:
    kaynak_temiz = kaynak.strip() or "Özel Derleme"
    with closing(get_conn()) as conn:
        conn.execute("BEGIN IMMEDIATE;")
        try:
            conn.execute(
                "INSERT INTO sozler (kategori, metin, kaynak) VALUES (?, ?, ?)",
                (kategori.strip(), metin.strip(), kaynak_temiz),
            )
            conn.execute(
                """
                INSERT INTO meta_durum (anahtar, deger) VALUES ('db_wiped', '0')
                ON CONFLICT(anahtar) DO UPDATE SET deger = '0'
                """
            )
            conn.execute("COMMIT;")
        except Exception:
            conn.execute("ROLLBACK;")
            raise


def update_quote(quote_id: int, kategori: str, metin: str, kaynak: str) -> None:
    with closing(get_conn()) as conn:
        conn.execute("BEGIN IMMEDIATE;")
        try:
            conn.execute(
                "UPDATE sozler SET kategori = ?, metin = ?, kaynak = ? WHERE id = ?",
                (kategori.strip(), metin.strip(), kaynak.strip() or "Özel Derleme", int(quote_id)),
            )
            conn.execute("COMMIT;")
        except Exception:
            conn.execute("ROLLBACK;")
            raise


def delete_quote(quote_id: int) -> None:
    with closing(get_conn()) as conn:
        conn.execute("BEGIN IMMEDIATE;")
        try:
            conn.execute("DELETE FROM sozler WHERE id = ?", (int(quote_id),))
            conn.execute("COMMIT;")
        except Exception:
            conn.execute("ROLLBACK;")
            raise


def wipe_all_database_atomically() -> None:
    with closing(get_conn()) as conn:
        conn.execute("BEGIN IMMEDIATE;")
        try:
            conn.execute("DELETE FROM sozler;")
            has_seq = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='sqlite_sequence'"
            ).fetchone()
            if has_seq:
                conn.execute("DELETE FROM sqlite_sequence WHERE name = 'sozler';")
            conn.execute(
                """
                INSERT INTO meta_durum (anahtar, deger) VALUES ('db_wiped', '1')
                ON CONFLICT(anahtar) DO UPDATE SET deger = '1'
                """
            )
            conn.execute("COMMIT;")
        except Exception:
            conn.execute("ROLLBACK;")
            raise
    with closing(get_conn()) as conn:
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")


def restore_default_quotes() -> None:
    with closing(get_conn()) as conn:
        conn.execute("BEGIN IMMEDIATE;")
        try:
            conn.execute("DELETE FROM sozler;")
            has_seq = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='sqlite_sequence'"
            ).fetchone()
            if has_seq:
                conn.execute("DELETE FROM sqlite_sequence WHERE name = 'sozler';")
            conn.executemany(
                "INSERT INTO sozler (kategori, metin, kaynak) VALUES (?, ?, ?)",
                DEFAULT_QUOTES,
            )
            conn.execute(
                """
                INSERT INTO meta_durum (anahtar, deger) VALUES ('db_wiped', '0')
                ON CONFLICT(anahtar) DO UPDATE SET deger = '0'
                """
            )
            conn.execute("COMMIT;")
        except Exception:
            conn.execute("ROLLBACK;")
            raise


def split_long_text_to_sentences(text: str) -> list[str]:
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    if not cleaned:
        return []
    protected = re.sub(r"\b(Hz|Sf|Kr|Dr|Prof|MÖ|MS)\.", r"\1<DOT>", cleaned)
    parts = re.split(r"(?<=[.!?…:;])\s+", protected)
    return [p.replace("<DOT>", ".").strip() for p in parts if p.strip()]


init_db()
if "initialized_once" not in st.session_state:
    seed_default_quotes_if_empty()
    st.session_state.initialized_once = True

for key, default in {
    "is_author_authenticated": False,
    "editing_quote_id": None,
    "failed_login_count": 0,
    "lockout_until": 0.0,
    "confirm_wipe_all": False,
}.items():
    if key not in st.session_state:
        st.session_state[key] = default

# ==========================================
# GENEL KOPYALAMA ENGELİ, YUMUŞAK TEMA VE SİYAH YAPIŞTIRMA
# ==========================================
st.markdown(
    """
<style>
    [data-testid="stHeader"],
    header[data-testid="stHeader"],
    .stAppDeployButton,
    #MainMenu {
        display: none !important;
        height: 0 !important;
        background: transparent !important;
    }
    html, body, .stApp, [data-testid="stAppViewContainer"],
    .quote-card, .legal-box, .stMarkdown, [data-testid="stMarkdownContainer"] {
        background: linear-gradient(180deg, #f5f1e8 0%, #eae3d4 100%);
        color: #1f242b;
        font-family: Georgia, 'Times New Roman', serif;
        -webkit-user-select: none !important;
        -moz-user-select: none !important;
        -ms-user-select: none !important;
        user-select: none !important;
        -webkit-touch-callout: none !important;
    }
    html, body, .stApp, [data-testid="stAppViewContainer"] {
        background: linear-gradient(180deg, #f5f1e8 0%, #eae3d4 100%) !important;
        overflow-x: hidden !important;
    }
    ::selection {
        background: transparent !important;
        color: inherit !important;
    }
    .block-container {
        padding-top: 0.45rem !important;
        padding-bottom: 1.5rem !important;
        padding-left: 0.5rem !important;
        padding-right: 0.5rem !important;
        max-width: 720px !important;
        width: 100% !important;
        margin: 0 auto !important;
    }
    textarea,
    input,
    [data-baseweb="textarea"] textarea,
    [data-baseweb="input"] input,
    [contenteditable="true"],
    [contenteditable="true"] * {
        color: #000000 !important;
        -webkit-text-fill-color: #000000 !important;
        background-color: #ffffff !important;
        -webkit-user-select: text !important;
        user-select: text !important;
        -webkit-touch-callout: default !important;
    }
    textarea,
    input[type="text"],
    input[type="password"] {
        font-size: 16px !important;
        line-height: 1.55 !important;
        border-radius: 10px !important;
        border: 1px solid rgba(138, 108, 36, 0.45) !important;
    }
    .stExpander,
    [data-testid="stExpander"] details,
    [data-testid="stExpander"] summary {
        background-color: #fcfaf5 !important;
        color: #1f242b !important;
        border-color: rgba(138, 108, 36, 0.32) !important;
        border-radius: 12px !important;
    }
    .stButton > button,
    .stFormSubmitButton > button {
        width: 100% !important;
        min-height: 42px !important;
        border-radius: 10px !important;
        font-size: 0.92rem !important;
        background-color: #efe9dc !important;
        color: #1f242b !important;
        border: 1px solid rgba(138, 108, 36, 0.38) !important;
    }
    .stButton > button[kind="primary"],
    .stFormSubmitButton > button[kind="primary"] {
        background-color: #9a7422 !important;
        color: #fffdf7 !important;
        border: none !important;
    }
    [data-testid="stHorizontalBlock"] {
        flex-wrap: wrap !important;
        gap: 0.4rem !important;
    }
    .quote-card {
        background: #fcfaf5 !important;
        border: 1px solid rgba(138, 108, 36, 0.28);
        border-radius: 12px;
        padding: 0.7rem 0.8rem;
        margin-bottom: 0.5rem;
        color: #1f242b;
        font-family: 'Segoe UI', Tahoma, sans-serif;
        font-size: 0.88rem;
        line-height: 1.45;
        word-break: break-word;
    }
    .legal-box {
        background: #f8f4eb !important;
        border: 1px solid rgba(138, 108, 36, 0.35);
        border-left: 4px solid #9a7422;
        border-radius: 12px;
        padding: 0.85rem 1rem;
        margin-top: 1rem;
        font-family: 'Segoe UI', Tahoma, sans-serif;
        font-size: clamp(0.8rem, 2.8vw, 0.9rem);
        line-height: 1.62;
        color: #3a3f47;
        word-break: break-word;
    }
    .legal-title {
        color: #7b5912;
        font-weight: 700;
        margin-bottom: 0.35rem;
    }
    @media (max-width: 640px) {
        [data-testid="stHorizontalBlock"] > [data-testid="column"] {
            flex: 1 1 100% !important;
            width: 100% !important;
            min-width: 100% !important;
        }
        .quote-actions [data-testid="stHorizontalBlock"] > [data-testid="column"] {
            flex: 1 1 46% !important;
            width: 46% !important;
            min-width: 120px !important;
        }
    }
</style>
<script>
    (function() {
        const isEditable = (el) => {
            if (!el) return false;
            const tag = el.tagName ? el.tagName.toUpperCase() : '';
            return tag === 'INPUT' || tag === 'TEXTAREA' || el.isContentEditable || Boolean(el.closest && el.closest('[contenteditable="true"]'));
        };
        const block = (e) => {
            if (isEditable(e.target)) return;
            e.preventDefault();
            return false;
        };
        ['contextmenu', 'selectstart', 'copy', 'cut', 'dragstart'].forEach((ev) => {
            document.addEventListener(ev, block, true);
        });
        document.addEventListener('paste', (e) => {
            if (!isEditable(e.target)) {
                e.preventDefault();
                return false;
            }
            const target = e.target;
            if (e.clipboardData && target.tagName && target.tagName.toUpperCase() === 'TEXTAREA') {
                const plain = e.clipboardData.getData('text/plain');
                if (plain) {
                    e.preventDefault();
                    const start = target.selectionStart ?? target.value.length;
                    const end = target.selectionEnd ?? target.value.length;
                    target.value = target.value.slice(0, start) + plain + target.value.slice(end);
                    target.dispatchEvent(new Event('input', { bubbles: true }));
                }
            }
            target.style.setProperty('color', '#000000', 'important');
            target.style.setProperty('-webkit-text-fill-color', '#000000', 'important');
            target.style.setProperty('background-color', '#ffffff', 'important');
        }, true);
        document.addEventListener('mouseup', () => {
            const active = document.activeElement;
            if (isEditable(active)) return;
            if (window.getSelection) {
                const sel = window.getSelection();
                if (sel && sel.removeAllRanges) sel.removeAllRanges();
            }
        });
        document.addEventListener('keydown', (e) => {
            if (isEditable(e.target)) return;
            if ((e.ctrlKey || e.metaKey) && ['c','x','v','a','s','u','p'].includes(e.key.toLowerCase())) {
                e.preventDefault();
                return false;
            }
        }, true);
        window.addEventListener('beforeprint', (e) => e.preventDefault());
    })();
</script>
""",
    unsafe_allow_html=True,
)

# ==========================================
# BAŞLIK
# ==========================================
st.markdown(
    """
<div style="text-align:center; padding: 0.15rem 0.2rem 0.35rem 0.2rem;">
    <div style="font-family:Georgia, 'Times New Roman', serif; font-size:clamp(1.45rem, 5.5vw, 2.35rem); font-weight:700; color:#6f5112; letter-spacing:0.8px; line-height:1.15;">
        Tefekkür-ü Mevt
    </div>
    <div style="font-family:'Segoe UI', sans-serif; font-size:clamp(0.76rem, 2.8vw, 0.94rem); color:#525862; margin-top:0.15rem;">
        Ölüm bir yokluk değil; hakikate ve kabir âlemine açılan tefekkür kapısıdır.
    </div>
</div>
""",
    unsafe_allow_html=True,
)

# ==========================================
# İNTERAKTİF SAHNE (KAYIT / CÜMLE / KELİME KAYAR YAZI)
# ==========================================
quotes = get_all_quotes()
payload = [{"kategori": k, "metin": m, "kaynak": s} for _, k, m, s in quotes]
quotes_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")

stage_html = f"""
<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<style>
  *, *::before, *::after {{
    box-sizing: border-box;
    user-select: none !important;
    -webkit-user-select: none !important;
    -moz-user-select: none !important;
    -webkit-touch-callout: none !important;
  }}
  ::selection {{ background: transparent !important; color: inherit !important; }}
  body {{ margin: 0; padding: 2px; background: transparent; color: #1f242b; font-family: 'Segoe UI', Tahoma, sans-serif; overflow-x: hidden; }}
  .top-grid {{ display: grid; grid-template-columns: 2.35fr 1fr; gap: 10px; align-items: stretch; }}
  .card {{ background: linear-gradient(160deg, #fcfaf5 0%, #f1ebe0 100%); border: 1px solid rgba(138,108,36,0.32); border-radius: 14px; padding: 8px; box-shadow: 0 8px 24px rgba(31,36,43,0.08); display: flex; flex-direction: column; justify-content: center; align-items: center; width: 100%; overflow: hidden; }}
  .grave-svg {{ width: 100%; height: auto; max-height: 220px; display: block; }}
  .hg-svg {{ width: 100%; max-width: 120px; height: auto; max-height: 155px; display: block; }}
  .hg-caption {{ margin-top: 4px; font-size: clamp(0.72rem, 2.3vw, 0.82rem); color: #6b5320; text-align: center; font-style: italic; line-height: 1.25; }}
  .hg-top {{ transform-origin: 90px 112px; animation: drainTop 9s linear infinite; }}
  .hg-bot {{ transform-origin: 90px 198px; animation: fillBot 9s linear infinite; }}
  .hg-stream {{ animation: pulse 0.9s ease-in-out infinite; }}
  @keyframes drainTop {{ 0% {{ transform: scaleY(1); }} 90% {{ transform: scaleY(0.04); }} 100% {{ transform: scaleY(0); }} }}
  @keyframes fillBot {{ 0% {{ transform: scaleY(0.06); }} 90% {{ transform: scaleY(1); }} 100% {{ transform: scaleY(1); }} }}
  @keyframes pulse {{ 0%, 100% {{ opacity: 0.35; }} 50% {{ opacity: 1; }} }}
  .player-card {{ margin-top: 10px; background: linear-gradient(145deg, #fcfaf5 0%, #f0e9dc 100%); border: 1px solid rgba(138,108,36,0.36); border-radius: 16px; padding: clamp(12px, 3vw, 22px); box-shadow: 0 10px 28px rgba(31,36,43,0.09); width: 100%; }}
  .mode-bar {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; justify-content: space-between; margin-bottom: 10px; font-size: 0.8rem; color: #525862; }}
  .mode-bar select {{ padding: 6px 10px; border-radius: 8px; border: 1px solid rgba(138,108,36,0.45); background: #fffdf7; color: #1f242b; font-size: 0.82rem; }}
  .stage-box {{ min-height: 140px; max-height: 240px; overflow: hidden; display: flex; flex-direction: column; align-items: center; justify-content: center; text-align: center; padding: 6px; position: relative; transition: opacity 0.3s ease, transform 0.3s ease; }}
  .stage-box.fading {{ opacity: 0; transform: translateY(8px); }}
  .badge {{ display: inline-block; padding: 4px 12px; border-radius: 999px; font-size: clamp(0.66rem, 2.1vw, 0.76rem); font-weight: 600; letter-spacing: 0.8px; text-transform: uppercase; color: #fffdf7; background: linear-gradient(90deg, #9a7422, #be9438); margin-bottom: 8px; flex-shrink: 0; }}
  .marquee-viewport {{ width: 100%; overflow: hidden; white-space: nowrap; position: relative; display: flex; align-items: center; min-height: 64px; }}
  .marquee-track {{ display: inline-block; font-family: Georgia, 'Times New Roman', serif; font-size: clamp(1.15rem, 4.2vw, 1.9rem); line-height: 1.4; color: #1b2026; will-change: transform; }}
  .quote-text {{ font-family: Georgia, 'Times New Roman', serif; font-size: clamp(1.05rem, 4.1vw, 1.85rem); line-height: 1.48; color: #1b2026; width: 100%; margin-bottom: 8px; word-break: break-word; overflow-y: auto; max-height: 150px; }}
  .quote-source {{ font-size: clamp(0.76rem, 2.5vw, 0.94rem); color: #6b5320; font-style: italic; line-height: 1.35; margin-top: 6px; }}
  .progress-wrap {{ width: 100%; height: 5px; background: rgba(31,36,43,0.12); border-radius: 999px; overflow: hidden; margin: 10px 0; }}
  .progress-bar {{ height: 100%; width: 0%; background: linear-gradient(90deg, #9a7422, #cfa648); transition: width 0.1s linear; }}
  .controls {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; justify-content: space-between; }}
  .btn-group {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 7px; width: 100%; }}
  button.ctrl-btn {{ background: #efe9dc; color: #1f242b; border: 1px solid rgba(138,108,36,0.38); border-radius: 9px; padding: 8px 10px; font-size: clamp(0.78rem, 2.8vw, 0.88rem); font-weight: 500; cursor: pointer; }}
  button.ctrl-btn.primary {{ background: linear-gradient(90deg, #9a7422, #be9438); color: #fffdf7; font-weight: 600; border: none; }}
  .meta-row {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; justify-content: space-between; width: 100%; margin-top: 2px; }}
  .speed-box {{ display: flex; align-items: center; gap: 8px; font-size: 0.82rem; color: #424852; flex: 1 1 200px; }}
  .speed-box input[type="range"] {{ flex: 1; accent-color: #9a7422; }}
  .counter {{ font-size: 0.82rem; color: #424852; font-weight: 600; }}

  @media (max-width: 640px) {{
    .top-grid {{ grid-template-columns: 1.85fr 1fr; gap: 6px; }}
    .card {{ padding: 5px; border-radius: 12px; }}
    .grave-svg {{ max-height: 125px; }}
    .hg-svg {{ max-width: 66px; max-height: 92px; }}
    .hg-caption {{ font-size: 0.64rem; margin-top: 2px; }}
    .player-card {{ margin-top: 7px; padding: 10px; border-radius: 14px; }}
    .stage-box {{ min-height: 125px; max-height: 195px; }}
    .quote-text {{ font-size: clamp(1rem, 4.3vw, 1.35rem); line-height: 1.42; }}
    button.ctrl-btn {{ padding: 8px 6px; font-size: 0.8rem; }}
  }}
</style>
</head>
<body oncontextmenu="return false;" onselectstart="return false;" oncopy="return false;" oncut="return false;" onpaste="return false;" ondragstart="return false;">
  <div class="top-grid">
    <div class="card">
      <svg class="grave-svg" viewBox="0 0 880 328" preserveAspectRatio="xMidYMid meet" xmlns="http://www.w3.org/2000/svg">
        <defs>
          <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#2b3748"/><stop offset="60%" stop-color="#5d6875"/><stop offset="100%" stop-color="#b9a98e"/></linearGradient>
          <linearGradient id="meadow" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#6e7c6a"/><stop offset="100%" stop-color="#4e5b4c"/></linearGradient>
          <linearGradient id="earth" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#8b7359"/><stop offset="45%" stop-color="#66523e"/><stop offset="100%" stop-color="#47382a"/></linearGradient>
          <linearGradient id="stone" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stop-color="#cfc7b8"/><stop offset="100%" stop-color="#8c8376"/></linearGradient>
          <radialGradient id="moon" cx="50%" cy="50%" r="50%"><stop offset="0%" stop-color="#fff8e3" stop-opacity="0.9"/><stop offset="50%" stop-color="#e5c878" stop-opacity="0.25"/><stop offset="100%" stop-color="#e5c878" stop-opacity="0"/></radialGradient>
          <radialGradient id="nur" cx="50%" cy="50%" r="50%"><stop offset="0%" stop-color="#fff3c4" stop-opacity="0.45"/><stop offset="100%" stop-color="#fff3c4" stop-opacity="0"/></radialGradient>
        </defs>
        <rect x="0" y="0" width="880" height="156" fill="url(#sky)" rx="12"/>
        <circle cx="775" cy="52" r="46" fill="url(#moon)"/>
        <path d="M780 28 A24 24 0 1 0 797 66 A18 18 0 1 1 780 28 Z" fill="#fff3c7"/>
        <path d="M36 156 Q48 76 57 40 Q66 76 78 156 Z" fill="#37453e"/><path d="M84 156 Q94 94 101 66 Q108 94 118 156 Z" fill="#415048"/><path d="M162 156 Q171 102 177 78 Q183 102 192 156 Z" fill="#39473f"/><path d="M685 156 Q696 86 704 54 Q712 86 723 156 Z" fill="#37453e"/><path d="M732 156 Q741 104 747 80 Q753 104 762 156 Z" fill="#3e4d45"/>
        <rect x="0" y="150" width="880" height="22" fill="url(#meadow)"/>
        <path d="M92 154 Q132 138 172 154 Z" fill="#85745f"/><path d="M98 154 L98 112 Q106 102 114 112 L114 154 Z" fill="url(#stone)"/><path d="M156 154 L156 124 Q162 116 168 124 L168 154 Z" fill="#9c9386"/>
        <path d="M214 154 Q256 136 298 154 Z" fill="#7c6c58"/><path d="M222 154 L222 104 Q231 92 240 104 L240 154 Z" fill="url(#stone)"/><circle cx="231" cy="100" r="8" fill="#bdb4a5"/><path d="M282 154 L282 122 Q288 114 294 122 L294 154 Z" fill="#9c9386"/>
        <path d="M645 154 Q686 139 727 154 Z" fill="#85745f"/><path d="M652 154 L652 114 Q660 105 668 114 L668 154 Z" fill="url(#stone)"/>
        <rect x="0" y="170" width="880" height="158" fill="url(#earth)" rx="8"/><rect x="0" y="170" width="880" height="10" fill="#9c856b"/>
        <path d="M332 162 L638 162 L624 298 L346 298 Z" fill="#4b3c2d" stroke="#c8ad7c" stroke-width="2.2"/>
        <ellipse cx="485" cy="240" rx="134" ry="44" fill="url(#nur)"/><line x1="348" y1="216" x2="622" y2="216" stroke="#8a745c" stroke-width="1.8" stroke-dasharray="6,5"/>
        <path d="M336 162 L336 108 Q347 93 358 108 L358 162 Z" fill="url(#stone)"/><path d="M612 162 L612 122 Q620 112 628 122 L628 162 Z" fill="#a89f92"/>
        <g transform="translate(384, 236)">
          <path d="M8 26 Q42 0 98 0 L172 2 Q204 4 218 26 Z" fill="#f6f1e6"/>
          <circle cx="34" cy="10" r="12" fill="#fcf9f2"/>
          <path d="M48 6 L184 8" stroke="#cfc5b2" stroke-width="1.6"/>
          <path d="M52 17 L202 18" stroke="#cfc5b2" stroke-width="1.6"/>
        </g>
        <text x="440" y="318" fill="#f6e7bd" font-size="13" text-anchor="middle" letter-spacing="1">MEZARLIK SİLUETİ VE KABİR KESİTİ — "HER NEFİS ÖLÜMÜ TADACAKTIR"</text>
      </svg>
    </div>
    <div class="card">
      <svg class="hg-svg" viewBox="0 0 180 230" preserveAspectRatio="xMidYMid meet" xmlns="http://www.w3.org/2000/svg">
        <rect x="26" y="12" width="128" height="14" rx="5" fill="#9a7422"/><rect x="26" y="204" width="128" height="14" rx="5" fill="#9a7422"/>
        <rect x="36" y="26" width="6" height="178" fill="#6d5218"/><rect x="138" y="26" width="6" height="178" fill="#6d5218"/>
        <path d="M46 26 L134 26 C134 76 102 104 94 115 C102 126 134 154 134 204 L46 204 C46 154 78 126 86 115 C78 104 46 76 46 26 Z" fill="rgba(154,116,34,0.08)" stroke="#9a7422" stroke-width="2.5"/>
        <clipPath id="topC"><path d="M49 29 L131 29 C131 75 100 101 90 112 C80 101 49 75 49 29 Z"/></clipPath>
        <g clip-path="url(#topC)"><rect class="hg-top" x="48" y="40" width="84" height="74" fill="#c79e43"/></g>
        <line class="hg-stream" x1="90" y1="115" x2="90" y2="200" stroke="#c79e43" stroke-width="2.6" stroke-dasharray="4,3"/>
        <clipPath id="botC"><path d="M49 201 L131 201 C131 155 100 129 90 118 C80 129 49 155 49 201 Z"/></clipPath>
        <g clip-path="url(#botC)"><rect class="hg-bot" x="48" y="136" width="84" height="66" fill="#c79e43"/></g>
      </svg>
      <div class="hg-caption">Kum taneleri gibi dökülen ömür.</div>
    </div>
  </div>
  <div class="player-card">
    <div class="mode-bar">
      <div>
        <label for="tokenMode">Akış Modu: </label>
        <select id="tokenMode">
          <option value="record">Kayıt Döngüsü</option>
          <option value="sentence" selected>Cümle Cümle</option>
          <option value="word">Kelime Kelime</option>
        </select>
        <label for="styleMode" style="margin-left:6px;">Görünüm: </label>
        <select id="styleMode">
          <option value="marquee" selected>Kayan Şerit</option>
          <option value="static">Sabit Sahne</option>
        </select>
      </div>
      <div id="chunkInfo"></div>
    </div>
    <div id="stage" class="stage-box">
      <div id="badge" class="badge">Yükleniyor</div>
      <div id="marqueeWrap" class="marquee-viewport">
        <div id="marqueeTrack" class="marquee-track"></div>
      </div>
      <div id="quoteText" class="quote-text" style="display:none;"></div>
      <div id="quoteSource" class="quote-source"></div>
    </div>
    <div class="progress-wrap"><div id="progressBar" class="progress-bar"></div></div>
    <div class="controls">
      <div class="btn-group">
        <button id="prevBtn" class="ctrl-btn">⏮ Önceki</button>
        <button id="toggleBtn" class="ctrl-btn primary">⏸ Duraklat</button>
        <button id="nextBtn" class="ctrl-btn">⏭ Sonraki</button>
        <button id="shuffleBtn" class="ctrl-btn">🔀 Karıştır</button>
      </div>
      <div class="meta-row">
        <div class="speed-box">
          <span>Süre / Hız:</span>
          <input id="speedRange" type="range" min="4" max="20" step="1" value="9" />
          <span id="speedLabel">9 sn</span>
        </div>
        <div id="counter" class="counter">0 / 0</div>
      </div>
    </div>
  </div>
  <script>
    (function() {{
      const blockEvt = (e) => {{ e.preventDefault(); return false; }};
      ['contextmenu', 'selectstart', 'copy', 'cut', 'dragstart'].forEach((ev) => {{
        document.addEventListener(ev, blockEvt, true);
      }});
      document.addEventListener('mouseup', () => {{
        if (window.getSelection) {{
          const sel = window.getSelection();
          if (sel && sel.removeAllRanges) sel.removeAllRanges();
        }}
      }});

      const quotes = {quotes_json};
      const stage = document.getElementById("stage");
      const badge = document.getElementById("badge");
      const marqueeWrap = document.getElementById("marqueeWrap");
      const marqueeTrack = document.getElementById("marqueeTrack");
      const quoteText = document.getElementById("quoteText");
      const quoteSource = document.getElementById("quoteSource");
      const progressBar = document.getElementById("progressBar");
      const counter = document.getElementById("counter");
      const chunkInfo = document.getElementById("chunkInfo");
      const toggleBtn = document.getElementById("toggleBtn");
      const prevBtn = document.getElementById("prevBtn");
      const nextBtn = document.getElementById("nextBtn");
      const shuffleBtn = document.getElementById("shuffleBtn");
      const speedRange = document.getElementById("speedRange");
      const speedLabel = document.getElementById("speedLabel");
      const tokenMode = document.getElementById("tokenMode");
      const styleMode = document.getElementById("styleMode");

      let qIdx = 0;
      let chunks = [];
      let cIdx = 0;
      let playing = true;
      let durationMs = Number(speedRange.value) * 1000;
      let elapsedMs = 0;
      let marqueeX = 0;
      let lastTick = performance.now();

      function tokenize(text, mode) {{
        const clean = (text || "").replace(/\\s+/g, " ").trim();
        if (!clean) return [];
        if (mode === "record") return [clean];
        if (mode === "word") return clean.split(" ");
        const protectedText = clean.replace(/\\b(Hz|Sf|Kr|Dr|Prof|MÖ|MS)\\./g, "$1<DOT>");
        const parts = protectedText.split(/(?<=[.!?…:;])\\s+/).map(s => s.replace(/<DOT>/g, ".").trim()).filter(Boolean);
        return parts.length ? parts : [clean];
      }}

      function syncIframeHeight() {{
        const h = Math.max(document.documentElement.scrollHeight || 0, document.body.scrollHeight || 0);
        window.parent.postMessage({{
          isStreamlitMessage: true,
          type: "streamlit:setFrameHeight",
          height: Math.min(Math.max(h + 12, 430), 940)
        }}, "*");
      }}

      function prepareMarquee() {{
        const vw = marqueeWrap.clientWidth || 560;
        marqueeX = vw;
        marqueeTrack.style.transform = `translateX(${{marqueeX}}px)`;
      }}

      function renderCurrent(resetAnim = true) {{
        if (!quotes.length) {{
          badge.textContent = "Boş";
          marqueeWrap.style.display = "none";
          quoteText.style.display = "block";
          quoteText.textContent = "Veritabanında henüz kayıtlı içerik bulunmuyor.";
          quoteSource.textContent = "Yazar panelinden yeni kayıt ekleyebilir veya varsayılan külliyatı yükleyebilirsiniz.";
          counter.textContent = "0 / 0";
          chunkInfo.textContent = "";
          progressBar.style.width = "0%";
          syncIframeHeight();
          return;
        }}
        qIdx = ((qIdx % quotes.length) + quotes.length) % quotes.length;
        const item = quotes[qIdx];
        chunks = tokenize(item.metin, tokenMode.value);
        if (!chunks.length) chunks = [""];
        cIdx = ((cIdx % chunks.length) + chunks.length) % chunks.length;
        const currentChunk = chunks[cIdx];

        const applyText = () => {{
          badge.textContent = item.kategori || "İçerik";
          quoteSource.textContent = item.kaynak || "";
          counter.textContent = `${{qIdx + 1}} / ${{quotes.length}}`;
          chunkInfo.textContent = tokenMode.value === "record"
            ? `${{item.metin.length}} kar.`
            : `Parça ${{cIdx + 1}} / ${{chunks.length}}`;

          if (styleMode.value === "marquee") {{
            marqueeWrap.style.display = "flex";
            quoteText.style.display = "none";
            marqueeTrack.style.fontSize = tokenMode.value === "word" ? "2.1rem" : "1.35rem";
            marqueeTrack.textContent = currentChunk;
            prepareMarquee();
          }} else {{
            marqueeWrap.style.display = "none";
            quoteText.style.display = "block";
            quoteText.style.fontSize = tokenMode.value === "word" ? "2.2rem" : "";
            quoteText.textContent = currentChunk;
          }}
          syncIframeHeight();
        }};

        if (resetAnim) {{
          stage.classList.add("fading");
          setTimeout(() => {{
            applyText();
            stage.classList.remove("fading");
          }}, 130);
        }} else {{
          applyText();
        }}
        elapsedMs = 0;
        progressBar.style.width = "0%";
      }}

      function advanceChunk(dir = 1) {{
        if (!quotes.length) return;
        const nextC = cIdx + dir;
        if (nextC >= 0 && nextC < chunks.length) {{
          cIdx = nextC;
        }} else if (dir > 0) {{
          cIdx = 0;
          qIdx = (qIdx + 1) % quotes.length;
        }} else {{
          qIdx = (qIdx - 1 + quotes.length) % quotes.length;
          const prevChunks = tokenize(quotes[qIdx].metin, tokenMode.value);
          cIdx = Math.max(prevChunks.length - 1, 0);
        }}
        renderCurrent(true);
      }}

      toggleBtn.addEventListener("click", () => {{
        playing = !playing;
        toggleBtn.textContent = playing ? "⏸ Duraklat" : "▶ Devam Et";
        lastTick = performance.now();
      }});
      prevBtn.addEventListener("click", () => advanceChunk(-1));
      nextBtn.addEventListener("click", () => advanceChunk(1));
      shuffleBtn.addEventListener("click", () => {{
        if (quotes.length <= 1) return;
        let nextIdx = qIdx;
        while (nextIdx === qIdx) nextIdx = Math.floor(Math.random() * quotes.length);
        qIdx = nextIdx;
        cIdx = 0;
        renderCurrent(true);
      }});
      speedRange.addEventListener("input", () => {{
        const sec = Number(speedRange.value);
        speedLabel.textContent = `${{sec}} sn`;
        durationMs = sec * 1000;
        elapsedMs = 0;
      }});
      tokenMode.addEventListener("change", () => {{ cIdx = 0; renderCurrent(true); }});
      styleMode.addEventListener("change", () => {{ renderCurrent(true); }});

      function loop(now) {{
        const dt = Math.min(now - lastTick, 120);
        lastTick = now;
        if (playing && quotes.length > 0) {{
          if (styleMode.value === "marquee") {{
            const speedPx = (21 - Number(speedRange.value)) * 22;
            marqueeX -= (speedPx * dt) / 1000;
            marqueeTrack.style.transform = `translateX(${{marqueeX}}px)`;
            const textW = marqueeTrack.scrollWidth || 220;
            const pct = Math.min(100, Math.max(0, ((marqueeWrap.clientWidth - marqueeX) / (marqueeWrap.clientWidth + textW)) * 100));
            progressBar.style.width = `${{pct}}%`;
            if (marqueeX < -textW - 24) {{
              advanceChunk(1);
            }}
          }} else {{
            elapsedMs += dt;
            const pct = Math.min(100, (elapsedMs / durationMs) * 100);
            progressBar.style.width = `${{pct}}%`;
            if (elapsedMs >= durationMs) advanceChunk(1);
          }}
        }}
        requestAnimationFrame(loop);
      }}

      renderCurrent(false);
      requestAnimationFrame(loop);
      window.addEventListener("load", syncIframeHeight);
      setTimeout(syncIframeHeight, 200);
      if (window.ResizeObserver) new ResizeObserver(syncIframeHeight).observe(document.body);
    }})();
  </script>
</body>
</html>
"""

components.html(stage_html, height=620, scrolling=False)

# ==========================================
# YAZAR GİRİŞİ VE İÇERİK YÖNETİM PANELİ
# ==========================================
st.divider()
with st.expander("✍️ Yazar Girişi ve İçerik Yönetim Paneli", expanded=st.session_state.is_author_authenticated):
    now = time.time()
    if not st.session_state.is_author_authenticated:
        if now < st.session_state.lockout_until:
            remaining = int(st.session_state.lockout_until - now) + 1
            st.error(f"Çok fazla hatalı giriş denemesi. Lütfen {remaining} saniye sonra tekrar deneyin.")
        else:
            with st.form("author_login_form", clear_on_submit=False):
                pwd = st.text_input("Yazar Şifresi", type="password")
                if st.form_submit_button("Giriş Yap"):
                    if pwd == AUTHOR_PASSWORD:
                        st.session_state.is_author_authenticated = True
                        st.session_state.failed_login_count = 0
                        st.session_state.lockout_until = 0.0
                        st.rerun()
                    else:
                        st.session_state.failed_login_count += 1
                        if st.session_state.failed_login_count >= MAX_FAILED_ATTEMPTS:
                            st.session_state.lockout_until = now + LOCKOUT_SECONDS
                            st.session_state.failed_login_count = 0
                            st.error(f"Hatalı şifre. {LOCKOUT_SECONDS} saniye kilitlendi.")
                        else:
                            left = MAX_FAILED_ATTEMPTS - st.session_state.failed_login_count
                            st.error(f"Hatalı şifre. Kalan deneme hakkı: {left}")
    else:
        top1, top2 = st.columns([3, 1])
        with top1:
            st.success("Aktif Oturum: *Misafir Yazar*")
        with top2:
            if st.button("Çıkış Yap", use_container_width=True):
                st.session_state.is_author_authenticated = False
                st.session_state.editing_quote_id = None
                st.session_state.confirm_wipe_all = False
                st.rerun()

        st.subheader("Yeni Metin / Uzun Dua / Hikmetli Söz Yükle")
        with st.form("add_item_form", clear_on_submit=True):
            fc1, fc2 = st.columns([1, 2])
            with fc1:
                kat = st.selectbox("Kategori", CATEGORIES, index=CATEGORIES.index("Dua Metni"))
            with fc2:
                kaynak = st.text_input("Kaynak", placeholder="Örn: Cevşen / Me'sûr Dua")
            metin = st.text_area(
                "Uzun Dua / Hikmetli Söz (Büyük Kapasiteli Yapıştırma Alanı)",
                height=360,
                placeholder="Ne kadar uzun olursa olsun dua, münacat veya hikmetli sözü buraya kopyalayıp yapıştırın...",
            )
            split_on_save = st.checkbox(
                "Kaydederken uzun metni cümlelere bölüp ayrı kayıtlar hâlinde ekle",
                value=False,
            )
            if st.form_submit_button("Veritabanına Ekle"):
                if metin.strip():
                    if split_on_save:
                        parts = split_long_text_to_sentences(metin)
                        base_src = kaynak.strip() or "Özel Derleme"
                        for idx, part in enumerate(parts, start=1):
                            add_quote(kat, part, f"{base_src} ({idx}/{len(parts)})")
                        st.success(f"{len(parts)} cümle kayıt eklendi.")
                    else:
                        add_quote(kat, metin, kaynak)
                        st.success("Kayıt eklendi.")
                    st.rerun()
                else:
                    st.warning("Metin alanı boş bırakılamaz.")

        st.divider()
        st.subheader("Veritabanını Tam Temizleme ve Yenileme")
        dc1, dc2 = st.columns(2)
        with dc1:
            if st.button("🗑️ Veritabanındaki Tüm Bilgileri Sil", type="primary", use_container_width=True):
                st.session_state.confirm_wipe_all = True
        with dc2:
            if st.button("🔄 Varsayılan Külliyatı Yükle", use_container_width=True):
                restore_default_quotes()
                st.session_state.editing_quote_id = None
                st.session_state.confirm_wipe_all = False
                st.success("Varsayılan içerikler yüklendi.")
                st.rerun()

        if st.session_state.confirm_wipe_all:
            st.warning(
                "Bu işlem tüm söz/içerik kayıtlarını kalıcı olarak siler "
                "ve yeniden başlatmada varsayılanları geri yüklemez."
            )
            ok_c, no_c = st.columns(2)
            with ok_c:
                if st.button("✅ Evet, Hepsini Kalıcı Sil", type="primary", use_container_width=True):
                    wipe_all_database_atomically()
                    st.session_state.editing_quote_id = None
                    st.session_state.confirm_wipe_all = False
                    st.success("Veritabanındaki tüm bilgiler kalıcı olarak silindi.")
                    st.rerun()
            with no_c:
                if st.button("Vazgeç", use_container_width=True):
                    st.session_state.confirm_wipe_all = False
                    st.rerun()

        if quotes:
            st.divider()
            st.subheader(f"Kayıtlı İçerikler ({len(quotes)})")

            if st.session_state.editing_quote_id is not None:
                target = next((q for q in quotes if q[0] == st.session_state.editing_quote_id), None)
                if target:
                    eq_id, eq_kat, eq_metin, eq_kaynak = target
                    st.markdown(f"*Kayıt #{eq_id} Güncelleniyor*")
                    with st.form(f"edit_form_{eq_id}"):
                        ec1, ec2 = st.columns([1, 2])
                        with ec1:
                            cat_index = CATEGORIES.index(eq_kat) if eq_kat in CATEGORIES else len(CATEGORIES) - 1
                            e_kat = st.selectbox("Kategori", CATEGORIES, index=cat_index)
                        with ec2:
                            e_kaynak = st.text_input("Kaynak", value=eq_kaynak)
                        e_metin = st.text_area("Cümle / Metin", value=eq_metin, height=220)
                        ec_save, ec_cancel = st.columns(2)
                        with ec_save:
                            save_clicked = st.form_submit_button("💾 Güncellemeyi Kaydet", use_container_width=True)
                        with ec_cancel:
                            cancel_clicked = st.form_submit_button("İptal", use_container_width=True)

                        if save_clicked:
                            if e_metin.strip():
                                update_quote(eq_id, e_kat, e_metin, e_kaynak)
                                st.session_state.editing_quote_id = None
                                st.success(f"Kayıt #{eq_id} güncellendi.")
                                st.rerun()
                            else:
                                st.warning("Metin alanı boş bırakılamaz.")
                        if cancel_clicked:
                            st.session_state.editing_quote_id = None
                            st.rerun()

            for q_id, q_kat, q_metin, q_kaynak in quotes:
                with st.container():
                    preview = q_metin if len(q_metin) <= 320 else q_metin[:320] + "..."
                    st.markdown(
                        f'<div class="quote-card"><em>[{html.escape(q_kat)}]</em> “{html.escape(preview)}” — {html.escape(q_kaynak)}</div>',
                        unsafe_allow_html=True,
                    )
                    st.markdown('<div class="quote-actions">', unsafe_allow_html=True)
                    b1, b2 = st.columns(2)
                    with b1:
                        if st.button("Güncelle", key=f"qupd_{q_id}", use_container_width=True):
                            st.session_state.editing_quote_id = q_id
                            st.rerun()
                    with b2:
                        if st.button("Sil", key=f"qdel_{q_id}", use_container_width=True):
                            delete_quote(q_id)
                            if st.session_state.editing_quote_id == q_id:
                                st.session_state.editing_quote_id = None
                            st.rerun()
                    st.markdown("</div>", unsafe_allow_html=True)

# ==========================================
# KAYNAK VE HUKUKİ BİLGİLENDİRME
# ==========================================
st.markdown(
    f"""
<div class="legal-box">
    <div class="legal-title">⚖️ Kaynak ve Hukuki Bilgilendirme</div>
    {html.escape(LEGAL_TEXT)}
</div>
""",
    unsafe_allow_html=True,
)