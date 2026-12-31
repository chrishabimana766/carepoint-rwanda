from pathlib import Path
import os
import json
import html
import urllib.request
import urllib.error
from datetime import date, datetime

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

# Modern Imigongo-inspired palette
PALETTES = {
    "Imigongo (default)": {
        "ivory": "#F7F3EA", "charcoal": "#242424",
        "terracotta": "#A94F30", "gold": "#C49A52", "green": "#315C48",
    },
    "Forest": {
        "ivory": "#F3F5EF", "charcoal": "#1E3028",
        "terracotta": "#A65A3A", "gold": "#C5A45D", "green": "#386B50",
    },
    "Warm earth": {
        "ivory": "#FAF1E5", "charcoal": "#352820",
        "terracotta": "#B45B3C", "gold": "#C89B4B", "green": "#52664A",
    },
}

# Official source portals. Links are not proof that a particular guideline
# has been imported into CarePoint's local AI reference library.
OFFICIAL_SOURCES = [
    {"name": "Rwanda Ministry of Health (MINISANTE) — Guidelines and Protocols",
     "url": "https://www.moh.gov.rw/guidelines-protocols",
     "scope": "Rwanda national health guidelines and protocols."},
    {"name": "Rwanda Ministry of Health — Publications",
     "url": "https://www.moh.gov.rw/publications",
     "scope": "Policies, strategies, reports and publications."},
    {"name": "Rwanda Biomedical Centre (RBC) — Guidelines",
     "url": "https://rbc.gov.rw/wp/category/guidelines/",
     "scope": "Rwanda public-health guidelines."},
    {"name": "Rwanda Public Health Bulletin",
     "url": "https://rbc.gov.rw/publichealthbulletin/",
     "scope": "Public-health research and reports."},
    {"name": "World Health Organization (WHO) — Guidelines",
     "url": "https://www.who.int/publications/who-guidelines",
     "scope": "International evidence-based health guidance."},
    {"name": "WHO — Rwanda Country Information",
     "url": "https://www.who.int/countries/rwa/",
     "scope": "WHO Rwanda country profile and publications."},
]

def secret(name, default=""):
    try:
        return st.secrets.get(name, default)
    except Exception:
        return default

def matching_column(frame, choices):
    lookup = {str(c).strip().lower(): c for c in frame.columns}
    for choice in choices:
        if choice.lower() in lookup:
            return lookup[choice.lower()]
    return None

def text_value(value):
    if pd.isna(value):
        return ""
    return str(value).strip()

def find_csv(candidates):
    """Find the first existing known filename under data/, regardless of folder case."""
    for candidate in candidates:
        matches = list(DATA.rglob(candidate))
        if matches:
            return matches[0]
    # Case-insensitive filename fallback
    wanted = {x.lower() for x in candidates}
    for path in DATA.rglob("*.csv"):
        if path.name.lower() in wanted:
            return path
    return None

@st.cache_data(show_spinner=False)
def read_csv(path_string):
    return pd.read_csv(path_string, low_memory=False)

def load_one_csv(candidates):
    path = find_csv(candidates)
    if path is None:
        return pd.DataFrame(), None
    try:
        return read_csv(str(path)), path
    except Exception as exc:
        return pd.DataFrame(), f"{path} — {exc}"

@st.cache_data(show_spinner=False)
def load_data():
    facilities, facilities_file = load_one_csv(["Facilities_Public.csv"])
    medicines, medicines_file = load_one_csv([
        "Rwanda_FDA_Medicines_200_Records.csv",
        "Rwanda_FDA_Medicine_200_Records.csv",
    ])
    education, education_file = load_one_csv(["Health_Education.csv"])
    return facilities, medicines, education, {
        "facilities": facilities_file, "medicines": medicines_file,
        "education": education_file,
    }

