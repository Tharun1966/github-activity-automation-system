# GitHub Activity Automation System

The GitHub Activity Automation System is a configurable, automated agentic solution that maintains active GitHub profiles. It consists of two primary agents: the **Daily Commit Agent**, which automatically commits activity markers to existing repositories, and the **Project Creator Agent**, which programmatically generates and seeds brand-new stub projects.

---

## 1. Prerequisites

Before setting up the system, make sure you have the following installed:
* **Python**: Version 3.10 or higher.
* **Git**: Installed and configured on your path.
* **GitHub Account**: A valid account with write access to repositories.

---

## 2. Project Structure

```text
github-activity-automation-system/
│
├── config.json          # Configuration parameters for both agents (no magic values)
├── state.json           # Local state persistence (tracks run dates and history)
├── utils.py             # Shared helper module (logging, configurations, state, auth)
├── daily_commit.py      # Daily Commit Agent entry point
├── project_creator.py   # Project Creator Agent entry point
├── test_agents.py       # Pytest unit tests for agent logic and guards
├── requirements.txt     # List of pinned dependencies
├── .env                 # Environment secrets (loaded via python-dotenv, not committed)
└── README.md            # System documentation (this file)
```

---

## 3. Setup Instructions

Follow these step-by-step instructions to get the system running locally:

### Step 3.1: Clone the Repository
Clone this repository to your local machine:
```bash
git clone https://github.com/your-username/github-activity-automation-system.git
cd github-activity-automation-system
```

### Step 3.2: Create and Activate Virtual Environment
Create a virtual environment named `venv` inside the project root:

* **Windows (PowerShell)**:
  ```powershell
  python -m venv venv
  venv\Scripts\Activate.ps1
  ```
* **macOS / Linux**:
  ```bash
  python3 -m venv venv
  source venv/bin/activate
  ```

### Step 3.3: Install Dependencies
Install all required libraries inside the virtual environment:
```bash
pip install -r requirements.txt
```

---

## 4. API Key & Credentials Setup

Both agents interact with GitHub on your behalf and require a Personal Access Token (PAT).

1. Go to your GitHub account settings: **Settings > Developer settings > Personal access tokens > Tokens (classic)**.
2. Click **Generate new token (classic)**.
3. Provide a name and select the **`repo`** scope (Full control of private and public repositories).
4. Click **Generate token** and copy it immediately.
5. Create a `.env` file in the root of the project (already ignored by `.gitignore`) and add your token:
   ```env
   GITHUB_TOKEN=ghp_yourActualTokenHere
   ```
*(Optional)* If you wish to use the Project Creator Agent with AI-driven ideas, add your Hugging Face API Token:
```env
HUGGINGFACE_TOKEN=hf_yourHuggingFaceTokenHere
```

---

## 5. Configuration Guide (`config.json`)

All runtime options are managed in a single file [config.json](file:///c:/Users/adapa/OneDrive/Documents/github-activity-automation-system/config.json). You do not need to modify any Python source files to adjust settings.

| Key | Description | Default Value |
| :--- | :--- | :--- |
| `kill_switch` | Emergency flag. When set to `true`, both agents abort immediately. | `false` |
| `log_file` | Path to the output log file. Logs are also sent to stdout. | `"automation.log"` |
| `daily_commit.target_file` | Tracking filename created/updated in targeted repositories. | `".contributions"` |
| `daily_commit.min_commits` | Minimum commits made in a single execution. | `1` |
| `daily_commit.max_commits` | Maximum commits made in a single execution. | `3` |
| `daily_commit.commit_messages` | Array of commit messages chosen randomly for activity commits. | `[...]` |
| `project_creator.run_interval_days` | Number of days to wait between creating new repositories. | `7` |
| `project_creator.languages` | Target languages for starter repositories. | `["python", "javascript"]` |
| `project_creator.project_name_prefix` | Prefix added to all programmatically created repositories. | `"auto-stub-"` |
| `project_creator.fallback_ideas` | List of structures used when the AI API is not active or fails. | `[...]` |

---

## 6. Running the Agents

Make sure your virtual environment is activated before running the commands.

### 6.1 Daily Commit Agent
By default, the Daily Commit Agent operates idempotently. If it has already run today, running it again does nothing.
* **Normal Run**:
  ```bash
  python daily_commit.py
  ```
* **Force Run (bypasses idempotency guard)**:
  ```bash
  python daily_commit.py --force
  ```

### 6.2 Project Creator Agent
Operates based on the configured interval (e.g. every 7 days). If the interval hasn't elapsed, it exits.
* **Normal Run**:
  ```bash
  python project_creator.py
  ```
* **Force Run (bypasses interval guard)**:
  ```bash
  python project_creator.py --force
  ```

### 6.3 Run Tests
Execute the unit test suite to verify the logic and guards:
```bash
pytest test_agents.py -v
```

---

## 7. Scheduling Automated Runs

To keep your profile active continuously, schedule the scripts to run daily.

### Option A: Windows Task Scheduler (Windows)
1. Open **Task Scheduler** and click **Create Basic Task**.
2. Set the trigger to **Daily** and choose a start time.
3. Under Action, select **Start a program**.
4. In the Program/script box, enter the path to the virtual environment's python executable:
   `C:\path\to\your\github-activity-automation-system\venv\Scripts\python.exe`
5. In the Add arguments box, enter:
   `daily_commit.py`
6. In the Start in box, enter the absolute path to your project root folder.
7. Click Finish. Repeat the steps to schedule `project_creator.py` if desired.

### Option B: Cron Job (Linux / macOS)
Add a cron job to run the agent every day at a specific hour (e.g. 10:00 AM):
```bash
0 10 * * * /path/to/github-activity-automation-system/venv/bin/python /path/to/github-activity-automation-system/daily_commit.py >> /path/to/github-activity-automation-system/cron.log 2>&1
```

---

## 8. Kill Switch

If you need to instantly halt all operations, open `config.json` and set the `"kill_switch"` property to `true`:
```json
{
  "kill_switch": true,
  ...
}
```
When active, executing any agent command logs a warning and exits immediately without making any requests or API calls.

---

## 9. Troubleshooting

* **Error: `GITHUB_TOKEN is missing or not configured`**
  * *Cause*: Your `.env` file does not exist, or the `GITHUB_TOKEN` variable is missing or set to `xxxx`.
  * *Fix*: Create a `.env` file in the root directory and ensure it contains your token in the format: `GITHUB_TOKEN=ghp_yourToken`.

* **Error: `GitHub API Error ... "sha" wasn't supplied.`**
  * *Cause*: Making multiple updates to a file in a loop without providing the updated SHA of the last commit.
  * *Fix*: The system has been optimized to automatically track and feed back the updated SHA returned by the API during consecutive file updates, mitigating this issue.

* **Error: `GitHub API error occurred ... 401 Unauthorized`**
  * *Cause*: Your Personal Access Token has expired, been revoked, or lacks the necessary scopes.
  * *Fix*: Re-generate a classic Personal Access Token with the `repo` scope selected, copy it, and update the value in your `.env` file.
