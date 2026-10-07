import os
import json
import osmnx as ox
import geopandas as gpd
import numpy as np
import h3
from scipy.spatial import cKDTree
from shapely.geometry import mapping
import folium
import branca.colormap as cm

# ==============================================================================
# 1. PARÂMETROS E CONFIGURAÇÃO INICIAL
# ==============================================================================
place_name = "Centro, Campo Largo, Paraná, Brazil"
BUFFER_METROS = 5000
H3_RESOLUTION = 10
cache_file = f"cache/amenities_buffer_{BUFFER_METROS}m.parquet"
output_html = "gym_site_selection.html"

print("=" * 70)
print("INTELIGÊNCIA GEOMARKETING: EXPANSÃO DE ACADEMIAS (SITE SELECTION)")
print("=" * 70)

# ==============================================================================
# 2. DEFINIÇÃO DA ÁREA DE ESTUDO E BASE GEOGRÁFICA
# ==============================================================================
print(f"Obtendo limites geográficos para: '{place_name}'...")
gdf_base = ox.geocode_to_gdf(place_name)
polygon_wgs84 = gdf_base.geometry.iloc[0]

gdf_proj = gdf_base.to_crs(epsg=32722)
polygon_buffer_proj = gdf_proj.geometry.iloc[0].buffer(BUFFER_METROS)
buffer_wgs84 = ox.projection.project_gdf(
    gpd.GeoDataFrame(geometry=[polygon_buffer_proj], crs=32722), 
    to_crs=4326
).geometry.iloc[0]

# ==============================================================================
# 3. BASE DE CONCORRENTES: ACADEMIAS EXISTENTES EM CAMPO LARGO
# ==============================================================================
print("Carregando base georreferenciada de academias existentes...")

EXISTING_GYMS_DATA = [
    {
        "name": "Smart Fit Campo Largo",
        "category": "Rede Low-Cost",
        "address": "Rua Xavier da Silva, 1305 - Centro",
        "lat": -25.4592242,
        "lon": -49.5238342,
        "icon": "building"
    },
    {
        "name": "Bluefit Campo Largo",
        "category": "Rede Low-Cost",
        "address": "Rua Xavier da Silva, 981 - Centro",
        "lat": -25.4575042,
        "lon": -49.5286197,
        "icon": "bolt"
    },
    {
        "name": "Ultra Academia",
        "category": "Academia de Grande Porte",
        "address": "Avenida Bom Jesus, 277 - Bom Jesus",
        "lat": -25.4531449,
        "lon": -49.5488807,
        "icon": "dumbbell"
    },
    {
        "name": "Academia VIP Sport",
        "category": "Academia Tradicional",
        "address": "Rua Romualdo Portugal, 1748 - Centro",
        "lat": -25.4533520,
        "lon": -49.5370501,
        "icon": "dumbbell"
    },
    {
        "name": "Sesc Campo Largo (Fitness & Lazer)",
        "category": "Centro Esportivo e Lazer",
        "address": "City Center Outlet - Rua João Bertoja, 1995",
        "lat": -25.4442739,
        "lon": -49.5699112,
        "icon": "medal"
    },
    {
        "name": "UP! Estúdio Personal",
        "category": "Studio & Personal Trainer",
        "address": "Rua Generoso Marques, 2600 - Centro",
        "lat": -25.4597856,
        "lon": -49.5346596,
        "icon": "user"
    },
    {
        "name": "Academia Ph.D Sports",
        "category": "Academia Completa",
        "address": "Rua Gonçalves Dias, 1147 - Centro",
        "lat": -25.4591437,
        "lon": -49.5309546,
        "icon": "dumbbell"
    },
    {
        "name": "MC Sports Natação & Fitness",
        "category": "Complexo Esportivo / Aquático",
        "address": "Rua Barão do Rio Branco - Centro",
        "lat": -25.4528122,
        "lon": -49.5142092,
        "icon": "water"
    },
    {
        "name": "Vila Olímpica Antônio Lacerda Braga",
        "category": "Complexo Poliesportivo Público",
        "address": "Rua Benedito Soares Pinto - Itaqui",
        "lat": -25.4634872,
        "lon": -49.5198207,
        "icon": "trophy"
    }
]

