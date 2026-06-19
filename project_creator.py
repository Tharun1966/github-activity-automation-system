import os
import sys
import random
import argparse
from datetime import datetime
import requests
from github import GithubException
from utils import load_config, setup_logging, check_kill_switch, load_state, save_state, get_github_client

def get_args():
    """Parses command line arguments."""
    parser = argparse.ArgumentParser(description="Project Creator Agent for auto-generating GitHub repositories.")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Bypass the frequency interval guard and force execution."
    )
    return parser.parse_args()

def fetch_ai_project_idea(hf_token, language_pool, logger):
    """Attempts to generate a unique project idea using the Hugging Face Inference API."""
    if not hf_token or hf_token == "xxxx":
        return None

    # We use a reliable instruction-tuned model from Hugging Face
    model_id = "Qwen/Qwen2.5-7B-Instruct"
    api_url = f"https://api-inference.huggingface.co/models/{model_id}"
    headers = {"Authorization": f"Bearer {hf_token}"}
    
    language = random.choice(language_pool)
    prompt = (
        f"Generate a mini project idea for a github repository in {language}. "
        "Respond ONLY with a valid raw JSON object. Do not wrap in markdown codeblocks. "
        "The JSON object must have keys: "
        "'name' (a lowercase kebab-case string under 25 chars, e.g. 'cli-weather-tool'), "
        "'description' (a brief one-sentence description of what the project does), "
        "'files' (a dictionary where keys are filenames and values are the string content of starter/boilerplate files). "
        "Provide at least two starter files: one main source file and one configuration file (like requirements.txt or package.json)."
    )

    try:
        logger.info(f"Calling Hugging Face Inference API ({model_id}) for a {language} project idea...")
        response = requests.post(
            api_url,
            json={"inputs": prompt, "parameters": {"max_new_tokens": 400, "temperature": 0.7}},
            headers=headers,
            timeout=15
        )
        
        if response.status_code == 200:
            result = response.json()
            text = ""
            if isinstance(result, list) and len(result) > 0:
                text = result[0].get("generated_text", "").strip()
            elif isinstance(result, dict):
                text = result.get("generated_text", "").strip()

            # Clean markdown code blocks if the model wrapped the JSON
            if text.startswith("```"):
                lines = text.splitlines()
                if len(lines) > 2:
                    text = "\n".join(lines[1:-1]).strip()
                    if text.startswith("json"):
                        text = text[4:].strip()

            import json
            idea = json.loads(text)
            
            # Basic schema validation
            if "name" in idea and "description" in idea and "files" in idea:
                # Ensure language matches what we selected
                idea["language"] = language
                logger.info(f"Successfully generated project idea: '{idea['name']}' using AI.")
                return idea
            else:
                logger.warning("AI response JSON did not match expected schema.")
        else:
            logger.warning(f"HF API returned status code {response.status_code}: {response.text}")
    except Exception as e:
        logger.warning(f"Error calling external AI API: {e}")
    
    return None

def get_project_idea(config, logger):
    """Returns a project idea: from external AI API, or fallback to config."""
    creator_config = config.get("project_creator", {})
    languages = creator_config.get("languages", ["python", "javascript"])
    
    # Check if Hugging Face Token is in env
    hf_token = os.getenv("HUGGINGFACE_TOKEN")
    
    # Try AI generation first
    idea = fetch_ai_project_idea(hf_token, languages, logger)
    if idea:
        return idea

    logger.info("Using pre-configured project ideas from config.json.")
    fallback_ideas = creator_config.get("fallback_ideas", [])
    
    if not fallback_ideas:
        # Emergency default fallback
        return {
            "name": "basic-utility",
            "description": "A basic starter repository stub for general automation utility.",
            "language": "python",
            "files": {
                "main.py": "def main():\n    print('Automation stub initialized.')\n\nif __name__ == '__main__':\n    main()\n",
                "requirements.txt": ""
            }
        }

    # Filter out already created fallback projects if possible to avoid duplicates
    state = load_state()
    created = state.get("project_creator", {}).get("created_projects", [])
    prefix = creator_config.get("project_name_prefix", "auto-stub-")
    
    eligible_ideas = [i for i in fallback_ideas if f"{prefix}{i['name']}" not in created]
    
    if eligible_ideas:
        selected_idea = random.choice(eligible_ideas)
    else:
        # Fallback to choosing any if all have been used
        selected_idea = random.choice(fallback_ideas)
        logger.warning("All pre-configured fallback ideas have already been created. Re-using one.")

    return selected_idea

