# CRIA Inteligência Imobiliária

Estou em um programa de empreendedorismo e devo criar um negócio com um amigo que será meus sócio. Eu tenho experiência de Web Data Mining e quero trabalhar com dados na área de real state (imobiliária).

O mercado imobiliário é um dos terrenos mais férteis para quem combina engenharia de dados web de alta performance com as capacidades analíticas da IA moderna.

Será que seria possível fazer um Mapa com Heatmap do valor dos imóveis com os dados vindos do OpenStreetMap?

Por enquanto eu não vou incluir dados de preços de imóveis, apenas dados que ajudem a calcular o valor dos imóveis.

## 1. Quais camadas do OSM geram o "Calor"
Você pode classificar as geometrias e pontos de interesse (POIs) do OSM em forças de atração (valorizam) e forças de repulsão (desvalorizam):

| Tipo de Força | Tags do OpenStreetMap | Impacto Típico |
| :--- | :--- | :--- |
| Mobilidade de Alta Capacidade | `railway=station`, `railway=subway_entrance`, `highway=bus_stop` (terminais/BRT) | 🔥 Muito Positivo (acessibilidade a pé) |
| Comércio e Serviços Premium | `amenity=cafe`, `shop=bakery`, `amenity=restaurant`, `shop=supermarket` | 🔥 Positivo (vitalidade urbana / conveniência) |
| Áreas Verdes e Lazer | `leisure=park`, `leisure=garden`, `leisure=fitness_centre` | 🔥 Positivo (qualidade de vida) |
| Saúde e Educação | `amenity=school`, `amenity=hospital`, `amenity=clinic` | 🔥 Positivo (demanda familiar contínua) |
| Poluição Sonora e Tráfego Pesado | `highway=motorway`, `highway=trunk`, vias arteriais expressas | ❄️ Negativo (ruído e poluição direta) |
| Impacto Visual / Industrial | `landuse=industrial`, `railway=rail` (linhas de carga) | ❄️ Negativo (barreiras urbanas e desvalorização) |

## 2. A Matemática por trás do Heatmap: Índice de Atratividade ($I_x$)

Para cada coordenada ou hexágono da cidade (ex: usando a malha hexagonal Uber H3 ou uma grade regular), você calcula uma pontuação ponderada baseada na proximidade dos elementos do OSM com decaimento por distância.

## 3. O Pipeline Técnico (100% Gratuito e Aberto)

[ OSMnx / Overpass API ] ──> Baixa malha de ruas + POIs (Metrô, Parques, Mercados)
            │
            ▼
[ Malha Hexagonal H3 (Uber) ] ──> Divide a cidade em células de ~100m (Resolução 9)
            │
            ▼
[ Scikit-Learn / SciPy ] ──> Calcula densidade de KDE ou matriz de distâncias
            │
            ▼
[ Normalização (Score 0 a 100) ] ──> Cada hexágono ganha um "Score de Atratividade"
            │
            ▼
[ Leaflet / Deck.gl / Folium ] ──> Renderiza o Heatmap com gradiente de cores

## Pré-requisitos

```bash
pip install osmnx geopandas numpy scipy folium matplotlib h3
```

## Executando

```bash
python main.py
```

O mapa será gerado em `mapa_atratividade_osm.html`.
