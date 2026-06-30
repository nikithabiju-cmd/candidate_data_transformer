import difflib
import uuid
from .normalizer import CanonicalNormalizer

class EntityResolver:
    """
    Groups and merges candidate profiles across structured and unstructured sources.
    Resolves conflicts based on source authority and records provenance metadata.
    """
    
    # Authority weights for fields (higher is more authoritative)
    AUTHORITY = {
        "recruiter_csv": {
            "full_name": 0.95,
            "emails": 0.95,
            "phones": 0.95,
            "location": 0.80,
            "headline": 0.70,
            "skills": 0.75,
            "experience": 0.90
        },
        "github": {
            "full_name": 0.85,
            "emails": 0.90,
            "phones": 0.70,
            "location": 0.85,
            "headline": 0.95,
            "skills": 0.98,
            "experience": 0.80
        }
    }

    def __init__(self, name_similarity_threshold=0.85):
        self.threshold = name_similarity_threshold

    def _are_similar_names(self, name1, name2):
        if not name1 or not name2:
            return False
        # Calculate similarity ratio
        ratio = difflib.SequenceMatcher(None, name1.lower().strip(), name2.lower().strip()).ratio()
        return ratio >= self.threshold

    def _get_source_category(self, source_name):
        """Maps specific source string (e.g. github:octocat) to basic category (github or recruiter_csv)."""
        if source_name.startswith("github"):
            return "github"
        return "recruiter_csv"

    def group_records(self, parsed_records):
        """
        Groups raw records into clusters representing unique candidates.
        Uses Email, Phone, and Fuzzy Name + Company as linkage keys.
        """
        # List of candidate clusters, each cluster is a list of parsed record dictionaries
        clusters = []

        for record in parsed_records:
            # Standardize temporary values for linkage comparisons
            rec_email = CanonicalNormalizer.normalize_email(record.get("raw_email"))
            rec_phone = CanonicalNormalizer.normalize_phone(record.get("raw_phone"))
            rec_name = record.get("raw_name")
            rec_company = record.get("raw_current_company")

            matched_cluster_idx = None
            
            for idx, cluster in enumerate(clusters):
                for member in cluster:
                    mem_email = CanonicalNormalizer.normalize_email(member.get("raw_email"))
                    mem_phone = CanonicalNormalizer.normalize_phone(member.get("raw_phone"))
                    mem_name = member.get("raw_name")
                    mem_company = member.get("raw_current_company")

                    # Linkage Rule 1: Exact email match
                    if rec_email and mem_email and rec_email == mem_email:
                        matched_cluster_idx = idx
                        break

                    # Linkage Rule 2: Exact phone match
                    if rec_phone and mem_phone and rec_phone == mem_phone:
                        matched_cluster_idx = idx
                        break

                    # Linkage Rule 3: Fuzzy name match + Company overlap
                    if rec_name and mem_name and self._are_similar_names(rec_name, mem_name):
                        # Verify company match if company is specified in both
                        if rec_company and mem_company:
                            comp_ratio = difflib.SequenceMatcher(None, rec_company.lower().strip(), mem_company.lower().strip()).ratio()
                            if comp_ratio >= 0.80:
                                matched_cluster_idx = idx
                                break
                        elif not rec_company or not mem_company:
                            # If name is highly similar and one has no company, treat as potential match
                            # (but keep threshold conservative)
                            name_ratio = difflib.SequenceMatcher(None, rec_name.lower().strip(), mem_name.lower().strip()).ratio()
                            if name_ratio >= 0.92:
                                matched_cluster_idx = idx
                                break
                
                if matched_cluster_idx is not None:
                    break

            if matched_cluster_idx is not None:
                clusters[matched_cluster_idx].append(record)
            else:
                clusters.append([record])

        return clusters

    def merge_cluster(self, cluster):
        """
        Merges a group of related candidate records into a single canonical schema profile.
        Tracks confidence and provenance for every field.
        """
        canonical_profile = {
            "candidate_id": str(uuid.uuid4()),
            "full_name": None,
            "emails": [],
            "phones": [],
            "location": {"city": None, "region": None, "country": None},
            "links": {"linkedin": [], "github": [], "portfolio": [], "other": []},
            "headline": None,
            "years_experience": None,
            "skills": [],
            "experience": [],
            "education": [],
            "provenance": [],
            "overall_confidence": 0.0
        }

        # Provenance logging helper
        def log_provenance(field, source, method):
            canonical_profile["provenance"].append({
                "field": field,
                "source": source,
                "method": method
            })

        # Track the highest authority record for fields
        field_authorities = {} # field -> (value, score, source)

        def update_field_authority(field, val, source, method):
            if val is None:
                return
            src_cat = self._get_source_category(source)
            score = self.AUTHORITY.get(src_cat, {}).get(field, 0.50)
            
            current_best = field_authorities.get(field)
            if current_best is None or score > current_best[1]:
                field_authorities[field] = (val, score, source, method)

        # Iterate over records to extract and normalize values
        all_skills = {} # skill_name -> {confidence, sources: set()}
        all_emails = set()
        all_phones = set()
        all_links = {"linkedin": set(), "github": set(), "portfolio": set(), "other": set()}

        earliest_date = None
        current_job = None

        for rec in cluster:
            source = rec.get("source")
            src_cat = self._get_source_category(source)

            # --- Name ---
            raw_name = rec.get("raw_name")
            if raw_name:
                update_field_authority("full_name", raw_name, source, "exact_copy")

            # --- Email ---
            raw_email = rec.get("raw_email")
            if raw_email:
                normalized_email = CanonicalNormalizer.normalize_email(raw_email)
                if normalized_email:
                    all_emails.add((normalized_email, source))

            # --- Phone ---
            raw_phone = rec.get("raw_phone")
            if raw_phone:
                normalized_phone = CanonicalNormalizer.normalize_phone(raw_phone)
                if normalized_phone:
                    all_phones.add((normalized_phone, source))

            # --- Location ---
            raw_loc = rec.get("raw_location")
            if raw_loc:
                norm_loc = CanonicalNormalizer.normalize_location(raw_loc)
                if any(norm_loc.values()):
                    update_field_authority("location", norm_loc, source, "location_parsing")

            # --- Links ---
            raw_links = rec.get("raw_links", [])
            for link in raw_links:
                l_lower = link.lower()
                if "linkedin.com" in l_lower:
                    all_links["linkedin"].add((link, source))
                elif "github.com" in l_lower:
                    all_links["github"].add((link, source))
                elif any(x in l_lower for x in ["portfolio", "resume", "cv", "personal"]):
                    all_links["portfolio"].add((link, source))
                else:
                    all_links["other"].add((link, source))

            # --- Headline / Bio ---
            raw_bio = rec.get("raw_bio")
            if raw_bio:
                update_field_authority("headline", raw_bio, source, "bio_extraction")
            elif rec.get("raw_title") and not field_authorities.get("headline"):
                # Fallback to current job title as headline
                update_field_authority("headline", f"{rec.get('raw_title')} at {rec.get('raw_current_company', 'Unknown')}", source, "title_fallback")

            # --- Skills ---
            raw_skills = rec.get("raw_skills", [])
            skill_conf = self.AUTHORITY.get(src_cat, {}).get("skills", 0.60)
            for skill in raw_skills:
                norm_skill = CanonicalNormalizer.normalize_skill(skill)
                if norm_skill:
                    if norm_skill not in all_skills:
                        all_skills[norm_skill] = {"confidence": skill_conf, "sources": set()}
                    else:
                        # Boost confidence slightly if found in multiple sources
                        all_skills[norm_skill]["confidence"] = min(0.99, all_skills[norm_skill]["confidence"] + 0.05)
                    all_skills[norm_skill]["sources"].add(source)

            # --- Experience Timeline ---
            if src_cat == "recruiter_csv" and rec.get("raw_current_company"):
                comp = rec.get("raw_current_company")
                tit = rec.get("raw_title")
                exp_entry = {
                    "company": comp,
                    "title": tit,
                    "start": None,
                    "end": None, # Indicates current
                    "summary": f"Identified via Recruiter database records as {tit}."
                }
                canonical_profile["experience"].append(exp_entry)
                log_provenance("experience", source, "csv_record_migration")
            
            # --- Years of Experience Inferences ---
            created_at = rec.get("raw_created_at")
            if created_at:
                parsed_date = CanonicalNormalizer.normalize_date(created_at)
                if parsed_date:
                    if not earliest_date or parsed_date < earliest_date:
                        earliest_date = parsed_date

        # Resolve single-value fields from authority tracking
        # Full Name
        if "full_name" in field_authorities:
            val, score, src, method = field_authorities["full_name"]
            canonical_profile["full_name"] = val
            log_provenance("full_name", src, method)
        
        # Location
        if "location" in field_authorities:
            val, score, src, method = field_authorities["location"]
            canonical_profile["location"] = val
            log_provenance("location", src, method)
            
        # Headline
        if "headline" in field_authorities:
            val, score, src, method = field_authorities["headline"]
            canonical_profile["headline"] = val
            log_provenance("headline", src, method)

        # Resolve multi-value list fields
        # Emails
        if all_emails:
            # Sort emails based on source authority score
            sorted_emails = sorted(all_emails, key=lambda x: self.AUTHORITY.get(self._get_source_category(x[1]), {}).get("emails", 0.50), reverse=True)
            canonical_profile["emails"] = [e[0] for e in sorted_emails]
            # Log provenance for emails
            for e, src in sorted_emails:
                log_provenance("emails", src, "email_normalization")

        # Phones
        if all_phones:
            sorted_phones = sorted(all_phones, key=lambda x: self.AUTHORITY.get(self._get_source_category(x[1]), {}).get("phones", 0.50), reverse=True)
            canonical_profile["phones"] = [p[0] for p in sorted_phones]
            for p, src in sorted_phones:
                log_provenance("phones", src, "phone_normalization")

        # Links
        for category, link_set in all_links.items():
            for link, src in link_set:
                canonical_profile["links"][category].append(link)
                log_provenance(f"links.{category}", src, "link_extraction")

        # Skills
        for skill_name, skill_info in all_skills.items():
            canonical_profile["skills"].append({
                "name": skill_name,
                "confidence": round(skill_info["confidence"], 2),
                "sources": list(skill_info["sources"])
            })
            log_provenance("skills", ",".join(skill_info["sources"]), "skill_canonicalization")

        # Experience dates inference
        if earliest_date:
            try:
                start_year = int(earliest_date.split("-")[0])
                current_year = datetime.now().year
                canonical_profile["years_experience"] = max(0, current_year - start_year)
                log_provenance("years_experience", "github_metadata", "creation_date_delta")
            except Exception:
                pass

        # Calculate Overall Confidence
        # Average of the active fields' confidence scores
        active_scores = []
        
        # Check single-value fields
        for field in ["full_name", "location", "headline"]:
            if field in field_authorities:
                active_scores.append(field_authorities[field][1])
                
        # Check email/phone confidence
        if canonical_profile["emails"]:
            # Take the maximum authority score of the merged emails
            email_scores = [self.AUTHORITY.get(self._get_source_category(e[1]), {}).get("emails", 0.50) for e in all_emails]
            active_scores.append(max(email_scores))
            
        if canonical_profile["phones"]:
            phone_scores = [self.AUTHORITY.get(self._get_source_category(p[1]), {}).get("phones", 0.50) for p in all_phones]
            active_scores.append(max(phone_scores))

        # Check skills confidence
        if canonical_profile["skills"]:
            skills_scores = [s["confidence"] for s in canonical_profile["skills"]]
            active_scores.append(sum(skills_scores) / len(skills_scores))

        if active_scores:
            score = sum(active_scores) / len(active_scores)
            # Heavy penalty if BOTH critical contact methods (email AND phone) are missing/invalid
            if not canonical_profile["emails"] and not canonical_profile["phones"]:
                score = score * 0.25 # reduces score dramatically to signal unusable profile
            canonical_profile["overall_confidence"] = round(score, 2)
        else:
            canonical_profile["overall_confidence"] = 0.20

        return canonical_profile

    def resolve(self, parsed_records):
        """Executes the complete entity grouping and merging pipeline."""
        clusters = self.group_records(parsed_records)
        merged_profiles = []
        for cluster in clusters:
            merged_profiles.append(self.merge_cluster(cluster))
        return merged_profiles
