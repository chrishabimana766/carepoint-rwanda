from pathlib import Path

import streamlit as st
import pandas as pd
import os
import json
# ==========================================
# CAREPOINT — APPLICATION CONFIGURATION
# ==========================================

st.set_page_config(
    page_title="CarePoint | Rwanda Healthcare",
    page_icon="🏥",
    layout="wide"
)

CAREPOINT = str(Path(__file__).resolve().parent)

# Modern Imigongo-inspired identity
CHARCOAL = "#242424"
IVORY = "#F7F3EA"
TERRACOTTA = "#A94F30"
GOLD = "#C49A52"
GREEN = "#315C48"

# ==========================================
# APPLICATION STYLING
# ==========================================

st.markdown("""
<style>
.stApp {
    background-color: #F7F3EA;
    color: #242424;
}
[data-testid="stSidebar"] {
    background-color: #242424;
}
[data-testid="stSidebar"] * {
    color: #F7F3EA !important;
}
h1, h2, h3 {
    color: #242424;
}
div[data-testid="stMetric"] {
    background: white;
    padding: 16px;
    border-radius: 10px;
    border-left: 4px solid #A94F30;
}
</style>
""", unsafe_allow_html=True)

# ==========================================
# DATA LOADING
# ==========================================

@st.cache_data
def load_data():

    base = os.path.join(CAREPOINT, "data")

    facilities = pd.read_csv(
        os.path.join(base, "facilities", "Facilities_Public.csv")
    )

    medicines = pd.read_csv(
        os.path.join(base, "medicines",
                     "Rwanda_FDA_Medicines_200_Records.csv")
    )

    education = pd.read_csv(
        os.path.join(base, "health_education", "Health_Education.csv")
    )

    return facilities, medicines, education


try:
    facilities, medicines, education = load_data()
    data_ready = True
except Exception as error:
    data_ready = False
    st.error("Application data could not be loaded.")
    st.code(str(error))

# ==========================================
# SIDEBAR NAVIGATION
# ==========================================

st.sidebar.title("CAREPOINT")
st.sidebar.caption("Connecting People to Better Healthcare.")
st.sidebar.divider()

page = st.sidebar.radio(
    "MAIN MENU",
    [
        "Home",
        "Find Hospitals",
        "Medicine Register",
        "Health Education",
        "Maternal Health",
        "About CarePoint"
    ]
)

st.sidebar.divider()
st.sidebar.caption("Rwanda Healthcare Information and Access Platform")

# ==========================================
# HOME DASHBOARD
# ==========================================

if page == "Home":

    st.title("Welcome to CarePoint")
    st.write("Connecting People to Better Healthcare.")

    st.markdown(
        "Find healthcare facilities, explore registered medicine "
        "information and access health education."
    )

    if data_ready:

        col1, col2, col3 = st.columns(3)

        col1.metric("Facility Records", f"{len(facilities):,}")
        col2.metric("Medicine Records", f"{len(medicines):,}")
        col3.metric("Education Topics", f"{len(education):,}")

        st.subheader("Explore CarePoint")

        st.write("Use the navigation menu to explore the available services.")

# ==========================================
# HOSPITAL DIRECTORY
# ==========================================

elif page == "Find Hospitals":

    st.title("Find Healthcare Facilities")

    if data_ready:

        districts = sorted(
            facilities["district_name"]
            .dropna()
            .astype(str)
            .unique()
        )

        selected_district = st.selectbox(
            "Choose a district",
            ["All Districts"] + districts
        )

        search = st.text_input("Search by facility name")

        results = facilities.copy()

        if selected_district != "All Districts":
            results = results[
                results["district_name"] == selected_district
            ]

        if search.strip():
            results = results[
                results["name"].astype(str).str.contains(
                    search.strip(), case=False, na=False
                )
            ]

        st.write("Facilities found:", len(results))

        display_columns = [
            "name",
            "district_name",
            "sector_name",
            "category",
            "ownership_status"
        ]

        st.dataframe(
            results[display_columns],
            use_container_width=True,
            hide_index=True
        )

# ==========================================
# MEDICINE REGISTER
# ==========================================

elif page == "Medicine Register":

    st.title("Rwanda FDA Medicine Register")

    st.info(
        "This section displays medicine registration information. "
        "It does not diagnose illnesses or recommend treatments."
    )

    if data_ready:

        search = st.text_input("Search medicine or generic name")

        results = medicines.copy()

        if search.strip():

            mask = (
                results["Brand Name"].astype(str).str.contains(
                    search, case=False, na=False
                )
                |
                results["Generic Name"].astype(str).str.contains(
                    search, case=False, na=False
                )
            )

            results = results[mask]

        st.write("Records found:", len(results))

        st.dataframe(
            results,
            use_container_width=True,
            hide_index=True
        )

# ==========================================
# HEALTH EDUCATION
# ==========================================

elif page == "Health Education":

    st.title("Health Education")

    if data_ready:

        for _, item in education.iterrows():

            with st.expander(str(item["title"])):

                st.write(item["summary"])
                st.caption("Source: " + str(item["source"]))
                st.caption("Date: " + str(item["date"]))

                if pd.notna(item["url"]) and str(item["url"]).startswith("https://"):
                    st.link_button("Open original source", str(item["url"]))

# ==========================================
# MATERNAL HEALTH
# ==========================================

elif page == "Maternal Health":

    st.title("Pregnancy and Maternal Health")

    st.info(
        "Educational information only. This section does not "
        "replace advice and care from qualified health professionals."
    )

    file_path = os.path.join(
        CAREPOINT, "data", "Maternal_Health.json"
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

# ==========================================
# ABOUT
# ==========================================

elif page == "About CarePoint":

    st.title("About CarePoint")

    st.write("CarePoint — Connecting People to Better Healthcare.")

    st.write(
        "CarePoint is a Rwanda healthcare information and access "
        "platform designed to help people explore healthcare "
        "facilities, medicine registration information and "
        "health education resources."
    )

    st.caption("Healthcare information should always be confirmed with appropriate official sources and qualified professionals.")
