# ouro documentation

ouro is an AI agent that learns. It does tasks on your computer with file, shell and web
tools. After each task it saves what worked as a reusable **skill** (a recipe, sometimes with
a script) or a one-line **lesson**, and it starts the next similar task from there. Nothing
is trained: everything it learns is plain text in a git repo that you can read, edit and undo.

| Guide | Read it when you want to |
| --- | --- |
| [Getting started](getting-started.md) | install ouro and run your first task |
| [How ouro learns](how-it-learns.md) | understand skills, lessons, trust and feedback |
| [Commands](commands.md) | look up every command and flag |
| [Settings](configuration.md) | change models, budgets and permissions |
| [Models and providers](models.md) | use OpenAI, Gemini, OpenRouter, Groq, Ollama, LM Studio or your own server |
| [The brain](brain.md) | see what is stored, edit it by hand, back it up or undo changes |
| [Safety and privacy](security.md) | know what the agent can touch and what leaves your machine |
| [Proving it learns: `ouro bench`](bench.md) | measure learning and add your own test tasks |
| [Architecture](architecture.md) | work on ouro's code or add a new model backend |
| [Troubleshooting](troubleshooting.md) | fix a problem |

## In one minute

```bash
ouro "total sales.csv by region into summary.csv" --check "test -s summary.csv"
#  -> does the task, the check passes, and it saves a trusted skill "csv-group-totals"

ouro "make country_totals.csv from orders.csv, summed by country"
#  -> sees the skill in its list, loads it, and finishes in fewer steps

ouro good          # the last task went well: trust what it learned
ouro wrong "keep the original file"   # it went wrong: this becomes a rule
ouro learned       # list everything it knows
```
