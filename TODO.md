# Real Estate Geo-Features: Valuation & Depreciation Guide (OSM)

This document synthesizes the geospatial reasoning for features extracted from OpenStreetMap (OSM) that can be used to either **depreciate (negative externalities)** or **appreciate (positive amenities / value drivers)** real estate and location suitability scores.

---

## 1. Features that Depreciate an Area (Negative Externalities)

In spatial econometrics and hedonic pricing models, negative externalities penalize living quality, increase insurance/health liabilities, or introduce safety and visual concerns.

### 1.1 Acoustic & Atmospheric Pollution (Noise, Exhaust, Vibration)
* **Heavy Road Corridors**:
  * `highway=motorway`, `highway=trunk` (High-speed traffic noise, nitrogen oxides, tire microplastics).
  * `highway=motorway_junction`, `highway=services` (Idling engines, congestion, heavy freight turnover).
* **Rail Corridors & Operations**:
  * `railway=rail` (Freight rail, ground vibrations, intermittent high decibel noise).
  * `railway=yard`, `railway=marshalling_yard` (24/7 shunting, braking squeals, industrial floodlighting).
* **Aviation Footprints**:
  * `aeroway=aerodrome`, `aeroway=runway`, `aeroway=helipad` (Acoustic footprint under approach/departure paths, building height constraints).

### 1.2 Environmental, Odor & Toxic Risks (Health Hazards)
* **Waste Management**:
  * `landuse=landfill` (Odor, vermin, leachate, long-term soil contamination stigma).
  * `amenity=waste_transfer_station`, `amenity=waste_disposal` (Garbage truck traffic, local odors).
  * `man_made=wastewater_plant` (Odor footprint shifting with prevailing winds).
* **Heavy Industrial & Refining**:
  * `landuse=industrial` with sub-tags: `industrial=chemical`, `industrial=refinery`, `industrial=heavy`.
  * `man_made=chimney`, `man_made=flare`, `man_made=storage_tank` (Visual reminder of hazard, emission plumes).
* **Resource Extraction**:
  * `landuse=quarry`, `man_made=mineshaft` (Blasting shockwaves, pervasive dust, heavy machinery convoys).

### 1.3 Visual Blight & Electromagnetic Stigma
* **High-Voltage Power Infrastructure**:
  * `power=line`, `power=tower`, `power=substation` (Buzzing noise, perceived electromagnetic fields, skyline obstruction).
* **Telecommunications**:
  * `man_made=mast`, `man_made=communications_tower` (Aesthetic degradation, blinking night beacons).
* **Scrap & Salvage**:
  * `landuse=scrapyard` (Visual blight, rust, fire risk, pest attractant).

### 1.4 Perceived Safety Risks & Institutional Stigma
* **Correctional Facilities**:
  * `amenity=prison` (Perimeter security stigma, high walls, sirens, transport vehicles).
* **Nighttime Disturbance (Residential Context)**:
  * `amenity=nightclub`, `amenity=stripclub`, `amenity=bar` (Clustering introduces late-night noise, rowdiness, parking spillover).

### 1.5 Urban Decay & Abandonment
* **Derelict / Unmaintained Real Estate**:
  * `abandoned:building=yes`, `disused:landuse=industrial`.
  * `building=ruins`, `historic=ruins` (when not preserved as public heritage).
  * `landuse=brownfield` (Potentially contaminated land awaiting remediation).

### 1.6 Cultural & Psychological Taboos
* **Funeral & Death Infrastructure**:
  * `landuse=cemetery` (Discount factor in various cultures; neutral/positive in dense Western cities if viewed as quiet green space).
  * `amenity=crematorium`, `amenity=mortuary` (Procession traffic, perceived smoke/ash).

---

## 2. Features that Appreciate an Area (Positive Amenities & Drivers)

Beyond the baseline necessities (supermarkets, basic schools, generic bus stops), these features act as catalysts for premium price-per-square-meter valuations.

### 2.1 "Blue Infrastructure" (Water & Waterfronts)
* **Scenic Water & Coastlines**:
  * `natural=coastline`, `natural=water`, `water=lake`, `natural=beach`, `waterway=riverbank`.
