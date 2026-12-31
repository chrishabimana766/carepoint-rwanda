from pathlib import Path
import os
import json
import html
import urllib.request
import urllib.error

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

# =========================================================
# CAREPOINT — RWANDA HEALTHCARE INFORMATION PLATFORM
# =========================================================

st.set_page_config(
    page_title="CarePoint | Rwanda Healthcare",
    page_icon="🏥",
    layout="wide",
    initial_sidebar_state="expanded",
)

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"

CHARCOAL = "#242424"
IVORY = "#F7F3EA"
TERRACOTTA = "#A94F30"
GOLD = "#C49A52"
GREEN = "#315C48"

# Official source portals. These are links to source libraries,
# not claims that every page has already been imported into the AI knowledge base.
OFFICIAL_SOURCES = [
    {
        "name": "Rwanda Ministry of Health (MINISANTE) — Guidelines and Protocols",
        "url": "https://www.moh.gov.rw/guidelines-protocols",
        "scope": "Rwanda national health guidelines and protocols",
    },
    {
        "name": "Rwanda Ministry of Health — Publications",
        "url": "https://www.moh.gov.rw/publications",
        "scope": "Policies, strategies, reports and scientific publications",
    },
    {
        "name": "Rwanda Biomedical Centre (RBC) — Guidelines",
        "url": "https://rbc.gov.rw/wp/category/guidelines/",
        "scope": "Rwanda public-health guidelines",
    },
    {
        "name": "Rwanda Public Health Bulletin",
        "url": "https://rbc.gov.rw/publichealthbulletin/",
        "scope": "Peer-reviewed public-health research and reports",
    },
    {
        "name": "World Health Organization (WHO) — Guidelines",
        "url": "https://www.who.int/publications/who-guidelines",
        "scope": "Evidence-based global health recommendations",
    },
    {
        "name": "WHO — Rwanda Country Information",
        "url": "https://www.who.int/countries/rwa/",
        "scope": "WHO country profile, publications and health updates",
    },
]

# =========================================================
# VISUAL DESIGN
# =========================================================