def get_facility_columns(frame):
    return {
        "name": matching_column(frame, ["name", "facility_name", "hospital_name"]),
        "province": matching_column(frame, ["province_name", "province"]),
        "district": matching_column(frame, ["district_name", "district"]),
        "sector": matching_column(frame, ["sector_name", "sector"]),
        "cell": matching_column(frame, ["cell_name", "cell"]),
        "category": matching_column(frame, ["category", "facility_type", "type"]),
        "ownership": matching_column(frame, ["ownership_status", "ownership", "owner", "ownership_type"]),
        "latitude": matching_column(frame, ["latitude", "lat", "gps_latitude", "map_latitude", "y_coordinate", "y"]),
        "longitude": matching_column(frame, ["longitude", "lon", "lng", "gps_longitude", "map_longitude", "x_coordinate", "x"]),
        "phone": matching_column(frame, ["phone", "telephone", "phone_number", "contact"]),
        "address": matching_column(frame, ["address", "physical_address"]),
    }

def valid_facility_coordinates(frame, cols):
    if not cols["latitude"] or not cols["longitude"]:
        return pd.DataFrame()
    out = frame.copy()
    out["_cp_lat"] = pd.to_numeric(out[cols["latitude"]], errors="coerce")
    out["_cp_lon"] = pd.to_numeric(out[cols["longitude"]], errors="coerce")
    out = out.dropna(subset=["_cp_lat", "_cp_lon"])
    return out[
        out["_cp_lat"].between(-5.0, 0.0)
        & out["_cp_lon"].between(28.0, 31.0)
    ]

