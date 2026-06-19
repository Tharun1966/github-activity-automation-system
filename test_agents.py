import pytest
import sys
from datetime import datetime
from unittest.mock import MagicMock, patch
from daily_commit import select_repository, run_agent
from project_creator import run_agent as run_project_creator
from utils import check_kill_switch

# Mock Logger for tests
@pytest.fixture
def mock_logger():
    return MagicMock()

# --- Repository Selection Tests ---

def test_select_repository_avoids_last_repo(mock_logger):
    """Test that select_repository successfully avoids the last targeted repository when options exist."""
    repo1 = MagicMock()
    repo1.full_name = "user/repo1"
    repo1.fork = False
    repo1.archived = False

    repo2 = MagicMock()
    repo2.full_name = "user/repo2"
    repo2.fork = False
    repo2.archived = False

    repos = [repo1, repo2]
    
    # Avoid repo1
    selected = select_repository(repos, "user/repo1", mock_logger)
    assert selected.full_name == "user/repo2"

    # Avoid repo2
    selected = select_repository(repos, "user/repo2", mock_logger)
    assert selected.full_name == "user/repo1"

def test_select_repository_fallback_if_only_one(mock_logger):
    """Test that select_repository falls back to the only available repository even if it was the last targeted one."""
    repo1 = MagicMock()
    repo1.full_name = "user/repo1"
    repo1.fork = False
    repo1.archived = False

    repos = [repo1]
    
    selected = select_repository(repos, "user/repo1", mock_logger)
    assert selected.full_name == "user/repo1"

def test_select_repository_empty_or_ineligible(mock_logger):
    """Test that select_repository returns None if no eligible repositories exist (e.g. all are forks/archived)."""
    repo1 = MagicMock()
    repo1.full_name = "user/repo1"
    repo1.fork = True  # Fork
    repo1.archived = False

    repo2 = MagicMock()
    repo2.full_name = "user/repo2"
    repo2.fork = False
    repo2.archived = True  # Archived

    repos = [repo1, repo2]
    
    selected = select_repository(repos, "", mock_logger)
    assert selected is None

# --- Kill Switch Tests ---

def test_kill_switch_active(mock_logger):
    """Test that check_kill_switch raises SystemExit when kill_switch is active in the config."""
    config = {"kill_switch": True}
    with pytest.raises(SystemExit) as excinfo:
        check_kill_switch(config, mock_logger)
    assert excinfo.value.code == 0
    mock_logger.warning.assert_called_once_with(
        "Kill switch is ACTIVE. Exiting immediately without making any API calls."
    )

def test_kill_switch_inactive(mock_logger):
    """Test that check_kill_switch does not exit when kill_switch is inactive."""
    config = {"kill_switch": False}
    # Should not raise SystemExit
    check_kill_switch(config, mock_logger)
    mock_logger.warning.assert_not_called()

# --- Idempotency Guard Tests ---

@patch("daily_commit.load_config")
@patch("daily_commit.setup_logging")
@patch("daily_commit.load_state")
@patch("daily_commit.save_state")
@patch("daily_commit.get_github_client")
def test_daily_commit_idempotency_prevents_run(mock_client, mock_save, mock_load_state, mock_log, mock_config):
    """Test that Daily Commit Agent skips execution if it already ran today (idempotency)."""
    mock_config.return_value = {"kill_switch": False}
    mock_load_state.return_value = {
        "daily_commit": {
            "last_run_date": datetime.today().strftime("%Y-%m-%d"),
            "last_repo_name": "user/repo"
        }
    }
    
    with pytest.raises(SystemExit) as excinfo:
        run_agent(force=False)
        
    assert excinfo.value.code == 0
    # Client should NOT be initialized since we exit early
    mock_client.assert_not_called()

@patch("daily_commit.load_config")
@patch("daily_commit.setup_logging")
@patch("daily_commit.load_state")
@patch("daily_commit.save_state")
@patch("daily_commit.get_github_client")
def test_daily_commit_force_bypasses_idempotency(mock_client, mock_save, mock_load_state, mock_log, mock_config):
    """Test that the force flag successfully bypasses the idempotency check."""
    mock_config.return_value = {
        "kill_switch": False,
        "daily_commit": {
            "target_file": ".contributions",
            "min_commits": 1,
            "max_commits": 1,
            "commit_messages": ["test commit"]
        }
    }
    mock_load_state.return_value = {
        "daily_commit": {
            "last_run_date": datetime.today().strftime("%Y-%m-%d"), # Already ran today
            "last_repo_name": "user/repo1"
        }
    }
    
    # Mock PyGithub structures
    github_inst = MagicMock()
    mock_client.return_value = github_inst
    
    user_mock = MagicMock()
    github_inst.get_user.return_value = user_mock
    
    repo1 = MagicMock()
    repo1.full_name = "user/repo1"
    repo1.fork = False
    repo1.archived = False
    repo1.default_branch = "main"
    
    # Mock file contents query
    file_content_mock = MagicMock()
    file_content_mock.decoded_content = b"old content\n"
    file_content_mock.sha = "12345"
    repo1.get_contents.return_value = file_content_mock
    
    user_mock.get_repos.return_value = [repo1]
    
    # Run agent with force=True, shouldn't raise SystemExit early
    run_agent(force=True)
    
    # Verify GitHub API interaction took place
    github_inst.get_user.assert_called_once()
    repo1.update_file.assert_called_once()
    mock_save.assert_called_once()

# --- Project Creator Interval Tests ---

@patch("project_creator.load_config")
@patch("project_creator.setup_logging")
@patch("project_creator.load_state")
@patch("project_creator.save_state")
@patch("project_creator.get_github_client")
def test_project_creator_interval_prevents_run(mock_client, mock_save, mock_load_state, mock_log, mock_config):
    """Test that Project Creator Agent skips execution if run interval has not elapsed."""
    mock_config.return_value = {
        "kill_switch": False,
        "project_creator": {
            "run_interval_days": 7
        }
    }
    mock_load_state.return_value = {
        "project_creator": {
            "last_run_date": datetime.today().strftime("%Y-%m-%d"), # Ran today
            "created_projects": []
        }
    }
    
    with pytest.raises(SystemExit) as excinfo:
        run_project_creator(force=False)
        
    assert excinfo.value.code == 0
    # Client should not be initialized
    mock_client.assert_not_called()
