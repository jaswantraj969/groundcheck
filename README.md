# GroundCheck

A RAG assistant that knows when not to answer.

GroundCheck answers questions over a document collection with an inline citation for every
claim, checks each claim against the passages it cites, and drops unsupported claims or
abstains, so that the error rate among the answers it gives stays at or below a target the
client chooses.

Status: in development. No results yet. See [docs/progress/TASKS.md](docs/progress/TASKS.md).

## Development

Requirements: Git, Git Bash, uv, Node 22, Docker Desktop, Ollama.

Keep the clone path short on Windows (for example `C:\src\GroundCheck`): some dependency paths
are long, and Windows limits paths to 260 characters unless long paths are enabled.

```bash
cd backend && uv sync && cd ..
npm --prefix frontend ci
bash scripts/tasks.sh lint
bash scripts/tasks.sh typecheck
bash scripts/tasks.sh test
```

`make <target>` works too where make is installed; it calls the same script.

## Licence

MIT. See [LICENSE](LICENSE).