def official_documents_context(question, max_chars=10000):
    folder = DATA / "official_sources"
    if not folder.exists():
        return ""
    terms = [w.lower() for w in question.split() if len(w) > 3]
    excerpts = []
    for path in sorted(folder.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in {".txt", ".md"}:
            continue
        try:
            body = path.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        if body.strip() and (not terms or any(t in body.lower() for t in terms)):
            excerpts.append(f"REFERENCE FILE: {path.name}\n{body[:4000]}")
        if sum(map(len, excerpts)) >= max_chars:
            break
    return "\n\n".join(excerpts)[:max_chars]

def dataframe_matches(frame, question, limit=20):
    if frame.empty:
        return frame
    terms = [w.lower() for w in question.split() if len(w) > 2]
    if not terms:
        return frame.head(limit)
    searchable = frame.fillna("").astype(str).agg(" ".join, axis=1).str.lower()
    mask = searchable.apply(lambda s: any(term in s for term in terms))
    result = frame[mask]
    return result.head(limit) if not result.empty else frame.head(0)

def carepoint_context(question, facilities, medicines, education):
    chunks = []
    if not facilities.empty:
        cols = get_facility_columns(facilities)
        # Facility-specific queries receive a broader name/location search.
        terms = [w.lower() for w in question.split() if len(w) > 2]
        searchable_cols = [cols[k] for k in ("name", "district", "sector", "category", "ownership") if cols[k]]
        if terms and searchable_cols:
            mask = pd.Series(False, index=facilities.index)
            for col in searchable_cols:
                mask |= facilities[col].fillna("").astype(str).str.lower().apply(
                    lambda value: any(term in value for term in terms)
                )
            found = facilities[mask].head(25)
        else:
            found = facilities.head(10)
        if not found.empty:
            chunks.append("CAREPOINT FACILITY DIRECTORY (records only):\n" + found.to_string(index=False))
    for label, frame, limit in [
        ("RWANDA FDA MEDICINE REGISTER (registration facts only)", medicines, 15),
        ("CAREPOINT HEALTH EDUCATION", education, 15),
    ]:
        found = dataframe_matches(frame, question, limit)
        if not found.empty:
            chunks.append(label + ":\n" + found.to_string(index=False))
    docs = official_documents_context(question)
    if docs:
        chunks.append("REVIEWED OFFICIAL DOCUMENT EXCERPTS:\n" + docs)
    return "\n\n".join(chunks)[:18000]

def call_ai(question, language, context="", task="health"):
    api_key = secret("OPENAI_API_KEY")
    if not api_key:
        return None, (
            "CarePoint AI is not connected. Add OPENAI_API_KEY in "
            "Streamlit Community Cloud → app settings → Secrets. "
            "Never put the key in app.py or share it in chat."
        )
    if task == "translate":
        system_text = (
            f"You are CarePoint's health-information translator. Translate into {language}. "
            "Preserve meaning, warnings, numbers, units, dates and medicine names. "
            "Do not add medical advice or facts. Explain ambiguity briefly."
        )
    else:
        system_text = f"""
You are CarePoint AI, an informational healthcare assistant for Rwanda.
Answer in {language}, clearly and respectfully.
Use only the supplied records for claims about facilities, medicine registration,
and CarePoint education topics. Prefer MINISANTE and RBC for Rwanda-specific
guidance and WHO for international guidance. Name a document and its URL only
when that information appears in the supplied text.
Official portal links alone do not prove a recommendation is in a guideline.
If no relevant official text is supplied, say the local reference library cannot
verify the detail. Never invent facilities, contacts, insurance contracts,
medicine approvals, stock, opening hours, citations or policy details.
Do not diagnose, prescribe, choose a medicine for a person, or tell someone to
start, stop or change a medicine. Explain that register entries are not personal
recommendations and do not confirm pharmacy stock.
For personal concerns, encourage speaking with a qualified health professional.
If the person has severe, rapidly worsening or urgent symptoms, advise urgent
professional care. Do not claim to be a clinician or emergency service.
Do not request names, ID numbers, exact addresses, patient files or other
unnecessary identifying information.
CAREPOINT DATA AND REVIEWED SOURCES:
{context if context else "No matching local records or reviewed official excerpts were found."}
"""
    payload = {
        "model": "gpt-4.1-mini",
        "messages": [
            {"role": "system", "content": system_text},
            {"role": "user", "content": question},
        ],
        "temperature": 0.2,
    }
    request = urllib.request.Request(
        "https://api.openai.com/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=45) as response:
            result = json.loads(response.read().decode("utf-8"))
        return result["choices"][0]["message"]["content"], None
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:500]
        return None, f"AI request failed. Check API access and key. {detail}"
    except Exception as exc:
        return None, f"AI service could not be reached: {exc}"

# Load datasets independently so one missing CSV does not hide all other sections.
facilities, facilities_file = load_one_csv(["Facilities_Public.csv"])
medicines, medicines_file = load_one_csv([
    "Rwanda_FDA_Medicines_200_Records.csv",
    "Rwanda_FDA_Medicine_200_Records.csv",
])
education, education_file = load_one_csv(["Health_Education.csv"])
data_files = {"Facilities": facilities_file, "Medicines": medicines_file, "Education": education_file}

# Theme selection
if "carepoint_theme" not in st.session_state:
    st.session_state.carepoint_theme = "Imigongo (default)"
palette_name = st.sidebar.selectbox(
    "Appearance", list(PALETTES), index=list(PALETTES).index(st.session_state.carepoint_theme)
)
st.session_state.carepoint_theme = palette_name
C = PALETTES[palette_name]
st.markdown(f"""
<style>
.stApp {{ background: radial-gradient(circle at 92% 4%, rgba(196,154,82,.10), transparent 22rem), {C['ivory']}; color: {C['charcoal']}; }}
[data-testid="stSidebar"] {{
 background-color: {C['charcoal']};
 background-image:
  linear-gradient(135deg,transparent 46%,rgba(196,154,82,.16) 47% 49%,transparent 50%),
  linear-gradient(45deg,transparent 46%,rgba(169,79,48,.20) 47% 49%,transparent 50%),
  linear-gradient(135deg,transparent 20%,rgba(247,243,234,.04) 21% 22%,transparent 23%);
 background-size:54px 54px,54px 54px,27px 27px; background-position:0 0,27px 27px,0 0;
 border-right:3px solid {C['gold']};
}}
[data-testid="stSidebar"] * {{ color:{C['ivory']} !important; }}
[data-testid="stSidebar"] [data-testid="stRadio"] label {{ border-radius:8px; padding:.28rem .45rem; }}
[data-testid="stSidebar"] [data-testid="stRadio"] label:hover {{ background:rgba(196,154,82,.18); }}
h1,h2,h3 {{ color:{C['charcoal']}; letter-spacing:-.02em; }}
h2 {{ border-bottom:2px solid rgba(169,79,48,.28); padding-bottom:.45rem; }}
[data-testid="stMetric"] {{ background:rgba(255,255,255,.88); padding:15px 17px; border-radius:13px; border:1px solid rgba(36,36,36,.08); border-top:4px solid {C['gold']}; box-shadow:0 5px 18px rgba(36,36,36,.05); }}
.stButton>button,.stLinkButton>a {{ border-radius:10px; border:1px solid {C['terracotta']}; font-weight:600; }}
.stButton>button[kind="primary"] {{ background:{C['terracotta']}; color:white; }}
[data-testid="stChatInput"] {{ border:1px solid {C['terracotta']}; border-radius:14px; background:#fffdf9; }}
.cp-hero {{ position:relative; overflow:hidden; background:linear-gradient(118deg,{C['charcoal']} 0%,{C['green']} 100%); color:{C['ivory']}; padding:2.1rem 2rem; border-radius:18px; border:1px solid rgba(196,154,82,.6); border-left:8px solid {C['terracotta']}; margin:.2rem 0 1.2rem 0; box-shadow:0 12px 28px rgba(36,36,36,.13); }}
.cp-hero:after {{ content:""; position:absolute; right:-35px; top:-48px; width:230px; height:230px; opacity:.22; background:linear-gradient(45deg,transparent 40%,{C['gold']} 41% 44%,transparent 45%),linear-gradient(-45deg,transparent 40%,{C['terracotta']} 41% 44%,transparent 45%),linear-gradient(135deg,transparent 40%,{C['ivory']} 41% 43%,transparent 44%); background-size:58px 58px; transform:rotate(12deg); }}
.cp-hero h1,.cp-hero p {{ color:{C['ivory']} !important; }}
.cp-kicker {{ color:{C['gold']}; font-size:.74rem; font-weight:800; letter-spacing:.16em; text-transform:uppercase; }}
.cp-section {{ background:rgba(255,255,255,.76); border:1px solid rgba(36,36,36,.09); border-top:4px solid {C['terracotta']}; border-radius:14px; padding:1rem 1.1rem; min-height:126px; box-shadow:0 5px 16px rgba(36,36,36,.04); }}
.cp-section h3 {{ margin:0 0 .45rem 0; font-size:1.02rem; }}
.cp-section p {{ margin:0; color:#514b43; font-size:.91rem; line-height:1.5; }}
.cp-pattern-rule {{ height:10px; border-radius:5px; margin:.6rem 0 1rem 0; background:linear-gradient(135deg,transparent 40%,{C['terracotta']} 41% 47%,transparent 48%) 0 0/22px 10px,linear-gradient(45deg,transparent 40%,{C['gold']} 41% 47%,transparent 48%) 11px 0/22px 10px; }}
.cp-note {{ background:#EFE5D5; border-left:5px solid {C['terracotta']}; padding:.85rem 1rem; border-radius:9px; }}
div[data-testid="stExpander"] {{ border:1px solid rgba(169,79,48,.22); border-radius:11px; background:rgba(255,255,255,.55); }}
</style>
""", unsafe_allow_html=True)

# Navigation: AI Dashboard is deliberately first.
st.sidebar.markdown("## 🏥 CAREPOINT")
st.sidebar.caption("Connecting People to Better Healthcare.")
st.sidebar.divider()
pages = [
    "AI Dashboard", "Find Hospitals", "Healthcare Map",
    "Language Translator", "Medicine Register", "Health Education",
    "Maternal Health", "Insurance Information", "Reminders",
    "Official Health Sources", "About CarePoint",
]
page = st.sidebar.radio("MAIN MENU", pages, index=0)
st.sidebar.divider()
st.sidebar.caption("Rwanda Healthcare Information and Access Platform")

# =========================================================
# AI DASHBOARD — PRIMARY ENTRY PAGE
# =========================================================
if page == "AI Dashboard":
    st.markdown("""
    <div class="cp-hero">
      <div class="cp-kicker">Rwanda Healthcare Information Platform</div>
      <h1>Welcome to CarePoint</h1>
      <p><b>Connecting People to Better Healthcare.</b></p>
      <p>Explore healthcare facilities, trusted health education, registered medicine information
      and official health resources — in one place.</p>
    </div>
    <div class="cp-pattern-rule"></div>
    """, unsafe_allow_html=True)

    a, b, c = st.columns(3)
    a.metric("Healthcare facilities", f"{len(facilities):,}" if not facilities.empty else "Not loaded")
    b.metric("Registered medicine records", f"{len(medicines):,}" if not medicines.empty else "Not loaded")
    c.metric("Health education topics", f"{len(education):,}" if not education.empty else "Not loaded")

    st.markdown("## CarePoint AI Assistant")
    st.markdown(
        '<div class="cp-note"><b>Educational information only.</b> CarePoint does not diagnose, '
        'prescribe or select medicines. It cannot replace a qualified health professional. '
        'Seek urgent professional care for severe or rapidly worsening symptoms.</div>',
        unsafe_allow_html=True,
    )
    language = st.selectbox("Response language", ["English", "Kinyarwanda", "French"], key="dashboard_language")
    if "carepoint_chat" not in st.session_state:
        st.session_state.carepoint_chat = []
    for message in st.session_state.carepoint_chat:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])
    question = st.chat_input("Ask about health education, facilities, services or CarePoint data...")
    if question:
        st.session_state.carepoint_chat.append({"role": "user", "content": question})
        with st.chat_message("user"):
            st.markdown(question)
        context = carepoint_context(question, facilities, medicines, education)
        with st.chat_message("assistant"):
            with st.spinner("CarePoint is checking its available records..."):
                answer, error = call_ai(question, language, context)
            if answer:
                st.markdown(answer)
                st.session_state.carepoint_chat.append({"role": "assistant", "content": answer})
            else:
                st.warning(error)
    if st.button("Clear conversation"):
        st.session_state.carepoint_chat = []
        st.rerun()

    st.markdown("## Explore CarePoint services")
    service_cards = [
        ("🏥", "Find healthcare facilities", "Search by facility name, district, category and ownership."),
        ("🗺️", "Healthcare map", "Explore mapped records and open directions to a facility."),
        ("📚", "Health education", "Read health topics and check their source details."),
        ("💊", "Medicine register", "Search Rwanda FDA medicine registration information."),
        ("🤰", "Maternal health", "Explore the existing maternal and newborn health topics."),
        ("🌐", "Official health sources", "Open MINISANTE, RBC and WHO information portals."),
    ]
    for row_start in range(0, len(service_cards), 3):
        columns = st.columns(3)
        for col, card in zip(columns, service_cards[row_start:row_start + 3]):
            icon, heading, description = card
            with col:
                st.markdown(
                    f'<div class="cp-section"><h3>{icon} {heading}</h3><p>{description}</p></div>',
                    unsafe_allow_html=True,
                )
    st.caption("Data counts reflect records loaded from the current repository files. "
               "Facility coordinates and ownership classifications may require verification.")

