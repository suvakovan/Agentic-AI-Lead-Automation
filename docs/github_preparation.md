# GitHub preparation

The public assessment repository is [suvakovan/Agentic-AI-Lead-Automation](https://github.com/suvakovan/Agentic-AI-Lead-Automation). Its `main` branch contains the backend, frontend, tests, configuration examples, synthetic evaluation data and assessment documents. The initial README commit is preserved.

Description: AI-powered lead automation platform with structured lead qualification, CRM deduplication, explainable scoring, automated follow-ups, human review and reproducible LLM evaluation.

Topics: artificial-intelligence, ai-agents, agentic-ai, lead-automation, langgraph, langchain, fastapi, python, react, typescript, llm, crm, llm-evaluation, human-in-the-loop.

## Clone and inspect

Use Git in PowerShell to clone the public repository and inspect the included files.

~~~powershell
git clone https://github.com/suvakovan/Agentic-AI-Lead-Automation.git
Set-Location Agentic-AI-Lead-Automation
git log --oneline -5
git ls-files
~~~

## Review future updates

~~~powershell
git status --short
git log --oneline --all
.\.venv\Scripts\python.exe -m scripts.audit_secrets
git check-ignore .env .venv frontend/node_modules frontend/dist relay.db
git add .gitignore .env.example README.md requirements.txt requirements-eval.txt
git add app config docs evaluation frontend prompts relay-n8n samples scripts templates tests
git add start.py start.ps1 start.bat relay_check.py
git diff --cached --stat
git diff --cached --check
~~~

Review the staged content privately for secrets and generated private artifacts. Review earlier commits with a secret scanner before public release. Do not paste sensitive diff output into a public channel.

Suggested truthful commit messages for actual changes (use only where the staged diff matches):

- fix: connect captured leads to conversation and review records
- fix: enforce booking consent and reply idempotency
- fix: correct evaluation counts and isolate generated reports
- docs: prepare audited assessment evidence and demo guide

Do not invent backdated commits or split a single implementation into fictional phases. Choose a license personally; none is selected by this audit.

After local review, commit the intended changes and push to the configured origin.

~~~powershell
git commit -m "Prepare Relay AI assessment with audited workflows and evidence"
git remote -v
git push -u origin main
~~~

The checked-in benchmark is the final sanitized offline run. Additional local run directories are ignored. Review a new run before explicitly adding it for publication. Verify updates through an anonymous clone or by opening GitHub while signed out.