df_gyms = gpd.GeoDataFrame(
    EXISTING_GYMS_DATA,
    geometry=gpd.points_from_xy([g["lon"] for g in EXISTING_GYMS_DATA], [g["lat"] for g in EXISTING_GYMS_DATA]),
    crs=4326
)
df_gyms_proj = df_gyms.to_crs(epsg=32722)
gym_coords_proj = np.array([[geom.x, geom.y] for geom in df_gyms_proj.geometry])
gym_tree = cKDTree(gym_coords_proj)
gym_names = [g["name"] for g in EXISTING_GYMS_DATA]
print(f"  • Total de academias mapeadas: {len(df_gyms)}")

# ==============================================================================
# 4. CARREGAMENTO DOS POLOS GERADORES DE DEMANDA (CACHE / PBF)
# ==============================================================================
if os.path.exists(cache_file):
    print(f"Carregando amenidades do cache local: '{cache_file}'...")
    df_amenities = gpd.read_parquet(cache_file)
else:
    raise FileNotFoundError(
        f"Arquivo de amenidades '{cache_file}' não encontrado.\n"
        f"Execute primeiro 'python main.py' para extrair os dados do OpenStreetMap e criar o cache."
    )

categories = {
    "transport": df_amenities[
        (df_amenities["highway"].isin(["bus_stop", "platform"])) | 
        (df_amenities["amenity"] == "bus_station")
    ],
    "markets": df_amenities[
        df_amenities["shop"].isin(["supermarket", "convenience", "grocery", "beverages", "mall", "department_store"]) |
        (df_amenities["amenity"] == "marketplace")
    ],
    "restaurants_and_cafes": df_amenities[
        df_amenities["amenity"].isin(["cafe", "restaurant", "fast_food", "bar", "pub", "ice_cream"]) |
        (df_amenities["shop"] == "bakery")
    ],
    "parks": df_amenities[
        df_amenities["leisure"].isin(["park", "garden", "pitch", "playground", "track", "fitness_station", "sports_centre", "stadium"])
    ],
    "education": df_amenities[
        df_amenities["amenity"].isin(["school", "college", "kindergarten", "language_school", "university"])
    ],
    "health": df_amenities[
        df_amenities["amenity"].isin(["pharmacy", "hospital", "clinic", "doctors", "dentist"])
    ],
}

amenity_trees = {}
for cat_name, cat_gdf in categories.items():
    if not cat_gdf.empty:
        cat_proj = cat_gdf.to_crs(epsg=32722)
        coords = np.array([[geom.x, geom.y] for geom in cat_proj.geometry])
        amenity_trees[cat_name] = cKDTree(coords)
        print(f"  • Amenidade '{cat_name}': {len(coords)} pontos indexados.")
    else:
        print(f"  • Amenidade '{cat_name}': 0 pontos encontrados.")

# ==============================================================================
# 5. GERAÇÃO DA MALHA HEXAGONAL H3
# ==============================================================================
print(f"\nGerando malha hexagonal Uber H3 (Resolução {H3_RESOLUTION})...")
geojson_geom = mapping(buffer_wgs84)

if hasattr(h3, 'geo_to_cells'):
    hex_ids = list(h3.geo_to_cells(geojson_geom, H3_RESOLUTION))
else:
    hex_ids = list(h3.polyfill(geojson_geom, H3_RESOLUTION, geo_json_conformant=True))

print(f"Total de hexágonos H3 gerados: {len(hex_ids)}")

# Obter centroides
centroids_wgs84 = []
for h in hex_ids:
    if hasattr(h3, 'cell_to_latlng'):
        lat, lon = h3.cell_to_latlng(h)
    else:
        lat, lon = h3.h3_to_geo(h)
    centroids_wgs84.append((lon, lat))

gdf_centroids = gpd.GeoDataFrame(
    {"h3_id": hex_ids},
    geometry=gpd.points_from_xy([c[0] for c in centroids_wgs84], [c[1] for c in centroids_wgs84]),
    crs=4326
)
gdf_centroids_proj = gdf_centroids.to_crs(epsg=32722)
coords_proj = np.array([[geom.x, geom.y] for geom in gdf_centroids_proj.geometry])

# ==============================================================================
# 6. DISTÂNCIAS EUCLIDIANAS (AMENIDADES + CONCORRENTES)
# ==============================================================================
print("Calculando distâncias euclidianas e análise de concorrência...")
distances = {}
for cat_name in categories.keys():
    if cat_name in amenity_trees:
        dists, _ = amenity_trees[cat_name].query(coords_proj)
        distances[cat_name] = dists
    else:
        distances[cat_name] = np.full(len(hex_ids), 99999.0)