def get_gitignore_content(language):
    """Returns a standard small gitignore content depending on the language."""
    if language.lower() == "python":
        return (
            "__pycache__/\n"
            "*.py[cod]\n"
            "*$py.class\n"
            ".venv/\n"
            "venv/\n"
            "env/\n"
            "*.log\n"
        )
    elif language.lower() == "javascript":
        return (
            "node_modules/\n"
            "npm-debug.log*\n"
            "yarn-debug.log*\n"
            "yarn-error.log*\n"
            "*.log\n"
            ".env\n"
        )
    else:
        return "*.log\n.DS_Store\n"

def run_agent(force=False):
    """Main execution block for the Project Creator Agent."""
    config = load_config()
    logger = setup_logging(config)
    
    logger.info("Starting Project Creator Agent...")
    
    # 1. Kill Switch Check
    check_kill_switch(config, logger)
    
    # 2. Run Frequency Interval Check
    state = load_state()
    creator_config = config.get("project_creator", {})
    interval_days = creator_config.get("run_interval_days", 7)
    
    last_run_str = state.get("project_creator", {}).get("last_run_date", "")
    today_str = datetime.now().strftime("%Y-%m-%d")
    
    if last_run_str and not force:
        try:
            last_run_date = datetime.strptime(last_run_str, "%Y-%m-%d")
            days_elapsed = (datetime.now() - last_run_date).days
            if days_elapsed < interval_days:
                logger.info(
                    f"Skipping run (Interval Guard). Last run was on {last_run_str} ({days_elapsed} days ago). "
                    f"Configured interval is {interval_days} days. Use --force to override."
                )
                sys.exit(0)
        except ValueError as e:
            logger.warning(f"Could not parse last run date '{last_run_str}': {e}. Proceeding.")

    # 3. Authenticate with GitHub
    g = get_github_client(logger)
    
    try:
        # 4. Generate Project Idea
        idea = get_project_idea(config, logger)
        prefix = creator_config.get("project_name_prefix", "auto-stub-")
        base_name = idea["name"]
        
        # Suffix a timestamp or random number if needed to guarantee uniqueness on GitHub
        repo_name = f"{prefix}{base_name}"
        repo_desc = idea.get("description", "Automated stub repository")
        
        logger.info(f"Attempting to create repository: '{repo_name}'...")
        user = g.get_user()
        
        # Verify if repository name already exists on user's account
        try:
            repo = user.get_repo(repo_name)
            logger.warning(f"Repository '{repo_name}' already exists. Appending timestamp for uniqueness.")
            timestamp_suffix = datetime.now().strftime("%H%M%S")
            repo_name = f"{repo_name}-{timestamp_suffix}"
        except GithubException as ge:
            if ge.status != 404:
                raise ge

        # Create the repository on GitHub
        repo = user.create_repo(
            name=repo_name,
            description=repo_desc,
            private=False,
            auto_init=False # We will initialize the files ourselves
        )
        logger.info(f"Created repository on GitHub: {repo.html_url}")
        
        # 5. Populate files
        # A. README.md
        readme_content = (
            f"# {repo_name}\n\n"
            f"{repo_desc}\n\n"
            f"## Details\n"
            f"- **Primary Language**: {idea.get('language', 'Unknown')}\n"
            f"- **Generated At**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n"
            f"---  \n"
            f"*This repository was automatically generated and seeded by the Project Creator Agent.*"
        )
        repo.create_file("README.md", "chore: initialize README.md", readme_content)
        
        # B. .gitignore
        gitignore_content = get_gitignore_content(idea.get("language", ""))
        repo.create_file(".gitignore", "chore: add .gitignore", gitignore_content)
        
        # C. Starter files from the idea definition
        files = idea.get("files", {})
        for filepath, content in files.items():
            repo.create_file(filepath, f"feat: add starter {filepath}", content)
            logger.info(f"Seeded starter file '{filepath}' in '{repo_name}'")
            
        # 6. Update state
        state["project_creator"]["last_run_date"] = today_str
        if repo_name not in state["project_creator"]["created_projects"]:
            state["project_creator"]["created_projects"].append(repo_name)
        save_state(state)
        
        logger.info("Project Creator Agent completed successfully.")
        
    except GithubException as e:
        logger.error(f"GitHub API error occurred during Project Creator execution: {e}")
        sys.exit(1)
    except Exception as e:
        logger.error(f"An unexpected error occurred during Project Creator execution: {e}")
        sys.exit(1)

if __name__ == "__main__":
    args = get_args()
    run_agent(force=args.force)
