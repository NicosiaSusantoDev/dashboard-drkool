import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import requests
import io
import urllib3
import calendar
from datetime import datetime

# Mematikan pesan peringatan keamanan di terminal agar rapi
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# ----------------------------------------------------
# KONFIGURASI HALAMAN & GOOGLE SHEETS
# ----------------------------------------------------
st.set_page_config(page_title="Dashboard Terpadu", layout="wide")
st.title("Aplikasi Monitor Dashboard Terpadu (Live)")

# ID dan GID Google Sheets Anda
SHEET_ID = '1qLrSiO15AaGVs3tDvflbarPJwqZK3H6eYdYblxbHSjo'
GID_STOK = '1411122468'
GID_PIUTANG = '1083520595'

# ----------------------------------------------------
# FUNGSI MEMUAT DATA LIVE
# ----------------------------------------------------
@st.cache_data(ttl=60)
def load_live_data(sheet_id, gid_stok, gid_piutang):
    try:
        url_stok = f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=csv&gid={gid_stok}"
        url_piutang = f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=csv&gid={gid_piutang}"
        
        response_stok = requests.get(url_stok, verify=False)
        response_piutang = requests.get(url_piutang, verify=False)
        
        if response_stok.status_code != 200 or response_piutang.status_code != 200:
            st.error("Gagal mengunduh data. Periksa kembali ID dan GID.")
            return None, None
            
        if "<html" in response_stok.text.lower():
            st.error("🚨 AKSES DITOLAK OLEH GOOGLE!")
            st.warning("Google tidak mengirimkan data tabel, melainkan halaman Login/HTML. Pastikan setelan Share di Google Sheets Anda sudah diubah menjadi 'Anyone with the link can view'.")
            return None, None

        df_stok = pd.read_csv(io.StringIO(response_stok.text))
        df_piutang = pd.read_csv(io.StringIO(response_piutang.text))
        
        # Membersihkan spasi tersembunyi di nama kolom
        df_stok.columns = df_stok.columns.str.strip()
        df_piutang.columns = df_piutang.columns.str.strip()
        
        # Membersihkan kolom kosong bawaan sistem
        df_stok = df_stok.loc[:, ~df_stok.columns.str.contains('^Unnamed')]
        df_piutang = df_piutang.loc[:, ~df_piutang.columns.str.contains('^Unnamed')]
        
        return df_stok, df_piutang
        
    except Exception as e:
        st.error(f"Terjadi kesalahan saat memproses tabel: {e}")
        return None, None

# ----------------------------------------------------
# FUNGSI MEMBUAT GRAFIK METERAN (FUEL METER)
# ----------------------------------------------------
def buat_fuel_meter(nilai, judul, nilai_maksimal=100):
    fig = go.Figure(go.Indicator(
        mode = "gauge+number",
        value = nilai,
        domain = {'x': [0, 1], 'y': [0, 1]},
        title = {'text': judul, 'font': {'size': 18}},
        number = {'suffix': "%"},
        gauge = {
            'axis': {'range': [0, nilai_maksimal]},
            'bar': {'color': "rgba(0,0,0,0.5)", 'thickness': 0.2},
            'steps' : [
                {'range': [0, 33], 'color': "#ffcccc"},     
                {'range': [33, 66], 'color': "#ffe6cc"},    
                {'range': [66, 100], 'color': "#ccffcc"}    
            ],
            'threshold' : {
                'line': {'color': "black", 'width': 4},
                'thickness': 0.75,
                'value': nilai
            }
        }
    ))
    fig.update_layout(margin=dict(l=20, r=20, t=50, b=20), height=300)
    return fig

# ----------------------------------------------------
# PEMANGGILAN DATA DAN PEMBUATAN HALAMAN (TAB)
# ----------------------------------------------------
df_stok, df_piutang = load_live_data(SHEET_ID, GID_STOK, GID_PIUTANG)