# Distância e nome da academia concorrente mais próxima
gym_dists, gym_indices = gym_tree.query(coords_proj)
distances["competitor"] = gym_dists
nearest_gym_col = [gym_names[idx] for idx in gym_indices]

# ==============================================================================
# 7. PERFIS DE MODELOS DE NEGÓCIO DE ACADEMIA
# ==============================================================================
GYM_PROFILES = {
    "white_space": {
        "name": "Oceano Azul",
        "description": "White Space: Alta demanda e vácuo de concorrência",
        "label": "Índice White Space / Oportunidade (0 a 100)",
        "icon": "🌊",
        "mode": "white_space",
        "weights": {
            "transport": {"weight": 3.0, "decay_m": 500},
            "markets": {"weight": 3.0, "decay_m": 500},
            "education": {"weight": 2.5, "decay_m": 700},
            "restaurants_and_cafes": {"weight": 2.0, "decay_m": 500},
            "health": {"weight": 1.5, "decay_m": 500},
            "parks": {"weight": 1.0, "decay_m": 600}
        }
    },
    "low_cost": {
        "name": "Rede Low-Cost",
        "description": "Smart Fit / Bluefit: Fluxo massivo e transporte",
        "label": "Índice Rede Low-Cost (0 a 100)",
        "icon": "⚡",
        "mode": "demand_pure",
        "weights": {
            "transport": {"weight": 4.0, "decay_m": 450},
            "markets": {"weight": 3.5, "decay_m": 450},
            "restaurants_and_cafes": {"weight": 2.5, "decay_m": 400},
            "education": {"weight": 2.0, "decay_m": 600},
            "health": {"weight": 1.0, "decay_m": 500},
            "parks": {"weight": 0.5, "decay_m": 600}
        }
    },
    "studio_boutique": {
        "name": "Studio & Boutique",
        "description": "Pilates, Cross, Personal: Parques e conveniência",
        "label": "Índice Studio & Boutique (0 a 100)",
        "icon": "🧘",
        "mode": "boutique",
        "weights": {
            "parks": {"weight": 3.5, "decay_m": 500},
            "restaurants_and_cafes": {"weight": 3.0, "decay_m": 450},
            "health": {"weight": 2.5, "decay_m": 500},
            "markets": {"weight": 2.0, "decay_m": 500},
            "transport": {"weight": 1.5, "decay_m": 600},
            "education": {"weight": 1.0, "decay_m": 700}
        }
    },
    "neighborhood": {
        "name": "Academia de Bairro",
        "description": "Proximidade residencial e atendimento a pé",
        "label": "Índice Academia de Bairro (0 a 100)",
        "icon": "🏘️",
        "mode": "neighborhood",
        "weights": {
            "markets": {"weight": 3.5, "decay_m": 600},
            "education": {"weight": 3.0, "decay_m": 700},
            "health": {"weight": 2.0, "decay_m": 600},
            "transport": {"weight": 1.5, "decay_m": 600},
            "parks": {"weight": 1.5, "decay_m": 600},
            "restaurants_and_cafes": {"weight": 1.0, "decay_m": 600}
        }
    },
    "competition": {
        "name": "Saturação",
        "description": "Mapeamento da pegada das academias existentes",
        "label": "Índice de Concorrência & Saturação (0 a 100)",
        "icon": "🥊",
        "mode": "saturation_only",
        "weights": {}
    }
}

scores_by_profile = {}

