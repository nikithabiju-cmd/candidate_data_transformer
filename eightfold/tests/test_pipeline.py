import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import unittest
from nexus_transformer import (
    CanonicalNormalizer,
    EntityResolver,
    ConfigurationProjector
)

class TestNormalizer(unittest.TestCase):
    def test_email_normalization(self):
        self.assertEqual(CanonicalNormalizer.normalize_email(" NIKITHA@GMAIL.COM "), "nikitha@gmail.com")
        self.assertEqual(CanonicalNormalizer.normalize_email("invalid_email"), None)

    def test_phone_normalization(self):
        self.assertEqual(CanonicalNormalizer.normalize_phone("+91 98765-43210"), "+919876543210")
        self.assertEqual(CanonicalNormalizer.normalize_phone("9876543210", default_region="IN"), "+919876543210")
        self.assertEqual(CanonicalNormalizer.normalize_phone("555-0199", default_region="US"), "+15550199")

    def test_location_normalization(self):
        loc = CanonicalNormalizer.normalize_location("Bengaluru, Karnataka, India")
        self.assertEqual(loc["city"], "Bengaluru")
        self.assertEqual(loc["region"], "Karnataka")
        self.assertEqual(loc["country"], "IN")

        loc2 = CanonicalNormalizer.normalize_location("California, USA")
        self.assertEqual(loc2["city"], "California")
        self.assertEqual(loc2["country"], "US")

    def test_skill_normalization(self):
        self.assertEqual(CanonicalNormalizer.normalize_skill("py"), "Python")
        self.assertEqual(CanonicalNormalizer.normalize_skill("python3"), "Python")
        self.assertEqual(CanonicalNormalizer.normalize_skill("react.js"), "React")
        self.assertEqual(CanonicalNormalizer.normalize_skill("c++"), "C++")

    def test_date_normalization(self):
        self.assertEqual(CanonicalNormalizer.normalize_date("Jul 2020"), "2020-07")
        self.assertEqual(CanonicalNormalizer.normalize_date("2020/05"), "2020-05")
        self.assertEqual(CanonicalNormalizer.normalize_date("Current"), None)


class TestResolverAndProjector(unittest.TestCase):
    def setUp(self):
        self.records = [
            {
                "raw_name": "Nikitha Biju",
                "raw_email": "nikithabiju006@gmail.com",
                "raw_phone": "+91 98765 43210",
                "raw_current_company": "Eightfold AI",
                "raw_title": "Intern",
                "source": "recruiter_csv"
            },
            {
                "raw_name": "Nikitha B.",
                "raw_email": "nikithabiju006@gmail.com",
                "raw_location": "Bengaluru, India",
                "raw_skills": ["py", "reactjs"],
                "source": "github:nikithabiju006"
            }
        ]
        self.resolver = EntityResolver()

    def test_entity_resolution_and_merge(self):
        # Resolve group
        clusters = self.resolver.group_records(self.records)
        # Should merge into 1 cluster
        self.assertEqual(len(clusters), 1)

        # Merge cluster
        profile = self.resolver.merge_cluster(clusters[0])
        self.assertEqual(profile["full_name"], "Nikitha Biju") # Preferred CSV title
        self.assertEqual(profile["emails"][0], "nikithabiju006@gmail.com")
        self.assertEqual(profile["location"]["country"], "IN")
        
        # Verify skills are canonicalized
        skills = [s["name"] for s in profile["skills"]]
        self.assertIn("Python", skills)
        self.assertIn("React", skills)

    def test_projection(self):
        clusters = self.resolver.group_records(self.records)
        profile = self.resolver.merge_cluster(clusters[0])

        config = {
            "fields": [
                { "path": "name", "from": "full_name", "type": "string", "required": True },
                { "path": "email", "from": "emails[0]", "type": "string" },
                { "path": "skills", "from": "skills[].name", "type": "string[]" }
            ],
            "include_confidence": False,
            "on_missing": "null"
        }

        projected = ConfigurationProjector.project_candidate(profile, config)
        self.assertEqual(projected["name"], "Nikitha Biju")
        self.assertEqual(projected["email"], "nikithabiju006@gmail.com")
        self.assertIn("Python", projected["skills"])

    def test_required_validation(self):
        profile = {
            "full_name": None,
            "emails": []
        }
        config = {
            "fields": [
                { "path": "name", "from": "full_name", "type": "string", "required": True }
            ],
            "include_confidence": False,
            "on_missing": "null"
        }
        with self.assertRaises(ValueError):
            ConfigurationProjector.project_candidate(profile, config)

if __name__ == "__main__":
    unittest.main()