if df_stok is not None and df_piutang is not None:
    tab1, tab2 = st.tabs(["📦 Monitor Stok", "💰 Monitor Piutang"])
    
    # ==========================================
    # TAB 1: STOK
    # ==========================================
    with tab1:
        st.header("Status Persediaan Barang")
        
        # DATA CLEANING: Hanya mengambil produk Dr Kool
        df_stok['Product'] = df_stok['Product'].astype(str)
        df_stok = df_stok[df_stok['Product'].str.contains('Dr Kool', case=False, na=False)]
        df_stok = df_stok.dropna(subset=['Product'])
        
        # PERBAIKAN PEMBERSIHAN ANGKA: Menghapus koma/titik pemisah ribuan sebelum konversi
        for col in ['Current Stock', 'Avg Daily Sales', 'Lead Time (Days)', 'Safety Stock (Days)']:
            if col in df_stok.columns:
                df_stok[col] = df_stok[col].astype(str).str.replace(r'[^\d.-]', '', regex=True)
                df_stok[col] = pd.to_numeric(df_stok[col], errors='coerce').fillna(0)
        
        # Konversi ke numerik
        df_stok['Current Stock'] = pd.to_numeric(df_stok['Current Stock'], errors='coerce')
        df_stok['Avg Daily Sales'] = pd.to_numeric(df_stok['Avg Daily Sales'], errors='coerce')
        df_stok['Lead Time (Days)'] = pd.to_numeric(df_stok['Lead Time (Days)'], errors='coerce')
        df_stok['Safety Stock (Days)'] = pd.to_numeric(df_stok['Safety Stock (Days)'], errors='coerce')

        # --- PENAMBAHAN LOGIKA TARGET BULANAN & HARIAN DINAMIS ---
        # Menghitung jumlah hari pada bulan dan tahun berjalan
        sekarang = datetime.now()
        jumlah_hari_bulan_ini = calendar.monthrange(sekarang.year, sekarang.month)[1]
        
        # Menentukan Target Bulanan berdasarkan kategori produk (sesuai tabel area 2 Anda)
        def ambil_target_bulanan(row):
            prod = str(row['Product']).lower()
            if 'adult 3\'s' in prod:
                return 19430  # Target Adult
            elif 'children' in prod:
                return 22668  # Target Children
            elif 'baby' in prod:
                return 22668  # Target Baby
            return 0

        df_stok['Target Bulanan'] = df_stok.apply(ambil_target_bulanan, axis=1)
        df_stok['Target Daily Sales'] = df_stok['Target Bulanan'] / jumlah_hari_bulan_ini
        
        # Menghitung Persentase Average Sales terhadap Target Harian
        df_stok['Persentase vs Target'] = (df_stok['Avg Daily Sales'] / df_stok['Target Daily Sales'] * 100).fillna(0).round(1)

        # PERHITUNGAN ROP REAL-TIME (Menggunakan batas Max antara Avg Sales vs Target Daily Sales)
        lead_time = df_stok['Lead Time (Days)'].fillna(0)
        safety_stock = df_stok['Safety Stock (Days)'].fillna(0)
        avg_sales = df_stok['Avg Daily Sales'].fillna(0)
        target_daily = df_stok['Target Daily Sales'].fillna(0)
        
        # Pendekatan konservatif: Ambil nilai tertinggi sebagai patokan sales aktif
        sales_aktif = pd.DataFrame({'avg': avg_sales, 'target': target_daily}).max(axis=1)
        df_stok['ROP Realtime'] = (sales_aktif * (lead_time + safety_stock)).round(0)

        def hitung_status_stok(row):
            try:
                stok = row['Current Stock']
                sales_out = row['Avg Daily Sales']
                lead_time = row['Lead Time (Days)']
                rop = row['ROP Realtime'] 
                
                doi_aktual = stok / sales_out if sales_out > 0 else 0
                if doi_aktual <= lead_time:
                    return "🔴 Kritis"
                elif stok <= rop:
                    return "🟡 Warning"
                else:
                    return "🟢 Aman"
            except:
                return "Data Tidak Lengkap"

        df_stok['Status'] = df_stok.apply(hitung_status_stok, axis=1)
        
        total_item = len(df_stok)
        item_aman = len(df_stok[df_stok['Status'] == '🟢 Aman'])
        persentase_stok_aman = (item_aman / total_item * 100) if total_item > 0 else 0
        
        st.plotly_chart(buat_fuel_meter(persentase_stok_aman, "Kesehatan Stok Global"), use_container_width=True)
        st.caption(f"💡 **Info:** Terdapat {item_aman} item berstatus Aman dari total {total_item} item produk utama (Pembagi hari bulan ini: {jumlah_hari_bulan_ini} hari).")
        
        st.divider()
        st.subheader("Daftar Prioritas Stok & Analisis Target")
        
        filter_status = st.selectbox("Tampilkan Status:", ["Semua", "🔴 Kritis", "🟡 Warning", "🟢 Aman"])
        if filter_status != "Semua":
            df_stok = df_stok[df_stok['Status'] == filter_status]
        
        # Memilih kolom yang akan ditampilkan termasuk metrik target baru
        kolom_stok_tampil = ['Status', 'Product', 'Current Stock', 'Avg Daily Sales', 'Target Daily Sales', 'Persentase vs Target', 'ROP Realtime', 'Lead Time (Days)']
        list_stok = df_stok[kolom_stok_tampil].copy()
        list_stok = list_stok.sort_values(by='Status') 
        
        def warnai_list_stok(val):
            if 'Kritis' in str(val): return 'color: #cc0000; font-weight: bold; background-color: #ffebcc'
            elif 'Warning' in str(val): return 'color: #cc6600; font-weight: bold; background-color: #fff5cc'
            elif 'Aman' in str(val): return 'color: #006600; font-weight: bold; background-color: #e6ffcc'
            return ''

        try:
            styled_list = list_stok.style.map(warnai_list_stok, subset=['Status']).format({
                'Target Daily Sales': '{:.1f}',
                'Persentase vs Target': '{}%'
            })
        except AttributeError:
            styled_list = list_stok.style.applymap(warnai_list_stok, subset=['Status']).format({
                'Target Daily Sales': '{:.1f}',
                'Persentase vs Target': '{}%'
            })
            
        st.dataframe(styled_list, use_container_width=True, hide_index=True)

   # ==========================================
    # TAB 2: PIUTANG
    # ==========================================
    with tab2:
        st.header("Kesehatan Penagihan Piutang")
        
        df_piutang['tgl jtuh tempo'] = pd.to_datetime(df_piutang['tgl jtuh tempo'], errors='coerce')
        df_piutang['Overdue'] = pd.to_numeric(df_piutang['Overdue'], errors='coerce')
        
        # Pembersihan kolom 'Nilai Piutang' ke angka murni
        df_piutang['Nilai Piutang'] = df_piutang['Nilai Piutang'].astype(str).str.replace(r'[^\d.-]', '', regex=True)
        df_piutang['Nilai Piutang'] = pd.to_numeric(df_piutang['Nilai Piutang'], errors='coerce').fillna(0)

        # 1. EKSTRAK BULAN DARI TANGGAL JATUH TEMPO
        # Menggunakan format nama bulan (Januari, Februari, dst.)
        df_piutang['Bulan Jatuh Tempo'] = df_piutang['tgl jtuh tempo'].dt.strftime('%B')
        # Terjemahan opsional atau dibiarkan format Inggris dari system, mari kita buat rapi/upper atau filter standar
        df_piutang['Bulan Jatuh Tempo'] = df_piutang['Bulan Jatuh Tempo'].fillna('Tidak Ada Tanggal')

        def tentukan_periode(tanggal):
            if pd.isna(tanggal): return "Tidak Ada Tanggal"
            if tanggal.day <= 15:
                return "Periode 1-15"
            else:
                return "Periode 16-31"

        df_piutang['Periode'] = df_piutang['tgl jtuh tempo'].apply(tentukan_periode)

        def status_piutang(overdue_days):
            if pd.isna(overdue_days): return "Tidak Valid"
            if overdue_days > 0:
                return "🔴 Kritis (Lewat Jatuh Tempo)"
            elif overdue_days >= -7:
                return "🟡 Warning (Mendekati)"
            else:
                return "🟢 Aman"
                
        df_piutang['Status Pembayaran'] = df_piutang['Overdue'].apply(status_piutang)
        
        total_uang_piutang = df_piutang['Nilai Piutang'].sum()
        uang_aman = df_piutang[df_piutang['Status Pembayaran'] == '🟢 Aman']['Nilai Piutang'].sum()
        persentase_uang_aman = (uang_aman / total_uang_piutang * 100) if total_uang_piutang > 0 else 0
        
        st.plotly_chart(buat_fuel_meter(persentase_uang_aman, "Indeks Pembayaran Aman"), use_container_width=True)
        
        st.divider()
        st.subheader("📊 Breakdown Piutang per Periode & Status")
        
        tabel_ringkasan = pd.pivot_table(
            df_piutang, 
            values='Nilai Piutang', 
            index='Periode', 
            columns='Status Pembayaran', 
            aggfunc='sum', 
            fill_value=0
        )
        
        st.bar_chart(tabel_ringkasan)
        st.dataframe(tabel_ringkasan.style.format("Rp {:,.0f}"), use_container_width=True)

        st.divider()
        
        # --- FITUR BARU: FILTER BULAN & TOTAL BULANAN ---
        st.subheader("Daftar Detail Piutang & Filter Bulanan")
        
        # Mengambil daftar bulan yang unik dari data
        daftar_bulan = ["Semua"] + sorted([b for b in df_piutang['Bulan Jatuh Tempo'].unique() if b != 'Tidak Ada Tanggal'])
        
        col1, col2, col3 = st.columns(3)
        with col1:
            filter_bulan = st.selectbox("Filter Bulan:", daftar_bulan)
        with col2:
            filter_periode = st.selectbox("Filter Periode:", ["Semua", "Periode 1-15", "Periode 16-31"])
        with col3:
            filter_status = st.selectbox("Filter Status:", ["Semua", "🔴 Kritis (Lewat Jatuh Tempo)", "🟡 Warning (Mendekati)", "🟢 Aman"])
            
        # Logika Filter Data
        df_tampil = df_piutang.copy()
        if filter_bulan != "Semua":
            df_tampil = df_tampil[df_tampil['Bulan Jatuh Tempo'] == filter_bulan]
        if filter_periode != "Semua":
            df_tampil = df_tampil[df_tampil['Periode'] == filter_periode]
        if filter_status != "Semua":
            df_tampil = df_tampil[df_tampil['Status Pembayaran'] == filter_status]

        # Menampilkan Total Nilai Piutang dari hasil filter bulan tersebut
        total_piutang_terfilter = df_tampil['Nilai Piutang'].sum()
        st.metric(label=f"💰 Total Piutang (Filter Aktif)", value=f"Rp {total_piutang_terfilter:,.0f}")

        kolom_penting = ['Bulan Jatuh Tempo', 'Periode', 'Status Pembayaran', 'Nama Customer', 'Nilai Piutang', 'tgl jtuh tempo', 'Overdue']
        
        def warnai_list_piutang(val):
            if 'Kritis' in str(val): return 'color: #cc0000; font-weight: bold; background-color: #ffebcc'
            elif 'Warning' in str(val): return 'color: #cc6600; font-weight: bold; background-color: #fff5cc'
            elif 'Aman' in str(val): return 'color: #006600; font-weight: bold; background-color: #e6ffcc'
            return ''

        try:
            styled_piutang = df_tampil[kolom_penting].style.map(warnai_list_piutang, subset=['Status Pembayaran']).format({'Nilai Piutang': 'Rp {:,.0f}'})
        except AttributeError:
            styled_piutang = df_tampil[kolom_penting].style.applymap(warnai_list_piutang, subset=['Status Pembayaran']).format({'Nilai Piutang': 'Rp {:,.0f}'})
            
        st.dataframe(styled_piutang, use_container_width=True, hide_index=True)
