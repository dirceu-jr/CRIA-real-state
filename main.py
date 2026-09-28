import osmnx as ox
import geopandas as gpd
import numpy as np
from scipy.spatial import cKDTree
import folium
from folium.plugins import HeatMap

# 1. DEFINIÇÃO DA ÁREA DE ESTUDO
# Usaremos um bairro compacto como exemplo para execução rápida e precisa
place_name = "Centro, Campo Largo, Paraná, Brazil"

# Baixa o polígono do bairro em coordenadas WGS84 (EPSG 4326)
boundary_gdf = ox.geocode_to_gdf(place_name)
polygon_wgs84 = boundary_gdf.geometry.iloc[0]

# Estima automaticamente o melhor fuso UTM métrico para cálculo de distâncias euclidianas precisas
target_crs = boundary_gdf.estimate_utm_crs()
boundary_proj = boundary_gdf.to_crs(target_crs)
polygon_proj = boundary_proj.geometry.iloc[0]

print(f"Área selecionada: '{place_name}'")
print(f"Sistema de coordenadas métrico adotado: {target_crs}")

# 2. EXTRAÇÃO DE AMENIDADES VIA OVERPASS API (OSMnx)
# Dicionário de tags com pesos atribuídos ao score de atratividade
amenity_weights = {
    "transporte": {"tags": {"highway": ["bus_stop", "platform"], "amenity": "bus_station"}, "weight": 3.5, "decay_m": 400},
    "parques": {"tags": {"leisure": ["park", "garden", "pitch"]}, "weight": 2.5, "decay_m": 500},
    "restaurantes_cafes": {"tags": {"amenity": ["cafe", "restaurant", "fast_food"], "shop": "bakery"}, "weight": 2.0, "decay_m": 350},
    "mercados": {"tags": {"shop": ["supermarket", "convenience", "grocery"]}, "weight": 2.5, "decay_m": 500},
    "saude": {"tags": {"amenity": ["pharmacy", "hospital", "clinic"]}, "weight": 2.0, "decay_m": 450},
    "educacao": {"tags": {"amenity": ["school", "college", "kindergarten"]}, "weight": 2.0, "decay_m": 600},
}

amenity_trees = {}

for name, config in amenity_weights.items():
    try:
        # Baixa os elementos geográficos dentro do limite definido (OSM Overpass requer WGS84)
        gdf = ox.features_from_polygon(polygon_wgs84, tags=config["tags"])
        if not gdf.empty:
            # Projeta para metros e reduz geometrias (polígonos/linhas) para centroides
            gdf_proj = gdf.to_crs(target_crs)
            centroids = gdf_proj.geometry.centroid
            coords = np.array([[pt.x, pt.y] for pt in centroids if not (np.isnan(pt.x) or np.isnan(pt.y))])
            
            if len(coords) > 0:
                # Indexa as coordenadas em KD-Tree para busca ultrarrápida de vizinho mais próximo
                amenity_trees[name] = {
                    "tree": cKDTree(coords),
                    "weight": config["weight"],
                    "decay_m": config["decay_m"]
                }
                print(f"Encontrados {len(coords)} registros de '{name}'.")
            else:
                print(f"Nenhum ponto válido para '{name}'.")
        else:
            print(f"Nenhum registro encontrado para '{name}'.")
    except Exception as e:
        print(f"Aviso para {name}: {e}")

# 3. GERAÇÃO DA GRADE REGULAR DE PONTOS (GRID)
minx, miny, maxx, maxy = polygon_proj.bounds
grid_step = 50  # Resolução da grade: um ponto a cada 50 metros

x_coords = np.arange(minx, maxx, grid_step)
y_coords = np.arange(miny, maxy, grid_step)
xx, yy = np.meshgrid(x_coords, y_coords)
grid_points = np.vstack([xx.ravel(), yy.ravel()]).T

# Filtra apenas pontos contidos estritamente dentro do polígono do bairro
pts_geom = gpd.points_from_xy(grid_points[:, 0], grid_points[:, 1], crs=target_crs)
mask = pts_geom.within(polygon_proj)
valid_points = grid_points[mask]

print(f"Grade gerada com {len(valid_points)} pontos de análise.")

if len(valid_points) == 0:
    raise ValueError("Nenhum ponto gerado dentro do polígono. Verifique as dimensões da grade.")

# 4. CÁLCULO DO SCORE DE ATRATIVIDADE COM DECAIMENTO EXPONENCIAL
# I(x) = sum(peso * exp(-distancia / raio_de_decaimento))
total_scores = np.zeros(len(valid_points))

for name, data in amenity_trees.items():
    # Consulta a distância até o ponto de interesse mais próximo para cada célula da grade
    dists, _ = data["tree"].query(valid_points, k=1)
    
    # Decaimento contínuo: quanto maior a distância, menor a pontuação
    score_component = data["weight"] * np.exp(-dists / data["decay_m"])
    total_scores += score_component

# Normalização de 0 a 100 com proteção contra divisão por zero
score_span = total_scores.max() - total_scores.min()
if score_span > 0:
    normalized_scores = 100 * (total_scores - total_scores.min()) / score_span
else:
    normalized_scores = np.full_like(total_scores, 50.0)

# 5. CONVERSÃO PARA COORDENADAS GEOGRÁFICAS (LAT/LON) E CRIAÇÃO DO MAPA INTERATIVO
grid_gdf = gpd.GeoDataFrame(
    {"score": normalized_scores},
    geometry=gpd.points_from_xy(valid_points[:, 0], valid_points[:, 1], crs=target_crs)
)
# Reprojeta de volta para WGS84 (EPSG 4326) exigido pelo Leaflet/Folium
grid_wgs84 = grid_gdf.to_crs(4326)

heat_data = [
    [point.y, point.x, float(score)] 
    for point, score in zip(grid_wgs84.geometry, grid_wgs84["score"])
    if not np.isnan(score)
]

# Centroide do mapa
centroid_wgs84 = boundary_gdf.to_crs(4326).geometry.iloc[0].centroid
m = folium.Map(location=[centroid_wgs84.y, centroid_wgs84.x], zoom_start=15, tiles="OpenStreetMap")

# Camada de HeatMap ponderada pelo score calculado
HeatMap(
    heat_data,
    radius=18,
    blur=14,
    max_zoom=16,
    gradient={0.2: "blue", 0.4: "lime", 0.7: "yellow", 1.0: "red"}
).add_to(m)

# Salva arquivo interativo HTML
output_file = "mapa_atratividade_osm.html"
m.save(output_file)
print(f"Mapa gerado com sucesso: '{output_file}'")