for p_key, p_cfg in GYM_PROFILES.items():
    mode = p_cfg.get("mode", "demand_pure")
    
    if mode == "saturation_only":
        # Saturação: quanto mais próximo da academia existente, maior o score (100 = colado ao concorrente)
        raw = np.exp(-distances["competitor"] / 600.0)
    elif mode == "white_space":
        # Demanda ponderada x Fator de Vácuo de Concorrência
        raw_dem = np.zeros(len(hex_ids))
        for cat_name, w_info in p_cfg["weights"].items():
            if cat_name in distances:
                raw_dem += w_info["weight"] * np.exp(-distances[cat_name] / w_info["decay_m"])
        
        # Fator White Space: se a academia mais próxima estiver a > 1.200m, bônus total
        # Se estiver colada (< 400m), penalidade severa por canibalização
        saturation_factor = np.exp(-distances["competitor"] / 700.0)
        white_space_multiplier = np.clip(1.0 - 0.75 * saturation_factor, 0.25, 1.0)
        raw = raw_dem * white_space_multiplier
    elif mode == "boutique":
        raw_dem = np.zeros(len(hex_ids))
        for cat_name, w_info in p_cfg["weights"].items():
            if cat_name in distances:
                raw_dem += w_info["weight"] * np.exp(-distances[cat_name] / w_info["decay_m"])
        # Studios preferem certa distância de grandes redes low-cost
        saturation_factor = np.exp(-distances["competitor"] / 600.0)
        raw = raw_dem * (1.0 - 0.40 * saturation_factor)
    elif mode == "neighborhood":
        raw_dem = np.zeros(len(hex_ids))
        for cat_name, w_info in p_cfg["weights"].items():
            if cat_name in distances:
                raw_dem += w_info["weight"] * np.exp(-distances[cat_name] / w_info["decay_m"])
        # Bairros precisam ter concorrência a mais de 800m
        saturation_factor = np.exp(-distances["competitor"] / 800.0)
        raw = raw_dem * (1.0 - 0.60 * saturation_factor)
    else: # low_cost
        raw = np.zeros(len(hex_ids))
        for cat_name, w_info in p_cfg["weights"].items():
            if cat_name in distances:
                raw += w_info["weight"] * np.exp(-distances[cat_name] / w_info["decay_m"])

    # Normalização 0 a 100
    p_min = raw.min()
    p_max = raw.max()
    if p_max - p_min > 0:
        scores_by_profile[p_key] = np.round(((raw - p_min) / (p_max - p_min)) * 100.0, 1)
    else:
        scores_by_profile[p_key] = np.zeros(len(hex_ids))

default_profile = "white_space"

# ==============================================================================
# 8. EMPACOTAMENTO COMPACTO H3 E DADOS DE SITE SELECTION
# ==============================================================================
print("Empacotando base de dados H3 compacta e inicializando mapa interativo...")

h3_payload = {
    "cells": hex_ids,
    "scores": {k: [round(float(v), 1) for v in scores] for k, scores in scores_by_profile.items()},
    "dists": {
        "competitor": [int(d) for d in distances["competitor"]],
        "transport": [int(d) for d in distances["transport"]],
        "markets": [int(d) for d in distances["markets"]],
        "parks": [int(d) for d in distances["parks"]],
        "education": [int(d) for d in distances["education"]],
        "restaurants_and_cafes": [int(d) for d in distances["restaurants_and_cafes"]],
        "health": [int(d) for d in distances["health"]],
    },
    "nearest_gym": [int(idx) for idx in gym_indices],
    "gym_names": gym_names,
}
json_data_str = json.dumps(h3_payload, separators=(',', ':'), ensure_ascii=False)

# ==============================================================================
# 9. MAPA INTERATIVO FOLIUM
# ==============================================================================
print("Configurando mapa interativo Folium...")
center_lat, center_lon = polygon_wgs84.centroid.y, polygon_wgs84.centroid.x

m = folium.Map(
    location=[center_lat, center_lon],
    zoom_start=14,
    tiles=None,
    zoom_control="bottomleft",
    prefer_canvas=True
)

m.get_root().header.add_child(folium.Element("<title>Expansão de Academias</title>"))

# Biblioteca cliente Uber H3 para reconstrução vetorial no frontend
m.get_root().header.add_child(folium.JavascriptLink("https://unpkg.com/h3-js@4.1.0/dist/h3-js.umd.js"))

# Embute diretamente os dados compactos no HTML (arquivo único autocontido)
m.get_root().header.add_child(folium.Element(f"<script>window.H3_DATA = {json_data_str};</script>"))

cartodb_key = "cb1_28w3_1_91e338b49cc6497d9db8b8f6"
tiles_url = f"https://{{s}}.basemaps.cartocdn.com/light_all/{{z}}/{{x}}/{{y}}{{r}}.png?key={cartodb_key}"
folium.TileLayer(
    tiles=tiles_url,
    attr=" ",
    control=False
).add_to(m)

