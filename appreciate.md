Looking at your customer profiles in [main.py](file:///Users/dirceu-jr/Desktop/CRIA-real-state/main.py#L61-L83), you already capture the core urban baseline: **transit, parks, dining, markets, health, and education**.

To take your valuation and attractiveness scoring to a premium/institutional level, several other OpenStreetMap features create strong **positive price premiums (hedonic appreciation)**:

---

### 1. "Blue Infrastructure" (Water & Waterfronts)
In real estate economics, water bodies frequently command the highest per-square-meter premiums due to unobstructed views, cooler microclimates, and recreational appeal.

* **Scenic Water & Coastline**:
  * `natural=coastline`, `natural=water`, `water=lake`, `natural=beach`, `waterway=riverbank`.
* **Marine & Nautical Amenities**:
  * `leisure=marina` (Strong proxy for high-net-worth areas).
* *Why it appreciates:* Long-term view preservation, acoustic barrier against city noise, premium lifestyle branding.

---

### 2. Walkability & Active Mobility ("15-Minute City")
Modern urban buyers prioritize areas where daily life does not require a car.

* **Dedicated Micromobility & Walking**:
  * `highway=cycleway` (Separated bike infrastructure).
  * `highway=pedestrian`, `highway=footway` (Car-free zones and boulevards).
  * `leisure=track` (Jogging paths and circuits).
* *Why it appreciates:* Strongly correlated with lower traffic casualties, higher street-level commerce vitality, and modern ESG/sustainability appeal.

---

### 3. Culture, Heritage & "Placemaking"
Neighborhoods with cultural anchors develop distinctive identities that resist commoditization and market downturns.

* **Cultural Anchors**:
  * `tourism=museum`, `amenity=theatre`, `amenity=arts_centre`, `tourism=gallery`.
* **Architectural & Historic Prestige**:
  * `historic=monument`, `historic=memorial`, `heritage=*`.
  * `amenity=library` (Civic pride, free workspace, and family value).
* *Why it appreciates:* Culture attracts high-income residents and foot traffic, fostering high-end hospitality and boutique businesses around it.

---

### 4. Specialized Sports & Premium Leisure
Generic green parks (`leisure=park`) are great, but specific, well-maintained leisure infrastructure signals upscale neighborhood investments.

* **Exclusive/Specialized Recreation**:
  * `leisure=golf_course`, `leisure=sports_centre`, `leisure=fitness_centre`.
  * `leisure=pitch` with `sport=tennis` or `sport=padel` (Padel/tennis courts have an extremely strong correlation with affluent suburban and urban pockets).
* **Pet-Friendly Infrastructure**:
  * `leisure=dog_park` (One of the fastest-growing deciding factors for young affluent couples and pet owners).

---

### 5. Specialty & Gourmet Retail (Beyond Supermarkets)
A standard supermarket (`shop=supermarket`) provides utility, but specialty retail indicates high resident purchasing power.

* **Lifestyle & Specialty Food**:
  * `shop=bakery` (In urban analysis, artisanal bakeries are often an early indicator of gentrification and neighborhood appreciation).
  * `shop=deli`, `shop=organic`, `shop=wine`, `shop=coffee`.
  * `shop=books`, `shop=florist`, `shop=mall`.
* *Why it appreciates:* Proximity to daily "casual luxuries" drives spontaneous neighborhood interactions and street vitality.

---

### 6. Urban Tree Canopy & Microclimate Comfort
Street greenery provides measurable thermodynamic cooling (mitigating urban heat islands) and aesthetic value.

* **Canopy & Green Shading**:
  * `natural=wood`, `landuse=forest`, `leisure=garden`.
  * `natural=tree_row` (Tree-lined streets consistently sell at higher price-per-square-meter than bare concrete avenues).

---

### 7. Transit Hierarchy: Metro/Rail Hubs vs. Surface Transit
In your current `transport` category, it is worth distinguishing the mode of transit:

* **High-Order Transit (TOD - Transit Oriented Development)**:
  * `railway=station`, `station=subway` (High-capacity, rapid, predictable transit).
* **Low-Order Transit**:
  * `highway=bus_stop`, `amenity=bus_station`.
* *Why this distinction matters:* A metro station creates a high appreciation bubble over a wider radius (800m – 1,200m / 10-15 min walk), whereas a simple bus stop has a much smaller radius of influence (200m – 400m) and may even create minor noise externalities right at the doorstep.

---

### 8. Remote Work & Professional Lifestyle
* `amenity=coworking_space`
* `amenity=cafe` with `wifi=yes` / laptop-friendly outdoor seating (`leisure=outdoor_seating`).
* *Why it appreciates:* Highly attractive to tech workers, remote professionals, and high-earning digital workers.

---

### Strategic Takeaways for Your Weighting Model

1. **Category Hierarchy**: A neighborhood with `supermarket + bus_stop` is *functional*; a neighborhood with `organic_market + artisanal_bakery + metro_station + cycleway + waterfront` is *high-appreciation*.
2. **Profile Mapping**:
   * **Young Professionals:** Value `cycleway`, `coworking`, `specialty cafes`, `metro`.
   * **High Net Worth / Luxury:** Value `waterfront`, `tennis/padel`, `marinas`, `tree canopy`.
   * **Families:** Value `dog_parks`, `libraries`, `pedestrian_zones`, `playgrounds`.