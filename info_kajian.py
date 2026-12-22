import html as html_lib
import re
import pandas as pd
import requests
import streamlit as st
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

# nama tabel di Supabase, sesuaikan kalau beda
TABEL = "kajian"
TABEL_USULAN = "kajian_usulan"

st.set_page_config(page_title="Agenda Kajian Islam", layout="wide")

st.markdown("""
<style>
/* popup detail abu-abu */
div[data-testid="stDialog"] div[role="dialog"] {
    background-color: #e8e8e8;
}
div[data-testid="stDialog"] div[role="dialog"] > div {
    background-color: transparent;
}
/* grid card hasil filter: 4 per baris di laptop, 1 di HP */
.grid-kajian { display:grid; grid-template-columns:repeat(4, 1fr);
               gap:12px; }
@media (max-width: 1100px) {
    .grid-kajian { grid-template-columns:repeat(2, 1fr); }
}
@media (max-width: 640px) {
    .grid-kajian { grid-template-columns:1fr; }
}
.card-kajian { border:1px solid rgba(128,128,128,0.4);
               border-radius:10px; padding:12px 14px;
               background-color:rgba(128,128,128,0.08);
               color:inherit; }
.card-kajian .judul { font-weight:700; font-size:1rem;
                      margin-bottom:8px; line-height:1.35; }
.card-kajian .baris { font-size:0.85rem; margin:3px 0;
                      line-height:1.4; }
</style>
""", unsafe_allow_html=True)

KELOMPOK = ["Ba'da Subuh", "Pagi / Dhuha", "Ba'da Dzuhur",
            "Ba'da Ashar", "Ba'da Maghrib", "Ba'da Isya", "Lainnya"]

HARI_ID = ["Senin", "Selasa", "Rabu", "Kamis",
           "Jumat", "Sabtu", "Minggu"]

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
    url = st.secrets["SUPABASE_URL"].strip().rstrip("/")
    key = st.secrets["SUPABASE_KEY"].strip()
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

# buang jadwal yang sudah lewat, sisakan hari ini dan seterusnya
df = df[df["tanggal_dt"] >= HARI_INI].reset_index(drop=True)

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

def form_input_kajian():
    with st.form("form_usulan", clear_on_submit=True):
        judul = st.text_input("Judul kajian *")
        pengisi = st.text_input("Pengisi kajian / ustadz")
        nama_masjid = st.text_input("Nama masjid / tempat *")
        # kota dipilih dari daftar yang sudah ada supaya
        # penamaannya konsisten, mis. Kota Bekasi vs Kabupaten Bekasi
        daftar_kota = sorted(
            k for k in df["kota"].unique()
            if k != "tidak ada info")
        kota_pilihan = st.selectbox(
            "Kota *", daftar_kota + ["Lainnya..."])
        kota_lain = st.text_input(
            "Kota lain (isi hanya kalau pilih Lainnya)",
            placeholder="mis. Kota Surabaya")
        kecamatan = st.text_input("Kecamatan")
        tanggal = st.date_input("Tanggal kajian *",
                                min_value=HARI_INI, value=HARI_INI)
        jam = st.text_input(
            "Jam / waktu *",
            placeholder="mis. Ba'da Maghrib, atau 19.30 WIB")
        link_online = st.text_input(
            "Link online (kalau ada)",
            placeholder="Kosongkan kalau kajian offline saja")
        sumber = st.text_input(
            "Sumber info / kontak pengirim",
            placeholder="mis. Instagram @..., atau nomor WA")
        # honeypot anti-bot: manusia tidak melihat field ini
        jebakan = st.text_input("Jangan diisi",
                                label_visibility="collapsed")

        kirim = st.form_submit_button("Kirim Usulan",
                                      use_container_width=True)

    if not kirim:
        return
    if jebakan:
        st.success("Terima kasih, usulan diterima.")
        return

    kota = kota_lain.strip() if kota_pilihan == "Lainnya..." \
        else kota_pilihan

    wajib = {"Judul kajian": judul, "Nama masjid": nama_masjid,
             "Kota": kota, "Jam / waktu": jam}
    kosong = [k for k, v in wajib.items() if not v.strip()]
    if kosong:
        st.error("Masih kosong: " + ", ".join(kosong))
        return

    # link boleh kosong, boleh tanpa https://,
    # dan isian "tidak ada info" dianggap kosong
    link = link_online.strip()
    if link.lower() in ("tidak ada info", "tidak ada", "kosong",
                        "offline", "-", "none", "nan"):
        link = ""
    if link and not link.lower().startswith(("http://", "https://")):
        link = "https://" + link

    data = {
        "judul_kajian": judul.strip(),
        "pengisi_kajian": pengisi.strip() or None,
        "nama_masjid": nama_masjid.strip(),
        "kecamatan": kecamatan.strip() or None,
        "kota": kota.strip().title(),
        "tanggal": tanggal.isoformat(),
        "hari": HARI_ID[tanggal.weekday()],
        "jam": jam.strip(),
        "sumber": sumber.strip() or None,
        "link_online": link or None,
        "status": "menunggu",
    }

    url = st.secrets["SUPABASE_URL"].strip().rstrip("/")
    key = st.secrets["SUPABASE_KEY"].strip()
    try:
        r = requests.post(
            f"{url}/rest/v1/{TABEL_USULAN}",
            headers={"apikey": key,
                     "Content-Type": "application/json",
                     "Prefer": "return=minimal"},
            json=data, timeout=30)
        if r.status_code >= 400:
            st.error(f"Gagal ({r.status_code}): {r.text}")
            return
    except Exception as e:
        st.error(f"Gagal mengirim usulan: {e}")
        return

    st.success("Terima kasih. Usulan masuk dan menunggu "
               "peninjauan admin sebelum tayang.")
    st.balloons()

