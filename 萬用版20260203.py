import streamlit as st
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
import seaborn as sns
import folium
import geopandas as gpd
from streamlit_folium import st_folium
import json
import os
import io

# 1. 網頁基本設定
st.set_page_config(page_title="台南市房地產數據分析系統", layout="wide")

# --- 2. 雲端中文字體處理 (讀取您上傳的 NotoSansTC-Regular.ttf) ---
font_path = 'NotoSansTC-Regular.ttf'

if os.path.exists(font_path):
    # 註冊字體到系統
    fm.fontManager.addfont(font_path)
    # 建立字體屬性物件供繪圖使用
    font_prop = fm.FontProperties(fname=font_path)
    # 設定 Matplotlib 全域字體
    plt.rcParams['font.sans-serif'] = [font_prop.get_name()]
else:
    st.error(f"❌ 找不到字體檔 {font_path}，請確保該檔案已位於 GitHub 根目錄。")
    font_prop = None

plt.rcParams['axes.unicode_minus'] = False 

class WebAnalyzer:
    def __init__(self):
        # 指定 information 資料夾下的 GeoJSON 檔案
        self.geojson_path = os.path.join('information', 'Tainan_County.geojson')

    def _find_column_index(self, df, keywords):
        for i, col_name in enumerate(df.columns):
            if any(key in str(col_name) for key in keywords):
                return i
        return None

def get_image_bytes(fig):
    """將圖表轉換為高品質圖片數據流"""
    buf = io.BytesIO()
    fig.savefig(buf, format='png', bbox_inches='tight', dpi=300)
    return buf.getvalue()

# --- 介面開始 ---
st.title("🏡 台南市房地產買賣大數據分析")
st.markdown("請上傳 Excel 檔案，系統將自動分析數據並產出視覺化圖表。")

with st.sidebar:
    st.header("⚙️ 檔案上傳")
    uploaded_file = st.file_uploader("選擇內政部 Excel 檔案 (xls, xlsx)", type=['xls', 'xlsx'])

