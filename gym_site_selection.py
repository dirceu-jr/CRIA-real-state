import os
import re
import pandas as pd
import pyogrio
import osmnx as ox
import geopandas as gpd
import numpy as np
import h3
from scipy.spatial import cKDTree
from shapely.geometry import Polygon, mapping
import folium
from folium.plugins import FloatImage
import branca.colormap as cm

# ==============================================================================
# 1. PARÂMETROS E CONFIGURAÇÃO INICIAL
# ==============================================================================
place_name = "Centro, Campo Largo, Paraná, Brazil"
BUFFER_METROS = 4500
H3_RESOLUTION = 10
PBF_FILE = "sul-260928.osm.pbf"
cache_file = "cache/amenities_buffer_4500m.parquet"
output_html = "academia_map.html"

print("=" * 70)
print("CRIA - INTELIGÊNCIA GEOMARKETING: EXPANSÃO DE ACADEMIAS (SITE SELECTION)")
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
    raise FileNotFoundError(f"Arquivo de amenidades '{cache_file}' não encontrado.")

categories = {
    "transporte": df_amenities[
        (df_amenities["highway"] == "bus_stop") | 
        (df_amenities["amenity"] == "bus_station")
    ],
    "mercados": df_amenities[
        (df_amenities["shop"].isin(["supermarket", "convenience", "bakery", "mall"]))
    ],
    "restaurantes_cafes": df_amenities[
        (df_amenities["amenity"].isin(["restaurant", "cafe"]))
    ],
    "parques": df_amenities[
        (df_amenities["leisure"] == "park")
    ],
    "educacao": df_amenities[
        (df_amenities["amenity"].isin(["school", "university"]))
    ],
    "saude": df_amenities[
        (df_amenities["amenity"].isin(["hospital", "clinic", "pharmacy"]))
    ],
}

amenity_trees = {}
for cat_name, cat_gdf in categories.items():
    if not cat_gdf.empty:
        cat_proj = cat_gdf.to_crs(epsg=32722)
        coords = np.array([[geom.x, geom.y] for geom in cat_proj.geometry])
        amenity_trees[cat_name] = cKDTree(coords)
        print(f"  • Amenidade '{cat_name}': {len(coords)} pontos indexados.")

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
for cat_name, tree in amenity_trees.items():
    dists, _ = tree.query(coords_proj)
    distances[cat_name] = dists

