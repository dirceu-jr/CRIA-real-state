import os
import re
import json
import pandas as pd
import pyogrio
import osmnx as ox
import geopandas as gpd
import numpy as np
import h3
from scipy.spatial import cKDTree
from shapely.geometry import mapping
import folium
import branca.colormap as cm

# ==============================================================================
# 1. DEFINIÇÃO DA ÁREA DE ESTUDO E RESOLUÇÃO H3
# ==============================================================================
# Local de estudo (bairro base)
place_name = "Centro, Campo Largo, Paraná, Brazil"

# Distância de expansão em metros além dos limites do bairro base (Buffer métrico)
# 0 = apenas o bairro estrito | 5000 = 5 km além do limite do Centro
BUFFER_METROS = 5000

# Resoluções do Uber H3:
# - Resolução 8: aresta ~461m (área ~0.74 km²) - Ideal para visão macro municipal
# - Resolução 9: aresta ~174m (área ~0.10 km²) - Padrão de mercado para caminhabilidade e bairros
# - Resolução 10: aresta ~65m (área ~0.015 km²) - Hiper-local (quarteirão a quarteirão)
H3_RESOLUTION = 10

# Arquivo OSM PBF local (Geofabrik https://download.geofabrik.de/south-america/brazil/sul.html)
PBF_FILE = "data/sul-261005.osm.pbf"
os.makedirs("cache", exist_ok=True)
cache_file = f"cache/amenities_buffer_{BUFFER_METROS}m.parquet"

print(f"Buscando polígono base para: '{place_name}'...")
boundary_gdf = ox.geocode_to_gdf(place_name)

# Estima automaticamente o melhor fuso UTM métrico para distâncias euclidianas precisas
target_crs = boundary_gdf.estimate_utm_crs()
boundary_proj = boundary_gdf.to_crs(target_crs)
polygon_base_proj = boundary_proj.geometry.iloc[0]

# Aplica o buffer métrico de expansão se configurado (> 0)
if BUFFER_METROS > 0:
    print(f"Aplicando expansão de {BUFFER_METROS}m ({BUFFER_METROS / 1000:.1f} km) além dos limites do Centro...")
    polygon_proj = polygon_base_proj.buffer(BUFFER_METROS)
else:
    polygon_proj = polygon_base_proj

# Converte o polígono expandido para WGS84 para a filtragem geoespacial e Uber H3
polygon_wgs84 = gpd.GeoSeries([polygon_proj], crs=target_crs).to_crs(4326).iloc[0]

area_km2 = polygon_proj.area / 1e6
print(f"Área total de análise: {area_km2:.1f} km²")
print(f"Sistema de coordenadas métrico adotado: {target_crs}")

