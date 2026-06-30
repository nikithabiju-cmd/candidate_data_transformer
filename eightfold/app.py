import os
import json
import streamlit as st
import pandas as pd
from nexus_transformer import (
    RecruiterCSVParser,
    GitHubAPIParser,
    EntityResolver,
    ConfigurationProjector,
    CanonicalNormalizer
)

# Page Configuration for Premium Aesthetic
st.set_page_config(
    page_title="Nexus Candidate Data Transformer",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS for Dark/Glassmorphic Themes & Styling
st.markdown("""
<style>
    /* Styling headers */
    .main-title {
        font-size: 2.8rem;
        font-weight: 800;
        background: linear-gradient(135deg, #3B82F6 0%, #8B5CF6 100%);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        margin-bottom: 0.2rem;
    }
    .subtitle {
        color: #64748B;
        font-size: 1.1rem;
        margin-bottom: 2rem;
    }
    /* Card containers */
    .card {
        background-color: #1E293B;
        border-radius: 12px;
        padding: 1.5rem;
        border: 1px solid #334155;
        margin-bottom: 1rem;
    }
    .badge {
        display: inline-block;
        background-color: #3B82F6;
        color: white;
        padding: 0.25rem 0.6rem;
        border-radius: 9999px;
        font-size: 0.75rem;
        font-weight: 600;
        margin-right: 0.4rem;
        margin-bottom: 0.4rem;
    }
    .badge-git {
        background-color: #10B981;
    }
    .badge-csv {
        background-color: #6366F1;
    }
</style>
""", unsafe_allow_html=True)

# App Directory Structure Setup
APP_DIR = os.path.dirname(os.path.abspath(__file__))
MOCK_DIR = os.path.join(APP_DIR, 'mock_data')
MOCK_CSV = os.path.join(MOCK_DIR, 'recruiter_sample.csv')
DEFAULT_PDF = "Nikitha Biju Karotupara_nikithabiju006@gmail.com_Eightfold.pdf"

# Initialize Session States
if "config_json" not in st.session_state:
    st.session_state.config_json = """{
  "fields": [
    { "path": "full_name", "type": "string", "required": true },
    { "path": "primary_email", "from": "emails[0]", "type": "string", "required": true },
    { "path": "phone", "from": "phones[0]", "type": "string", "normalize": "E.164" },
    { "path": "skills", "from": "skills[].name", "type": "string[]", "normalize": "canonical" }
  ],
  "include_confidence": true,
  "on_missing": "null"
}"""

# --- Header ---
st.markdown("<h1 class='main-title'>⚡ Nexus Candidate Transformer</h1>", unsafe_allow_html=True)
st.markdown("<p class='subtitle'>Multi-Source Entity Linkage, Normalization, & Configurable Projection Engine</p>", unsafe_allow_html=True)

# --- Sidebar Controls ---
st.sidebar.image("https://img.icons8.com/nolan/96/lightning-bolt.png", width=80)
st.sidebar.header("Pipeline Ingestion Controls")

# Source Options
use_mock = st.sidebar.checkbox("Use Demo Preloaded Files", value=True, help="Loads sample CSV and cached GitHub profiles automatically")

uploaded_csv = None
if not use_mock:
    uploaded_csv = st.sidebar.file_uploader("Upload Recruiter CSV Export", type=["csv"])

github_urls = st.sidebar.text_input(
    "GitHub Profile URLs / Usernames (comma-separated)",
    value="nikithabiju006, jane_doe" if use_mock else "",
    placeholder="e.g. nikithabiju006, github.com/octocat"
)

# API Mode Toggle
api_mode = st.sidebar.selectbox("GitHub Fetch Mode", ["Offline Cache (100% Deterministic)", "Live GitHub API (Requires Token)"])
token = None
if api_mode == "Live GitHub API (Requires Token)":
    token = st.sidebar.text_input("GitHub Token", type="password", help="Enter Personal Access Token to avoid rate limits")

st.sidebar.markdown("---")
st.sidebar.header("Runtime Output Configuration")

# Config Editor
config_input = st.sidebar.text_area(
    "Reshaping Config JSON",
    value=st.session_state.config_json,
    height=250
)
st.session_state.config_json = config_input

# Run button
run_pipeline = st.sidebar.button("⚡ Execute Pipeline", use_container_width=True)

# Cache check
if not os.path.exists(MOCK_DIR):
    st.error(f"Mock Data Directory not found. Ensure '{MOCK_DIR}' exists containing mock inputs.")

# --- Processing Pipeline ---
if run_pipeline or use_mock:
    # Set input paths
    csv_path = None
    if use_mock:
        csv_path = MOCK_CSV
    elif uploaded_csv:
        # Write temporary file
        temp_csv = os.path.join(APP_DIR, "temp_upload.csv")
        with open(temp_csv, "wb") as f:
            f.write(uploaded_csv.getbuffer())
        csv_path = temp_csv

    # Parse Github list
    gh_list = [x.strip() for x in github_urls.split(",") if x.strip()]

    # Run parsers
    parsed_records = []
    
    # 1. Structured Parser
    if csv_path and os.path.exists(csv_path):
        csv_parser = RecruiterCSVParser(csv_path)
        try:
            csv_records = csv_parser.parse()
            parsed_records.extend(csv_records)
        except Exception as e:
            st.error(f"Error parsing CSV: {e}")
            
    # 2. Unstructured Parser
    if gh_list:
        is_live = (api_mode == "Live GitHub API (Requires Token)")
        gh_parser = GitHubAPIParser(use_live_api=is_live, api_token=token)
        for input_item in gh_list:
            try:
                gh_record = gh_parser.parse(input_item)
                if gh_record:
                    parsed_records.append(gh_record)
            except Exception as e:
                st.warning(f"Failed to ingest GitHub '{input_item}': {e}")

    # Remove temporary file if created
    if not use_mock and csv_path and os.path.exists(csv_path) and "temp_upload.csv" in csv_path:
        os.remove(csv_path)

    if not parsed_records:
        st.warning("No records loaded. Please verify input sources.")
    else:
        # 3. Entity Resolution
        resolver = EntityResolver()
        merged_profiles = resolver.resolve(parsed_records)

        # 4. JSON Config Parsing
        valid_config = False
        config_data = {}
        try:
            config_data = json.loads(config_input)
            valid_config = True
        except Exception as e:
            st.error(f"Invalid Configuration JSON format: {e}")

        # 5. Output Projection
        projected_profiles = []
        projection_error = None
        if valid_config:
            try:
                projected_profiles = ConfigurationProjector.project_all(merged_profiles, config_data)
            except Exception as e:
                projection_error = str(e)

        # --- GUI Presentation Layout ---
        tab_overview, tab_profiles, tab_projected, tab_document = st.tabs([
            "📊 Dashboard Overview",
            "👤 Canonical Profiles",
            "⚙️ Runtime Projected Output",
            "📄 Technical One-Pager PDF"
        ])

        # TAB 1: OVERVIEW & METRICS
        with tab_overview:
            st.markdown("### Nexus Pipeline Diagnostic Summary")
            
            # Metric Columns
            col_m1, col_m2, col_m3, col_m4 = st.columns(4)
            col_m1.metric("Ingested Records", len(parsed_records))
            col_m2.metric("Resolved Candidates", len(merged_profiles))
            
            avg_conf = sum(p["overall_confidence"] for p in merged_profiles) / len(merged_profiles) if merged_profiles else 0
            col_m3.metric("Average Match Confidence", f"{avg_conf:.0%}")
            
            # Determine unique skills count
            skills_set = set()
            for p in merged_profiles:
                for s in p.get("skills", []):
                    skills_set.add(s["name"])
            col_m4.metric("Extracted Tech Skills", len(skills_set))

            st.markdown("#### Candidate Resolution Matrix")
            # Build list showing name, sources linked, and confidence
            matrix_data = []
            for p in merged_profiles:
                source_strings = [x["source"] for x in p.get("provenance", [])]
                unique_sources = list(set(source_strings))
                matrix_data.append({
                    "Candidate Name": p["full_name"] or "Unknown",
                    "Primary Email": p["emails"][0] if p["emails"] else "None",
                    "Phone": p["phones"][0] if p["phones"] else "None",
                    "Sources Linked": ", ".join(unique_sources),
                    "Confidence Score": p["overall_confidence"]
                })
            st.dataframe(pd.DataFrame(matrix_data), use_container_width=True)

            # Draw skills visualizer
            st.markdown("#### Top Canonicalized Tech Skills")
            skill_counts = {}
            for p in merged_profiles:
                for s in p.get("skills", []):
                    name = s["name"]
                    skill_counts[name] = skill_counts.get(name, 0) + 1
            if skill_counts:
                skills_df = pd.DataFrame(list(skill_counts.items()), columns=["Skill", "Candidates count"]).sort_values("Candidates count", ascending=False)
                st.bar_chart(skills_df.set_index("Skill"))
            else:
                st.info("No skills resolved in the current dataset.")

        # TAB 2: MERGED PROFILE VIEWER
        with tab_profiles:
            st.markdown("### Profile Ingestion & Provenance Auditor")
            
            # Selector
            candidate_names = [p["full_name"] or f"Candidate {idx}" for idx, p in enumerate(merged_profiles)]
            selected_name = st.selectbox("Select Candidate to Audit", candidate_names)
            selected_idx = candidate_names.index(selected_name)
            candidate = merged_profiles[selected_idx]

            # Layout profile cards
            col_left, col_right = st.columns([1, 1.2])

            with col_left:
                st.markdown(f"#### {candidate['full_name']}")
                st.markdown(f"**Headline:** _{candidate['headline'] or 'No Headline Provided'}_")
                st.markdown(f"**Experience:** {candidate['years_experience'] or 'Unknown'} years calculated")
                
                st.markdown("##### Contact Fields")
                st.write(f"📧 Emails: {', '.join(candidate['emails']) if candidate['emails'] else 'None'}")
                st.write(f"📞 Phones: {', '.join(candidate['phones']) if candidate['phones'] else 'None'}")
                st.write(f"📍 Location: {candidate['location']['city'] or 'N/A'}, {candidate['location']['region'] or 'N/A'} ({candidate['location']['country'] or 'N/A'})")

                st.markdown("##### Associated Links")
                st.write(f"GitHub: {', '.join(candidate['links']['github']) if candidate['links']['github'] else 'None'}")
                st.write(f"Portfolio: {', '.join(candidate['links']['portfolio']) if candidate['links']['portfolio'] else 'None'}")
                
                st.markdown("##### Tech Badge Stack")
                for s in candidate["skills"]:
                    st.markdown(f"<span class='badge'>{s['name']} (Conf: {s['confidence']:.0%})</span>", unsafe_allow_html=True)

            with col_right:
                st.markdown("#### Source Provenance Timeline & Audit Logs")
                # Provenance Dataframe
                prov_df = pd.DataFrame(candidate["provenance"])
                if not prov_df.empty:
                    st.dataframe(prov_df, use_container_width=True)
                else:
                    st.info("No provenance tracking logs logged.")

                st.markdown("#### Complete Canonical Profile JSON Schema")
                st.json(candidate)

        # TAB 3: CUSTOM PROJECTION & VALIDATION
        with tab_projected:
            st.markdown("### Configuration-Driven Custom Projection Layer")
            
            if projection_error:
                st.markdown("❌ **Dynamic Schema Validation: Failure**")
                st.error(f"Projection Validation Error: {projection_error}")
                st.info("Ensure required fields are present in the source candidate profile, or change config 'on_missing' settings.")
            else:
                st.markdown("✅ **Dynamic Schema Validation: Success**")
                st.markdown("The custom-projected payload conforms strictly to runtime requirements. Showing output:")
                st.json(projected_profiles)

        # TAB 4: STAGE 1 PDF REPORT
        with tab_document:
            st.markdown("### Technical Design PDF Generation (Stage 1)")
            st.write("A professional, single-page Technical Design document was generated. You can view or download the PDF file directly below:")
            
            if os.path.exists(DEFAULT_PDF):
                with open(DEFAULT_PDF, "rb") as f:
                    pdf_bytes = f.read()
                st.download_button(
                    label="📥 Download Technical Design PDF",
                    data=pdf_bytes,
                    file_name=DEFAULT_PDF,
                    mime="application/pdf",
                    use_container_width=True
                )
                
                # Show instructions
                st.info(f"PDF Location on Disk: {os.path.join(APP_DIR, DEFAULT_PDF)}")
            else:
                st.error(f"Design document PDF not found. Run 'python generate_pdf.py' to build it.")
                if st.button("Generate PDF Now"):
                    try:
                        import sys
                        import subprocess
                        subprocess.run([sys.executable, "generate_pdf.py"], check=True)
                        st.success("PDF generated successfully! Refresh to download.")
                    except Exception as e:
                        st.error(f"Failed to generate PDF: {e}")