# Distância e nome da academia concorrente mais próxima
gym_dists, gym_indices = gym_tree.query(coords_proj)
distances["concorrente"] = gym_dists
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
            "transporte": {"weight": 3.0, "decay_m": 500},
            "mercados": {"weight": 3.0, "decay_m": 500},
            "educacao": {"weight": 2.5, "decay_m": 700},
            "restaurantes_cafes": {"weight": 2.0, "decay_m": 500},
            "saude": {"weight": 1.5, "decay_m": 500},
            "parques": {"weight": 1.0, "decay_m": 600}
        }
    },
    "low_cost": {
        "name": "Rede Low-Cost",
        "description": "Smart Fit / Bluefit: Fluxo massivo e transporte",
        "label": "Índice Rede Low-Cost (0 a 100)",
        "icon": "⚡",
        "mode": "demand_pure",
        "weights": {
            "transporte": {"weight": 4.0, "decay_m": 450},
            "mercados": {"weight": 3.5, "decay_m": 450},
            "restaurantes_cafes": {"weight": 2.5, "decay_m": 400},
            "educacao": {"weight": 2.0, "decay_m": 600},
            "saude": {"weight": 1.0, "decay_m": 500},
            "parques": {"weight": 0.5, "decay_m": 600}
        }
    },
    "studio_boutique": {
        "name": "Studio & Boutique",
        "description": "Pilates, Cross, Personal: Parques e conveniência",
        "label": "Índice Studio & Boutique (0 a 100)",
        "icon": "🧘",
        "mode": "boutique",
        "weights": {
            "parques": {"weight": 3.5, "decay_m": 500},
            "restaurantes_cafes": {"weight": 3.0, "decay_m": 450},
            "saude": {"weight": 2.5, "decay_m": 500},
            "mercados": {"weight": 2.0, "decay_m": 500},
            "transporte": {"weight": 1.5, "decay_m": 600},
            "educacao": {"weight": 1.0, "decay_m": 700}
        }
    },
    "bairro": {
        "name": "Academia de Bairro",
        "description": "Proximidade residencial e atendimento a pé",
        "label": "Índice Academia de Bairro (0 a 100)",
        "icon": "🏘️",
        "mode": "neighborhood",
        "weights": {
            "mercados": {"weight": 3.5, "decay_m": 600},
            "educacao": {"weight": 3.0, "decay_m": 700},
            "saude": {"weight": 2.0, "decay_m": 600},
            "transporte": {"weight": 1.5, "decay_m": 600},
            "parques": {"weight": 1.5, "decay_m": 600},
            "restaurantes_cafes": {"weight": 1.0, "decay_m": 600}
        }
    },
    "concorrencia": {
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
        raw = np.exp(-distances["concorrente"] / 600.0)
    elif mode == "white_space":
        # Demanda ponderada x Fator de Vácuo de Concorrência
        raw_dem = np.zeros(len(hex_ids))
        for cat_name, w_info in p_cfg["weights"].items():
            if cat_name in distances:
                raw_dem += w_info["weight"] * np.exp(-distances[cat_name] / w_info["decay_m"])
        
        # Fator White Space: se a academia mais próxima estiver a > 1.200m, bônus total
        # Se estiver colada (< 400m), penalidade severa por canibalização
        saturation_factor = np.exp(-distances["concorrente"] / 700.0)
        white_space_multiplier = np.clip(1.0 - 0.75 * saturation_factor, 0.25, 1.0)
        raw = raw_dem * white_space_multiplier
    elif mode == "boutique":
        raw_dem = np.zeros(len(hex_ids))
        for cat_name, w_info in p_cfg["weights"].items():
            if cat_name in distances:
                raw_dem += w_info["weight"] * np.exp(-distances[cat_name] / w_info["decay_m"])
        # Studios preferem certa distância de grandes redes low-cost
        saturation_factor = np.exp(-distances["concorrente"] / 600.0)
        raw = raw_dem * (1.0 - 0.40 * saturation_factor)
    elif mode == "neighborhood":
        raw_dem = np.zeros(len(hex_ids))
        for cat_name, w_info in p_cfg["weights"].items():
            if cat_name in distances:
                raw_dem += w_info["weight"] * np.exp(-distances[cat_name] / w_info["decay_m"])
        # Bairros precisam ter concorrência a mais de 800m
        saturation_factor = np.exp(-distances["concorrente"] / 800.0)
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
# 8. CONSTRUÇÃO DO GEODATAFRAME H3 COM POLÍGONOS
# ==============================================================================
print("Construindo polígonos dos hexágonos H3...")
hex_polys = []
for h in hex_ids:
    if hasattr(h3, 'cell_to_boundary'):
        boundary = h3.cell_to_boundary(h)
    else:
        boundary = h3.h3_to_geo_boundary(h)
    poly = Polygon([(p[1], p[0]) for p in boundary])
    hex_polys.append(poly)

# Status de mercado textual para o tooltip
market_statuses = []
for dist, score_ws in zip(distances["concorrente"], scores_by_profile["white_space"]):
    if dist < 450:
        market_statuses.append("🔴 Saturado (Concorrência Imediata)")
    elif dist < 1000:
        market_statuses.append("🟡 Disputado (Concorrência Próxima)")
    elif score_ws >= 40:
        market_statuses.append("🟢 Alta Oportunidade (White Space)")
    else:
        market_statuses.append("⚪ Baixa Densidade / Periférico")

h3_gdf = gpd.GeoDataFrame({
    "h3_id": hex_ids,
    "score": scores_by_profile[default_profile],
    "perfil_ativo": GYM_PROFILES[default_profile]["description"],
    "status_mercado": market_statuses,
    "concorrente_prox": nearest_gym_col,
    "dist_concorrente": [f"{int(d)} m" for d in distances["concorrente"]],
    "dist_transporte": [f"{int(d)} m" for d in distances["transporte"]],
    "dist_mercados": [f"{int(d)} m" for d in distances["mercados"]],
    "dist_parques": [f"{int(d)} m" for d in distances["parques"]],
    "dist_educacao": [f"{int(d)} m" for d in distances["educacao"]],
    "dist_restaurantes": [f"{int(d)} m" for d in distances["restaurantes_cafes"]],
}, geometry=hex_polys, crs=4326)

for p_key, p_scores in scores_by_profile.items():
    h3_gdf[f"score_{p_key}"] = p_scores

# ==============================================================================
# 9. MAPA INTERATIVO FOLIUM
# ==============================================================================
print("Configurando mapa interativo Folium...")
center_lat, center_lon = polygon_wgs84.centroid.y, polygon_wgs84.centroid.x

m = folium.Map(
    location=[center_lat, center_lon],
    zoom_start=14,
    tiles=None,
    prefer_canvas=True
)

m.get_root().header.add_child(folium.Element("<title>CRIA Fit - Expansão de Academias</title>"))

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
    vmax=100.0
)
colormap.caption = GYM_PROFILES[default_profile]["label"]
colormap.width = 340
colormap.add_to(m)

def get_hex_color(score):
    try:
        val = max(0.0, min(99.99, float(score)))
        return colormap(val)
    except Exception:
        return "#d7191c"

