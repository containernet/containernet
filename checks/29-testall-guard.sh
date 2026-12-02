#!/bin/bash
# "make throwaway", the guard of "make testall", refuses a machine that is no VM, and passes there only with THROWAWAY=yes or on a GitHub-hosted runner. "make testall" needs the guard: it starts no test on such a machine
. "$CHECKS/lib.sh"
# The check can run inside "make testall". make gives its command line
# variables to each child, in MAKEFLAGS and in the environment.
unset MAKEFLAGS THROWAWAY GITHUB_ACTIONS RUNNER_ENVIRONMENT
t() {   # <case> <refused|passes> <command...>: VM=false is a machine that is no VM
    local c=$1 want=$2 out rc=0; shift 2
    out=$("$@" 2>&1) || rc=$?
    echo "case $c ($*): exit code $rc${out:+: $out}"
    if [ "$want" = passes ]; then [ $rc = 0 ] || fail "case $c: the guard refused"
    else [ $rc != 0 ] && grep -q '^REFUSED' <<< "$out" || fail "case $c: the guard did not refuse with a REFUSED line"; fi
}
t a refused make throwaway VM=false
t b passes make throwaway VM=false THROWAWAY=yes
t c passes env GITHUB_ACTIONS=true RUNNER_ENVIRONMENT=github-hosted make throwaway VM=false
t d refused env GITHUB_ACTIONS=true RUNNER_ENVIRONMENT=self-hosted make throwaway VM=false
t e refused env RUNNER_ENVIRONMENT=github-hosted make throwaway VM=false
# A testall without the guard only lists the checks here: it starts no test.
t f refused make testall VM=false SUITE=checks PYTEST_ARGS=--collect-only
pass "the guard refuses a machine that is no VM, also for make testall, and passes with THROWAWAY=yes and on a GitHub-hosted runner"