# ==============================================================================
# 2. PERFIS DE CLIENTES E EXTRAÇÃO DE AMENIDADES VIA PBF (GEOFABRIK)
# ==============================================================================
CUSTOMER_PROFILES = {
    "general": {
        "name": "Geral",
        "description": "Geral (Equilibrado)",
        "label": "Índice de Atratividade (0 a 100)",
        "icon": "⚖️",
        "weights": {
            "transport": {"weight": 3.0, "decay_m": 500},
            "parks": {"weight": 2.5, "decay_m": 600},
            "restaurants_and_cafes": {"weight": 2.0, "decay_m": 400},
            "markets": {"weight": 2.5, "decay_m": 600},
            "health": {"weight": 2.0, "decay_m": 500},
            "education": {"weight": 2.0, "decay_m": 700},
        }
    },
    "family": {
        "name": "Família",
        "description": "Família com Filhos",
        "label": "Índice Família (0 a 100)",
        "icon": "👨‍👩‍👧‍👦",
        "weights": {
            "education": {"weight": 4.5, "decay_m": 900},
            "parks": {"weight": 3.5, "decay_m": 800},
            "health": {"weight": 2.5, "decay_m": 700},
            "markets": {"weight": 2.0, "decay_m": 600},
            "transport": {"weight": 1.0, "decay_m": 500},
            "restaurants_and_cafes": {"weight": 0.5, "decay_m": 400},
        }
    },
    "young": {
        "name": "Jovem Profissional",
        "description": "Jovem Profissional",
        "label": "Índice Jovem Profissional (0 a 100)",
        "icon": "🚀",
        "weights": {
            "transport": {"weight": 4.0, "decay_m": 500},
            "restaurants_and_cafes": {"weight": 3.5, "decay_m": 400},
            "markets": {"weight": 2.5, "decay_m": 500},
            "parks": {"weight": 1.5, "decay_m": 600},
            "health": {"weight": 0.5, "decay_m": 500},
            "education": {"weight": 0.0, "decay_m": 500},
        }
    },
    "elderly": {
        "name": "Melhor Idade",
        "description": "Melhor Idade / Aposentados",
        "label": "Índice Melhor Idade (0 a 100)",
        "icon": "🌿",
        "weights": {
            "health": {"weight": 4.5, "decay_m": 500},
            "parks": {"weight": 3.5, "decay_m": 600},
            "markets": {"weight": 3.0, "decay_m": 500},
            "transport": {"weight": 1.0, "decay_m": 400},
            "restaurants_and_cafes": {"weight": 0.5, "decay_m": 400},
            "education": {"weight": 0.0, "decay_m": 500},
        }
    },
    "investor": {
        "name": "Investidor",
        "description": "Investidor / Locação",
        "label": "Índice Investidor (0 a 100)",
        "icon": "📈",
        "weights": {
            "transport": {"weight": 4.0, "decay_m": 500},
            "markets": {"weight": 2.5, "decay_m": 500},
            "education": {"weight": 2.5, "decay_m": 800},
            "restaurants_and_cafes": {"weight": 2.0, "decay_m": 400},
            "health": {"weight": 1.0, "decay_m": 500},
            "parks": {"weight": 0.5, "decay_m": 600},
        }
    }
}

def parse_hstore(text):
    if not text or pd.isna(text):
        return {}
    return dict(re.findall(r'\"([^\"]+)\"=>\"([^\"]*)\"', text))

amenity_trees = {}

if os.path.exists(cache_file):
    print(f"Carregando amenidades do cache local: '{cache_file}'...")
    df_amenities = gpd.read_parquet(cache_file)
elif os.path.exists(PBF_FILE):
    print(f"Extraindo dados diretamente do arquivo PBF local: '{PBF_FILE}'...")
    minx, miny, maxx, maxy = polygon_wgs84.bounds
    margin = 0.005
    bbox = (minx - margin, miny - margin, maxx + margin, maxy + margin)
    
    print("  • Lendo camada de pontos do PBF...")
    pts = pyogrio.read_dataframe(PBF_FILE, layer="points", bbox=bbox)
    print("  • Lendo camada de multipolígonos do PBF...")
    polys = pyogrio.read_dataframe(PBF_FILE, layer="multipolygons", bbox=bbox)
    print("  • Lendo camada de linhas do PBF...")
    lines = pyogrio.read_dataframe(PBF_FILE, layer="lines", bbox=bbox)
    
    records = []
    
    # Processa pontos
    for _, row in pts.iterrows():
        hstore = parse_hstore(row.get("other_tags"))
        records.append({
            "highway": row.get("highway") or hstore.get("highway", ""),
            "amenity": hstore.get("amenity", ""),
            "shop": hstore.get("shop", ""),
            "leisure": hstore.get("leisure", ""),
            "geometry": row.geometry
        })
        
    # Processa multipolígonos (centroides)
    for _, row in polys.iterrows():
        hstore = parse_hstore(row.get("other_tags"))
        amenity = row.get("amenity") if pd.notna(row.get("amenity")) else hstore.get("amenity", "")
        shop = row.get("shop") if pd.notna(row.get("shop")) else hstore.get("shop", "")
        leisure = row.get("leisure") if pd.notna(row.get("leisure")) else hstore.get("leisure", "")
        geom = row.geometry.centroid if row.geometry else None
        if geom:
            records.append({
                "highway": hstore.get("highway", ""),
                "amenity": amenity,
                "shop": shop,
                "leisure": leisure,
                "geometry": geom
            })
            
    # Processa linhas (paradas e plataformas de transporte)
    for _, row in lines.iterrows():
        hstore = parse_hstore(row.get("other_tags"))
        highway = row.get("highway") or hstore.get("highway", "")
        if highway in ["bus_stop", "platform"] or hstore.get("public_transport") in ["platform", "stop_position"]:
            geom = row.geometry.centroid if row.geometry else None
            if geom:
                records.append({
                    "highway": highway,
                    "amenity": hstore.get("amenity", ""),
                    "shop": hstore.get("shop", ""),
                    "leisure": hstore.get("leisure", ""),
                    "geometry": geom
                })
                
    df_all = gpd.GeoDataFrame(records, crs=4326)
    
    # Filtra estritamente dentro do polígono expandido de interesse
    mask = df_all.geometry.within(polygon_wgs84)
    df_amenities = df_all[mask].copy()
    
    # Salva em cache para futuras execuções instantâneas
    df_amenities.to_parquet(cache_file)
    print(f"  • {len(df_amenities)} amenidades salvas em cache local '{cache_file}'.")
