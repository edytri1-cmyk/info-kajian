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
div[data-testid="stDialog"] div[role="dialog"] {
    background-color: #e8e8e8;
}
div[data-testid="stDialog"] div[role="dialog"] > div {
    background-color: transparent;
}
</style>
""", unsafe_allow_html=True)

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
st.header("Filter Jadwal")

if "kota" in df.columns:
    daftar_kota = sorted(k for k in df["kota"].unique()
                         if k != "tidak ada info")
    kota_terpilih = st.selectbox(
        "Nama kota", daftar_kota, index=None,
        placeholder="Pilih kota (opsional)")
else:
    kota_terpilih = None

df_kota = df if kota_terpilih is None else df[df["kota"] == kota_terpilih]

mode_filter = st.radio(
    "Filter berdasarkan",
    ["Nama pengisi kajian", "Nama masjid"],
    index=None, horizontal=True)

kolom_filter = None
terpilih_nama = None
cari = ""
if mode_filter is not None:
    kolom_filter = ("pengisi_kajian" if mode_filter == "Nama pengisi kajian"
                    else "nama_masjid")
    cari = st.text_input("Ketik untuk mencari",
                         placeholder="mis. Firanda / Al Ikhlas")
    pilihan = sorted(df_kota[kolom_filter].unique())
    if cari:
        pilihan = [p for p in pilihan if cari.lower() in p.lower()]
    terpilih_nama = st.selectbox(
        mode_filter, pilihan, index=None,
        placeholder=f"Pilih {mode_filter.lower()} (opsional)")

filter_aktif = (kota_terpilih is not None or cari != ""
                or terpilih_nama is not None)

if filter_aktif:
    hasil = df_kota
    if kolom_filter is not None and cari:
        hasil = hasil[hasil[kolom_filter].str.contains(
            cari, case=False, na=False)]
    if terpilih_nama is not None:
        hasil = hasil[hasil[kolom_filter] == terpilih_nama]

    st.write(f"Ditemukan **{len(hasil)}** jadwal")
    kolom_tampil = [c for c in df.columns
                    if c not in ("tanggal_dt", "kelompok", "urutan")]
    st.dataframe(hasil[kolom_tampil], hide_index=True,
                 use_container_width=True)

    for _, r in hasil.iterrows():
        with st.expander(f"{r['tanggal']} • {r['jam']} • {r['judul_kajian']}"):
            tampil_detail(r)
else:
    st.caption("Belum ada filter dipilih, menampilkan jadwal hari ini dan besok di bawah.")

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
