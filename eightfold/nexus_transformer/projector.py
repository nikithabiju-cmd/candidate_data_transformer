import re
from .normalizer import CanonicalNormalizer

class ConfigurationProjector:
    """
    Projector layer that reshapes canonical candidate profiles into custom outputs
    at runtime based on a JSON config. Validates schemas and handles missing values.
    """
    
    @staticmethod
    def _get_nested_value(data, path_str):
        """
        Retrieves a value from a nested dict/list using JSONPath-like syntax.
        Supports:
          - 'full_name'
          - 'location.city'
          - 'emails[0]'
          - 'skills[].name'
        """
        if not data:
            return None, []

        # Case 1: Array mapping (e.g. skills[].name)
        if "[]. " in path_str or "[]." in path_str:
            parts = path_str.split("[].")
            array_key = parts[0]
            sub_key = parts[1] if len(parts) > 1 else None
            
            array_data = data.get(array_key, [])
            if not isinstance(array_data, list):
                return None, []
                
            if sub_key:
                res = []
                for item in array_data:
                    if isinstance(item, dict) and sub_key in item:
                        res.append(item[sub_key])
                return res if res else None, [array_key]
            return array_data, [array_key]

        # Case 2: Array indexing (e.g. emails[0])
        array_index_match = re.match(r"^([a-zA-Z_]+)\[(\d+)\]$", path_str)
        if array_index_match:
            key, idx = array_index_match.groups()
            idx = int(idx)
            array_data = data.get(key, [])
            if isinstance(array_data, list) and idx < len(array_data):
                return array_data[idx], [f"{key}[{idx}]"]
            return None, []

        # Case 3: Nested object dot-notation (e.g. location.city)
        if "." in path_str:
            parts = path_str.split(".")
            curr = data
            provenance_fields = []
            for part in parts:
                if isinstance(curr, dict) and part in curr:
                    curr = curr[part]
                    provenance_fields.append(part)
                else:
                    return None, []
            return curr, [".".join(provenance_fields)]

        # Case 4: Simple key
        if path_str in data:
            return data[path_str], [path_str]
            
        return None, []

    @classmethod
    def _extract_provenance(cls, canonical_profile, matched_paths):
        """Extracts provenance history matching the field paths."""
        prov_list = []
        for path in matched_paths:
            # Match provenance field
            # e.g., if path is 'location.city', match 'location' or 'location.city' in provenance
            for p in canonical_profile.get("provenance", []):
                if p["field"] == path or p["field"].startswith(path + "."):
                    prov_list.append({
                        "source": p["source"],
                        "method": p["method"]
                    })
        return prov_list

    @classmethod
    def _extract_confidence(cls, canonical_profile, matched_paths):
        """Determines the confidence score matching the field paths."""
        # Fallback to overall confidence if specific fields not found
        default_conf = canonical_profile.get("overall_confidence", 0.50)
        
        # Check skill confidence specifically if mapping from skills
        if any("skills" in p for p in matched_paths):
            skills = canonical_profile.get("skills", [])
            if skills:
                return round(sum(s.get("confidence", 0.90) for s in skills) / len(skills), 2)
                
        # Default field confidence mapping based on provenance source
        prov = cls._extract_provenance(canonical_profile, matched_paths)
        if prov:
            # Estimate from source weight
            sources = [p["source"] for p in prov]
            # Simple average: Recruiter CSV = 0.95, GitHub = 0.90
            weights = []
            for s in sources:
                if "github" in s.lower():
                    weights.append(0.90)
                else:
                    weights.append(0.95)
            return round(sum(weights) / len(weights), 2)
            
        return default_conf

    @classmethod
    def project_candidate(cls, canonical_profile, config):
        """
        Projects a single canonical profile based on a runtime config.
        Reshapes fields, normalizes on the fly, logs confidence/provenance.
        """
        projected = {}
        fields_config = config.get("fields", [])
        on_missing = config.get("on_missing", "null") # "null", "omit", "error"
        include_confidence = config.get("include_confidence", False)

        for f_conf in fields_config:
            target_path = f_conf.get("path")
            from_path = f_conf.get("from") or target_path
            field_type = f_conf.get("type", "string")
            required = f_conf.get("required", False)
            normalize_rule = f_conf.get("normalize")

            # Retrieve raw value and matching keys for provenance
            val, matched_paths = cls._get_nested_value(canonical_profile, from_path)

            # Check if missing
            is_missing = (val is None) or (isinstance(val, list) and not val)

            if is_missing:
                if required:
                    raise ValueError(f"Required field '{target_path}' (from '{from_path}') is missing for candidate.")
                
                if on_missing == "error":
                    raise ValueError(f"Missing field '{target_path}' encountered under strict on_missing:error setting.")
                elif on_missing == "omit":
                    continue
                else:
                    # Default: null
                    val = None

            # Apply runtime normalizations if value is present
            if val is not None and normalize_rule:
                if normalize_rule == "E.164":
                    if isinstance(val, list):
                        val = [CanonicalNormalizer.normalize_phone(p) for p in val]
                    else:
                        val = CanonicalNormalizer.normalize_phone(val)
                elif normalize_rule == "canonical":
                    if isinstance(val, list):
                        val = [CanonicalNormalizer.normalize_skill(s) for s in val]
                    else:
                        val = CanonicalNormalizer.normalize_skill(val)

            # Type casting validation checks
            if val is not None:
                # Basic check
                if field_type == "string" and not isinstance(val, str):
                    val = str(val)
                elif field_type == "string[]":
                    if not isinstance(val, list):
                        val = [str(val)]
                    else:
                        val = [str(x) for x in val]
                elif field_type == "number":
                    try:
                        val = float(val) if "." in str(val) else int(val)
                    except ValueError:
                        pass

            # Construct field wrapper if confidence is toggled
            if include_confidence and not is_missing:
                field_confidence = cls._extract_confidence(canonical_profile, matched_paths)
                field_provenance = cls._extract_provenance(canonical_profile, matched_paths)
                
                projected[target_path] = {
                    "value": val,
                    "confidence": field_confidence,
                    "provenance": field_provenance
                }
            elif not is_missing or on_missing == "null":
                projected[target_path] = val

        return projected

    @classmethod
    def project_all(cls, canonical_profiles, config):
        """Projects a list of profiles and returns a structured output payload."""
        results = []
        for profile in canonical_profiles:
            try:
                projected = cls.project_candidate(profile, config)
                if projected:
                    results.append(projected)
            except Exception as e:
                # If strict configuration error/required fails, skip or raise depending on policy
                print(f"[Error] Failed to project candidate {profile.get('full_name')}: {e}")
                # We can bubble up errors if needed
                if config.get("on_missing") == "error":
                    raise e
        return results