else:
    raise FileNotFoundError(f"Arquivo '{PBF_FILE}' não encontrado. Certifique-se de que o arquivo está no diretório.")

print("Classificando categorias e construindo índices espaciais KD-Tree...")
category_filters = {
    "transport": (df_amenities["highway"].isin(["bus_stop", "platform"])) | (df_amenities["amenity"] == "bus_station"),
    "parks": df_amenities["leisure"].isin(["park", "garden", "pitch", "playground", "track", "fitness_station", "sports_centre", "stadium"]),
    "restaurants_and_cafes": df_amenities["amenity"].isin(["cafe", "restaurant", "fast_food", "bar", "pub", "ice_cream"]) | (df_amenities["shop"] == "bakery"),
    "markets": df_amenities["shop"].isin(["supermarket", "convenience", "grocery", "beverages", "mall", "department_store"]) | (df_amenities["amenity"] == "marketplace"),
    "health": df_amenities["amenity"].isin(["pharmacy", "hospital", "clinic", "doctors", "dentist"]),
    "education": df_amenities["amenity"].isin(["school", "college", "kindergarten", "language_school", "university"]),
}

for name, filter_mask in category_filters.items():
    cat_gdf = df_amenities[filter_mask]
    if not cat_gdf.empty:
        cat_proj = cat_gdf.to_crs(target_crs)
        coords = np.array([[pt.x, pt.y] for pt in cat_proj.geometry])
        if len(coords) > 0:
            amenity_trees[name] = cKDTree(coords)
            print(f"  • {name.capitalize()}: {len(coords)} registros encontrados.")
        else:
            print(f"  • {name.capitalize()}: Nenhum ponto válido após projeção.")
    else:
        print(f"  • {name.capitalize()}: Nenhum registro encontrado.")

# ==============================================================================
# 3. GERAÇÃO DA MALHA HEXAGONAL DISCRETA UBER H3
# ==============================================================================
print(f"Gerando malha hexagonal Uber H3 (Resolução {H3_RESOLUTION})...")

h3_shape = h3.geo_to_h3shape(mapping(polygon_wgs84))
hex_cells = list(h3.polygon_to_cells(h3_shape, res=H3_RESOLUTION))

# Fallback caso o polígono seja menor que a célula da resolução escolhida
if len(hex_cells) == 0:
    centroid_latlng = (polygon_wgs84.centroid.y, polygon_wgs84.centroid.x)
    hex_cells = [h3.latlng_to_cell(centroid_latlng[0], centroid_latlng[1], res=H3_RESOLUTION)]

print(f"Total de hexágonos H3 gerados: {len(hex_cells)}")

# Obtém centroides de cada célula H3 para cálculo de distâncias métricas
centers_latlng = [h3.cell_to_latlng(c) for c in hex_cells]
centers_wgs84 = gpd.points_from_xy(
    [p[1] for p in centers_latlng], 
    [p[0] for p in centers_latlng], 
    crs=4326
)
centers_proj = centers_wgs84.to_crs(target_crs)
coords_proj = np.array([[pt.x, pt.y] for pt in centers_proj])

# ==============================================================================
# 4. CÁLCULO DO SCORE DE ATRATIVIDADE COM DECAIMENTO EXPONENCIAL POR PERFIL
# ==============================================================================
print("Calculando distâncias euclidianas e scores por perfil de cliente...")
category_dists = {}
cell_distances = {}

