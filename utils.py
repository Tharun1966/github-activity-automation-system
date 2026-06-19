import os
import sys
import json
import logging
from datetime import datetime
from dotenv import load_dotenv
from github import Github, GithubException

# Load environment variables from .env file
load_dotenv()

CONFIG_PATH = os.path.join(os.path.dirname(__file__), "config.json")
STATE_PATH = os.path.join(os.path.dirname(__file__), "state.json")

def load_config():
    """Loads configuration settings from config.json."""
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            config = json.load(f)
        return config
    except FileNotFoundError:
        print(f"Error: Configuration file not found at {CONFIG_PATH}")
        sys.exit(1)
    except json.JSONDecodeError as e:
        print(f"Error: Invalid JSON in config file: {e}")
        sys.exit(1)

def setup_logging(config):
    """Sets up logging to stdout and the configured log file."""
    log_file = config.get("log_file", "automation.log")
    
    # Define log format
    log_format = "%(asctime)s [%(levelname)s] %(message)s"
    formatter = logging.Formatter(log_format)
    
    logger = logging.getLogger("github_automation")
    logger.setLevel(logging.INFO)
    
    # Remove existing handlers to avoid duplicates
    if logger.hasHandlers():
        logger.handlers.clear()
        
    # File handler
    try:
        fh = logging.FileHandler(log_file, encoding="utf-8")
        fh.setFormatter(formatter)
        logger.addHandler(fh)
    except Exception as e:
        print(f"Warning: Could not create log file handler: {e}")
        
    # Console handler
    ch = logging.StreamHandler(sys.stdout)
    ch.setFormatter(formatter)
    logger.addHandler(ch)
    
    return logger

def check_kill_switch(config, logger=None):
    """Checks the kill switch in config and exits immediately if active."""
    if config.get("kill_switch", False):
        msg = "Kill switch is ACTIVE. Exiting immediately without making any API calls."
        if logger:
            logger.warning(msg)
        else:
            print(msg)
        sys.exit(0)

def load_state():
    """Loads state details from state.json."""
    try:
        with open(STATE_PATH, "r", encoding="utf-8") as f:
            state = json.load(f)
        return state
    except FileNotFoundError:
        # Fallback default state
        return {
            "daily_commit": {
                "last_run_date": "",
                "last_repo_name": ""
            },
            "project_creator": {
                "last_run_date": "",
                "created_projects": []
            }
        }
    except json.JSONDecodeError:
        return {
            "daily_commit": {
                "last_run_date": "",
                "last_repo_name": ""
            },
            "project_creator": {
                "last_run_date": "",
                "created_projects": []
            }
        }

def save_state(state):
    """Saves state details back to state.json."""
    try:
        with open(STATE_PATH, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2, ensure_ascii=False)
    except Exception as e:
        print(f"Error saving state: {e}")

def get_github_client(logger):
    """Initializes and returns an authenticated PyGithub Github client."""
    token = os.getenv("GITHUB_TOKEN")
    if not token or token == "xxxx":
        logger.error("GITHUB_TOKEN is missing or not configured in environment/.env file.")
        sys.exit(1)
        
    try:
        # Quick credential verification
        g = Github(token)
        # Accessing authenticated user details to trigger an API check
        user = g.get_user()
        logger.info(f"Authenticated successfully as GitHub user: {user.login}")
        return g
    except GithubException as e:
        logger.error(f"GitHub authentication failed: {e}")
        sys.exit(1)
    except Exception as e:
        logger.error(f"Unexpected error during GitHub client initialization: {e}")
        sys.exit(1)
