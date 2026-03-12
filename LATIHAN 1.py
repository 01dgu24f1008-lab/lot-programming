import streamlit as st
import pandas as pd
import geopandas as gpd
from shapely.geometry import Polygon
import math
import folium
from streamlit_folium import st_folium
from pyproj import Transformer
import io
import zipfile
import os
import tempfile


# --- KONFIGURASI HALAMAN ---
st.set_page_config(page_title="MyLot Surveyor Pro", layout="wide", page_icon="🗺️")

# --- SISTEM LOGIN ---
def login():
    st.markdown("""
        <style>
        .login-box {
            padding: 2rem;
            border-radius: 10px;
            background-color: #f0f2f6;
            box-shadow: 0 4px 6px rgba(0, 0, 0, 0.1);
            max-width: 400px;
            margin: auto;
        }
        </style>
    """, unsafe_allow_html=True)

    users_db = {
        "1": "SITI ZULAIKA",
        "2": "NUR FADILAH",
        "3": "NUR JAZZRENE"
    }

    col1, col2, col3 = st.columns([1, 2, 1])
    
    with col2:
        st.markdown("## 🔐 MyLot Surveyor")
        with st.container():
            username = st.text_input("ID Pengguna ")
            password = st.text_input("Kata Laluan", type="password")
            submit = st.button("Log Masuk", use_container_width=True)

            if submit:
                if username in users_db and password == "admin123":
                    st.session_state["logged_in"] = True
                    st.session_state["current_user"] = users_db[username]
                    st.success(f"Selamat Datang, {users_db[username]}!")
                    st.rerun()
                elif username not in users_db:
                    st.error("ID Pengguna tidak dijumpai.")
                else:
                    st.error("Kata laluan salah. Sila cuba lagi.")

def dd_to_dms(dd):
    dd = float(dd) % 360
    degrees = int(dd)
    minutes_full = (dd - degrees) * 60
    minutes = int(minutes_full)
    seconds = int((minutes_full - minutes) * 60)
    return f"{degrees}° {minutes:02d}' {seconds:02d}\""