for name in category_filters.keys():
    if name in amenity_trees:
        tree = amenity_trees[name]
        dists, _ = tree.query(coords_proj, k=1)
        category_dists[name] = dists
        cell_distances[name] = [int(d) for d in dists]
    else:
        category_dists[name] = np.full(len(hex_cells), 99999.0)
        cell_distances[name] = [-1 for _ in range(len(hex_cells))]

# Calcula o score de atratividade normalizado (0 a 100) para cada perfil
profile_scores = {}
for p_key, p_cfg in CUSTOMER_PROFILES.items():
    raw_score = np.zeros(len(hex_cells))
    for cat_name, cat_params in p_cfg["weights"].items():
        if cat_name in category_dists and cat_params["weight"] > 0:
            d = category_dists[cat_name]
            raw_score += cat_params["weight"] * np.exp(-d / cat_params["decay_m"])
    
    score_span = raw_score.max() - raw_score.min()
    if score_span > 0:
        norm = 100.0 * (raw_score - raw_score.min()) / score_span
    else:
        norm = np.full_like(raw_score, 50.0)
    profile_scores[p_key] = [round(float(v), 1) for v in norm]

default_profile = "general"

# Metadados das categorias de amenidades para tooltips interativos
CATEGORY_METADATA = [
    {"key": "transport", "alias": "Transporte mais próximo:"},
    {"key": "parks", "alias": "Parque / Praça:"},
    {"key": "markets", "alias": "Mercado:"},
    {"key": "restaurants_and_cafes", "alias": "Restaurante / Café:"},
    {"key": "health", "alias": "Saúde / Farmácia:"},
    {"key": "education", "alias": "Escola / Educação:"},
]

# ==============================================================================
# 5. EMPACOTAMENTO COMPACTO H3 E CONSTRUÇÃO DO MAPA INTERATIVO (FOLIUM)
# ==============================================================================
print("Empacotando base de dados H3 compacta e inicializando mapa interativo...")

# Payload tabular ultracompacto (sem repetição de geometria de polígonos no backend)
h3_payload = {
    "cells": hex_cells,
    "scores": profile_scores,
    "dists": cell_distances,
}
json_data_str = json.dumps(h3_payload, separators=(',', ':'), ensure_ascii=False)

# Mapa centralizado com renderização Canvas para máxima fluidez com 7k+ hexágonos
centroid_wgs84 = boundary_gdf.to_crs(4326).geometry.iloc[0].centroid
m = folium.Map(
    location=[centroid_wgs84.y, centroid_wgs84.x],
    zoom_start=13,
    tiles=None,
    zoom_control="bottomleft",
    prefer_canvas=True
)

# Adiciona título personalizado à página HTML (<title>)
m.get_root().header.add_child(folium.Element("<title>Inteligência Imobiliária</title>"))

# Biblioteca cliente Uber H3 para reconstrução geométrica vetorial em tempo de execução
m.get_root().header.add_child(folium.JavascriptLink("https://unpkg.com/h3-js@4.1.0/dist/h3-js.umd.js"))

# Embute diretamente no HTML para distribuição em arquivo único
m.get_root().header.add_child(folium.Element(f"<script>window.H3_DATA = {json_data_str};</script>"))

# Adiciona o basemap fixo em segundo plano (control=False remove a opção do menu de camadas)
cartodb_key = "cb1_28w3_1_91e338b49cc6497d9db8b8f6"
tiles_url = f"https://{{s}}.basemaps.cartocdn.com/light_all/{{z}}/{{x}}/{{y}}{{r}}.png?key={cartodb_key}"
folium.TileLayer(
    tiles=tiles_url,
    attr=" ",
    control=False
).add_to(m)

# Escala de cores profissional (Azul -> Verde -> Amarelo -> Laranja -> Vermelho)
colormap = cm.LinearColormap(
    colors=["#2b83ba", "#abdda4", "#ffffbf", "#fdae61", "#d7191c"],
    vmin=0,
    vmax=100.0001
)

colormap.caption = CUSTOMER_PROFILES[default_profile]["label"]
colormap.width = 340
colormap.add_to(m)

# ==============================================================================
# 6. COMPONENTE INTERATIVO DE SELEÇÃO DE PERFIL E RECONSTRUÇÃO H3 CLIENT-SIDE
# ==============================================================================
map_var = m.get_name()
colormap_var = colormap.get_name()