st.title("📖 Agenda Kajian Islam")
st.caption(f"Hari ini {HARI_INI:%d-%m-%Y} • Besok {BESOK:%d-%m-%Y} • "
           f"Total {len(df)} jadwal")

# ---------- informasi sumber ----------
st.info(
    "ℹ️ **Sumber data:** jadwal di halaman ini dihimpun otomatis dari "
    "[kajiansunnah.info](https://kajiansunnah.info), "
    "[majelis.info](https://majelis.info), "
    "web al azhar(https://masjidagungalazhar.com), "
    "channel Telegram [@jadwalkajianID](https://t.me/jadwalkajianID) "
    "dan [@jadwalkajiansunnah](https://t.me/jadwalkajiansunnah), "
    "serta inputan info dari umum. Tautan sumber tiap jadwal ada di "
    "kartu kajiannya. Jadwal dapat berubah sewaktu-waktu, "
    "mohon konfirmasi ke panitia atau masjid setempat. "
    "ℹ️ **cakupan wilayah:** jabodetabekpok "
)

# ---------- form input dari umum ----------
with st.expander("➕ Input info Kajian"):
    st.caption("Punya info kajian? Kirim di sini, akan ditinjau "
               "admin sebelum ditampilkan.")
    form_input_kajian()

# ---------- filter di paling atas, default kosong ----------
st.header("Pilih Wilayah")

if "kota" in df.columns:
    daftar_kota = sorted(k for k in df["kota"].unique()
                         if k != "tidak ada info")
    kota_terpilih = st.selectbox(
        "Nama kota", daftar_kota, index=None,
        placeholder="Pilih kota (opsional)")
else:
    kota_terpilih = None
    st.warning("Kolom kota tidak ditemukan di tabel Supabase.")

# ---------- filter sumber kajian ----------
# selain kajian sunnah = hanya dari majelis.info dan
# masjidagungalazhar.com, selebihnya kajian sunnah
def dari_selain_kajian_sunnah(sumber):
    s = str(sumber).lower()
    return "majelis.info" in s or "masjidagungalazhar.com" in s

mask_selain = df["sumber"].apply(dari_selain_kajian_sunnah)
mask_sunnah = ~mask_selain
pilihan_sumber = st.radio(
    "Sumber kajian",
    [f"Kajian Sunnah ({mask_sunnah.sum()})",
     f"Selain Kajian Sunnah ({mask_selain.sum()})",
     f"Semua ({len(df)})"],
    index=0, horizontal=True)

if pilihan_sumber.startswith("Kajian Sunnah"):
    df_tampil = df[mask_sunnah]
