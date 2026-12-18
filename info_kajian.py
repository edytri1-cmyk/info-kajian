import re
import pandas as pd
import requests
import streamlit as st
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

# nama tabel di Supabase, sesuaikan kalau beda
TABEL = "kajian"

st.set_page_config(page_title="Dashboard Jadwal Kajian", layout="wide")

st.markdown("""
<style>
.tabel-kajian { width:100%; border-collapse:collapse;
                table-layout:fixed; font-size:0.85rem;
                color:inherit; background-color:transparent; }
.tabel-kajian th, .tabel-kajian td {
    border:1px solid rgba(128,128,128,0.4); padding:6px 8px;
    text-align:left; vertical-align:top; word-wrap:break-word;
    overflow-wrap:break-word; white-space:normal;
    background-color:transparent; color:inherit; }
.tabel-kajian th { background-color:rgba(128,128,128,0.18);
                   font-weight:600; }
</style>

KELOMPOK = ["Ba'da Subuh", "Pagi / Dhuha", "Ba'da Dzuhur",
            "Ba'da Ashar", "Ba'da Maghrib", "Ba'da Isya", "Lainnya"]

def kelompok_waktu(jam):
    teks = str(jam).lower()
    if "subuh" in teks:
        return "Ba'da Subuh"
    if "dzuhur" in teks or "zuhur" in teks:
        return "Ba'da Dzuhur"
    if "ashar" in teks or "asar" in teks:
        return "Ba'da Ashar"
    if "maghrib" in teks or "magrib" in teks:
        return "Ba'da Maghrib"
    if "isya" in teks:
        return "Ba'da Isya"
    m = re.search(r"(\d{1,2})[.:](\d{2})", teks)
    if not m:
        return "Lainnya"
    menit = int(m.group(1)) * 60 + int(m.group(2))
    if menit < 6 * 60:
        return "Ba'da Subuh"
    if menit < 11 * 60:
        return "Pagi / Dhuha"
    if menit < 15 * 60:
        return "Ba'da Dzuhur"
    if menit < 18 * 60:
        return "Ba'da Ashar"
    if menit < 19 * 60 + 30:
        return "Ba'da Maghrib"
    return "Ba'da Isya"

@st.cache_data(ttl=300)
def muat_data():
    url = st.secrets["SUPABASE_URL"].rstrip("/")
    key = st.secrets["SUPABASE_KEY"]
    headers = {"apikey": key}
    semua, mulai, ukuran = [], 0, 1000
    while True:
        r = requests.get(
            f"{url}/rest/v1/{TABEL}",
            headers={**headers, "Range-Unit": "items",
                     "Range": f"{mulai}-{mulai + ukuran - 1}"},
            params={"select": "*", "order": "tanggal.asc,jam.asc"},
            timeout=30,
        )
        r.raise_for_status()
        batch = r.json()
        semua.extend(batch)
        if len(batch) < ukuran:
            break
        mulai += ukuran
    df = pd.DataFrame(semua).astype(str).fillna("tidak ada info")
    df = df.replace({"None": "tidak ada info", "nan": "tidak ada info", "": "tidak ada info"})
    df["tanggal_dt"] = pd.to_datetime(df["tanggal"], errors="coerce").dt.date
    df["kelompok"] = df["jam"].apply(kelompok_waktu)
    df["urutan"] = df["kelompok"].apply(KELOMPOK.index)
    return df.sort_values(["tanggal", "urutan", "jam"]).reset_index(drop=True)

try:
    df = muat_data()
except Exception as e:
    st.error(f"Gagal mengambil data dari Supabase: {e}")
    st.stop()

# tanggal mengikuti WIB, bukan zona waktu server Streamlit Cloud (UTC)
HARI_INI = datetime.now(ZoneInfo("Asia/Jakarta")).date()
BESOK = HARI_INI + timedelta(days=1)

if "detail_id" not in st.session_state:
    st.session_state.detail_id = None

def tampil_detail(row):
    st.subheader(row["judul_kajian"])
    kolom = [c for c in df.columns if c not in ("tanggal_dt", "kelompok", "urutan")]
    detail = pd.DataFrame({"Field": kolom, "Isi": [row[c] for c in kolom]})
    st.dataframe(detail, hide_index=True, use_container_width=True)
    if str(row["sumber"]).startswith("http"):
        st.link_button("Buka sumber", row["sumber"])
    if str(row["link_online"]).startswith("http"):
        st.link_button("Buka link online", row["link_online"])

def kartu_kajian(sub, kunci):
    if sub.empty:
        st.info("Tidak ada jadwal.")
        return
    for nama in KELOMPOK:
        grup = sub[sub["kelompok"] == nama]
        if grup.empty:
            continue
        with st.expander(f"{nama} ({len(grup)} kajian)", expanded=True):
            for _, r in grup.iterrows():
                label = (f"🕐 {r['jam']}  |  {r['judul_kajian']}\n\n"
                         f"🕌 {r['nama_masjid']}  •  🎙 {r['pengisi_kajian']}")
                if st.button(label, key=f"{kunci}_{r['id']}",
                             use_container_width=True):
                    st.session_state.detail_id = r["id"]

@st.dialog("Detail Kajian", width="large")
def dialog_detail(row):
    tampil_detail(row)
    if st.button("Tutup", use_container_width=True):
        st.session_state.detail_id = None
        st.rerun()

st.title("📖 Dashboard Jadwal Kajian")
st.caption(f"Hari ini {HARI_INI:%d-%m-%Y} • Besok {BESOK:%d-%m-%Y} • "
           f"Total {len(df)} jadwal")

# ---------- filter di paling atas, default kosong ----------
# ---------- filter di paling atas, default kosong ----------
st.header("Filter Jadwal")

if "kota" in df.columns:
    daftar_kota = sorted(k for k in df["kota"].unique()
                         if k != "tidak ada info")
    kota_terpilih = st.selectbox(
        "Nama kota", daftar_kota, index=None,
        placeholder="Pilih kota (opsional)")
else:
    kota_terpilih = None
    st.warning("Kolom kota tidak ditemukan di tabel Supabase.")

if kota_terpilih is not None:
    import html as html_lib

    hasil = df[df["kota"] == kota_terpilih].copy()

    kolom_tampil = {
        "nama_masjid": "Nama Masjid",
        "kecamatan": "Kecamatan",
        "judul_kajian": "Judul Kajian",
        "pengisi_kajian": "Pengisi Kajian",
        "tanggal": "Tanggal",
        "hari": "Hari",
        "jam": "Jam",
    }
    kolom_tampil = {k: v for k, v in kolom_tampil.items()
                    if k in hasil.columns}

    # buang baris yang semua kolom tampilnya kosong / tidak ada info
    isi = hasil[list(kolom_tampil)].replace("tidak ada info", "")
    hasil = hasil[isi.apply(lambda b: any(str(x).strip() for x in b), axis=1)]

    st.write(f"Ditemukan **{len(hasil)}** jadwal di **{kota_terpilih}**")

    lebar = {"nama_masjid": 18, "kecamatan": 12, "judul_kajian": 28,
             "pengisi_kajian": 18, "tanggal": 10, "hari": 7, "jam": 7}
    kepala = "".join(
        f'<th style="width:{lebar.get(k, 12)}%">{v}</th>'
        for k, v in kolom_tampil.items())
    baris_html = ""
    for _, r in hasil.iterrows():
        sel = ""
        for k in kolom_tampil:
            nilai = "" if r[k] == "tidak ada info" else str(r[k])
            sel += f"<td>{html_lib.escape(nilai)}</td>"
        baris_html += f"<tr>{sel}</tr>"

    st.markdown(f"""
    <style>
    .tabel-kajian {{ width:100%; border-collapse:collapse;
                     table-layout:fixed; font-size:0.85rem; }}
    .tabel-kajian th, .tabel-kajian td {{
        border:1px solid #ddd; padding:6px 8px; text-align:left;
        vertical-align:top; word-wrap:break-word;
        overflow-wrap:break-word; white-space:normal; }}
    .tabel-kajian th {{ background-color:#f0f2f6; }}
    .tabel-kajian tr:nth-child(even) {{ background-color:#fafafa; }}
    </style>
    <table class="tabel-kajian">
      <thead><tr>{kepala}</tr></thead>
      <tbody>{baris_html}</tbody>
    </table>
    """, unsafe_allow_html=True)

    st.caption("Kosongkan filter kota untuk kembali ke jadwal hari ini dan besok.")
else:
    st.caption("Belum ada kota dipilih, menampilkan jadwal hari ini dan besok di bawah.")
    st.divider()

    # ---------- layar utama: hari ini & besok ----------
    kiri, kanan = st.columns(2)
    with kiri:
        hari_ini = df[df["tanggal_dt"] == HARI_INI]
        st.header(f"Hari Ini ({len(hari_ini)})")
        kartu_kajian(hari_ini, "hari_ini")
    with kanan:
        besok = df[df["tanggal_dt"] == BESOK]
        st.header(f"Besok ({len(besok)})")
        kartu_kajian(besok, "besok")

    # ---------- detail dari klik ----------
    if st.session_state.detail_id is not None:
        terpilih = df[df["id"] == st.session_state.detail_id]
        if not terpilih.empty:
            dialog_detail(terpilih.iloc[0])
