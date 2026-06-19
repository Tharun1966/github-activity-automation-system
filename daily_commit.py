import sys
import random
import argparse
from datetime import datetime
from github import GithubException
from utils import load_config, setup_logging, check_kill_switch, load_state, save_state, get_github_client

def get_args():
    """Parses command line arguments."""
    parser = argparse.ArgumentParser(description="Daily Commit Agent for keeping GitHub active.")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Bypass the once-per-day guard and force execution."
    )
    return parser.parse_args()

def select_repository(repos, last_repo_name, logger):
    """Selects a repository randomly, avoiding the last targeted one if possible."""
    if not repos:
        logger.error("No repositories available for selection.")
        return None

    # Filter out forks and archived repositories
    active_repos = [r for r in repos if not r.fork and not r.archived]
    if not active_repos:
        logger.warning("All user repositories are either forks or archived.")
        return None

    # Try to avoid the last targeted repository
    eligible_repos = [r for r in active_repos if r.full_name != last_repo_name]
    
    if eligible_repos:
        selected = random.choice(eligible_repos)
        logger.info(f"Selected repo '{selected.full_name}' from {len(eligible_repos)} eligible repositories (avoiding '{last_repo_name}').")
        return selected
    else:
        # Fallback to any active repository if no other options are available (e.g. only 1 repository exists)
        selected = random.choice(active_repos)
        logger.info(f"Selected repo '{selected.full_name}' as fallback (only 1 active repository exists or matches last targeted).")
        return selected

def make_commits(repo, config, logger):
    """Makes a configurable number of contribution commits to the repository."""
    daily_config = config.get("daily_commit", {})
    target_file = daily_config.get("target_file", ".contributions")
    min_commits = daily_config.get("min_commits", 1)
    max_commits = daily_config.get("max_commits", 3)
    message_pool = daily_config.get("commit_messages", ["docs: update contribution history"])

    num_commits = random.randint(min_commits, max_commits)
    logger.info(f"Planning to make {num_commits} commit(s) to '{repo.full_name}' in file '{target_file}' on branch '{repo.default_branch}'.")

    # 1. Fetch current content and SHA once to prevent caching/replication lag issues
    try:
        file_content = repo.get_contents(target_file, ref=repo.default_branch)
        current_content = file_content.decoded_content.decode("utf-8")
        sha = file_content.sha
        exists = True
        logger.info(f"File '{target_file}' exists. Initial SHA: {sha}")
    except GithubException as ge:
        if ge.status == 404:
            current_content = ""
            sha = None
            exists = False
            logger.info(f"File '{target_file}' does not exist yet. Will create it on the first commit.")
        else:
            logger.error(f"Failed to check target file '{target_file}' existence: {ge}")
            raise ge

    for i in range(num_commits):
        commit_msg = random.choice(message_pool)
        timestamp = datetime.now().isoformat()
        new_line = f"{timestamp} - Automated activity sync commit {i + 1} of {num_commits}\n"
        current_content += new_line
        
        try:
            if not exists and i == 0:
                # Create file
                res = repo.create_file(
                    path=target_file,
                    message=commit_msg,
                    content=current_content,
                    branch=repo.default_branch
                )
                sha = res["content"].sha
                exists = True
                logger.info(f"Successfully created '{target_file}' in '{repo.full_name}' (Commit {i + 1}/{num_commits}: '{commit_msg}', new SHA: {sha})")
            else:
                # Update file
                res = repo.update_file(
                    path=target_file,
                    message=commit_msg,
                    content=current_content,
                    sha=sha,
                    branch=repo.default_branch
                )
                sha = res["content"].sha
                logger.info(f"Successfully updated '{target_file}' in '{repo.full_name}' (Commit {i + 1}/{num_commits}: '{commit_msg}', new SHA: {sha})")
        except GithubException as e:
            logger.error(f"GitHub API Error during commit {i + 1} to '{repo.full_name}': {e}")
            raise e
        except Exception as e:
            logger.error(f"Unexpected error during commit {i + 1} to '{repo.full_name}': {e}")
            raise e

def run_agent(force=False):
    """Main execution block for the Daily Commit Agent."""
    config = load_config()
    logger = setup_logging(config)
    
    logger.info("Starting Daily Commit Agent...")
    
    # 1. Kill Switch Check
    check_kill_switch(config, logger)
    
    # 2. Idempotency Check
    state = load_state()
    today_str = datetime.now().strftime("%Y-%m-%d")
    last_run_date = state.get("daily_commit", {}).get("last_run_date", "")
    
    if last_run_date == today_str and not force:
        logger.info(f"Daily Commit Agent already executed today ({today_str}). Skipping run (Idempotent). Use --force to override.")
        sys.exit(0)
        
    # 3. GitHub Client Init
    g = get_github_client(logger)
    
    try:
        user = g.get_user()
        # Fetching all repositories for authenticated user
        logger.info("Fetching user repositories...")
        repos = list(user.get_repos())
        
        last_repo_name = state.get("daily_commit", {}).get("last_repo_name", "")
        selected_repo = select_repository(repos, last_repo_name, logger)
        
        if not selected_repo:
            logger.error("No eligible repository found to commit to.")
            sys.exit(1)
            
        # 4. Perform commits
        make_commits(selected_repo, config, logger)
        
        # 5. Update state
        state["daily_commit"]["last_run_date"] = today_str
        state["daily_commit"]["last_repo_name"] = selected_repo.full_name
        save_state(state)
        
        logger.info("Daily Commit Agent completed successfully.")
        
    except GithubException as e:
        logger.error(f"GitHub API error occurred during Daily Commit execution: {e}")
        sys.exit(1)
    except Exception as e:
        logger.error(f"An unexpected error occurred during Daily Commit execution: {e}")
        sys.exit(1)

if __name__ == "__main__":
    args = get_args()
    run_agent(force=args.force)
