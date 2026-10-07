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
    zoom_start=13,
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
for _, gym in df_gyms.iterrows():
    folium.Marker(
        location=[gym["lat"], gym["lon"]],
        tooltip=f"🏋️ {gym['name']} ({gym['category']})",
        icon=folium.Icon(color="darkblue", icon="dumbbell", prefix="fa")
    ).add_to(m)

# ==============================================================================
# 11. INTERFACE MODERNA (UI): NAVEGAÇÃO DE PERFIS & SLIDER DE OPACIDADE
# ==============================================================================
map_var = m.get_name()
colormap_var = colormap.get_name()

profile_labels_js = json.dumps({k: v["label"] for k, v in GYM_PROFILES.items()}, ensure_ascii=False)
profile_descs_js = json.dumps({k: v["description"] for k, v in GYM_PROFILES.items()}, ensure_ascii=False)

profile_buttons_html = "".join([
    f'<button type="button" class="profile-tab{" active" if k == default_profile else ""}" data-profile="{k}" title="{v["description"]}">'
    f'<span class="tab-icon">{v["icon"]}</span> {v["name"]}'
    f'</button>'
    for k, v in GYM_PROFILES.items()
])

ui_html = f"""
<div class="cria-top-container">
  <div class="map-city-header">Onde abrir uma academia em Campo Largo, PR</div>
  
  <div class="cria-profile-nav" id="cria-profile-nav">
    {profile_buttons_html}
  </div>

  <div class="map-opacity-control" id="map-opacity-control">
    <label for="opacity-range" class="opacity-label">
      <span>Opacidade:</span>
      <span id="opacity-val">60%</span>
    </label>
    <input type="range" id="opacity-range" min="0" max="100" value="60" step="5">
  </div>
</div>

<style>
.leaflet-control-attribution {{ display: none !important; }}

.cria-top-container {{
    position: fixed;
    top: 12px;
    left: 50%;
    transform: translateX(-50%);
    z-index: 1000;
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 7px;
    pointer-events: none;
}}

.map-city-header {{
    background: rgba(255, 255, 255, 0.94);
    backdrop-filter: blur(8px);
    -webkit-backdrop-filter: blur(8px);
    padding: 3px 14px;
    border-radius: 20px;
    box-shadow: 0 2px 8px rgba(0, 0, 0, 0.10);
    border: 1px solid rgba(0, 0, 0, 0.08);
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    font-size: 12.5px;
    font-weight: 700;
    color: #0f172a;
    letter-spacing: 0.3px;
    white-space: nowrap;
    user-select: none;
}}

.cria-profile-nav {{
    display: flex;
    align-items: center;
    gap: 4px;
    background: rgba(255, 255, 255, 0.94);
    backdrop-filter: blur(12px);
    -webkit-backdrop-filter: blur(12px);
    padding: 4px 6px;
    border-radius: 30px;
    box-shadow: 0 4px 18px rgba(0, 0, 0, 0.12);
    border: 1px solid rgba(0, 0, 0, 0.08);
    pointer-events: auto;
    user-select: none;
}}

.profile-tab {{
    display: flex;
    align-items: center;
    gap: 5px;
    background: transparent;
    border: none;
    border-radius: 20px;
    padding: 6px 12px;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    font-size: 12px;
    font-weight: 600;
    color: #475569;
    cursor: pointer;
    transition: all 0.18s ease;
    white-space: nowrap;
}}

.profile-tab:hover {{
    background: #f1f5f9;
    color: #0f172a;
}}

.profile-tab.active {{
    background: #0f172a;
    color: #ffffff;
    box-shadow: 0 2px 8px rgba(15, 23, 42, 0.25);
}}

.profile-tab .tab-icon {{
    font-size: 13px;
}}

.map-opacity-control {{
    display: flex;
    align-items: center;
    gap: 10px;
    background: rgba(255, 255, 255, 0.94);
    backdrop-filter: blur(12px);
    -webkit-backdrop-filter: blur(12px);
    padding: 4px 14px;
    border-radius: 20px;
    box-shadow: 0 4px 18px rgba(0, 0, 0, 0.12);
    border: 1px solid rgba(0, 0, 0, 0.08);
    pointer-events: auto;
    user-select: none;
}}

.opacity-label {{
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    font-size: 11.5px;
    font-weight: 600;
    color: #475569;
    display: flex;
    align-items: center;
    gap: 4px;
}}

.opacity-label span#opacity-val {{
    color: #0f172a;
    font-weight: 700;
}}

#opacity-range {{
    -webkit-appearance: none;
    appearance: none;
    width: 120px;
    height: 5px;
    border-radius: 5px;
    background: #e2e8f0;
    outline: none;
    cursor: pointer;
}}

#opacity-range::-webkit-slider-thumb {{
    -webkit-appearance: none;
    appearance: none;
    width: 13px;
    height: 13px;
    border-radius: 50%;
    background: #0f172a;
    cursor: pointer;
    box-shadow: 0 1px 4px rgba(0, 0, 0, 0.25);
    transition: transform 0.15s ease;
}}

#opacity-range::-webkit-slider-thumb:hover {{
    transform: scale(1.15);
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

/* Caixa e Fundo Branco do Colormap (Legenda) */
.legend.leaflet-control {{
    background: rgba(255, 255, 255, 0.94) !important;
    backdrop-filter: blur(12px);
    -webkit-backdrop-filter: blur(12px);
    padding: 10px 14px 15px 14px !important;
    border-radius: 14px !important;
    box-shadow: 0 4px 18px rgba(0, 0, 0, 0.12) !important;
    border: 1px solid rgba(0, 0, 0, 0.08) !important;
    margin-top: 14px !important;
    margin-right: 14px !important;
    max-width: 90vw !important;
    pointer-events: auto;
    transition: all 0.2s ease;
}}

.legend svg {{
    overflow: visible;
    display: block;
}}

.legend text {{
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif !important;
    user-select: none;
}}

.legend text.caption {{
    font-weight: 700 !important;
    font-size: 11px !important;
    fill: #1e293b !important;
    letter-spacing: 0.2px;
    transform: translateY(6px);
    -webkit-transform: translateY(6px);
}}

.legend .tick text {{
    font-size: 10px !important;
    font-weight: 500 !important;
    fill: #64748b !important;
}}

.legend .tick line {{
    display: none;
}}

.legend path.domain {{
    stroke: #000000 !important;
    stroke-width: 1px !important;
    stroke-linecap: butt !important;
    fill: none;
    shape-rendering: crispEdges;
}}

/* Responsividade Mobile */
@media (max-width: 768px) {{
    .cria-top-container {{
        top: 8px;
        width: 96vw;
    }}
    .cria-profile-nav {{
        max-width: 100%;
        overflow-x: auto;
        justify-content: flex-start;
        padding: 4px;
        scrollbar-width: none;
        -webkit-overflow-scrolling: touch;
    }}
    .cria-profile-nav::-webkit-scrollbar {{
        display: none;
    }}
    .profile-tab {{
        padding: 5px 10px;
        font-size: 11px;
    }}
    .map-opacity-control {{
        padding: 3px 12px;
    }}
    .leaflet-top.leaflet-right {{
        left: 0;
        right: 0;
        width: 100%;
        margin-top: 116px;
        display: flex;
        justify-content: center;
        pointer-events: none;
    }}
    .legend.leaflet-control {{
        float: none !important;
        margin: 0 !important;
        transform-origin: center top;
        transform: scale(0.9);
        pointer-events: auto;
    }}
}}

@media (max-width: 480px) {{
    .legend.leaflet-control {{
        transform: scale(0.82);
    }}
}}

@media (max-width: 380px) {{
    .legend.leaflet-control {{
        transform: scale(0.74);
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

        // Remove os pequenos pontos (outer ticks) nas extremidades 0 e 100 da barra
        var domainPath = document.querySelector('.legend path.domain');
        if (domainPath) {{
            var d = domainPath.getAttribute('d');
            if (d) {{
                var match = d.match(/H(\d+(?:\.\d+)?)/);
                var w = match ? match[1] : '290';
                domainPath.setAttribute('d', 'M0,0H' + w);
            }}
        }}

        var colormapFn = colormapObj.color;
        var currentProfile = '{default_profile}';
        var currentOpacity = 0.60;

        var profileLabels = {profile_labels_js};
        var profileDescriptions = {profile_descs_js};

        var h3Layer = L.featureGroup().addTo(mapInstance);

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
                    opacity: currentOpacity,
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
                        opacity: 1.0,
                        fillOpacity: Math.min(1.0, currentOpacity + 0.25)
                    }});
                }});

                poly.on('mouseout', function() {{
                    var s = window.H3_DATA.scores[currentProfile][this.cellIdx];
                    this.setStyle({{
                        fillColor: colormapFn(s),
                        color: "#333333",
                        weight: 1.2,
                        opacity: currentOpacity,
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
                    opacity: currentOpacity,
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
                        opacity: currentOpacity,
                        fillOpacity: currentOpacity
                    }});
                }});
            }});
        }}

        // Impede propagação de cliques para o mapa Leaflet
        var interactiveControls = document.querySelectorAll('.cria-profile-nav, .map-opacity-control, .legend');
        interactiveControls.forEach(function(el) {{
            L.DomEvent.disableClickPropagation(el);
            L.DomEvent.disableScrollPropagation(el);
        }});
    }});
}});
</script>
"""

m.get_root().html.add_child(folium.Element(ui_html))

# Salva arquivo HTML interativo
m.save(output_html)
print(f"\n[SUCESSO] Mapa de Site Selection para Academias gerado em: '{output_html}'")
