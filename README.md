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

[ Geofabrik (.osm.pbf) / OSMnx ] ──> Extrai POIs locais (Parques, Mercados, Saúde, Transporte)
            │
            ▼
[ Malha Hexagonal H3 (Uber) ] ──> Divide a área urbana em hexágonos discretos (Resolução 10 / ~65m)
            │
            ▼
[ SciPy cKDTree ] ──> Calcula distâncias euclidianas ultrarrápidas com decaimento exponencial
            │
            ▼
[ Normalização (Score 0 a 100) ] ──> Cada célula H3 ganha um "Score de Atratividade" + distâncias
            │
            ▼
[ Folium / Leaflet ] ──> Renderiza Malha Hexagonal interativa com tooltips e HeatMap

## Pré-requisitos

```bash
pip install osmnx geopandas numpy scipy folium matplotlib h3 pyogrio pyarrow
```

## Executando os Módulos

### 1. Inteligência Imobiliária Residencial (CRIA Real Estate)
```bash
python main.py
```
Gera o arquivo `index.html` com a análise de atratividade residencial por perfis de clientes (Geral, Família com Filhos, Jovem Profissional, Melhor Idade e Investidor).

---

### 2. Geomarketing & Expansão de Academias (CRIA Fit - Site Selection)
```bash
python gym_site_selection.py
```
Gera o arquivo `academia_map.html` voltado a **Site Selection / Expansão Comercial**:
- **Concorrência Mapeada**: Marcadores interativos das academias existentes em Campo Largo (Smart Fit, Bluefit, Ultra, VIP Sport, Sesc, UP! Personal, Ph.D Sports, MC Sports, etc.).
- **Perfis de Expansão**:
  1. 🌊 **Oceano Azul (White Space)**: Áreas de alta demanda e vácuo de concorrência.
  2. ⚡ **Rede Low-Cost**: Foco em fluxo massivo, transporte público e eixos comerciais.
  3. 🧘 **Studio & Boutique**: Foco em parques, conveniência, cafés e saúde.
  4. 🏘️ **Academia de Bairro**: Proximidade residencial caminhável (800m).
  5. 🥊 **Saturação**: Mapeamento da pegada dos concorrentes atuais.
- **Diagnóstico em tempo real nos Tooltips**: Exibe distância da academia concorrente mais próxima, nome da academia e diagnóstico (*Oportunidade / White Space*, *Mercado Disputado*, *Mercado Saturado*).
- **Controle de Opacidade**: Slider interativo para ajustar a transparência da malha H3 sobre o mapa base.