# =========================================================
# FACILITY SEARCH
# =========================================================
elif page == "Find Hospitals":
    st.title("Find Healthcare Facilities")
    if facilities.empty:
        st.error("Facility CSV was not found or could not be read. Check data/facilities/Facilities_Public.csv.")
    else:
        cols = get_facility_columns(facilities)
        x, y, z = st.columns(3)
        districts = sorted(facilities[cols["district"]].dropna().astype(str).unique()) if cols["district"] else []
        owners = sorted(facilities[cols["ownership"]].dropna().astype(str).unique()) if cols["ownership"] else []
        categories = sorted(facilities[cols["category"]].dropna().astype(str).unique()) if cols["category"] else []
        district = x.selectbox("District", ["All Districts"] + districts)
        ownership = y.selectbox("Ownership", ["All"] + owners)
        category = z.selectbox("Facility category", ["All"] + categories)
        search = st.text_input("Search facility name")
        result = facilities.copy()
        if cols["district"] and district != "All Districts":
            result = result[result[cols["district"]].astype(str) == district]
        if cols["ownership"] and ownership != "All":
            result = result[result[cols["ownership"]].astype(str) == ownership]
        if cols["category"] and category != "All":
            result = result[result[cols["category"]].astype(str) == category]
        if cols["name"] and search.strip():
            result = result[result[cols["name"]].astype(str).str.contains(search.strip(), case=False, na=False, regex=False)]
        st.metric("Matching records", f"{len(result):,}")
        display = [cols[k] for k in ["name", "province", "district", "sector", "cell", "category", "ownership"] if cols[k]]
        st.dataframe(result[display] if display else result, use_container_width=True, hide_index=True)
        st.caption("Ownership values are shown as recorded. Missing or unclear labels are not reclassified.")

