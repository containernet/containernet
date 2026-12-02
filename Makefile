MININET = mininet/*.py
TEST = mininet/test/*.py
EXAMPLES = mininet/examples/*.py
MN = mininet/mn.py
PYTHON ?= python3
PYMN = $(PYTHON) -B mininet/mn.py
BIN = $(MN)
PYSRC = $(MININET) $(TEST) $(EXAMPLES) $(BIN)
MNEXEC = mnexec
MANPAGES = mn.1 mnexec.1
P8IGN = E251,E201,E302,E202,E126,E127,E203,E226,E402,W504,W503,E731,E501
PREFIX ?= /usr
BINDIR ?= $(PREFIX)/bin
MANDIR ?= $(PREFIX)/share/man/man1
CC ?= cc

CFLAGS += -Wall -Wextra

all: codecheck test

clean:
	rm -rf build dist *.egg-info *.pyc $(MNEXEC) $(MANPAGES)

codecheck: $(PYSRC)
	-echo "Running code check"
	pyflakes3 $(PYSRC)
	pycodestyle --repeat --ignore=$(P8IGN) $(PYSRC)

errcheck: $(PYSRC)
	-echo "Running check for errors only"
	pyflakes3 $(PYSRC)

test: $(MININET) $(TEST)
	-echo "Running tests"
	pytest -m 'not slow' mininet/test/ examples/test/

slowtest: $(MININET)
	-echo "Running slower tests (examples)"
	pytest -v examples/test/

# testall: the whole suite, one part after another: the unit tests and the
# example tests as root, the checks as the user. Run it in a throwaway
# machine, as a normal user with sudo rights and the venv active.
#   make testall [SUITE="unit examples checks"] [TESTS=<files or node IDs>]
#                [PYTEST_ARGS=<arguments>] [THROWAWAY=yes]
# TESTS replaces the tests of the part and needs a SUITE with one part.
# PYTEST_ARGS goes to pytest of each part. So a -k expression or a junit
# file also needs a SUITE with one part.
SUITE = unit examples checks
VM = systemd-detect-virt --quiet --vm
# The tests get no MAKEFLAGS and no MAKELEVEL: a test that runs make gets a
# make of the top level. The command line variables stay in the environment.
PYTEST = env -u MAKEFLAGS -u MAKELEVEL PATH="$$PATH" pytest -v
RUN_unit = sudo $(PYTEST) $(PYTEST_ARGS) $(or $(TESTS),mininet/test/)
RUN_examples = sudo $(PYTEST) -p no:cacheprovider $(PYTEST_ARGS) $(or $(TESTS),examples/test/)
RUN_checks = $(PYTEST) -p no:cacheprovider $(PYTEST_ARGS) $(or $(TESTS),checks) < /dev/null

.PHONY: throwaway testall
throwaway:
	@[ "$(THROWAWAY)" = yes ] || [ "$(GITHUB_ACTIONS),$(RUNNER_ENVIRONMENT)" = true,github-hosted ] || $(VM) || \
	{ echo "REFUSED: the tests change the network, the firewall and the Docker state of this machine." \
	"Run them only in a throwaway machine. make testall runs in a VM, on a GitHub-hosted runner, or with THROWAWAY=yes."; exit 1; }

testall: throwaway
	$(if $(or $(filter-out unit examples checks,$(SUITE)),$(if $(strip $(SUITE)),,empty)),$(error SUITE needs one or more of the parts unit examples checks))
	$(if $(and $(TESTS),$(word 2,$(SUITE))),$(error TESTS needs a SUITE with one part))
	rc=0; $(foreach s,$(SUITE),$(RUN_$s) || { rc=1; echo "testall: the part $s FAILED"; };) exit $$rc

mnexec: mnexec.c mininet/net.py
# The version comes from mininet/net.py. "mn --version" needs the Python
# packages of the venv, which the install of the dependencies does not have.
	v=`sed -n 's/^VERSION = "\(.*\)"$$/\1/p' mininet/net.py`; \
	test -n "$$v" || { echo "No VERSION line in mininet/net.py" >&2; exit 1; }; \
	$(CC) $(CFLAGS) $(LDFLAGS) -DVERSION=\"$$v\" $< -o $@

install-mnexec: $(MNEXEC)
	install -D $(MNEXEC) $(BINDIR)/$(MNEXEC)

install-manpages: $(MANPAGES)
	install -D -m 644 -t $(MANDIR) $(MANPAGES)

mn.1: $(MN)
#	help2man accepts the traceback of a failed mn as help text. Stop first.
	PYTHONPATH=. $(PYMN) --version > /dev/null
	PYTHONPATH=. help2man -N -n "create a Mininet network." \
	--no-discard-stderr "$(PYMN)" -o $@
#	help2man names the page after the file mn.py. The command is mn.
	sed -i 's/mn\.py/mn/g; s/MN\.PY/MN/g' $@

mnexec.1: mnexec
	help2man -N -n "execution utility for Mininet." \
	-h "-h" -v "-v" --no-discard-stderr ./$< -o $@