* **Nautical & Marine Recreation**:
  * `leisure=marina` (Strong proxy for high-income maritime lifestyle).
* *Driver:* Permanent view corridors, cooling microclimates, recreational status.

### 2.2 Walkability & Active Mobility ("15-Minute City")
* **Dedicated Micromobility & Pedestrian Corridors**:
  * `highway=cycleway` (Protected bike lanes).
  * `highway=pedestrian`, `highway=footway` (Car-free retail and residential streets).
  * `leisure=track` (Outdoor running tracks and athletic paths).
* *Driver:* Lower vehicular accident risk, active street fronts, strong ESG/sustainability appeal.

### 2.3 Culture, Heritage & "Placemaking"
* **Cultural Anchors**:
  * `tourism=museum`, `amenity=theatre`, `amenity=arts_centre`, `tourism=gallery`.
* **Civic Pride & Heritage**:
  * `historic=monument`, `historic=memorial`, `heritage=*`.
  * `amenity=library` (Civic space, family-friendly, educational prestige).
* *Driver:* Unique neighborhood identity, attracting upscale hospitality, galleries, and events.

### 2.4 Specialized Sports & Premium Leisure
* **Affluent Recreation**:
  * `leisure=golf_course`, `leisure=sports_centre`, `leisure=fitness_centre`.
  * `leisure=pitch` with `sport=tennis` or `sport=padel` (Direct correlation with affluent demographic pockets).
* **Pet-Friendly Infrastructure**:
  * `leisure=dog_park` (Key criterion for younger, high-earning households and families).

### 2.5 Specialty & Gourmet Retail (Lifestyle Commerce)
* **Specialty Food & Daily Luxuries**:
  * `shop=bakery` (Artisanal bakeries are a leading spatial indicator of gentrification).
  * `shop=deli`, `shop=organic`, `shop=wine`, `shop=coffee`.
  * `shop=books`, `shop=florist`, `shop=mall`.
* *Driver:* High street vitality, pedestrian activation, indicator of resident purchasing power.

### 2.6 Urban Tree Canopy & Microclimate Comfort
* **Green Canopy**:
  * `natural=wood`, `landuse=forest`, `leisure=garden`.
  * `natural=tree_row` (Tree-lined streets provide microclimate shade, urban heat island dampening, and aesthetic value).

### 2.7 Transit Hierarchy (TOD - Transit Oriented Development)
* **High-Order Transit**:
  * `railway=station`, `station=subway` (High-capacity, fast, traffic-independent).
* *Driver:* Expands the appreciation catchment area (800m – 1,200m radius) compared to localized surface bus stops (200m – 400m).

### 2.8 Remote Work & Professional Spaces
* `amenity=coworking_space`, `amenity=cafe` with outdoor seating (`leisure=outdoor_seating`).
* *Driver:* Attracts digital economy professionals and remote workers seeking third places.

---

## 3. Modeling & Implementation Recommendations

1. **Non-Linear Distance Decay & Buffer Cutoffs**:
   * **Depreciation features** (e.g., motorway, landfill, railway) need a short-range, aggressive negative penalty (e.g., strong penalty within 100m–300m, tapering off to zero at 800m).
   * **Appreciation features** (e.g., metro stations, large parks, beaches) have larger influence radiuses (500m–1,500m).
2. **Dual-Nature Amenities**:
   * Example: `highway=motorway` is a severe disamenity at <150m (noise/air pollution), but an amenity at 1km–2km (rapid regional mobility).
3. **Target Profiles Integration**:
   * **Families:** Prioritize `education`, `parks`, `dog_parks`, `libraries`, `pedestrian_zones`; penalize `nightclubs`, `highways`.
   * **Young Professionals:** Prioritize `metro`, `cycleway`, `specialty retail / bakeries`, `coworking`, `fitness`.
   * **High Net Worth:** Prioritize `waterfront`, `tree_rows`, `tennis/padel`, `marinas`; strongly penalize `industrial`, `power_lines`, `prisons`.