# =========================================================
# MAP — retains Google Maps integration
# =========================================================
elif page == "Healthcare Map":
    st.title("CarePoint Healthcare Map")
    if facilities.empty:
        st.error("Facility data is unavailable.")
    else:
        cols = get_facility_columns(facilities)
        map_frame = valid_facility_coordinates(facilities, cols)
        if map_frame.empty:
            st.warning("No valid Rwanda coordinates were detected. CarePoint will not guess facility locations.")
        else:
            districts = sorted(map_frame[cols["district"]].dropna().astype(str).unique()) if cols["district"] else []
            district = st.selectbox("Filter by district", ["All Districts"] + districts)
            if cols["district"] and district != "All Districts":
                map_frame = map_frame[map_frame[cols["district"]].astype(str) == district]
            st.metric("Facilities with valid coordinates", f"{len(map_frame):,}")
            name_col = cols["name"]
            own_col = cols["ownership"]
            records = []
            for _, row in map_frame.iterrows():
                records.append({
                    "lat": float(row["_cp_lat"]), "lng": float(row["_cp_lon"]),
                    "name": text_value(row[name_col]) if name_col else "Healthcare facility",
                    "district": text_value(row[cols["district"]]) if cols["district"] else "",
                    "ownership": text_value(row[own_col]) if own_col else "",
                })
            maps_key = secret("GOOGLE_MAPS_API_KEY")
            if maps_key:
                marker_json = json.dumps(records, ensure_ascii=True).replace("<", "\\u003c")
                map_html = f"""
                <div id="carepoint-map" style="width:100%;height:560px;border-radius:14px"></div>
                <script>
                const cpFacilities={marker_json};
                function cpEscape(s){{return String(s||'').replace(/[&<>"']/g,c=>({{
                  '&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#039;'
                }}[c]));}}
                function initCarePointMap(){{
                  const map=new google.maps.Map(document.getElementById('carepoint-map'),{{
                    center:{{lat:-1.9403,lng:29.8739}},zoom:8,streetViewControl:false
                  }});
                  const bounds=new google.maps.LatLngBounds(), info=new google.maps.InfoWindow();
                  cpFacilities.forEach(f=>{{
                    const isPrivate=/private/i.test(f.ownership);
                    const marker=new google.maps.Marker({{
                      map,position:{{lat:f.lat,lng:f.lng}},title:f.name,
                      icon:{{path:google.maps.SymbolPath.CIRCLE,scale:7,
                        fillColor:isPrivate?'{C['terracotta']}':'{C['green']}',
                        fillOpacity:1,strokeColor:'{C['ivory']}',strokeWeight:2}}
                    }});
                    marker.addListener('click',()=>{{
                      info.setContent('<b>'+cpEscape(f.name)+'</b><br>'+cpEscape(f.district)+'<br>'+cpEscape(f.ownership));
                      info.open(map,marker);
                    }});
                    bounds.extend(marker.getPosition());
                  }});
                  if(cpFacilities.length) map.fitBounds(bounds);
                }}
                </script>
                <script async defer src="https://maps.googleapis.com/maps/api/js?key={html.escape(maps_key)}&callback=initCarePointMap"></script>
                """
                components.html(map_html, height=580, scrolling=False)
                st.caption("Markers use coordinates in the CarePoint dataset. Coordinate accuracy should be verified with the responsible authority.")
            else:
                st.info("Google Maps API key is not configured. Showing a coordinate preview instead.")
                st.map(map_frame[["_cp_lat", "_cp_lon"]].rename(columns={"_cp_lat": "lat", "_cp_lon": "lon"}))
            if name_col:
                options = map_frame[name_col].fillna("").astype(str).tolist()
                selected = st.selectbox("Choose a facility for directions", options)
                row = map_frame[map_frame[name_col].astype(str) == selected].iloc[0]
                st.link_button("Open directions in Google Maps",
                    f"https://www.google.com/maps/dir/?api=1&destination={row['_cp_lat']},{row['_cp_lon']}")