# Monta os botões HTML dinamicamente com base em CUSTOMER_PROFILES
profile_buttons_html = "".join([
    f'<button type="button" class="profile-tab{" active" if p_key == default_profile else ""}" data-profile="{p_key}" title="{p_data["description"]}">'
    f'<span class="tab-icon">{p_data["icon"]}</span> {p_data["name"]}'
    f'</button>'
    for p_key, p_data in CUSTOMER_PROFILES.items()
])

profile_labels_js = json.dumps({p_key: p_data["label"] for p_key, p_data in CUSTOMER_PROFILES.items()}, ensure_ascii=False)
profile_descs_js = json.dumps({p_key: p_data["description"] for p_key, p_data in CUSTOMER_PROFILES.items()}, ensure_ascii=False)
category_meta_js = json.dumps(CATEGORY_METADATA, ensure_ascii=False)

ui_html = f"""
<div class="cria-top-container">
  <div class="map-city-header">Onde morar em Campo Largo, PR</div>
  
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
}}
.foliumtooltip td {{
    padding: 2px 2px 2px 6px;
    font-size: 11px;
    font-weight: 700;
    color: #0f172a;
    text-align: right;
}}

/* Caixa e Fundo Branco do Colormap (Legenda) */
.legend.leaflet-control {{
    background: rgba(255, 255, 255, 0.96) !important;
    backdrop-filter: blur(12px);
    -webkit-backdrop-filter: blur(12px);
    padding: 10px 14px 15px 14px;
    border-radius: 14px;
    box-shadow: 0 4px 18px rgba(0, 0, 0, 0.12);
    border: 1px solid rgba(0, 0, 0, 0.08);
    margin-top: 14px !important;
    margin-right: 14px !important;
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
        var categoryMeta = {category_meta_js};

        var h3Layer = L.featureGroup().addTo(mapInstance);

        function buildTooltipHtml(cellIdx) {{
            if (!window.H3_DATA) return '';
            var profileDesc = profileDescriptions[currentProfile];
            var score = window.H3_DATA.scores[currentProfile][cellIdx];
            var table = '<table>' +
                '<tr><th>Perfil Analisado:</th><td>' + profileDesc + '</td></tr>' +
                '<tr><th>Score de Atratividade:</th><td>' + (typeof score === 'number' ? score.toFixed(1) : score) + '</td></tr>';
            for (var i = 0; i < categoryMeta.length; i++) {{
                var cat = categoryMeta[i];
                var d = window.H3_DATA.dists[cat.key][cellIdx];
                var distStr = (d == null || d < 0 || d === 99999) ? 'N/A' : (d + ' m');
                table += '<tr><th>' + cat.alias + '</th><td>' + distStr + '</td></tr>';
            }}
            table += '</table>';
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

            // Atualiza estilo dos botões
            var tabs = document.querySelectorAll('.profile-tab');
            tabs.forEach(function(tab) {{
                if (tab.getAttribute('data-profile') === profileKey) {{
                    tab.classList.add('active');
                }} else {{
                    tab.classList.remove('active');
                }}
            }});

            // Atualiza o título na barra de legenda de cores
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

            // Atualiza o hash na URL para permitir compartilhamento direto
            if (history.replaceState) {{
                history.replaceState(null, null, '#' + profileKey);
            }}
        }}

        function startWithData(data) {{
            window.H3_DATA = data;
            renderH3Hexagons(data);

            var initialHash = window.location.hash.replace('#', '');
            if (initialHash && profileLabels[initialHash]) {{
                updateProfile(initialHash);
            }}
        }}

        if (window.H3_DATA) {{
            startWithData(window.H3_DATA);
        }} else {{
            fetch('h3_data.json')
                .then(function(res) {{
                    if (!res.ok) throw new Error('HTTP ' + res.status);
                    return res.json();
                }})
                .then(startWithData)
                .catch(function(err) {{
                    console.error('Falha ao carregar dados H3:', err);
                }});
        }}

        // Adiciona evento de clique em cada aba de perfil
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
output_file = "index.html"
m.save(output_file)

print(f"\n[SUCESSO] Mapa H3 interativo gerado em: '{output_file}'")
