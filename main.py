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
import branca.colormap as cm

# ==============================================================================
# 1. DEFINIÇÃO DA ÁREA DE ESTUDO E RESOLUÇÃO H3
# ==============================================================================
# Local de estudo (bairro base)
place_name = "Centro, Campo Largo, Paraná, Brazil"

# Distância de expansão em metros além dos limites do bairro base (Buffer métrico)
# 0 = apenas o bairro estrito | 4500 = 4.5 km além do limite do Centro
BUFFER_METROS = 4500

# Resoluções do Uber H3:
# - Resolução 8: aresta ~461m (área ~0.74 km²) - Ideal para visão macro municipal
# - Resolução 9: aresta ~174m (área ~0.10 km²) - Padrão de mercado para caminhabilidade e bairros
# - Resolução 10: aresta ~65m (área ~0.015 km²) - Hiper-local (quarteirão a quarteirão)
H3_RESOLUTION = 10

# Arquivo OSM PBF local (Geofabrik)
PBF_FILE = "sul-260928.osm.pbf"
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
# 2. EXTRAÇÃO DE AMENIDADES VIA ARQUIVO LOCAL PBF (GEOFABRIK)
# ==============================================================================
amenity_weights = {
    "transporte": {"weight": 3.5, "decay_m": 400},
    "parques": {"weight": 2.5, "decay_m": 500},
    "restaurantes_cafes": {"weight": 2.0, "decay_m": 350},
    "mercados": {"weight": 2.5, "decay_m": 500},
    "saude": {"weight": 2.0, "decay_m": 450},
    "educacao": {"weight": 2.0, "decay_m": 600},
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
    "transporte": (df_amenities["highway"].isin(["bus_stop", "platform"])) | (df_amenities["amenity"] == "bus_station"),
    "parques": df_amenities["leisure"].isin(["park", "garden", "pitch", "playground"]),
    "restaurantes_cafes": df_amenities["amenity"].isin(["cafe", "restaurant", "fast_food", "bar", "pub", "ice_cream"]) | (df_amenities["shop"] == "bakery"),
    "mercados": df_amenities["shop"].isin(["supermarket", "convenience", "grocery", "beverages"]),
    "saude": df_amenities["amenity"].isin(["pharmacy", "hospital", "clinic", "doctors", "dentist"]),
    "educacao": df_amenities["amenity"].isin(["school", "college", "kindergarten", "language_school", "university"]),
}

for name, filter_mask in category_filters.items():
    cat_gdf = df_amenities[filter_mask]
    if not cat_gdf.empty:
        cat_proj = cat_gdf.to_crs(target_crs)
        coords = np.array([[pt.x, pt.y] for pt in cat_proj.geometry])
        if len(coords) > 0:
            amenity_trees[name] = {
                "tree": cKDTree(coords),
                "weight": amenity_weights[name]["weight"],
                "decay_m": amenity_weights[name]["decay_m"]
            }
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
# 4. CÁLCULO DO SCORE DE ATRATIVIDADE COM DECAIMENTO EXPONENCIAL
# ==============================================================================
print("Calculando distâncias euclidianas e score de atratividade...")
total_scores = np.zeros(len(hex_cells))
cell_distances = {name: [] for name in amenity_weights.keys()}

for name, config in amenity_weights.items():
    if name in amenity_trees:
        tree = amenity_trees[name]["tree"]
        dists, _ = tree.query(coords_proj, k=1)
        score_component = config["weight"] * np.exp(-dists / config["decay_m"])
        total_scores += score_component
        cell_distances[name] = [f"{int(d)} m" for d in dists]
    else:
        cell_distances[name] = ["N/A" for _ in range(len(hex_cells))]

# Normalização de 0 a 100
score_span = total_scores.max() - total_scores.min()
if score_span > 0:
    normalized_scores = 100 * (total_scores - total_scores.min()) / score_span
else:
    normalized_scores = np.full_like(total_scores, 50.0)

# ==============================================================================
# 5. CONSTRUÇÃO DO GEODATAFRAME H3 E MAPA INTERATIVO (FOLIUM)
# ==============================================================================
print("Construindo polígonos dos hexágonos e mapa interativo...")

# Converte cada hexágono em polígono Shapely (Lng, Lat)
hex_polygons = []
for cell in hex_cells:
    boundary = h3.cell_to_boundary(cell)
    # boundary retorna (lat, lng); shapely requer (lng, lat)
    poly = Polygon([[lng, lat] for lat, lng in boundary])
    hex_polygons.append(poly)

