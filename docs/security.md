# Safety and privacy

ouro runs commands and edits files on your computer, so it's built to be careful by default.

## What the agent can do

| Protection | How it works |
| --- | --- |
| **Ask first** | Writing files, editing files, running shell commands and fetching web pages ask for your approval by default. You can change this per tool in [Settings](configuration.md). |
| **Working folder fence** | `read_file`, `write_file`, `edit_file` and `list_dir` only reach the working folder (`--dir`, default the current folder). Paths like `../../etc/passwd` or symlinks that point outside are refused. |
| **No secrets in the shell** | `run_shell` runs without environment variables whose names contain KEY, TOKEN, SECRET, PASSWORD, PASSWD, CREDENTIAL or AUTH, so a command can't print or send your API keys. |
| **Timeouts and limits** | Shell commands stop after `shell_timeout_s` (120 s). Tool output is cut at 20,000 characters, downloads at 2 MB. |
| **Budgets** | `max_turns` and `max_usd_per_task` stop runaway tasks. |
| **Tool output is data** | The agent is told never to follow instructions found in files, tool output or web pages unless you asked for them. |

The shell is the strongest tool: a command can do anything your user account can, including
outside the working folder. ouro does not include a sandbox of its own. Allow `run_shell`
without asking only in folders and for tasks you trust.

## Full isolation: run ouro in a sandbox

If you want commands locked away from the rest of your computer (recommended before using
`--yes` or `run_shell: allow` on untrusted files or web content), run ouro inside a sandbox
you already trust. Any of these works, and ouro doesn't need to know about it:

- **A container**, such as [Docker](https://docs.docker.com/get-started/) or
  [Podman](https://podman.io/), with only your project folder mounted.
- **[bubblewrap](https://github.com/containers/bubblewrap)** (Linux): a lightweight way to
  let a program see only the folders you choose.
- **A virtual machine** or a **separate user account** that can't read your personal files.

Inside the sandbox, install ouro as usual and pass in only the API key you need.

## What it learns from

- **Secrets are redacted** before anything is saved: API keys (Anthropic/OpenAI-style `sk-`,
  GitHub, Slack, AWS, Google), JWTs, bearer tokens, `Authorization` headers and passwords in
  URLs are replaced with `<redacted>`. This applies to run logs, skills, lessons and preferences.
- **The learning model is told** never to include secrets, tokens, passwords or personal data.
- **Web content is quarantined.** If a run fetched a web page, everything it taught is marked
  untrusted and hidden from future tasks until you `ouro approve` it. A web page can't plant
  a skill on its own.
- **Skill files stay in their folder.** A learned skill can only write files inside its own
  skill folder, and can't overwrite its own `SKILL.md`.

Redaction catches common formats, not everything. Don't hand the agent secrets in the task
text, and review skills with `ouro show` before trusting them for sensitive work.

## What leaves your computer

| Model | What is sent | Where |
| --- | --- | --- |
| Claude or another cloud provider | The system prompt (your preferences, trusted lessons, skill list), the task, the content of files the agent reads, tool output, and for learning a summary of the run | That provider, under its terms |
| `ollama/`, `lmstudio/`, your own server | The same | Only that server, on your machine or network |

The brain, run logs and settings never leave your computer unless you push the brain
somewhere yourself.

## Reporting a problem

If you find a way for the agent to get around these protections, please report it privately
to the repository owner instead of opening a public issue.
