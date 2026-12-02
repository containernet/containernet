#!/bin/bash
# example-containers/build.sh builds its 3 images, each image has ping and ip, the hosts of containernet_container_test.py ping d1, its stop message ends its line, and a failed build stops the script
. "$CHECKS/lib.sh"
tags="debian13 ubuntu2404 alpine3"
images_note
trap 'clean_mn; images_restore' EXIT

echo "== sudo ./build.sh in examples/example-containers"
start=$(date +%s)
download "$CHECK_DIR/build.txt" bash -c 'cd examples/example-containers && sudo ./build.sh'
rc=$?
echo "build.sh exit code $rc after $(( $(date +%s) - start )) s"
grep -E 'naming to|ERROR' "$CHECK_DIR/build.txt" | head -n 20
[ $rc = 0 ] || { tail -n 20 "$CHECK_DIR/build.txt"; fail "build.sh exit code $rc"; }
for t in $tags; do
    sudo docker image inspect containernet_example:$t > /dev/null 2>&1 || fail "image containernet_example:$t is missing"
    out=$(sudo docker run --rm containernet_example:$t sh -c 'for c in ping ip; do command -v $c || exit 1; done')
    rc=$?
    echo "$t: $(echo $out)"
    [ $rc = 0 ] || fail "$t has not ping and ip"
done

echo "== containernet_container_test.py with the 3 images"
printf 'exit\n' | root timeout 300 python3 examples/containernet_container_test.py > "$CHECK_DIR/ct.txt" 2>&1
rc=$?
grep -E 'Results:|Traceback|Error|Stopping network' "$CHECK_DIR/ct.txt"
[ $rc = 0 ] || { tail -n 15 "$CHECK_DIR/ct.txt"; fail "containernet_container_test.py exit code $rc"; }
grep -q '\*\*\* Stopping network$' "$CHECK_DIR/ct.txt" || fail "no newline after '*** Stopping network'"
n=$(grep -c 'Results: 0% dropped' "$CHECK_DIR/ct.txt")
[ "$n" = 2 ] || fail "$n of 2 hosts reach d1 with 0% dropped"
clean_mn

echo "== a copy where the second build fails: build.sh must stop there"
cp -r examples/example-containers "$CHECK_DIR/ec"
sed -i '/^FROM/a RUN false' "$CHECK_DIR/ec/Dockerfile.ubuntu2404"
marker=check-$$-$RANDOM
sed -i "/^FROM/a LABEL check.marker=$marker" "$CHECK_DIR/ec/Dockerfile.alpine3"
( cd "$CHECK_DIR/ec" && sudo ./build.sh ) > "$CHECK_DIR/fail.txt" 2>&1
rc=$?
label=$(sudo docker image inspect -f '{{index .Config.Labels "check.marker"}}' containernet_example:alpine3 2>/dev/null)
echo "build.sh exit code $rc, label of containernet_example:alpine3: '$label'"
[ $rc != 0 ] || fail "build.sh ended with exit code 0 after a failed build"
[ "$label" != "$marker" ] || fail "build.sh went on and built alpine3 after the failed ubuntu2404"
pass "build.sh built 3 images with ping and ip, the hosts ping d1, and a failed build stops the script"
