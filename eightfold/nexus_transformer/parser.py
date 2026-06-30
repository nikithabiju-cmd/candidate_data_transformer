import os
import csv
import json
import re
import urllib.parse
import requests

class RecruiterCSVParser:
    """
    Parses structured Recruiter CSV exports.
    Expected columns: name, email, phone, current_company, title
    """
    def __init__(self, file_path):
        self.file_path = file_path

    def parse(self):
        records = []
        if not os.path.exists(self.file_path):
            raise FileNotFoundError(f"CSV file not found: {self.file_path}")

        with open(self.file_path, mode='r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            # Normalize headers by stripping whitespace and converting to lowercase
            reader.fieldnames = [name.strip().lower() for name in reader.fieldnames]
            
            for row_idx, row in enumerate(reader, start=1):
                name = row.get('name', '').strip()
                email = row.get('email', '').strip()
                phone = row.get('phone', '').strip()
                company = row.get('current_company', '').strip()
                title = row.get('title', '').strip()

                # Basic validation: Skip records completely missing both name and email
                if not name and not email:
                    print(f"[Warning] Row {row_idx} is malformed (missing name and email). Skipping.")
                    continue

                records.append({
                    "raw_name": name or None,
                    "raw_email": email or None,
                    "raw_phone": phone or None,
                    "raw_current_company": company or None,
                    "raw_title": title or None,
                    "source": "recruiter_csv",
                    "row_index": row_idx
                })
        return records


class GitHubAPIParser:
    """
    Parses unstructured candidate data from GitHub Profile URLs or Usernames.
    Utilizes local cache by default for offline execution, but falls back
    to live API requests if credentials or live mode is configured.
    """
    def __init__(self, cache_dir=None, use_live_api=False, api_token=None):
        self.cache_dir = cache_dir or os.path.join(os.path.dirname(os.path.dirname(__file__)), 'mock_data', 'github_cache')
        self.use_live_api = use_live_api
        self.api_token = api_token

    def _extract_username(self, url_or_username):
        """Extracts username from a GitHub URL or returns the input string if it's already a username."""
        clean = url_or_username.strip()
        if not clean:
            return None
        # Check if URL
        if "github.com/" in clean:
            parsed = urllib.parse.urlparse(clean)
            path = parsed.path.strip("/")
            # The username is the first segment of path (e.g. github.com/username/repo -> username)
            parts = path.split("/")
            return parts[0] if parts else None
        return clean

    def parse(self, url_or_username):
        username = self._extract_username(url_or_username)
        if not username:
            print(f"[Warning] Invalid GitHub identifier: {url_or_username}")
            return None

        profile_data = None
        repos_data = []

        # Attempt Live API if requested
        if self.use_live_api:
            try:
                headers = {}
                if self.api_token:
                    headers["Authorization"] = f"token {self.api_token}"
                
                # Fetch profile
                p_res = requests.get(f"https://api.github.com/users/{username}", headers=headers, timeout=10)
                if p_res.status_code == 200:
                    profile_data = p_res.json()
                    # Fetch repos
                    r_res = requests.get(f"https://api.github.com/users/{username}/repos?per_page=100", headers=headers, timeout=10)
                    if r_res.status_code == 200:
                        repos_data = r_res.json()
                else:
                    print(f"[Warning] Live GitHub API returned status {p_res.status_code} for user {username}. Falling back to cache.")
            except Exception as e:
                print(f"[Warning] Failed to fetch live GitHub data: {e}. Falling back to cache.")

        # Fallback to Local Offline Cache
        if not profile_data:
            cache_file = os.path.join(self.cache_dir, f"{username}.json")
            if os.path.exists(cache_file):
                with open(cache_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    profile_data = data.get("profile")
                    repos_data = data.get("repos", [])
            else:
                print(f"[Warning] Cache file not found for GitHub user '{username}' at {cache_file}.")
                return None

        # Process and structure raw values
        raw_name = profile_data.get("name") or profile_data.get("login")
        raw_email = profile_data.get("email")
        raw_location = profile_data.get("location")
        raw_bio = profile_data.get("bio")
        blog = profile_data.get("blog")

        # Gather links
        links = [f"https://github.com/{username}"]
        if blog:
            links.append(blog)

        # Extract skills from repos and bio
        languages = set()
        skills = []
        
        # Populate direct language listings
        for repo in repos_data:
            lang = repo.get("language")
            if lang:
                languages.add(lang)
            
            # Check desc and name for potential skills (keywords)
            for text in [repo.get("name", ""), repo.get("description", "") or ""]:
                # Simple keyword matcher for popular tech
                for tech in ["React", "TensorFlow", "PyTorch", "NodeJS", "Express", "TailwindCSS", "PostgreSQL", "MongoDB"]:
                    if re.search(r'\b' + re.escape(tech) + r'\b', text, re.IGNORECASE):
                        skills.append(tech)

        for lang in languages:
            skills.append(lang)
            
        skills = list(set(skills))

        # Extract experience metrics from profile creation and repo updates
        created_at = profile_data.get("created_at")
        
        # Structure the parsed output
        return {
            "raw_name": raw_name,
            "raw_email": raw_email,
            "raw_location": raw_location,
            "raw_bio": raw_bio,
            "raw_skills": skills,
            "raw_links": links,
            "raw_repos_count": len(repos_data),
            "raw_total_stars": sum(repo.get("stargazers_count", 0) for repo in repos_data),
            "raw_created_at": created_at,
            "source": f"github:{username}"
        }
