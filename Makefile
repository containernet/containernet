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
P8IGN = E251,E201,E302,E202,E126,E127,E203,E226,E402,W504,W503,E731
PREFIX ?= /usr
BINDIR ?= $(PREFIX)/bin
MANDIR ?= $(PREFIX)/share/man/man1
DOCDIRS = doc/html doc/latex
PDF = doc/latex/refman.pdf
CC ?= cc

CFLAGS += -Wall -Wextra

all: codecheck test

clean:
	rm -rf build dist *.egg-info *.pyc $(MNEXEC) $(MANPAGES) $(DOCDIRS)

codecheck: $(PYSRC)
	-echo "Running code check"
	util/versioncheck.py
	pyflakes $(PYSRC)
	pylint --rcfile=.pylint $(PYSRC)
#	Exclude miniedit from pycodestyle checking for now
	pycodestyle --repeat --ignore=$(P8IGN) `ls $(PYSRC) | grep -v miniedit.py`

errcheck: $(PYSRC)
	-echo "Running check for errors only"
	pyflakes $(PYSRC)
	pylint -E --rcfile=.pylint $(PYSRC)

test: $(MININET) $(TEST)
	-echo "Running tests"
	pytest mininet/test/
	$(PYTHON) examples/test/runner.py -quick

slowtest: $(MININET)
	-echo "Running slower tests (examples)"
	$(PYTHON) examples/test/runner.py -v

mnexec: mnexec.c mininet/net.py
# The version comes from mininet/net.py. "mn --version" needs the Python
# packages of the venv, which the install of the dependencies does not have.
	v=`sed -n 's/^VERSION = "\(.*\)"$$/\1/p' mininet/net.py`; \
	test -n "$$v" || { echo "No VERSION line in mininet/net.py" >&2; exit 1; }; \
	$(CC) $(CFLAGS) $(LDFLAGS) -DVERSION=\"$$v\" $< -o $@

install-mnexec: $(MNEXEC)
	install -D $(MNEXEC) $(BINDIR)/$(MNEXEC)

install-manpages: $(MANPAGES)
	install -D -t $(MANDIR) $(MANPAGES)

install: install-mnexec
#	This seems to work on all pip versions
	$(PYTHON) -m pip uninstall -y mininet || true
	$(PYTHON) -m pip install .
#	The man page of mn needs the packages that pip installs
	$(MAKE) install-manpages

develop: $(MNEXEC)
# 	Perhaps we should link these as well
	install $(MNEXEC) $(BINDIR)
	$(PYTHON) -m pip uninstall -y mininet || true
	$(PYTHON) -m pip install -e . --no-binary :all:
#	The man page of mn needs the packages that pip installs
	$(MAKE) man
	install $(MANPAGES) $(MANDIR)

man: $(MANPAGES)

mn.1: $(MN)
#	help2man accepts the traceback of a failed mn as help text. Stop first.
	PYTHONPATH=. $(PYMN) --version > /dev/null
	PYTHONPATH=. help2man -N -n "create a Mininet network." \
	--no-discard-stderr "$(PYMN)" -o $@

mnexec.1: mnexec
	help2man -N -n "execution utility for Mininet." \
	-h "-h" -v "-v" --no-discard-stderr ./$< -o $@

.PHONY: doc

# doxygen does not stop when its input filter fails. Run the filter on each
# input file first, so that a failure stops make.
doc: man
	for f in mininet/*.py; do util/doxify.py $$f > /dev/null || exit 1; done
	doxygen doc/doxygen.cfg
	make -C doc/latex