# =========================================================
# TRANSLATOR
# =========================================================
elif page == "Language Translator":
    st.title("CarePoint Language Translator")
    st.info("Translations help people understand information. Confirm important medical instructions with a qualified professional.")
    target = st.selectbox("Translate into", ["English", "Kinyarwanda", "French"])
    source_text = st.text_area("Enter text to translate", height=180)
    if st.button("Translate", type="primary", disabled=not source_text.strip()):
        with st.spinner("Translating..."):
            translated, error = call_ai(source_text.strip(), target, task="translate")
        if translated:
            st.text_area("Translation", translated, height=220)
        else:
            st.error(error)

# =========================================================
# MEDICINE REGISTER
# =========================================================
elif page == "Medicine Register":
    st.title("Rwanda FDA Medicine Register")
    st.info("Registration information only. A register entry is not a personal recommendation and does not confirm current pharmacy stock. CarePoint does not prescribe.")
    if medicines.empty:
        st.error("Medicine CSV was not found. Check the data/medicines folder and the exact CSV filename.")
    else:
        search = st.text_input("Search brand or generic name")
        result = medicines.copy()
        searchable = [c for c in medicines.columns if any(k in c.lower() for k in ["brand", "generic", "registration"])]
        if search.strip() and searchable:
            mask = pd.Series(False, index=result.index)
            for col in searchable:
                mask |= result[col].astype(str).str.contains(search.strip(), case=False, na=False, regex=False)
            result = result[mask]
        st.metric("Records found", f"{len(result):,}")
        st.dataframe(result, use_container_width=True, hide_index=True)