# Cria o GeoDataFrame completo
h3_gdf = gpd.GeoDataFrame({
    "h3_id": hex_cells,
    "score": np.round(normalized_scores, 1),
    "dist_transporte": cell_distances["transporte"],
    "dist_parques": cell_distances["parques"],
    "dist_mercados": cell_distances["mercados"],
    "dist_restaurantes_cafes": cell_distances["restaurantes_cafes"],
    "dist_saude": cell_distances["saude"],
    "dist_educacao": cell_distances["educacao"],
}, geometry=hex_polygons, crs=4326)

# Mapa centralizado (sem tiles padrão para não criar opção no seletor de camadas)
centroid_wgs84 = boundary_gdf.to_crs(4326).geometry.iloc[0].centroid
m = folium.Map(
    location=[centroid_wgs84.y, centroid_wgs84.x], 
    zoom_start=13 if BUFFER_METROS >= 3000 else (14 if BUFFER_METROS >= 1000 else 15), 
    tiles=None
)

# Adiciona título personalizado à página HTML (<title>)
m.get_root().header.add_child(folium.Element("<title>CRIA Inteligência Imobiliária</title>"))

# Adiciona o basemap fixo em segundo plano (control=False remove a opção do menu de camadas)
cartodb_key = "cb1_28w3_1_91e338b49cc6497d9db8b8f6"
tiles_url = f"https://{{s}}.basemaps.cartocdn.com/light_all/{{z}}/{{x}}/{{y}}{{r}}.png?key={cartodb_key}"
folium.TileLayer(
    tiles=tiles_url,
    attr=" ",
    control=False  # Não exibe a opção de basemap no controle de camadas
).add_to(m)

# Adiciona o nome da cidade no topo da página e oculta a caixa de atribuição do Leaflet
m.get_root().html.add_child(folium.Element("""
<div class="map-city-header">Campo Largo/PR</div>
<style>
.leaflet-control-attribution { display: none !important; }

.map-city-header {
    position: fixed;
    top: 12px;
    left: 50%;
    transform: translateX(-50%);
    z-index: 1000;
    background: rgba(255, 255, 255, 0.94);
    backdrop-filter: blur(8px);
    -webkit-backdrop-filter: blur(8px);
    padding: 6px 18px;
    border-radius: 20px;
    box-shadow: 0 2px 10px rgba(0, 0, 0, 0.12);
    border: 1px solid rgba(0, 0, 0, 0.08);
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    font-size: 14px;
    font-weight: 700;
    color: #0f172a;
    letter-spacing: 0.3px;
    white-space: nowrap;
    user-select: none;
    pointer-events: none;
}

@media (max-width: 600px) {
    .map-city-header {
        top: 8px;
        font-size: 13px;
        padding: 5px 14px;
    }
    .leaflet-top.leaflet-right {
        margin-top: 42px;
    }
}
</style>
"""))

# Escala de cores profissional (Azul -> Verde -> Amarelo -> Laranja -> Vermelho)
colormap = cm.LinearColormap(
    colors=["#2b83ba", "#abdda4", "#ffffbf", "#fdae61", "#d7191c"],
    vmin=0, 
    vmax=100
)
colormap.caption = "Índice de Atratividade (0 a 100)"
colormap.width = 340
colormap.add_to(m)

# Adiciona a Malha Hexagonal H3 diretamente ao mapa
folium.GeoJson(
    h3_gdf,
    style_function=lambda feature: {
        "fillColor": colormap(feature["properties"]["score"]),
        "color": "#333333",
        "weight": 1.2,
        "fillOpacity": 0.60,
    },
    highlight_function=lambda feature: {
        "fillColor": colormap(feature["properties"]["score"]),
        "color": "#ffffff",
        "weight": 3,
        "fillOpacity": 0.85,
    },
    tooltip=folium.GeoJsonTooltip(
        fields=[
            "h3_id", 
            "score", 
            "dist_transporte", 
            "dist_parques", 
            "dist_mercados", 
            "dist_restaurantes_cafes", 
            "dist_saude", 
            "dist_educacao"
        ],
        aliases=[
            "ID Célula H3:", 
            "Score de Atratividade:", 
            "Transporte mais próximo:", 
            "Parque / Praça:", 
            "Mercado:", 
            "Restaurante / Café:", 
            "Saúde / Farmácia:", 
            "Escola / Educação:"
        ],
        localize=True,
        sticky=True,
    ),
).add_to(m)

# Salva arquivo HTML interativo
output_file = "index.html"
m.save(output_file)
print(f"\n[SUCESSO] Mapa H3 interativo gerado em: '{output_file}'")
