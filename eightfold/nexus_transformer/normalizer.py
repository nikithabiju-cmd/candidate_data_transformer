import re
from datetime import datetime

class CanonicalNormalizer:
    """
    Applies rule-based canonical normalizations to raw candidate fields.
    Formats:
      - Email: lowercased, trimmed, regex-validated.
      - Phone: formatted to E.164.
      - Date: normalized to YYYY-MM.
      - Country: resolved to ISO-3166-1 alpha-2.
      - Skills: mapped to a canonical skill taxonomy dictionary.
    """
    
    # Static dictionary for skill normalization
    SKILL_TAXONOMY = {
        "py": "Python",
        "python3": "Python",
        "python": "Python",
        "js": "JavaScript",
        "javascript": "JavaScript",
        "es6": "JavaScript",
        "ts": "TypeScript",
        "typescript": "TypeScript",
        "react": "React",
        "reactjs": "React",
        "react.js": "React",
        "pytorch": "PyTorch",
        "torch": "PyTorch",
        "tensorflow": "TensorFlow",
        "tf": "TensorFlow",
        "nodejs": "Node.js",
        "node.js": "Node.js",
        "node": "Node.js",
        "express": "Express.js",
        "expressjs": "Express.js",
        "tailwindcss": "Tailwind CSS",
        "tailwind": "Tailwind CSS",
        "html": "HTML",
        "html5": "HTML",
        "css": "CSS",
        "css3": "CSS",
        "mongodb": "MongoDB",
        "postgres": "PostgreSQL",
        "postgresql": "PostgreSQL"
    }

    # Static country mapping list for location resolution
    COUNTRY_MAPPING = {
        "india": "IN",
        "in": "IN",
        "bengaluru": "IN",
        "bangalore": "IN",
        "mumbai": "IN",
        "delhi": "IN",
        "karnataka": "IN",
        "united states": "US",
        "usa": "US",
        "us": "US",
        "california": "US",
        "ca": "US",
        "new york": "US",
        "ny": "US",
        "united kingdom": "GB",
        "uk": "GB",
        "london": "GB",
        "germany": "DE",
        "deutschland": "DE",
        "de": "DE",
        "canada": "CA",
        "toronto": "CA"
    }

    @staticmethod
    def normalize_email(email_str):
        """Lowercase, trim, and validate email using a simple RFC-5322 regex."""
        if not email_str:
            return None
        cleaned = email_str.strip().lower()
        # Simple email regex
        pattern = r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$"
        if re.match(pattern, cleaned):
            return cleaned
        return None

    @staticmethod
    def normalize_phone(phone_str, default_region="IN"):
        """
        Converts phone numbers into strict E.164 format.
        Example: '+91 98765 43210' -> '+919876543210'
                 '555-0199' (with US default) -> '+15550199'
        """
        if not phone_str:
            return None
            
        # Strip all characters except digits and '+'
        digits_only = re.sub(r"[^\d+]", "", phone_str.strip())
        
        if not digits_only:
            return None

        normalized = None

        # Check if already starts with '+'
        if digits_only.startswith("+"):
            normalized = digits_only
        else:
            # Otherwise, assign country prefix based on default region
            if len(digits_only) == 10:
                # Standard 10-digit number
                prefix = "+91" if default_region == "IN" else "+1"
                normalized = prefix + digits_only
            elif len(digits_only) == 7:
                # Local 7-digit number
                prefix = "+1"
                normalized = prefix + digits_only
            elif digits_only.startswith("91") and len(digits_only) == 12:
                # India number without leading +
                normalized = "+" + digits_only
            elif digits_only.startswith("1") and len(digits_only) == 11:
                # US number without leading +
                normalized = "+" + digits_only
            elif len(digits_only) > 8:
                normalized = "+" + digits_only

        # Strict E.164 validation: Must start with '+' and contain 7 to 15 digits following it
        if normalized and normalized.startswith("+"):
            digits_part = normalized[1:]
            if digits_part.isdigit() and 7 <= len(digits_part) <= 15:
                return normalized
                
        return None

    @classmethod
    def normalize_location(cls, location_str):
        """
        Parses location string and standardizes to {city, region, country}.
        Country must be ISO-3166-1 alpha-2.
        """
        if not location_str:
            return {"city": None, "region": None, "country": None}
            
        # Split by comma or semicolon
        parts = [p.strip() for p in re.split(r"[,;]", location_str)]
        
        city = None
        region = None
        country_code = None
        
        # Traverse parts backward to resolve country, then region, then city
        resolved_country = None
        
        # Find country code from text
        for part in reversed(parts):
            val = part.lower()
            if val in cls.COUNTRY_MAPPING:
                resolved_country = cls.COUNTRY_MAPPING[val]
                break
                
        # Fill default country as US or IN if keyword matches
        if not resolved_country:
            # Attempt check for country name in full string
            full_lower = location_str.lower()
            for name, code in cls.COUNTRY_MAPPING.items():
                if name in full_lower:
                    resolved_country = code
                    break
        
        # Extract fields based on parts list
        if len(parts) >= 3:
            city = parts[0]
            region = parts[1]
            country_code = resolved_country or parts[2]
        elif len(parts) == 2:
            city = parts[0]
            # Check if second part is country or region
            p2_lower = parts[1].lower()
            if p2_lower in cls.COUNTRY_MAPPING:
                country_code = cls.COUNTRY_MAPPING[p2_lower]
            else:
                region = parts[1]
                country_code = resolved_country
        else:
            # Only one part
            p_lower = parts[0].lower()
            if p_lower in cls.COUNTRY_MAPPING:
                country_code = cls.COUNTRY_MAPPING[p_lower]
            else:
                city = parts[0]
                country_code = resolved_country
                
        return {
            "city": city or None,
            "region": region or None,
            "country": country_code or None
        }

    @classmethod
    def normalize_skill(cls, skill_str):
        """Standardizes a technology or skill name using the taxonomy map."""
        if not skill_str:
            return None
        cleaned = skill_str.strip().lower()
        if cleaned in cls.SKILL_TAXONOMY:
            return cls.SKILL_TAXONOMY[cleaned]
        # Capitalize words if not in map
        return " ".join(word.capitalize() for word in cleaned.split())

    @staticmethod
    def normalize_date(date_str):
        """
        Standardizes date strings (e.g. 'Jul 2020', '2020-07', 'Current') into 'YYYY-MM'.
        Returns None for current/present or malformed dates.
        """
        if not date_str:
            return None
        cleaned = date_str.strip().lower()
        
        if cleaned in ["current", "present", "now", "ongoing", "active"]:
            return None
            
        # Try formats:
        # Format 1: YYYY-MM or YYYY/MM
        match = re.match(r"^(\d{4})[-/](\d{1,2})$", cleaned)
        if match:
            year, month = match.groups()
            return f"{year}-{int(month):02d}"
            
        # Format 2: Month Year (e.g. 'Jul 2020', 'July 2020')
        # Format 3: Year (e.g. '2020')
        for fmt in ["%b %Y", "%B %Y", "%Y", "%m-%Y", "%m/%Y"]:
            try:
                dt = datetime.strptime(cleaned, fmt)
                # If only year was matched, standard is Jan
                if fmt == "%Y":
                    return f"{dt.year}-01"
                return dt.strftime("%Y-%m")
            except ValueError:
                continue
                
        # If it contains 4 digits, try to extract year
        year_match = re.search(r"\b(\d{4})\b", cleaned)
        if year_match:
            return f"{year_match.group(1)}-01"
            
        return None