st.markdown(
    """
    <style>
    .stApp { background: #F7F3EA; color: #242424; }
    [data-testid="stSidebar"] { background: #242424; }
    [data-testid="stSidebar"] * { color: #F7F3EA !important; }
    h1, h2, h3 { color: #242424; }
    [data-testid="stMetric"] {
        background: #FFFFFF; padding: 15px; border-radius: 12px;
        border-left: 4px solid #A94F30;
    }
    [data-testid="stChatMessage"] {
        border: 1px solid #E5D8C4; border-radius: 12px;
    }
    .stButton > button, .stLinkButton > a {
        border-radius: 9px; border-color: #A94F30;
    }
    .cp-hero {
        background: linear-gradient(120deg, #242424 0%, #315C48 100%);
        color: #F7F3EA; padding: 2rem; border-radius: 17px;
        border-left: 7px solid #C49A52; margin-bottom: 1rem;
    }
    .cp-hero h1 { color: #F7F3EA !important; margin: 0 0 .4rem 0; }
    .cp-hero p { color: #F7F3EA !important; margin: .25rem 0; }
    .cp-note {
        background: #EFE5D5; border-left: 4px solid #A94F30;
        padding: .85rem 1rem; border-radius: 8px;
    }
    .cp-kicker {
        color: #A94F30; font-weight: 700; letter-spacing: .08em;
        text-transform: uppercase; font-size: .78rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# =========================================================
# DATA HELPERS
# =========================================================

@st.cache_data
def read_csv_safely(path_string):
    return pd.read_csv(path_string, low_memory=False)


@st.cache_data
def load_data():
    facilities_path = DATA / "facilities" / "Facilities_Public.csv"
    medicine_path = DATA / "medicine" / "Rwanda_FDA_Medicine_200_Records.csv"
    education_path = DATA / "health_education" / "Health_Education.csv"

    facilities = read_csv_safely(str(facilities_path))
    medicines = read_csv_safely(str(medicine_path))
    education = read_csv_safely(str(education_path))
    return facilities, medicines, education


def matching_column(frame, choices):
    lookup = {str(c).strip().lower(): c for c in frame.columns}
    for choice in choices:
        if choice.strip().lower() in lookup:
            return lookup[choice.strip().lower()]
    return None


def text_value(value):
    if pd.isna(value):
        return ""
    return str(value).strip()


def safe_secrets_value(key_name):
    try:
        return st.secrets.get(key_name, "")
    except Exception:
        return ""


def maps_key():
    # This browser key is visible to website visitors after the map loads.
    # Restrict it in Google Cloud by HTTP referrer and API.
    return safe_secrets_value("GOOGLE_MAPS_API_KEY")


def get_facility_columns(frame):
    return {
        "name": matching_column(frame, ["name", "facility_name", "hospital_name"]),
        "province": matching_column(frame, ["province_name", "province"]),
        "district": matching_column(frame, ["district_name", "district"]),
        "sector": matching_column(frame, ["sector_name", "sector"]),
        "cell": matching_column(frame, ["cell_name", "cell"]),
        "village": matching_column(frame, ["village_name", "village"]),
        "category": matching_column(frame, ["category", "facility_type", "type"]),
        "ownership": matching_column(
            frame, ["ownership_status", "ownership", "owner", "ownership_type"]
        ),
        "latitude": matching_column(
            frame, ["latitude", "lat", "gps_latitude", "y_coordinate", "y"]
        ),
        "longitude": matching_column(
            frame, ["longitude", "lon", "lng", "gps_longitude", "x_coordinate", "x"]
        ),
        "phone": matching_column(frame, ["phone", "telephone", "phone_number", "contact"]),
        "address": matching_column(frame, ["address", "physical_address"]),
    }


def valid_facility_coordinates(frame, columns):
    lat_col, lon_col = columns["latitude"], columns["longitude"]
    if not lat_col or not lon_col:
        return pd.DataFrame()
    mapped = frame.copy()
    mapped["_cp_lat"] = pd.to_numeric(mapped[lat_col], errors="coerce")
    mapped["_cp_lon"] = pd.to_numeric(mapped[lon_col], errors="coerce")
    mapped = mapped.dropna(subset=["_cp_lat", "_cp_lon"])
    # Rwanda bounding box used only to reject obviously invalid coordinates.
    mapped = mapped[
        mapped["_cp_lat"].between(-5.0, 0.0)
        & mapped["_cp_lon"].between(28.0, 31.0)
    ]
    return mapped


def official_documents_context(question, max_chars=9000):
    """
    Load owner-reviewed text/Markdown files placed in data/official_sources.
    Include a source title and URL in each file, ideally at the top.
    No document is assumed to exist until it is actually added.
    """
    folder = DATA / "official_sources"
    if not folder.exists():
        return ""
    terms = [w.lower() for w in question.split() if len(w) > 3]
    found = []
    for path in sorted(folder.glob("*")):
        if path.suffix.lower() not in {".txt", ".md"}:
            continue
        try:
            content = path.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        if not content.strip():
            continue
        if not terms or any(term in content.lower() for term in terms):
            found.append(f"OFFICIAL REFERENCE FILE: {path.name}\n{content[:3500]}")
        if sum(len(item) for item in found) >= max_chars:
            break
    return "\n\n".join(found)[:max_chars]


def carepoint_data_context(question, facilities, medicines, education):
    terms = [w.lower() for w in question.split() if len(w) > 3][:10]
    chunks = []
    if facilities is not None and not facilities.empty and terms:
        cols = get_facility_columns(facilities)

        searchable = [
            c for c in [
                cols["name"],
                cols["district"],
                cols["sector"],
                cols["category"],
                cols["ownership"]
            ]
            if c and c in facilities.columns
        ]

        mask = pd.Series(False, index=facilities.index)

        for col in searchable:
            values = facilities[col].fillna("").astype(str).str.lower()
            column_mask = values.apply(
                lambda value: any(term in value for term in terms)
            )
            mask = mask | column_mask

        matches = facilities[mask].head(8)

        if not matches.empty:
            chunks.append(
                "CAREPOINT FACILITY RECORDS (directory information only):\n"
                + matches.to_string(index=False)
            )

    if medicines is not None and not medicines.empty and terms:
        searchable = medicines.fillna("").astype(str).agg(" ".join, axis=1).str.lower()
        mask = searchable.apply(
            lambda value: any(term in value for term in terms)
        )
        matches = medicines[mask].head(5)

        if not matches.empty:
            chunks.append(
                "RWANDA FDA REGISTER MATCHES (registration details only):\n"
                + matches.to_string(index=False)
            )

    if education is not None and not education.empty and terms:
        searchable = education.fillna("").astype(str).agg(" ".join, axis=1).str.lower()
        mask = searchable.apply(
            lambda value: any(term in value for term in terms)
        )
        matches = education[mask].head(5)

        if not matches.empty:
            chunks.append(
                "CAREPOINT HEALTH EDUCATION RECORDS:\n"
                + matches.to_string(index=False)
            )

    official_text = official_documents_context(question)

    if official_text:
        chunks.append(
            "LOADED OFFICIAL REFERENCE EXCERPTS:\n" + official_text
        )

    return "\n\n".join(chunks)[:14000]

    if not facilities.empty and terms:
        cols = get_facility_columns(facilities)
        searchable = [c for c in [cols["name"], cols["district"], cols["sector"],
                                  cols["category"], cols["ownership"]] if c]
        mask = pd.Series(False, index=facilities.index)
        for col in searchable:
            mask = mask | facilities[col].astype(str).apply(
                lambda value: any(term in value.lower() for term in terms)
            )
        matches = facilities[mask].head(8)
        if not matches.empty:
            chunks.append(
                "CAREPOINT FACILITY RECORDS (directory information only):\n"
                + matches.to_string(index=False)
            )

    if not medicines.empty and terms:
        searchable = medicines.astype(str).agg(" ".join, axis=1)
        mask = searchable.apply(lambda value: any(term in value.lower() for term in terms))
        matches = medicines[mask].head(5)
        if not matches.empty:
            chunks.append(
                "RWANDA FDA REGISTER MATCHES (registration details only):\n"
                + matches.to_string(index=False)
            )

    if not education.empty and terms:
        searchable = education.astype(str).agg(" ".join, axis=1)
        mask = searchable.apply(lambda value: any(term in value.lower() for term in terms))
        matches = education[mask].head(5)
        if not matches.empty:
            chunks.append(
                "CAREPOINT HEALTH EDUCATION RECORDS:\n"
                + matches.to_string(index=False)
            )

    official_text = official_documents_context(question)
    if official_text:
        chunks.append("LOADED OFFICIAL REFERENCE EXCERPTS:\n" + official_text)

    return "\n\n".join(chunks)[:14000]



def local_translate(text, language):
    """Limited offline glossary translation; not suitable for critical medical instructions."""
    glossary = {
        "Kinyarwanda": {
            "health": "ubuzima", "hospital": "ibitaro", "health centre": "ikigo nderabuzima",
            "doctor": "muganga", "medicine": "umuti", "pregnancy": "inda",
            "baby": "uruhinja", "child": "umwana", "water": "amazi",
            "malaria": "malariya", "vaccination": "ikingira", "vaccine": "urukingo",
            "fever": "umuriro", "pain": "ububabare", "emergency": "ibyihutirwa",
        },
        "French": {
            "health": "santé", "hospital": "hôpital", "health centre": "centre de santé",
            "doctor": "médecin", "medicine": "médicament", "pregnancy": "grossesse",
            "baby": "bébé", "child": "enfant", "water": "eau", "malaria": "paludisme",
            "vaccination": "vaccination", "vaccine": "vaccin", "fever": "fièvre",
            "pain": "douleur", "emergency": "urgence",
        },
        "English": {}
    }
    if language == "English":
        return text
    result = text
    for source in sorted(glossary.get(language, {}), key=len, reverse=True):
        target = glossary[language][source]
        result = result.replace(source, target).replace(source.title(), target.title())
    return result


def local_health_answer(user_text, language, context, facilities, medicines, education):
    """Searches local CarePoint records. It does not diagnose or recommend treatment."""
    q = user_text.lower()
    if language == "Kinyarwanda":
        intro = "### Igisubizo cya CarePoint"
        no_match = "Nta makuru ahagije ajyanye n'iki kibazo nabonye mu bubiko bwa CarePoint. Reba amasoko yemewe cyangwa ubaze inzobere mu buzima."
        urgent = "Niba ufite ibimenyetso bikomeye cyangwa ikibazo cyihutirwa, shaka ubufasha kwa muganga vuba."
        disclaimer = "**Icyitonderwa:** Aya ni amakuru rusange, si isuzuma cyangwa ubuvuzi. Ntutangire cyangwa ngo uhagarike umuti utabanje kugisha inama inzobere mu buzima."
    elif language == "French":
        intro = "### Réponse de CarePoint"
        no_match = "La base de données actuelle de CarePoint ne contient pas assez d'informations vérifiées. Consultez les sources officielles ou un professionnel de santé."
        urgent = "En cas de signes graves ou d'urgence, demandez rapidement des soins médicaux."
        disclaimer = "**Important :** Ces informations sont générales, pas un diagnostic ni un traitement. Ne commencez, n'arrêtez ou ne modifiez aucun médicament sans avis professionnel."
    else:
        intro = "### CarePoint answer"
        no_match = "CarePoint's current local library does not contain enough verified information to answer this question. Check the official sources listed in the app or ask a qualified health professional."
        urgent = "For severe symptoms or an urgent concern, seek prompt help from a qualified health professional or emergency service."
        disclaimer = "**Important:** This is general educational information, not a diagnosis or treatment plan. Do not start, stop or change medicines based on this response."

    out = [intro]
    if not facilities.empty and any(w in q for w in [
        "hospital", "health centre", "health center", "clinic", "facility",
        "ibitaro", "ikigo nderabuzima", "hôpital", "centre de santé", "find a"
    ]):
        cols = get_facility_columns(facilities)
        searchable = [cols[k] for k in ["name", "district", "category", "ownership"] if cols.get(k)]
        terms = [w for w in q.replace(",", " ").split() if len(w) > 3]
        mask = pd.Series(False, index=facilities.index)
        for col in searchable:
            mask |= facilities[col].astype(str).str.lower().apply(lambda v: any(t in v for t in terms))
        found = facilities[mask].head(8)
        if found.empty and any(w in q for w in ["hospital", "ibitaro", "hôpital"]):
            found = facilities.head(8)
        if not found.empty:
            show = [cols[k] for k in ["name", "district", "category", "ownership"] if cols.get(k)]
            out.append("#### Matching CarePoint facility records\n" + found[show].fillna("").to_markdown(index=False))
            out.append("These are directory records only. Confirm services, location and opening status with the facility before travelling.")

    if not medicines.empty and any(w in q for w in ["medicine", "medication", "drug", "umuti", "médicament"]):
        terms = [w for w in q.split() if len(w) > 3]
        combined = medicines.astype(str).agg(" ".join, axis=1).str.lower()
        found = medicines[combined.apply(lambda v: any(t in v for t in terms))].head(6)
        if not found.empty:
            out.append("#### Rwanda FDA register matches (registration information only)\n" + found.fillna("").to_markdown(index=False))
        else:
            out.append("No matching record was found in the currently loaded CarePoint medicine register.")
        out.append("A register entry does not establish whether a medicine is suitable for you or currently available. Ask a qualified health professional or pharmacist.")

    if not education.empty:
        terms = [w for w in q.split() if len(w) > 3]
        combined = education.astype(str).agg(" ".join, axis=1).str.lower()
        found = education[combined.apply(lambda v: any(t in v for t in terms))].head(4)
        if not found.empty:
            out.append("#### Related CarePoint health education\n" + found.fillna("").to_string(index=False))

    if context:
        out.append(
        ""#### Additional information\n"
        "Relevant records were checked in the CarePoint database. "
        "Please use the matching records above and verify details with the relevant official source."
    )
    if len(out) == 1:
        out.append(no_match)
    out.extend([urgent, disclaimer])
    answer = "\n\n".join(out)
    if language != "English":
        answer = local_translate(answer, language)
        answer += "\n\n*Offline translation uses a limited glossary and may be incomplete. Verify important medical instructions with a qualified translator or health professional.*"
    return answer


def call_carepoint_ai(user_text, language, context, facilities=None, medicines=None,
                      education=None, task="health"):
    """Offline replacement for the paid API dependency."""
    if task == "translate":
        return local_translate(user_text, language), None
    return local_health_answer(
        user_text, language, context,
        facilities if facilities is not None else pd.DataFrame(),
        medicines if medicines is not None else pd.DataFrame(),
        education if education is not None else pd.DataFrame()
    ), None


# =========================================================
# LOAD DATA
# =========================================================

try:
    facilities, medicines, education = load_data()
    data_ready = True
    load_error = ""
except Exception as error:
    facilities = pd.DataFrame()
    medicines = pd.DataFrame()
    education = pd.DataFrame()
    data_ready = False
    load_error = str(error)

# =========================================================
# NAVIGATION
# =========================================================

st.sidebar.markdown("## 🏥 CAREPOINT")
st.sidebar.caption("Connecting People to Better Healthcare.")
st.sidebar.divider()

page = st.sidebar.radio(
    "MAIN MENU",
    [
        "Home",
        "Find Hospitals",
        "Healthcare Map",
        "CarePoint AI Assistant",
        "Language Translator",
        "Medicine Register",
        "Health Education",
        "Maternal Health",
        "Official Health Sources",
        "About CarePoint",
    ],
)

st.sidebar.divider()
st.sidebar.caption("Rwanda Healthcare Information and Access Platform")

if not data_ready:
    st.error("Some CarePoint data could not be loaded. Check the data folder and filenames.")
    st.code(load_error)

# =========================================================
# HOME
# =========================================================

if page == "Home":
    st.markdown(
        """
        <div class="cp-hero">
            <div class="cp-kicker" style="color:#C49A52">RWANDA HEALTHCARE INFORMATION PLATFORM</div>
            <h1>Welcome to CarePoint</h1>
            <p><strong>Connecting People to Better Healthcare.</strong></p>
            <p>Find healthcare facilities, explore registered medicine information,
            access trusted health education and communicate across languages.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if data_ready:
        c1, c2, c3 = st.columns(3)
        c1.metric("Facility Records", f"{len(facilities):,}")
        c2.metric("Medicine Records", f"{len(medicines):,}")
        c3.metric("Education Topics", f"{len(education):,}")

    st.subheader("Explore CarePoint")
    cards = st.columns(3)
    with cards[0]:
        st.markdown("### 🏥 Find Hospitals")
        st.write("Search facilities across Rwanda by district, ownership and name.")
    with cards[1]:
        st.markdown("### 🗺️ Healthcare Map")
        st.write("Explore facilities with valid geographic coordinates.")
    with cards[2]:
        st.markdown("### 🤖 CarePoint AI")
        st.write("Ask general health-information and CarePoint navigation questions.")
    cards2 = st.columns(3)
    with cards2[0]:
        st.markdown("### 🌐 Language Translator")
        st.write("Translate health information between English, Kinyarwanda and French.")
    with cards2[1]:
        st.markdown("### 💊 Medicine Register")
        st.write("Explore the Rwanda FDA registration dataset.")
    with cards2[2]:
        st.markdown("### 📚 Health Education")
        st.write("Read educational topics and follow their original sources.")

    st.markdown(
        '<div class="cp-note">CarePoint provides information and navigation support. '
        'It does not replace a qualified health professional.</div>',
        unsafe_allow_html=True,
    )

# =========================================================
# FIND HOSPITALS
# =========================================================

elif page == "Find Hospitals":
    st.title("Find Healthcare Facilities")
    st.write("Search the facility records currently included in CarePoint.")

    if data_ready:
        cols = get_facility_columns(facilities)
        f1, f2, f3 = st.columns(3)

        if cols["district"]:
            districts = sorted(facilities[cols["district"]].dropna().astype(str).unique())
        else:
            districts = []

        with f1:
            district = st.selectbox("District", ["All Districts"] + districts)
        with f2:
            ownership_values = (
                sorted(facilities[cols["ownership"]].dropna().astype(str).unique())
                if cols["ownership"] else []
            )
            ownership = st.selectbox("Ownership", ["All"] + ownership_values)
        with f3:
            category_values = (
                sorted(facilities[cols["category"]].dropna().astype(str).unique())
                if cols["category"] else []
            )
            category = st.selectbox("Facility category", ["All"] + category_values)

        search = st.text_input("Search facility name")
        result = facilities.copy()

        if cols["district"] and district != "All Districts":
            result = result[result[cols["district"]].astype(str) == district]
        if cols["ownership"] and ownership != "All":
            result = result[result[cols["ownership"]].astype(str) == ownership]
        if cols["category"] and category != "All":
            result = result[result[cols["category"]].astype(str) == category]
        if cols["name"] and search.strip():
            result = result[
                result[cols["name"]].astype(str).str.contains(
                    search.strip(), case=False, na=False, regex=False
                )
            ]

        st.metric("Matching facility records", f"{len(result):,}")

        display_cols = [
            cols[key] for key in ["name", "province", "district", "sector",
                                  "cell", "category", "ownership", "phone", "address"]
            if cols[key]
        ]
        if display_cols:
            st.dataframe(result[display_cols], use_container_width=True, hide_index=True)
        else:
            st.warning("Expected facility name/location columns were not detected.")
            st.dataframe(result, use_container_width=True, hide_index=True)

        st.caption(
            "The filters reflect the values in the source dataset. Missing or unclear "
            "ownership labels are not automatically reclassified."
        )

# =========================================================
# HEALTHCARE MAP
# =========================================================

elif page == "Healthcare Map":
    st.title("CarePoint Healthcare Map")
    st.write("Explore facilities with valid coordinates in the CarePoint dataset.")

    if data_ready:
        cols = get_facility_columns(facilities)
        if not cols["latitude"] or not cols["longitude"]:
            st.warning(
                "The facility file does not currently expose recognizable latitude "
                "and longitude columns. We must confirm the coordinate column names "
                "before placing facilities on a map. CarePoint will not guess locations."
            )
        else:
            map_frame = valid_facility_coordinates(facilities, cols)
            if cols["district"]:
                districts = sorted(map_frame[cols["district"]].dropna().astype(str).unique())
            else:
                districts = []

            selected_district = st.selectbox(
                "Filter map by district", ["All Districts"] + districts
            )
            if cols["district"] and selected_district != "All Districts":
                map_frame = map_frame[
                    map_frame[cols["district"]].astype(str) == selected_district
                ]

            st.metric("Facilities with valid mapped coordinates", f"{len(map_frame):,}")

            if map_frame.empty:
                st.info("No facilities with valid coordinates match this filter.")
            else:
                name_col = cols["name"]
                ownership_col = cols["ownership"]
                marker_records = []
                for _, row in map_frame.iterrows():
                    label = text_value(row[name_col]) if name_col else "Healthcare facility"
                    district_name = (
                        text_value(row[cols["district"]]) if cols["district"] else ""
                    )
                    ownership_name = (
                        text_value(row[ownership_col]) if ownership_col else ""
                    )
                    marker_records.append({
                        "lat": float(row["_cp_lat"]),
                        "lng": float(row["_cp_lon"]),
                        "name": label,
                        "district": district_name,
                        "ownership": ownership_name,
                    })

                key = maps_key()
                if key:
                    # The Maps JavaScript key is delivered to the browser.
                    # Restrict it by HTTP referrer and Maps JavaScript API in Google Cloud.
                    marker_json = json.dumps(marker_records, ensure_ascii=True).replace(
                        "<", "\\u003c"
                    )
                    map_html = f"""
                    <div id="carepoint-map" style="width:100%;height:560px;border-radius:14px;"></div>
                    <script>
                    const carepointFacilities = {marker_json};
                    function initCarePointMap() {{
                        const map = new google.maps.Map(document.getElementById("carepoint-map"), {{
                            center: {{lat: -1.9403, lng: 29.8739}},
                            zoom: 8,
                            mapTypeControl: true,
                            streetViewControl: false,
                            fullscreenControl: true
                        }});
                        const bounds = new google.maps.LatLngBounds();
                        const info = new google.maps.InfoWindow();
                        carepointFacilities.forEach((facility) => {{
                            const isPrivate = /private/i.test(facility.ownership);
                            const marker = new google.maps.Marker({{
                                position: {{lat: facility.lat, lng: facility.lng}},
                                map: map,
                                title: facility.name,
                                icon: {{
                                    path: google.maps.SymbolPath.CIRCLE,
                                    scale: 7,
                                    fillColor: isPrivate ? "#A94F30" : "#315C48",
                                    fillOpacity: 1,
                                    strokeColor: "#F7F3EA",
                                    strokeWeight: 2
                                }}
                            }});
                            marker.addListener("click", () => {{
                                const content = "<strong>" + escapeHtml(facility.name) +
                                    "</strong><br>" + escapeHtml(facility.district) +
                                    "<br>" + escapeHtml(facility.ownership);
                                info.setContent(content);
                                info.open(map, marker);
                            }});
                            bounds.extend(marker.getPosition());
                        }});
                        if (carepointFacilities.length > 0) map.fitBounds(bounds);
                    }}
                    function escapeHtml(value) {{
                        return String(value || "").replace(/[&<>"']/g, (char) => ({{
                            "&": "&amp;", "<": "&lt;", ">": "&gt;",
                            '"': "&quot;", "'": "&#039;"
                        }}[char]));
                    }}
                    </script>
                    <script async defer
                      src="https://maps.googleapis.com/maps/api/js?key={html.escape(key)}&callback=initCarePointMap">
                    </script>
                    """
                    components.html(map_html, height=580, scrolling=False)
                    st.caption(
                        "Map markers are based only on coordinates in the CarePoint dataset. "
                        "Green indicates records not labelled private; terracotta indicates "
                        "records whose ownership text contains 'private'."
                    )
                else:
                    st.info(
                        "Google Maps is not configured yet. Showing a coordinate preview "
                        "below. Add GOOGLE_MAPS_API_KEY to Streamlit Secrets to enable "
                        "the interactive Google map."
                    )
                    st.map(
                        map_frame[["_cp_lat", "_cp_lon"]].rename(
                            columns={"_cp_lat": "lat", "_cp_lon": "lon"}
                        )
                    )

                facility_names = []
                if name_col:
                    facility_names = map_frame[name_col].fillna("").astype(str).tolist()
                if facility_names:
                    selected_name = st.selectbox(
                        "Choose a facility for directions", facility_names
                    )
                    selected_rows = map_frame[
                        map_frame[name_col].astype(str) == selected_name
                    ]
                    if not selected_rows.empty:
                        chosen = selected_rows.iloc[0]
                        destination = f"{chosen['_cp_lat']},{chosen['_cp_lon']}"
                        directions_url = (
                            "https://www.google.com/maps/dir/?api=1&destination="
                            + destination
                        )
                        st.link_button("Get directions in Google Maps", directions_url)

# =========================================================
# CAREPOINT AI ASSISTANT
# =========================================================

elif page == "CarePoint AI Assistant":
    st.title("CarePoint AI Healthcare Assistant")
    st.write(
        "Search CarePoint's local facility, medicine and health-education records. "
        "This offline assistant does not require an OpenAI API key."
    )
    st.info(
        "This offline assistant searches the records included in CarePoint. It does not "
        "diagnose, prescribe, or replace qualified medical care. Kinyarwanda and French "
        "support uses a limited glossary and may be incomplete."
    )

    language = st.selectbox(
        "Answer language", ["English", "Kinyarwanda", "French"], key="assistant_language"
    )

    if "carepoint_chat" not in st.session_state:
        st.session_state.carepoint_chat = []

    for message in st.session_state.carepoint_chat:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    question = st.chat_input("Ask CarePoint a question...")
    if question:
        st.session_state.carepoint_chat.append({"role": "user", "content": question})
        with st.chat_message("user"):
            st.markdown(question)

        context = ""
        if data_ready:
            context = carepoint_data_context(
                question, facilities, medicines, education
            )
        with st.chat_message("assistant"):
            with st.spinner("CarePoint is preparing an answer..."):
                answer, error = call_carepoint_ai(
                    question, language, context,
                    facilities=facilities if data_ready else pd.DataFrame(),
                    medicines=medicines if data_ready else pd.DataFrame(),
                    education=education if data_ready else pd.DataFrame(),
                    task="health"
                )
                if answer:
                    st.markdown(answer)
                    st.session_state.carepoint_chat.append(
                        {"role": "assistant", "content": answer}
                    )
                else:
                    st.warning(error)
                    st.session_state.carepoint_chat.append(
                        {"role": "assistant", "content": error}
                    )

    if st.button("Clear AI conversation"):
        st.session_state.carepoint_chat = []
        st.rerun()

    with st.expander("How CarePoint AI uses trusted sources"):
        st.write(
            "CarePoint can use local facility, medicine and health-education records. "
            "It can also retrieve text from reviewed .txt or .md documents placed in "
            "data/official_sources. The official websites below are source portals; "
            "a link alone does not mean a guideline has been imported into the AI."
        )
        for source in OFFICIAL_SOURCES:
            st.markdown(f"- [{source['name']}]({source['url']}) — {source['scope']}")

# =========================================================
# LANGUAGE TRANSLATOR
# =========================================================

elif page == "Language Translator":
    st.title("CarePoint Language Translator")
    st.write(
        "Translate health information between English, Kinyarwanda and French."
    )
    st.info(
        "Offline translation uses a small built-in glossary, not a full language model. "
        "It may leave sentences partly untranslated. Verify medical instructions with a "
        "qualified translator or health professional."
    )

    target_language = st.selectbox(
        "Translate into",
        ["English", "Kinyarwanda", "French"],
        key="translator_target",
    )
    source_text = st.text_area(
        "Enter text to translate",
        height=190,
        placeholder="Paste the text you want translated here...",
    )

    if st.button("Translate text", type="primary", disabled=not source_text.strip()):
        with st.spinner("Translating..."):
            translation, error = call_carepoint_ai(
                source_text.strip(),
                target_language,
                context="",
                task="translate",
            )
        if translation:
            st.subheader("Translation")
            st.text_area("Translated text", value=translation, height=220)
        else:
            st.error(error)

# =========================================================
# MEDICINE REGISTER
# =========================================================

elif page == "Medicine Register":
    st.title("Rwanda FDA Medicine Register")
    st.info(
        "This section displays registration information only. Registration does not "
        "confirm current stock or that a medicine is suitable for a particular person. "
        "CarePoint does not prescribe medicines."
    )

    if data_ready:
        brand_col = matching_column(medicines, ["Brand Name", "brand_name"])
        generic_col = matching_column(medicines, ["Generic Name", "generic_name"])
        search = st.text_input("Search medicine or generic name")
        result = medicines.copy()

        if search.strip():
            search_cols = [c for c in [brand_col, generic_col] if c]
            if search_cols:
                mask = pd.Series(False, index=result.index)
                for col in search_cols:
                    mask = mask | result[col].astype(str).str.contains(
                        search.strip(), case=False, na=False, regex=False
                    )
                result = result[mask]
            else:
                st.warning("Medicine name columns were not found.")

        st.metric("Records found", f"{len(result):,}")
        st.dataframe(result, use_container_width=True, hide_index=True)

# =========================================================
# HEALTH EDUCATION
# =========================================================

elif page == "Health Education":
    st.title("Health Education")
    if data_ready:
        title_col = matching_column(education, ["title"])
        summary_col = matching_column(education, ["summary", "information", "content"])
        source_col = matching_column(education, ["source"])
        date_col = matching_column(education, ["date", "publication_date"])
        url_col = matching_column(education, ["url", "link"])

        if not title_col:
            st.warning("The education dataset does not contain a recognizable title column.")
            st.dataframe(education, use_container_width=True, hide_index=True)
        else:
            for _, item in education.iterrows():
                with st.expander(text_value(item[title_col]) or "Health topic"):
                    if summary_col:
                        st.write(text_value(item[summary_col]))
                    if source_col:
                        st.caption("Source: " + text_value(item[source_col]))
                    if date_col:
                        st.caption("Date: " + text_value(item[date_col]))
                    if url_col:
                        url = text_value(item[url_col])
                        if url.startswith("https://"):
                            st.link_button("Open original source", url)

# =========================================================
# MATERNAL HEALTH — PRESERVED FROM THE USER'S ORIGINAL APP
# =========================================================

elif page == "Maternal Health":

    st.title("Pregnancy and Maternal Health")

    st.info(
        "Educational information only. This section does not "
        "replace advice and care from qualified health professionals."
    )

    file_path = os.path.join(
        str(ROOT), "data", "Maternal_Health.json"
    )

    try:
        with open(file_path, "r", encoding="utf-8") as file:
            topics = json.load(file)

        if not isinstance(topics, list):
            st.error("Maternal Health data must be a list of topics.")

        else:
            for topic in topics:

                if not isinstance(topic, dict):
                    continue

                title = topic.get(
                    "topic", "Maternal Health Topic"
                )

                with st.expander(title):

                    st.write(topic.get("information", ""))

                    st.caption(
                        "Source: " + str(topic.get("source", ""))
                    )

                    st.caption(
                        "Date: " + str(topic.get("date", ""))
                    )

                    url = topic.get("url", "")

                    if isinstance(url, str) and url.startswith("https://"):
                        st.link_button(
                            "Open original source", url
                        )

    except FileNotFoundError:
        st.error("Maternal Health data file was not found.")

    except json.JSONDecodeError:
        st.error("Maternal Health JSON file contains invalid data.")

    except Exception as error:
        st.error("Maternal health information could not be loaded.")
        st.caption(str(error))

# =========================================================
# OFFICIAL HEALTH SOURCES
# =========================================================

elif page == "Official Health Sources":
    st.title("Official Health Sources")
    st.write(
        "Use these official portals to find Rwanda-specific and international "
        "health guidance. Check the publication date and issuing institution."
    )
    for source in OFFICIAL_SOURCES:
        with st.container(border=True):
            st.markdown(f"**{source['name']}**")
            st.write(source["scope"])
            st.link_button("Open official source", source["url"])

    st.subheader("Add reviewed documents to CarePoint AI")
    st.write(
        "To make the AI answer from the actual wording of official guidance, "
        "place reviewed plain-text or Markdown extracts in "
        "`data/official_sources/`. Include the document title, issuing institution, "
        "publication/update date and original URL at the top of each file. "
        "Do not upload patient records or personal medical information."
    )

# =========================================================
# ABOUT
# =========================================================

elif page == "About CarePoint":
    st.title("About CarePoint")
    st.write("CarePoint — Connecting People to Better Healthcare.")
    st.write(
        "CarePoint is a Rwanda healthcare information and access platform designed "
        "to help people explore healthcare facilities, medicine registration "
        "information, trusted health education and official health resources."
    )
    st.caption(
        "Healthcare information should be confirmed with appropriate official "
        "sources and qualified professionals."
    )