elif pilihan_sumber.startswith("Selain"):
    df_tampil = df[mask_selain]
else:
    df_tampil = df

if kota_terpilih is not None:
    hasil = df_tampil[df_tampil["kota"] == kota_terpilih].copy()

    # buang baris yang judul dan masjidnya sama-sama kosong
    hasil = hasil[~((hasil["judul_kajian"] == "tidak ada info") &
                     (hasil["nama_masjid"] == "tidak ada info"))]

    st.write(f"Ditemukan **{len(hasil)}** jadwal di **{kota_terpilih}**")

    def bersih(nilai):
        nilai = str(nilai).strip()
        return "" if nilai == "tidak ada info" else nilai

    def tampil_cards(sub):
        if sub.empty:
            st.info("Tidak ada jadwal.")
            return
        cards = ""
        for _, r in sub.iterrows():
            baris = []
            masjid = bersih(r.get("nama_masjid", ""))
            kecamatan = bersih(r.get("kecamatan", ""))
            if masjid:
                teks = f"🕌 {masjid}"
                if kecamatan:
                    teks += f", {kecamatan}"
                baris.append(html_lib.escape(teks))
            pengisi = bersih(r.get("pengisi_kajian", ""))
            if pengisi:
                baris.append(html_lib.escape(f"🎙 {pengisi}"))
            hari = bersih(r.get("hari", ""))
            tanggal = bersih(r.get("tanggal", ""))
            jam = bersih(r.get("jam", ""))
            waktu = ", ".join(x for x in [hari, tanggal] if x)
            if jam:
                waktu = f"{waktu} • {jam}" if waktu else jam
            if waktu:
                baris.append(html_lib.escape(f"🗓 {waktu}"))
            sumber = bersih(r.get("sumber", ""))
            if sumber.startswith("http"):
                baris.append(
                    f'🔗 <a href="{html_lib.escape(sumber, quote=True)}" '
                    f'target="_blank" rel="noopener">Sumber info</a>')
            elif sumber:
                baris.append(html_lib.escape(f"🔗 {sumber}"))

            isi_baris = "".join(
                f'<div class="baris">{b}</div>' for b in baris)
            cards += f"""
            <div class="card-kajian">
              <div class="judul">{html_lib.escape(bersih(r.get("judul_kajian", "")) or "Kajian")}</div>
              {isi_baris}
            </div>"""

        st.markdown(f'<div class="grid-kajian">{cards}</div>',
                    unsafe_allow_html=True)

    # pilah hasil filter kota: hari ini, besok, lusa dan seterusnya
    hari_ini = hasil[hasil["tanggal_dt"] == HARI_INI]
    besok = hasil[hasil["tanggal_dt"] == BESOK]
    lusa_ke_atas = hasil[hasil["tanggal_dt"] > BESOK]

    tab1, tab2, tab3 = st.tabs([
        f"Hari Ini ({len(hari_ini)})",
        f"Besok ({len(besok)})",
        f"2 Hari Lagi ke Atas ({len(lusa_ke_atas)})",
    ])
    with tab1:
        tampil_cards(hari_ini)
    with tab2:
        tampil_cards(besok)
    with tab3:
        tampil_cards(lusa_ke_atas)

    st.caption("Kosongkan filter kota untuk kembali ke jadwal hari ini dan besok.")
else:
    st.caption("Belum ada kota dipilih, menampilkan jadwal hari ini dan besok di bawah.")
    st.divider()

    # ---------- layar utama: hari ini & besok ----------
    kiri, kanan = st.columns(2)
    with kiri:
        hari_ini = df_tampil[df_tampil["tanggal_dt"] == HARI_INI]
        st.header(f"Hari Ini ({len(hari_ini)})")
        kartu_kajian(hari_ini, "hari_ini")
    with kanan:
        besok = df_tampil[df_tampil["tanggal_dt"] == BESOK]
        st.header(f"Besok ({len(besok)})")
        kartu_kajian(besok, "besok")

    # ---------- detail dari klik ----------
    if st.session_state.detail_id is not None:
        terpilih = df[df["id"] == st.session_state.detail_id]
        if not terpilih.empty:
            dialog_detail(terpilih.iloc[0])
