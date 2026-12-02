# Checks

A check is a shell script that tests one code path through a user action. pytest runs each check as one test. `make test` does not run the checks. `make testall` runs the unit tests, the example tests and the checks.

## Run the checks

Install Containernet as `README-beta.md` in the project root shows. Then run the checks as a normal user who can use `sudo` without a password:

```
cd containernet
source venv/bin/activate
pytest checks
```

Some options:

```
pytest checks -k 16-nat-rules          # one check
pytest checks -m 'not slow'            # without the slow checks
pytest checks -rA                      # the output of each check in the report
```

The checks change the system. They install helper packages, pull Docker images and start networks. Run them only on a test machine.

## How a check runs

`test_checks.py` runs each file `checks/NN-name.sh` with `bash`, in the order of the names. The test ID is the name without `.sh`.

- The current directory is the project directory.
- The check runs as the user of pytest, with the venv of pytest first on `PATH`.
- These variables are set: `D` (the project directory), `CHECKS` (this directory), `CHECK_DIR` (an empty work directory) and `OWNER`. When the user can write the project directory, `OWNER` is `user`. When root owns the project directory, for example a clone in `/opt`, it is `root`. Then `root` runs its command in a login shell of root.
- Each check has a time limit of 600 seconds. `LONG` in `test_checks.py` gives a longer limit to some checks. After a time-out, `test_checks.py` will kill each process of the check that lives on, also behind `sudo`, and name it in the output.
- After the check, `test_checks.py` removes `CHECK_DIR`. After a time-out, the output first gets the last 30 lines of each file in `CHECK_DIR`.

The exit code of the check gives the result:

| Exit code | Result |
|---|---|
| 0 | Pass. |
| 77 | Skip. The reason is the text of the last `SKIP:` line. The system cannot run the check, for example a kernel feature is missing. |
| 75 | Fail with the text `INFRA`. A download failed after 3 tries. This is not a fault of the product. |
| Other | Fail. The message shows the last 5 lines of the output. A time-out also fails. |

After a failure, `test_checks.py` runs `mn -c`, so that the next check starts on a clean system.

The mark:

- `slow`: the checks 13, 49 and 53. Each takes more than 5 minutes.

## Add a check

1. Write `checks/NN-name.sh`. `NN` sets the order. The second line names what the check proves.
2. Start the check with `. "$CHECKS/lib.sh"`. `lib.sh` gives these variables and functions:
   - `ENGINE`: the container engine behind the `docker` command, `docker` or `podman`.
   - `PLAY`: the playbook command of `README-beta.md` as an array. With Podman, it has `-e containernet_engine=podman`.
   - `root <command>`: the command as root with the venv first on `PATH`.
   - `pass`, `fail`, `skip` and `infra`: print the text and exit with the code of the result.
   - `need <text> <command...>`: run the command. When it fails, the check fails with the text.
   - `clean_mn`: run `mn -c`. Use it in a trap.
   - `download <log> <command...>`: run a command that downloads, with its output in `<log>`. See "Download errors".
   - `apt_helper <package...>`: install helper packages and say so.
   - `xvfb_start`: start a virtual display and set `DISPLAY`.
   - `images_note` and `images_restore`: for a check that builds or pulls Docker images. Call `images_note` before the trap. Call `images_restore` in the trap. It removes the images that the check added and the build cache. Each image name from before the check stays, also after a new build of that image.
3. Use a user action and assert its result: a ping result, a file, a limit read back from the cgroup, an exit code and an output line. Print the values that you assert. In a long check, start each phase (a build, a pull, a run) with an output line `== <text>`. A test runner can time each phase, see `CHECK_TS` in `lib.sh`.
4. Write only to `$CHECK_DIR` or `/tmp`. The project directory can belong to root.
5. Clean up. If the check starts a network, use `trap clean_mn EXIT`. Remove the containers, images and files that the check made. For images, use `images_note` and `images_restore`. A check must not depend on another check.
6. If the check takes more than 600 seconds, add it to `LONG` in `test_checks.py`. If it takes more than 5 minutes, add it to `SLOW`.

## Download errors

A failed download is not a fault of the product. `download-errors.txt` holds the patterns of a download error, one extended regular expression on each line. Examples are HTTP 403, 429 and 5xx, a failed name lookup, a refused connection, a time-out and the Docker Hub pull limit.

`download <log> <command...>` runs the command. If the command fails and its output has a download error, the function waits and tries again. It makes 3 tries in all. It prints one line for each try with the exit code and the error line. After 3 tries with a download error, the check ends with `INFRA: download failed after 3 tries: <line>` and exit code 75.

A failure without a download error gets no second try. A host name that does not exist (NXDOMAIN) is a fault of the product. It also gets no second try.