if uploaded_file:
    analyzer = WebAnalyzer()
    
    try:
        # 跳過第二行英文標題
        df = pd.read_excel(uploaded_file, sheet_name=0, skiprows=[1])
    except Exception as e:
        st.error(f"讀取檔案失敗: {e}")
        st.stop()
    
    # 自動偵測關鍵欄位
    area_idx = analyzer._find_column_index(df, ['鄉鎮', '區', '行政區'])
    price_idx = analyzer._find_column_index(df, ['總價', '金額', '價格', '成交價'])

    if area_idx is not None:
        col1, col2 = st.columns([1, 1])
        
        analysis_data = df.iloc[:, area_idx].dropna().astype(str).str.strip()
        total_count = len(analysis_data)
        top_items = analysis_data.value_counts().head(10)

        # --- 左側：排行與佔比 ---
        with col1:
            # A. 長條圖
            title_bar = st.text_input("長條圖標題：", value="📊 區域交易排行前十名")
            fig_bar, ax_bar = plt.subplots(figsize=(10, 6))
            sns.barplot(x=top_items.values, y=top_items.index, hue=top_items.index, palette='viridis', ax=ax_bar, legend=False)
            
            for i, v in enumerate(top_items.values):
                pct = (v / total_count * 100).round(1)
                ax_bar.text(v + 0.1, i, f' {int(v)} 筆 ({pct}%)', va='center', fontweight='bold', 
                            fontproperties=font_prop if font_prop else None)
            
            ax_bar.set_title(title_bar, fontsize=16, pad=20, fontproperties=font_prop if font_prop else None)
            for label in ax_bar.get_yticklabels():
                label.set_fontproperties(font_prop)
                
            st.pyplot(fig_bar)
            st.download_button(label="💾 下載此長條圖 (PNG)", data=get_image_bytes(fig_bar), file_name=f"{title_bar}.png")

            st.divider()

            # B. 區域圓餅圖
            title_pie_area = st.text_input("區域佔比圖標題：", value="📍 行政區成交市場份額")
            fig_pie, ax_pie = plt.subplots(figsize=(10, 8))
            pie_data_raw = analysis_data.value_counts()
            pie_final = pd.concat([pie_data_raw.head(5), pd.Series({'其他': pie_data_raw.iloc[5:].sum()})])
            
            wedges, texts, autotexts = ax_pie.pie(
                pie_final.values, labels=pie_final.index, autopct='%1.1f%%',
                startangle=140, pctdistance=0.75, colors=sns.color_palette('Set3'),
                wedgeprops={'width': 0.5, 'edgecolor': 'white', 'linewidth': 2}
            )
            for t in texts:
                t.set_fontproperties(font_prop)
            plt.setp(autotexts, size=10, weight="bold", color="#333333")
            
            ax_pie.set_title(title_pie_area, fontsize=16, pad=20, fontproperties=font_prop if font_prop else None)
            ax_pie.text(0, 0, f'總成交\n{total_count}筆', ha='center', va='center', fontsize=14, fontweight='bold', 
                        fontproperties=font_prop if font_prop else None)
            st.pyplot(fig_pie)
            st.download_button(label="💾 下載此佔比圖 (PNG)", data=get_image_bytes(fig_pie), file_name=f"{title_pie_area}.png")

        # --- 右側：價格區間分析 ---
        with col2:
            title_price = st.text_input("價格分析圖標題：", value="💰 總價區間分佈比例")
            if price_idx is not None:
                price_series = df.iloc[:, price_idx].astype(str).str.replace(',', '').str.strip()
                price_data = pd.to_numeric(price_series, errors='coerce').dropna()
                
                bins = [0, 5000000, 10000000, 15000000, 20000000, float('inf')]
                labels = ['0-500萬', '500-1000萬', '1000-1500萬', '1500-2000萬', '2000萬以上']
                price_groups = pd.cut(price_data, bins=bins, labels=labels, right=False)
                group_counts = price_groups.value_counts().reindex(labels).fillna(0)
                
                fig_price, ax_price = plt.subplots(figsize=(10, 8.5))
                w, t, at = ax_price.pie(
                    group_counts.values, labels=group_counts.index, autopct='%1.1f%%',
                    startangle=140, pctdistance=0.75, colors=sns.color_palette('pastel'),
                    wedgeprops={'width': 0.5, 'edgecolor': 'white', 'linewidth': 2}
                )
                for text_label in t:
                    text_label.set_fontproperties(font_prop)
                plt.setp(at, size=11, weight="bold", color="#333333")
                
                ax_price.set_title(title_price, fontsize=16, pad=20, fontproperties=font_prop if font_prop else None)
                ax_price.text(0, 0, f'價格樣本\n{len(price_data)} 筆', ha='center', va='center', fontsize=12, fontweight='bold', 
                             fontproperties=font_prop if font_prop else None)
                st.pyplot(fig_price)
                st.download_button(label="💾 下載此價格圖 (PNG)", data=get_image_bytes(fig_price), file_name=f"{title_price}.png")
            else:
                st.warning("⚠️ 找不到成交價相關欄位。")

        # --- 下方：互動式地圖 (NLSC 底圖) ---
        st.divider()
        st.subheader("🗺️ 台南市行政區成交地理分佈")
        
        if os.path.exists(analyzer.geojson_path):
            @st.cache_data
            def get_map_data(path):
                gdf_inner = gpd.read_file(path)
                gdf_inner['TOWN'] = gdf_inner['TOWN'].str.replace('台南市|臺南市', '', regex=True).str.strip()
                return gdf_inner

            gdf = get_map_data(analyzer.geojson_path)
            df_map = df.copy()
            df_map.iloc[:, area_idx] = df_map.iloc[:, area_idx].astype(str).str.replace('台南市|臺南市', '', regex=True).str.strip()
            map_stats = df_map.iloc[:, area_idx].value_counts().reset_index()
            map_stats.columns = ['區名', '筆數']
            map_stats['比例'] = (map_stats['筆數'] / total_count * 100).round(1)

            m = folium.Map(location=[23.15, 120.35], zoom_start=11, tiles=None, prefer_canvas=True)
            folium.TileLayer(
                tiles='https://wmts.nlsc.gov.tw/wmts/EMAP/default/GoogleMapsCompatible/{z}/{y}/{x}',
                attr='&copy; 國土測繪圖資服務雲', name='國土測繪電子地圖'
            ).add_to(m)

            folium.Choropleth(
                geo_data=gdf, data=map_stats, columns=['區名', '筆數'],
                key_on='feature.properties.TOWN', fill_color='YlOrRd',
                fill_opacity=0.4, line_opacity=0.2
            ).add_to(m)

            stats_dict = map_stats.set_index('區名').to_dict('index')
            for _, row in gdf.iterrows():
                town = row['TOWN']
                if town in stats_dict:
                    centroid = row.geometry.centroid
                    s = stats_dict[town]
                    label_html = f"""
                    <div style="font-family: 'Microsoft JhengHei', 'Noto Sans TC'; text-align: center; pointer-events: none; 
                        width: 120px; color: black; text-shadow: 1px 1px 2px white, -1px -1px 2px white;">
                        <div style="font-size: 1.1vw; font-weight: 900;">{town}</div>
                        <div style="font-size: 0.9vw; font-weight: bold;">{int(s['筆數'])}筆 ({s['比例']}%)</div>
                    </div>
                    """
                    folium.Marker(location=[centroid.y, centroid.x],
                        icon=folium.DivIcon(icon_size=(120, 40), icon_anchor=(60, 20), html=label_html)
                    ).add_to(m)

            st_folium(m, width="100%", height=650, key="tainan_map_final", returned_objects=[])
        else:
            st.error(f"❌ 找不到 GeoJSON 檔案：{analyzer.geojson_path}")

    st.success("✅ 數據分析完成！")
else:
    st.info("👋 歡迎！請上傳 Excel 檔案開始分析。")