# =========================================================
# HEALTH EDUCATION
# =========================================================
elif page == "Health Education":
    st.title("Health Education")
    if education.empty:
        st.error("Health education CSV was not found.")
    else:
        title_col = matching_column(education, ["title", "topic", "name"])
        summary_col = matching_column(education, ["summary", "information", "content", "description"])
        source_col = matching_column(education, ["source", "institution"])
        date_col = matching_column(education, ["date", "publication_date", "updated"])
        url_col = matching_column(education, ["url", "link"])
        if not title_col:
            st.dataframe(education, use_container_width=True, hide_index=True)
        else:
            for _, item in education.iterrows():
                with st.expander(text_value(item[title_col]) or "Health topic"):
                    if summary_col: st.write(text_value(item[summary_col]))
                    if source_col: st.caption("Source: " + text_value(item[source_col]))
                    if date_col: st.caption("Date: " + text_value(item[date_col]))
                    if url_col:
                        link = text_value(item[url_col])
                        if link.startswith("https://"): st.link_button("Open original source", link)

# =========================================================
# MATERNAL HEALTH — EXISTING JSON TOPICS PRESERVED
# =========================================================
elif page == "Maternal Health":
    st.title("Pregnancy and Maternal Health")
    st.info("Educational information only. This section does not replace care from qualified health professionals.")
    maternal_file = DATA / "Maternal_Health.json"
    try:
        topics = json.loads(maternal_file.read_text(encoding="utf-8"))
        if not isinstance(topics, list):
            st.error("Maternal Health data must be a list of topics.")
        else:
            for topic in topics:
                if not isinstance(topic, dict): continue
                with st.expander(topic.get("topic", "Maternal Health Topic")):
                    st.write(topic.get("information", ""))
                    if topic.get("source"): st.caption("Source: " + str(topic["source"]))
                    if topic.get("date"): st.caption("Date: " + str(topic["date"]))
                    link = topic.get("url", "")
                    if isinstance(link, str) and link.startswith("https://"):
                        st.link_button("Open original source", link)
    except FileNotFoundError:
        st.error("Maternal_Health.json was not found at data/Maternal_Health.json.")
    except json.JSONDecodeError:
        st.error("Maternal_Health.json contains invalid JSON.")

