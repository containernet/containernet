# Containernet

Rules for anybody who works on this project with an AI assistant.

## The project

Containernet is Mininet with Docker containers as hosts, plus VMs and Compose networks in a lab. This branch is the 4.x beta line. The Python package is `mininet`.

- `mininet/`: the package. `mininet/test/`: its unit tests.
- `examples/`: the examples, `examples/test/`: their tests.
- `checks/`: the checks, one shell script for each user action (`checks/README.md`).
- `ansible/install.yml`: the install. `doc/`: the guides. `util/`: helper scripts.

Supported systems: Ubuntu 24.04 and 26.04, Debian 13 and Kali Linux. Other Debian-based distributions can work, and they are not tested.

The one install path is the Ansible playbook of `README-beta.md`, then `pip install` into a venv. Do not add another install method.

## Safety and tests

The tests need root, and they change the network, the firewall and the Docker state of the machine. Never install or run the project, its tests or `mn` on a development machine. Run them only in a throwaway machine: a fresh VM that you delete after the tests.

- The whole suite is one command: `make testall`. Run it as a normal user with `sudo` rights, in the venv of the install. It refuses to run on a machine that is not a VM.
- A part of the suite for a change: `make testall SUITE=checks PYTEST_ARGS='-k 16-nat-rules'`. `checks/README.md` has the details.
- `make testall` passes on each supported system before each push.
- A change of `ansible/`, `Makefile`, `Dockerfile`, `pyproject.toml` or `mnexec.c` needs a fresh install on each supported system before the tests.
- A repair gets a test that fails before the repair and passes after it.
- Never make a test pass by weakening it.

## Commits

- One logical change for each commit. No development debris.
- Subject in the imperative, about 60 characters.
- The body says what was broken or missing, why, and what the change does. It is as long as the change needs. No test history.
- The last lines name the AI: `Assisted-by: <assistant>:<model>`, for example `Assisted-by: Claude:claude-opus-5-5`. No `Co-Authored-By` for the AI and no session links.

## Private data

Tracked files and commit messages hold no private data: no host names, domain names, IP addresses or networks of a private site, no user names, key paths, account ids or names of persons. The only host name is the one of the project URL. Local notes stay out of git, and tracked files do not link to them.

The setup of your AI assistant or editor is private data too: its settings, personal rules, keys and tokens. `.gitignore` keeps these files out. Never add one with `git add -f`. The only shared rule files are `AGENTS.md` and `CLAUDE.md`. A rule for all assistants goes into `AGENTS.md`.