# Paleta de Cores: Azul (Frio/Baixo) -> Amarelo -> Vermelho (Quente/Oportunidade)
colormap = cm.LinearColormap(
    colors=['#2b83ba', '#abdda4', '#ffffbf', '#fdae61', '#d7191c'],
    vmin=0.0,
    vmax=100.0001
)
colormap.caption = GYM_PROFILES[default_profile]["label"]
colormap.width = 340
colormap.add_to(m)

# ==============================================================================
# 10. CAMADA DE MARCADORES: ACADEMIAS EXISTENTES
# ==============================================================================
print("Adicionando marcadores das academias concorrentes...")
gyms_group = folium.FeatureGroup(name="🏋️ Academias Existentes (Concorrentes)", show=True)

for _, gym in df_gyms.iterrows():
    popup_html = f"""
    <div style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; width: 230px; padding: 4px;">
        <div style="display: flex; align-items: center; gap: 8px; margin-bottom: 6px;">
            <span style="font-size: 20px;">🏋️</span>
            <strong style="font-size: 14px; color: #111;">{gym['name']}</strong>
        </div>
        <div style="background: #eef2f6; color: #1e3a8a; font-size: 11px; font-weight: 600; padding: 3px 8px; border-radius: 4px; display: inline-block; margin-bottom: 8px;">
            {gym['category']}
        </div>
        <div style="font-size: 12px; color: #555; line-height: 1.4;">
            📍 <b>Endereço:</b><br>{gym['address']}
        </div>
    </div>
    """
    
    icon_color = "red" if "Low-Cost" in gym["category"] else "darkblue"
    
    folium.Marker(
        location=[gym["lat"], gym["lon"]],
        popup=folium.Popup(popup_html, max_width=280),
        tooltip=f"🏋️ {gym['name']} ({gym['category']})",
        icon=folium.Icon(color=icon_color, icon="dumbbell", prefix="fa")
    ).add_to(gyms_group)

gyms_group.add_to(m)

# Controle de Camadas Nativo do Folium
layer_control = folium.LayerControl(position="topleft", collapsed=False)
layer_control.add_to(m)
layer_control_var = layer_control.get_name()

# ==============================================================================
# 11. INTERFACE MODERNA (UI): NAVEGAÇÃO DE PERFIS & SLIDER DE OPACIDADE
# ==============================================================================
map_var = m.get_name()
colormap_var = colormap.get_name()

profile_labels_js = json.dumps({k: v["label"] for k, v in GYM_PROFILES.items()}, ensure_ascii=False)
profile_descs_js = json.dumps({k: v["description"] for k, v in GYM_PROFILES.items()}, ensure_ascii=False)

tabs_html = ""
for k, v in GYM_PROFILES.items():
    active_cls = " active" if k == default_profile else ""
    tabs_html += f"""
    <button class="profile-tab{active_cls}" data-profile="{k}">
        <span class="tab-icon">{v['icon']}</span>
        <span class="tab-name">{v['name']}</span>
    </button>
    """