# =========================================================
# INSURANCE DIRECTORY — VERIFIED STARTER ENTRY, NOT EXHAUSTIVE
# =========================================================
elif page == "Insurance Information":
    st.title("Rwanda Health Insurance Information")
    st.warning("This is a starter information page, not a complete insurer or hospital-contract database. Confirm current coverage and facility acceptance directly before seeking non-emergency services.")
    st.subheader("Community-Based Health Insurance (CBHI / Mutuelle de Santé)")
    st.write("RSSB describes CBHI as a community-based scheme. Its official information says it is used at public and contracted facilities; some private facilities may accept it under specific agreements.")
    st.caption("Source: Rwanda Social Security Board (RSSB). Always confirm current eligibility, benefits, contributions and facility acceptance with RSSB or the facility.")
    st.link_button("Open official RSSB CBHI information", "https://www.rssb.rw/schemes/cbhi-scheme")
    st.divider()
    st.write("CarePoint does not yet have a verified, current insurer-by-facility contract dataset. Until one is added from an authoritative source, it will not claim that a particular hospital accepts a particular insurance plan.")
    st.markdown("**For each future verified record, CarePoint should store:** insurer name, facility name, service/coverage scope, source URL, verification date, effective date and status (confirmed / pending / unknown).")

# =========================================================
# REMINDERS — SESSION-ONLY DEMO, NOT EMAIL OR PERSISTENT
# =========================================================
elif page == "Reminders":
    st.title("CarePoint Reminders")
    st.info("This is a simple reminder planner for the current browser session. It does not send email, SMS or notifications, and entries may disappear when the session ends.")
    if "cp_reminders" not in st.session_state:
        st.session_state.cp_reminders = []
    with st.form("reminder_form"):
        reminder_title = st.text_input("Reminder title", placeholder="Example: Health appointment")
        reminder_date = st.date_input("Reminder date", min_value=date.today())
        submitted = st.form_submit_button("Add reminder")
    if submitted and reminder_title.strip():
        st.session_state.cp_reminders.append({
            "title": reminder_title.strip(), "date": reminder_date.isoformat()
        })
    if st.session_state.cp_reminders:
        for i, reminder in enumerate(st.session_state.cp_reminders):
            col1, col2 = st.columns([4, 1])
            col1.write(f"**{reminder['title']}** — {reminder['date']}")
            if col2.button("Remove", key=f"remove_{i}"):
                st.session_state.cp_reminders.pop(i)
                st.rerun()
    else:
        st.caption("No reminders have been added in this session.")
    st.divider()
    st.subheader("Email integration")
    st.write("Gmail sending and automatic official-notice monitoring are not enabled in this version. They require a separately authorized, secure Gmail integration and explicit user permission. Do not store Gmail passwords or access tokens in app.py.")

# =========================================================
# OFFICIAL SOURCES
# =========================================================
elif page == "Official Health Sources":
    st.title("Official Health Sources")
    st.write("Open the original institutions and check the publication date and issuing authority.")
    for source in OFFICIAL_SOURCES:
        with st.container(border=True):
            st.markdown(f"**{source['name']}**")
            st.write(source["scope"])
            st.link_button("Open official source", source["url"])
    st.subheader("Add reviewed documents to the AI reference library")
    st.write("Place reviewed .txt or .md extracts in data/official_sources/. Include the document title, issuing institution, publication/update date and original URL. Do not upload patient records or personal medical information.")
    st.subheader("Current local data files")
    for label, file_path in data_files.items():
        st.write(f"**{label}:** {file_path if file_path else 'Not found'}")

# =========================================================
# ABOUT
# =========================================================
elif page == "About CarePoint":
    st.title("About CarePoint")
    st.markdown("### Connecting People to Better Healthcare.")
    st.write("CarePoint is a Rwanda healthcare information and access platform for exploring healthcare facilities, registered medicine information, health education and official resources.")
    st.caption("CarePoint provides information and navigation support. It is not a medical provider, diagnosis service or emergency service.")
