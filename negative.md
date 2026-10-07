In spatial econometrics and real estate valuation (hedonic pricing models), features that depreciate an area are known as **negative externalities** or **environmental disamenities**. 

When extracting signals from OpenStreetMap (OSM), these features can be grouped by the specific mechanism of nuisance or depreciation they introduce:

---

### 1. Acoustic & Atmospheric Pollution (Noise, Exhaust, Vibration)
Heavy transportation corridors directly lower residential quality of life through high decibels and particulate emissions.

* **Heavy Road Corridors**:
  * `highway=motorway`, `highway=trunk` (High-speed traffic noise, nitrogen oxides, microplastics from tires).
  * `highway=motorway_junction` / `highway=services` (Congestion, engine idling, heavy truck traffic).
* **Rail Corridors & Operations**:
  * `railway=rail` (Particularly freight rail with ground vibrations and intermittent high decibel noise).
  * `railway=yard`, `railway=marshalling_yard` (24/7 shunting, braking screeches, and bright industrial floodlighting).
* **Aviation**:
  * `aeroway=aerodrome`, `aeroway=runway`, `aeroway=helipad` (Acoustic footprint under departure/approach corridors; structural height restrictions).

---

### 2. Environmental, Odor & Toxic Risks (Health Hazards)
Proximity to odor-emitting, toxic, or hazardous operations carries strong price discounts and insurance liabilities.

* **Waste Management**:
  * `landuse=landfill` (Odor, vermin, leachate stigma).
  * `amenity=waste_transfer_station`, `amenity=waste_disposal` (Heavy truck turnover, odor, noise).
  * `man_made=wastewater_plant` (Pervasive odor radius depending on prevailing winds).
* **Heavy Industrial & Refining**:
  * `landuse=industrial` with sub-tags: `industrial=chemical`, `industrial=refinery`, `industrial=heavy`.
  * `man_made=chimney`, `man_made=flare`, `man_made=storage_tank` (Visual reminders of hazard, emission plumes, industrial noise).
* **Resource Extraction**:
  * `landuse=quarry`, `man_made=mineshaft` (Blasting shockwaves, heavy dust, truck convoys).

---

### 3. Visual Blight & Electromagnetic Stigma
Features that are visually intrusive, obscure sightlines, or evoke health-risk anxieties (whether scientifically grounded or perceived by buyers).

* **Power Transmission**:
  * `power=line` (High-voltage overhead lines), `power=tower`, `power=substation` (Buzzing noise, perceived electromagnetic fields, aesthetic obstruction).
* **Telecommunications**:
  * `man_made=mast`, `man_made=communications_tower` (Aesthetic degradation, flashing aircraft beacons).
* **Scrap & Junkyards**:
  * `landuse=scrapyard` (Visual blight, rust, fire risk, vermin).

---

### 4. Perceived Safety Risks & Institutional Stigma
Facilities associated with security concerns or undesirable social presence.

* **Correctional Facilities**:
  * `amenity=prison` (Security perimeter stigma, searchlights, transport sirens).
* **Nighttime Disturbance (Residential Context)**:
  * `amenity=nightclub`, `amenity=stripclub`, `amenity=bar` (Clustering can cause late-night rowdiness, vandalism, street parking congestion).

---

### 5. Urban Blight, Decay & Abandonment
Physical decay strongly correlates with disinvestment, safety risks, and crime perception ("Broken Windows" theory).

* **Derelict Infrastructure**:
  * `abandoned:building=yes`, `disused:landuse=industrial`
  * `building=ruins`, `historic=ruins` (when not maintained as heritage sites).
  * `landuse=brownfield` (Potentially contaminated land awaiting remediation).

---

### 6. Psychological & Cultural Taboos
In many cultures and property markets, proximity to death or funeral infrastructure creates strong psychological disamenities.

* `landuse=cemetery` (Can decrease valuation significantly in certain Asian and Latin American markets, though occasionally neutral or positive in dense Western cities due to guaranteed green open space).
* `amenity=crematorium`, `amenity=mortuary` (Traffic from funeral processions, smoke/ash perception).

---

### Important Methodological Nuances to Reason About

1. **The "Dual Nature" of Amenities (Accessibility vs. Nuisance)**:
   * A `highway=motorway` is an asset at 1.5 km (quick commute access), but a strong liability at 50 meters (noise and pollution). Any depreciation model needs non-linear distance decay functions (buffer zones or Gaussian decay).
2. **Asset Class Dependency**:
   * What depreciates a **residential property** (e.g., proximity to `landuse=industrial` or `highway=motorway`) may **appreciate a logistics warehouse or retail gym** due to highway accessibility and loading dock feasibility.
3. **Density & Urban Fabric**:
   * In dense metro areas, a bar or train line is often accepted as part of urban vibrancy; in suburban/high-end residential neighborhoods, the same feature introduces severe price penalties.