ui_html = f"""
<div id="cria-gym-nav">
    <div class="nav-brand">
        <div class="brand-title">
            <span class="brand-logo">🏋️ CRIA Fit</span>
            <span class="brand-badge">Site Selection</span>
        </div>
        <div class="brand-city">Campo Largo / PR</div>
        <div class="brand-sub">Inteligência de Expansão & Geomarketing de Academias</div>
    </div>
    
    <div class="profile-tabs-container">
        <div class="tabs-scroll">
            {tabs_html}
        </div>
    </div>

    <!-- Controle de Opacidade dos Hexágonos -->
    <div class="opacity-container">
        <label for="opacity-range" class="opacity-label">
            <span>Opacidade H3:</span>
            <span id="opacity-val">60%</span>
        </label>
        <input type="range" id="opacity-range" min="10" max="100" value="60" step="5">
    </div>
</div>

<style>
.leaflet-control-attribution {{ display: none !important; }}

#cria-gym-nav {{
    position: fixed;
    top: 12px;
    left: 50%;
    transform: translateX(-50%);
    z-index: 1000;
    display: flex;
    flex-direction: column;
    align-items: center;
    background: rgba(15, 23, 42, 0.90);
    backdrop-filter: blur(12px);
    -webkit-backdrop-filter: blur(12px);
    padding: 8px 16px 10px 16px;
    border-radius: 18px;
    box-shadow: 0 10px 30px rgba(0, 0, 0, 0.35), 0 0 0 1px rgba(255, 255, 255, 0.12);
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    color: #ffffff;
    max-width: 95vw;
    pointer-events: auto;
}}

.nav-brand {{
    text-align: center;
    margin-bottom: 6px;
}}

.brand-title {{
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 8px;
}}

.brand-logo {{
    font-size: 15px;
    font-weight: 800;
    letter-spacing: 0.5px;
    background: linear-gradient(135deg, #f59e0b, #ef4444);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
}}

.brand-badge {{
    background: rgba(239, 68, 68, 0.25);
    color: #fca5a5;
    font-size: 10px;
    font-weight: 700;
    text-transform: uppercase;
    padding: 2px 7px;
    border-radius: 6px;
    border: 1px solid rgba(239, 68, 68, 0.4);
}}

.brand-city {{
    font-size: 12px;
    font-weight: 600;
    color: #cbd5e1;
    margin-top: 1px;
}}

.brand-sub {{
    font-size: 11px;
    color: #94a3b8;
    margin-top: 1px;
}}

.profile-tabs-container {{
    width: 100%;
    overflow-x: auto;
    scrollbar-width: none;
    -ms-overflow-style: none;
    padding: 2px 0 6px 0;
}}

.profile-tabs-container::-webkit-scrollbar {{
    display: none;
}}

.tabs-scroll {{
    display: flex;
    gap: 6px;
    justify-content: center;
    min-width: max-content;
}}

.profile-tab {{
    display: flex;
    align-items: center;
    gap: 6px;
    background: rgba(255, 255, 255, 0.08);
    color: #cbd5e1;
    border: 1px solid rgba(255, 255, 255, 0.10);
    padding: 6px 12px;
    border-radius: 12px;
    font-size: 12px;
    font-weight: 600;
    cursor: pointer;
    transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1);
    white-space: nowrap;
}}

.profile-tab:hover {{
    background: rgba(255, 255, 255, 0.16);
    color: #ffffff;
    transform: translateY(-1px);
}}

.profile-tab.active {{
    background: linear-gradient(135deg, #ef4444, #b91c1c);
    color: #ffffff;
    border-color: rgba(255, 255, 255, 0.35);
    box-shadow: 0 4px 14px rgba(239, 68, 68, 0.45);
}}

.opacity-container {{
    display: flex;
    align-items: center;
    gap: 10px;
    margin-top: 4px;
    padding-top: 4px;
    border-top: 1px solid rgba(255, 255, 255, 0.08);
    width: 100%;
    justify-content: center;
}}

.opacity-label {{
    font-size: 11px;
    color: #94a3b8;
    display: flex;
    gap: 4px;
}}

.opacity-label span#opacity-val {{
    color: #f87171;
    font-weight: 700;
}}

#opacity-range {{
    -webkit-appearance: none;
    appearance: none;
    width: 130px;
    height: 5px;
    border-radius: 5px;
    background: rgba(255, 255, 255, 0.2);
    outline: none;
    cursor: pointer;
}}

#opacity-range::-webkit-slider-thumb {{
    -webkit-appearance: none;
    appearance: none;
    width: 13px;
    height: 13px;
    border-radius: 50%;
    background: #ef4444;
    cursor: pointer;
    box-shadow: 0 0 5px rgba(0,0,0,0.5);
}}

/* Tooltip Customizado */
.foliumtooltip table {{
    margin: auto;
    border-collapse: collapse;
}}
.foliumtooltip tr {{
    text-align: left;
}}
.foliumtooltip th {{
    padding: 2px 10px 2px 2px;
    font-size: 11px;
    font-weight: 600;
    color: #475569;
    white-space: nowrap;
}}
.foliumtooltip td {{
    padding: 2px 2px 2px 6px;
    font-size: 11px;
    color: #0f172a;
    text-align: right;
    white-space: nowrap;
}}

/* Ajuste da Legenda no Top-Right */
.legend.leaflet-control {{
    padding: 6px 10px !important;
    background: rgba(255, 255, 255, 0.94) !important;
    backdrop-filter: blur(8px) !important;
    border-radius: 12px !important;
    box-shadow: 0 6px 20px rgba(0,0,0,0.18) !important;
    border: 1px solid rgba(0, 0, 0, 0.08) !important;
    max-width: 90vw !important;
}}

.legend text.caption {{
    font-size: 11px !important;
    font-weight: 700 !important;
    fill: #1e293b !important;
}}

/* Responsividade Mobile */
@media (max-width: 768px) {{
    #cria-gym-nav {{
        width: 96%;
        top: 8px;
        padding: 6px 10px 8px 10px;
    }}
    .tabs-scroll {{
        justify-content: flex-start;
    }}
    .profile-tab {{
        padding: 5px 9px;
        font-size: 11px;
    }}
    .leaflet-top.leaflet-right {{
        margin-top: 88px;
    }}
}}
</style>

<script>
window.addEventListener('load', function() {{
    function waitForDependencies(callback) {{
        if (typeof h3 !== 'undefined' && window['{map_var}'] && window['{colormap_var}']) {{
            callback();
        }} else {{
            setTimeout(function() {{ waitForDependencies(callback); }}, 40);
        }}
    }}

    waitForDependencies(function() {{
        var mapInstance = window['{map_var}'];
        var colormapObj = window['{colormap_var}'];
        if (!mapInstance || !colormapObj) return;

        var colormapFn = colormapObj.color;
        var currentProfile = '{default_profile}';
        var currentOpacity = 0.60;

        var profileLabels = {profile_labels_js};
        var profileDescriptions = {profile_descs_js};

        var h3Layer = L.featureGroup().addTo(mapInstance);

        // Conecta ao LayerControl nativo do Folium se presente
        var layerControlObj = window['{layer_control_var}'];
        if (layerControlObj && typeof layerControlObj.addOverlay === 'function') {{
            layerControlObj.addOverlay(h3Layer, "Malha H3 - Potencial de Mercado");
        }}

        function buildTooltipHtml(cellIdx) {{
            if (!window.H3_DATA) return '';
            var cellId = window.H3_DATA.cells[cellIdx];
            var profileDesc = profileDescriptions[currentProfile];
            var score = window.H3_DATA.scores[currentProfile][cellIdx];
            var distConc = window.H3_DATA.dists.competitor[cellIdx];
            var scoreWs = window.H3_DATA.scores['white_space'][cellIdx];

            var statusMercado = "⚪ Baixa Densidade / Periférico";
            if (distConc < 450) {{
                statusMercado = "🔴 Saturado (Concorrência Imediata)";
            }} else if (distConc < 1000) {{
                statusMercado = "🟡 Disputado (Concorrência Próxima)";
            }} else if (scoreWs >= 40) {{
                statusMercado = "🟢 Alta Oportunidade (White Space)";
            }}

            var gymName = window.H3_DATA.gym_names[window.H3_DATA.nearest_gym[cellIdx]];

            var formatDist = function(d) {{
                return (d == null || d < 0 || d === 99999) ? 'N/A' : (d + ' m');
            }};

            var table = '<table>' +
                '<tr><th>Perfil Analisado:</th><td>' + profileDesc + '</td></tr>' +
                '<tr><th>Score Potencial (0-100):</th><td><b>' + (typeof score === 'number' ? score.toFixed(1) : score) + '</b></td></tr>' +
                '<tr><th>Diagnóstico de Mercado:</th><td>' + statusMercado + '</td></tr>' +
                '<tr><th>Academia Mais Próxima:</th><td><b>' + gymName + '</b></td></tr>' +
                '<tr><th>Dist. Concorrente:</th><td>' + formatDist(distConc) + '</td></tr>' +
                '<tr><th>Dist. Transporte Público:</th><td>' + formatDist(window.H3_DATA.dists.transport[cellIdx]) + '</td></tr>' +
                '<tr><th>Dist. Mercados / Varejo:</th><td>' + formatDist(window.H3_DATA.dists.markets[cellIdx]) + '</td></tr>' +
                '<tr><th>Dist. Parques / Áreas Verdes:</th><td>' + formatDist(window.H3_DATA.dists.parks[cellIdx]) + '</td></tr>' +
                '<tr><th>Dist. Escolas / Faculdades:</th><td>' + formatDist(window.H3_DATA.dists.education[cellIdx]) + '</td></tr>' +
                '<tr><th>Dist. Restaurantes / Cafés:</th><td>' + formatDist(window.H3_DATA.dists.restaurants_and_cafes[cellIdx]) + '</td></tr>' +
                '<tr><th>Dist. Saúde / Clínicas:</th><td>' + formatDist(window.H3_DATA.dists.health[cellIdx]) + '</td></tr>' +
                '</table>';
            return table;
        }}

        function renderH3Hexagons(data) {{
            var cells = data.cells;
            var scores = data.scores[currentProfile];

            for (var i = 0; i < cells.length; i++) {{
                var cellId = cells[i];
                var boundary = h3.cellToBoundary(cellId);
                var score = scores[i];

                var poly = L.polygon(boundary, {{
                    fillColor: colormapFn(score),
                    color: "#333333",
                    weight: 1.2,
                    fillOpacity: currentOpacity
                }});

                poly.cellIdx = i;

                poly.bindTooltip(function(layer) {{
                    return buildTooltipHtml(layer.cellIdx);
                }}, {{
                    sticky: true,
                    className: "foliumtooltip"
                }});

                poly.on('mouseover', function() {{
                    var s = window.H3_DATA.scores[currentProfile][this.cellIdx];
                    this.setStyle({{
                        fillColor: colormapFn(s),
                        color: "#ffffff",
                        weight: 3,
                        fillOpacity: Math.min(1.0, currentOpacity + 0.25)
                    }});
                }});

                poly.on('mouseout', function() {{
                    var s = window.H3_DATA.scores[currentProfile][this.cellIdx];
                    this.setStyle({{
                        fillColor: colormapFn(s),
                        color: "#333333",
                        weight: 1.2,
                        fillOpacity: currentOpacity
                    }});
                }});

                h3Layer.addLayer(poly);
            }}
        }}

        function updateProfile(profileKey) {{
            if (!profileLabels[profileKey] || !window.H3_DATA) return;
            currentProfile = profileKey;

            // Atualiza abas
            var tabs = document.querySelectorAll('.profile-tab');
            tabs.forEach(function(tab) {{
                if (tab.getAttribute('data-profile') === profileKey) {{
                    tab.classList.add('active');
                }} else {{
                    tab.classList.remove('active');
                }}
            }});

            // Atualiza legenda
            var legendText = d3.select('.legend text.caption');
            if (!legendText.empty()) {{
                legendText.text(profileLabels[profileKey]);
            }}

            // Atualiza as cores de todas as células H3 na tela instantaneamente
            var newScores = window.H3_DATA.scores[currentProfile];
            h3Layer.eachLayer(function(poly) {{
                var s = newScores[poly.cellIdx];
                poly.setStyle({{
                    fillColor: colormapFn(s),
                    fillOpacity: currentOpacity
                }});
            }});

            if (history.replaceState) {{
                history.replaceState(null, null, '#' + profileKey);
            }}
        }}

        // Inicialização com dados H3
        if (window.H3_DATA) {{
            renderH3Hexagons(window.H3_DATA);
            var initialHash = window.location.hash.replace('#', '');
            if (initialHash && profileLabels[initialHash]) {{
                updateProfile(initialHash);
            }} else {{
                updateProfile(currentProfile);
            }}
        }}

        // Cliques nas abas
        var tabs = document.querySelectorAll('.profile-tab');
        tabs.forEach(function(tab) {{
            tab.addEventListener('click', function(e) {{
                e.stopPropagation();
                var p = this.getAttribute('data-profile');
                updateProfile(p);
            }});
        }});

        // Controle de Opacidade Slider
        var opRange = document.getElementById('opacity-range');
        var opVal = document.getElementById('opacity-val');
        if (opRange && opVal) {{
            opRange.addEventListener('input', function() {{
                currentOpacity = parseFloat(this.value) / 100.0;
                opVal.textContent = this.value + '%';
                
                h3Layer.eachLayer(function(poly) {{
                    poly.setStyle({{
                        fillOpacity: currentOpacity
                    }});
                }});
            }});
        }}

        // Desativa propagação de cliques para o Leaflet
        var nav = document.getElementById('cria-gym-nav');
        if (nav) {{
            L.DomEvent.disableClickPropagation(nav);
            L.DomEvent.disableScrollPropagation(nav);
        }}
    }});
}});
</script>
"""

m.get_root().html.add_child(folium.Element(ui_html))

# Salva arquivo HTML interativo
m.save(output_html)
print(f"\n[SUCESSO] Mapa de Site Selection para Academias gerado em: '{output_html}'")
