# Study Planner

Study Planner is a Streamlit app for turning coursework deadlines into a weekly schedule. Set a daily study target for an assignment, fit it around lectures, and use the timer to track how much time you actually spend on it.

## Plan your first study session

1. Sign in with Google. In **Plan → Subjects**, add a subject such as Databases and give it a short code like DB.
2. In **Plan → Tasks**, add “Finish the SQL assignment”, choose a deadline, and set a daily target of 30 minutes. Choose today's weekday if you want to try the timer right away.
3. Add lectures or other commitments under **Fixed Events**. Open **Schedule** to check the week for overlaps.
4. In **Today**, start the timer on your task. Stop it when you finish studying, then check **Dashboard** for your progress.

**Chat** can also make changes to your planner. Try “Add a subject called Statistics with the short code STAT.” Check **Plan** to see the result.

## Run locally

Use Python 3.12, Git, and a Supabase project with PostgreSQL and Google sign-in. An OpenAI API key is only needed for Chat.

### 1. Install dependencies

From a macOS or Linux terminal, run the following commands.

```bash
git clone https://github.com/Nisal64/Study_Management.git
cd Study_Management
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

On Windows PowerShell, use `py -3.12 -m venv .venv`, activate with `.\.venv\Scripts\Activate.ps1`, and copy the template with `Copy-Item .env.example .env`.

### 2. Configure Google sign-in

Enable Google as a provider in Supabase Authentication. In your Google OAuth client, register the callback URL shown by Supabase. In Supabase's redirect URL allowlist, add `http://localhost:8501` so the browser can return to Streamlit after login.

### 3. Fill in the local environment file

Edit the new `.env` file. Keep real credentials out of [.env.example](.env.example) and Git.

| Variable | Value |
| --- | --- |
| `SUPABASE_URL` | Project URL for Supabase Auth |
| `SUPABASE_KEY` | Project publishable or legacy anon key |
| `SUPABASE_DB_URL` | PostgreSQL transaction pooler URI, including the database password and port 6543 |
| `REDIRECT_URL` | `http://localhost:8501` for local development |
| `OPENAI_API_KEY` | Optional key for Chat. The model is set in [config.py](config.py). |

### 4. Start Streamlit

```bash
python -m streamlit run app.py
```

Open [localhost:8501](http://localhost:8501) and sign in. On the first authenticated visit, the app creates tables for subjects, tasks, fixed events, scheduled sessions, and timer sessions. The database role needs permission to create these tables.

## Deployment and privacy

For Streamlit Community Cloud, select `app.py` as the entry point and set the environment values as top-level secrets. Use the deployed app URL for both `REDIRECT_URL` and the Supabase redirect allowlist.

Chat sends messages and planner context to OpenAI. The app writes interactions to `agent_log.jsonl`, and debug logging can include planner data in server logs. Review log access and retention before inviting other users. Keep the database URI and API keys private.

## Project structure

| File | Responsibility |
| --- | --- |
| [app.py](app.py) | Google sign-in, navigation, planner views, and timer controls |
| [database_supabase.py](database_supabase.py) | Table creation and PostgreSQL queries scoped to the signed-in user |
| [agent.py](agent.py) | Chat context and interpretation of requests |
| [tools.py](tools.py) | Validation and execution of planner actions |
| [logger.py](logger.py) | Chat interaction logs |
| [utils.py](utils.py) | Shared planner helpers |