# Camada H3
h3_layer = folium.GeoJson(
    h3_gdf,
    name="Malha H3 - Potencial de Mercado",
    style_function=lambda feature: {
        "fillColor": get_hex_color(feature["properties"]["score"]),
        "color": "#333333",
        "weight": 1.2,
        "fillOpacity": 0.60,
    },
    highlight_function=lambda feature: {
        "fillColor": get_hex_color(feature["properties"]["score"]),
        "color": "#ffffff",
        "weight": 3,
        "fillOpacity": 0.85,
    },
    tooltip=folium.GeoJsonTooltip(
        fields=[
            "h3_id", 
            "perfil_ativo",
            "score", 
            "status_mercado",
            "concorrente_prox",
            "dist_concorrente",
            "dist_transporte", 
            "dist_mercados", 
            "dist_parques", 
            "dist_educacao", 
            "dist_restaurantes"
        ],
        aliases=[
            "<b>H3 Hex ID:</b>",
            "<b>Perfil Analisado:</b>",
            "<b>Score Potencial (0-100):</b>",
            "<b>Diagnóstico de Mercado:</b>",
            "<b>Academia Mais Próxima:</b>",
            "<b>Dist. Concorrente:</b>",
            "<b>Dist. Transporte Público:</b>",
            "<b>Dist. Mercados / Varejo:</b>",
            "<b>Dist. Parques / Áreas Verdes:</b>",
            "<b>Dist. Escolas / Faculdades:</b>",
            "<b>Dist. Restaurantes / Cafés:</b>"
        ],
        localize=True,
        sticky=True
    )
)
h3_layer.add_to(m)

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
folium.LayerControl(position="topleft", collapsed=False).add_to(m)

# ==============================================================================
# 11. INTERFACE MODERNA (UI): NAVEGAÇÃO DE PERFIS & SLIDER DE OPACIDADE
# ==============================================================================
layer_var = h3_layer.get_name()
colormap_var = colormap.get_name()

profile_labels_js = "{" + ", ".join([f"'{k}': '{v['label']}'" for k, v in GYM_PROFILES.items()]) + "}"
profile_descs_js = "{" + ", ".join([f"'{k}': '{v['description']}'" for k, v in GYM_PROFILES.items()]) + "}"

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
    var h3Layer = {layer_var};
    var colormapObj = window['{colormap_var}'];
    if (!h3Layer || !colormapObj) return;

    // Corrige limite superior d3 threshold
    if (colormapObj && colormapObj.color && colormapObj.color.range && colormapObj.color.domain) {{
        var dom = colormapObj.color.domain();
        var rng = colormapObj.color.range();
        if (dom.length === rng.length) {{
            colormapObj.color.range(rng.concat([rng[rng.length - 1]]));
        }}
    }}

    var colormapFn = colormapObj.color;
    var currentProfile = '{default_profile}';
    var currentOpacity = 0.60;

    var profileLabels = {profile_labels_js};
    var profileDescriptions = {profile_descs_js};

    function getSafeColor(score) {{
        if (score === undefined || score === null || isNaN(score)) return "#d7191c";
        var val = parseFloat(score);
        var clamped = Math.max(0.0, Math.min(99.99, val));
        var col = colormapFn(clamped);
        if (!col) col = colormapFn(val);
        return col || "#d7191c";
    }}

    function updateProfile(profileKey) {{
        if (!profileLabels[profileKey]) return;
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

        // Atualiza styler e highlighter
        window['{layer_var}_styler'] = function(feature) {{
            var score = feature.properties['score_' + currentProfile];
            return {{
                fillColor: getSafeColor(score),
                color: "#333333",
                weight: 1.2,
                fillOpacity: currentOpacity
            }};
        }};

        window['{layer_var}_highlighter'] = function(feature) {{
            var score = feature.properties['score_' + currentProfile];
            return {{
                fillColor: getSafeColor(score),
                color: "#ffffff",
                weight: 3,
                fillOpacity: Math.min(1.0, currentOpacity + 0.25)
            }};
        }};

        h3Layer.options.style = window['{layer_var}_styler'];

        var propKey = 'score_' + currentProfile;
        h3Layer.eachLayer(function(l) {{
            if (l.feature && l.feature.properties) {{
                var s = l.feature.properties[propKey];
                l.feature.properties.score = s;
                l.feature.properties.perfil_ativo = profileDescriptions[currentProfile];
                if (typeof l.setStyle === 'function') {{
                    l.setStyle({{
                        fillColor: getSafeColor(s),
                        fillOpacity: currentOpacity
                    }});
                }}
            }}
        }});

        if (history.replaceState) {{
            history.replaceState(null, null, '#' + profileKey);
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
            
            h3Layer.eachLayer(function(l) {{
                if (typeof l.setStyle === 'function') {{
                    l.setStyle({{
                        fillOpacity: currentOpacity
                    }});
                }}
            }});
        }});
    }}

    // Desativa propagação de cliques para o Leaflet
    var nav = document.getElementById('cria-gym-nav');
    if (nav) {{
        L.DomEvent.disableClickPropagation(nav);
        L.DomEvent.disableScrollPropagation(nav);
    }}

    // Inicialização
    var initialHash = window.location.hash.replace('#', '');
    if (initialHash && profileLabels[initialHash]) {{
        updateProfile(initialHash);
    }} else {{
        updateProfile(currentProfile);
    }}
}});
</script>
"""

m.get_root().html.add_child(folium.Element(ui_html))

# Salva arquivo HTML interativo
m.save(output_html)
print(f"\n[SUCESSO] Mapa de Site Selection para Academias gerado em: '{output_html}'")