# --- APLIKASI UTAMA ---
def main_app():
    user_name = st.session_state.get("current_user", "Pengguna")
    st.sidebar.markdown(f"👤 **Pengguna: {user_name}**")
    
    if st.sidebar.button("🚪 Log Keluar"):
        st.session_state["logged_in"] = False
        st.session_state["current_user"] = None
        st.rerun()

    st.title(" MYLOT SURVEYOR")

    # --- SIDEBAR (IKUT IMEJ RUJUKAN ANDA) ---
    st.sidebar.markdown("### ⚙️ Tetapan Peta")
    show_satelite = st.sidebar.toggle("🌍 Buka Layer Satelit (On/Off)", value=True)
    
    # Kotak Info Biru
    st.sidebar.info("Sistem perlukan Kod EPSG untuk tahu lokasi sebenar di atas muka bumi.")
    
    epsg_code = st.sidebar.text_input("Kod EPSG (Cth: 4390, 3386, 3168):", value="4390")
    
    # Slider Margin (Zum Keluar)
    st.sidebar.markdown("🔍 **Zum Keluar Peta (Margin dalam Meter)**")
    margin_val = st.sidebar.slider("", 0, 100, 5, label_visibility="collapsed")
    st.sidebar.write(f"<span style='color:red; font-weight:bold;'>{margin_val}</span>", unsafe_allow_html=True)

    st.sidebar.divider()
    
    st.sidebar.markdown("### 🏷️ Tetapan Label")
    show_stn = st.sidebar.checkbox("Papar Label Stesen (STN)", value=True)
    show_labels = st.sidebar.checkbox("Papar Bering & Jarak", value=True)
    show_area_label = st.sidebar.checkbox("Papar Label Luas", value=False)
    
    uploaded_file = st.file_uploader("Muat naik CSV (Format kolum: STN, E, N)", type=['csv'])

    if uploaded_file is not None:
        df = pd.read_csv(uploaded_file)
        df.columns = df.columns.str.strip() 
        
        if 'E' in df.columns and 'N' in df.columns and 'STN' in df.columns:
            df['E'] = pd.to_numeric(df['E'], errors='coerce')
            df['N'] = pd.to_numeric(df['N'], errors='coerce')
            df = df.dropna(subset=['E', 'N'])

            try:
                transformer = Transformer.from_crs(f"EPSG:{epsg_code}", "EPSG:4326", always_xy=True)
                df['lon'], df['lat'] = transformer.transform(df['E'].values, df['N'].values)
            except Exception as e:
                st.error(f"Ralat Kod EPSG: {e}")
                return

            # 1. Bina Poligon & Centroid
            coords_latlon = [[row['lat'], row['lon']] for _, row in df.iterrows()]
            poly_shape = Polygon(list(zip(df['lon'], df['lat'])))
            cx, cy = poly_shape.centroid.y, poly_shape.centroid.x
            
            # 2. Sediakan Peta
            tiles_url = 'https://mt1.google.com/vt/lyrs=y&x={x}&y={y}&z={z}' if show_satelite else 'openstreetmap'
            
            m = folium.Map(
                location=[cx, cy], 
                zoom_start=19, 
                max_zoom=22, 
                tiles=tiles_url, 
                attr='Google Satellite Hybrid'
            )

            # 3. Logik Margin (Zum Keluar)
            lat_margin = margin_val * 0.000009
            lon_margin = margin_val * 0.000009 / math.cos(math.radians(cx))
            
            sw = [df['lat'].min() - lat_margin, df['lon'].min() - lon_margin]
            ne = [df['lat'].max() + lat_margin, df['lon'].max() + lon_margin]
            m.fit_bounds([sw, ne])

            # 4. Lapisan Visual
            fg_poly = folium.FeatureGroup(name="Poligon Lot").add_to(m)
            fg_stn = folium.FeatureGroup(name="Label Stesen").add_to(m)
            fg_brg = folium.FeatureGroup(name="Bering & Jarak").add_to(m)

            folium.Polygon(
                locations=coords_latlon,
                color="#FFFF00", weight=4, fill=True, fill_color="#FFFF00", fill_opacity=0.2
            ).add_to(fg_poly)

            # 5. Label Luas (Jika ditanda)
            if show_area_label:
                folium.Marker(
                    location=[cx, cy],
                    icon=folium.DivIcon(html=f"""<div style="font-size: 11pt; color: #00FF00; text-shadow: 2px 2px #000; 
                        font-weight: bold; width: 150px; text-align: center; margin-left: -75px;">
                        LUAS: {poly_shape.area:.2f} m²</div>""")
                ).add_to(fg_poly)

            # 6. Labeling Stesen (DENGAN POPUP KOORDINAT)
            for i in range(len(df)):
                p1 = df.iloc[i]
                p2 = df.iloc[(i + 1) % len(df)] 
                
                if show_stn:
                    # Kandungan Popup seperti dalam imej rujukan
                    popup_html = f"""
                    <div style="font-family: Arial; min-width: 140px; font-size: 12px;">
                        <b style="font-size: 14px;">STESEN {int(p1['STN'])}</b><br>
                        E: {p1['E']:.3f}<br>
                        N: {p1['N']:.3f}
                    </div>
                    """
                    
                    folium.Marker(
                        location=[p1['lat'], p1['lon']],
                        popup=folium.Popup(popup_html, max_width=200),
                        icon=folium.DivIcon(html=f"""
                            <div style="font-family: Arial; color: white; background: red; 
                            border-radius: 50%; width: 24px; height: 24px; text-align: center; 
                            line-height: 24px; font-size: 9pt; font-weight: bold; border: 2px solid white;
                            cursor: pointer; box-shadow: 2px 2px 5px rgba(0,0,0,0.5);">
                            {int(p1['STN'])}</div>""")
                    ).add_to(fg_stn)

                if show_labels:
                    de, dn = p2['E'] - p1['E'], p2['N'] - p1['N']
                    dist = math.sqrt(de**2 + dn**2)
                    brg = math.degrees(math.atan2(de, dn)) % 360
                    mid_lat, mid_lon = (p1['lat'] + p2['lat']) / 2, (p1['lon'] + p2['lon']) / 2

                    folium.Marker(
                        location=[mid_lat, mid_lon],
                        icon=folium.DivIcon(html=f"""<div style="font-size: 9pt; color: #FFFF00; text-shadow: 2px 2px #000; 
                            font-weight: bold; width: 140px; text-align: center; margin-left: -75px;">
                            {dd_to_dms(brg)}<br>{dist:.3f}m</div>""")
                    ).add_to(fg_brg)

            # 7. Papar Peta
            st_folium(m, width=1200, height=600, returned_objects=[])
            
            # 8. Metrik Luas di Sidebar
            # --- TAMBAHAN: BUTTON EXPORT ---
            st.sidebar.divider()
            st.sidebar.markdown("### 📥 Eksport Data")
            
            # Persediaan GeoDataFrame
            gdf = gpd.GeoDataFrame(geometry=[poly_shape], crs="EPSG:4326")
            
            # 1. Butang Eksport GeoJSON
            st.sidebar.download_button(
                label="Export GeoJSON",
                data=gdf.to_json(),
                file_name="lot_data.geojson",
                mime="application/json"
            )
            
            # 2. Butang Eksport Shapefile (ZIP)
            if st.sidebar.button("Export Shapefile (ZIP)"):
                with tempfile.TemporaryDirectory() as tmp_dir:
                    shp_path = os.path.join(tmp_dir, "lot.shp")
                    gdf.to_file(shp_path, driver='ESRI Shapefile')
                    
                    zip_buffer = io.BytesIO()
                    with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zip_file:
                        for root, _, files in os.walk(tmp_dir):
                            for file in files:
                                zip_file.write(os.path.join(root, file), file)
                    
                    st.sidebar.download_button(
                        label="Download Shapefile ZIP",
                        data=zip_buffer.getvalue(),
                        file_name="lot_data.zip",
                        mime="application/zip"
                    )

# --- KAWALAN ALIRAN SESSION STATE ---
if "logged_in" not in st.session_state:
    st.session_state["logged_in"] = False

if not st.session_state["logged_in"]:
    login()
else:
    main_app()