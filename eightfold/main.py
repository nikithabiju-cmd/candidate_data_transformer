import os
import argparse
import json
from nexus_transformer import (
    RecruiterCSVParser,
    GitHubAPIParser,
    EntityResolver,
    ConfigurationProjector
)

def run_pipeline(csv_path, github_inputs, config_path, output_path, use_live_api=False, api_token=None):
    parsed_records = []

    # 1. Parse CSV structured input
    if csv_path:
        if os.path.exists(csv_path):
            print(f"[*] Ingesting structured CSV: {csv_path}")
            csv_parser = RecruiterCSVParser(csv_path)
            csv_records = csv_parser.parse()
            parsed_records.extend(csv_records)
            print(f"[+] Loaded {len(csv_records)} records from CSV.")
        else:
            print(f"[Error] CSV path does not exist: {csv_path}")

    # 2. Parse GitHub unstructured input
    if github_inputs:
        github_parser = GitHubAPIParser(use_live_api=use_live_api, api_token=api_token)
        for input_item in github_inputs:
            print(f"[*] Ingesting unstructured GitHub profile: {input_item}")
            gh_record = github_parser.parse(input_item)
            if gh_record:
                parsed_records.append(gh_record)
                print(f"[+] Loaded GitHub profile record for: {gh_record.get('raw_name')}")

    if not parsed_records:
        print("[Warning] No raw records ingested. Exiting.")
        return

    # 3. Perform Entity Linkage & Merging
    print("[*] Running Entity Resolution & Merging Grid...")
    resolver = EntityResolver()
    merged_profiles = resolver.resolve(parsed_records)
    print(f"[+] Merged raw records into {len(merged_profiles)} canonical profiles.")

    # 4. Handle Config Projection
    output_payload = merged_profiles
    if config_path:
        if os.path.exists(config_path):
            print(f"[*] Applying dynamic output projection config: {config_path}")
            with open(config_path, 'r', encoding='utf-8') as f:
                config = json.load(f)
            output_payload = ConfigurationProjector.project_all(merged_profiles, config)
            print("[+] Output projected successfully.")
        else:
            print(f"[Error] Config path does not exist: {config_path}. Outputting standard schema.")

    # 5. Output Result
    result_json = json.dumps(output_payload, indent=2)
    if output_path:
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(result_json)
        print(f"[+] Results saved to: {output_path}")
    else:
        print("\n=== PIPELINE OUTPUT ===")
        print(result_json)
        print("=======================")

def main():
    parser = argparse.ArgumentParser(description="Nexus Multi-Source Candidate Data Transformer")
    parser.add_argument("--csv", type=str, help="Path to Recruiter CSV file")
    parser.add_argument("--github", type=str, help="Comma-separated GitHub URLs or Usernames")
    parser.add_argument("--config", type=str, help="Path to projection configuration JSON")
    parser.add_argument("--output", type=str, help="Path to write the resulting output JSON")
    parser.add_argument("--live", action="store_true", help="Enable live API calls to GitHub (requires internet)")
    parser.add_argument("--token", type=str, help="GitHub API personal access token for live requests")
    
    args = parser.parse_args()

    gh_list = [x.strip() for x in args.github.split(",")] if args.github else []
    
    run_pipeline(
        csv_path=args.csv,
        github_inputs=gh_list,
        config_path=args.config,
        output_path=args.output,
        use_live_api=args.live,
        api_token=args.token
    )

if __name__ == "__main__":
    main()
