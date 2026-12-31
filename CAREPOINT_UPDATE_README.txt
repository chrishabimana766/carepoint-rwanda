CAREPOINT UPDATE PACKAGE

Files in this ZIP:
- app.py: updated CarePoint Streamlit app (use this as the replacement entry file)
- app_original_backup.py: the exact app.py file uploaded by the user (backup)
- requirements.txt: required Python packages

BEFORE DEPLOYING:
1. In GitHub, open the CarePoint repository and download/keep the current app.py as an additional backup.
2. Upload the new app.py from this ZIP to the repository root, replacing the old app.py.
3. Keep the existing data/ folder and all its contents.
4. Keep data/Maternal_Health.json in its existing location.
5. The updated app searches recursively for Facilities_Public.csv,
   Rwanda_FDA_Medicines_200_Records.csv or Rwanda_FDA_Medicine_200_Records.csv,
   and Health_Education.csv, so it is more tolerant of folder/name differences.
6. In Streamlit Cloud Secrets, configure OPENAI_API_KEY and GOOGLE_MAPS_API_KEY
   only if you already have valid keys. Never paste keys into app.py or public GitHub.

WHAT IS INCLUDED:
- AI Dashboard as the first page
- Imigongo-inspired palette and selectable theme variations
- Existing facility search and Google Maps view
- AI assistant using available CarePoint facility, medicine and education data
- English, Kinyarwanda and French responses and translator
- Medicine Register, Health Education and Maternal Health JSON sections
- Official MINISANTE, RBC and WHO source portal links
- Starter insurance information page and reminder planner

IMPORTANT LIMITS:
- This is syntax-checked but not yet deployed or tested against the live GitHub data.
- The insurance page is not a complete verified insurer-by-hospital acceptance directory.
  Do not rely on it to confirm coverage; contact the insurer and facility.
- The reminders page is session-only and does not send email or SMS.
- Gmail integration/automatic notices require a separate authorized integration.
- The AI is informational only; it must not diagnose or prescribe medicines.
- Official website links are discovery links. The AI only cites actual reviewed text
  placed in data/official_sources/; it does not claim to have read every web page.
