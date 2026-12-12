#!/bin/sh
# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
# Install the .deb on a clean Ubuntu (no Python, no Graphviz, no Qt) and use it. Run it in a
# container of a supported Ubuntu (ubuntu:24.04 or ubuntu:26.04), with this repository in /src
# and the .deb in /dist:
#   docker run --rm -v "$PWD:/src:ro" -v "$PWD/dist:/dist:ro" ubuntu:24.04 \
#     sh /src/packaging/clean-machine-test.sh /dist/harness-design-studio_X_amd64.deb
set -eu
deb=$1
export DEBIAN_FRONTEND=noninteractive
for c in python3 dot; do
  if command -v "$c" >/dev/null; then echo "FAIL: this computer is not clean, it has $c"; exit 1; fi
done
apt-get update -qq
apt-get install -y -qq --no-install-recommends "$deb" > /tmp/apt.log || { cat /tmp/apt.log; exit 1; }
for c in python3 dot; do
  if command -v "$c" >/dev/null; then echo "FAIL: the .deb brought in $c"; exit 1; fi
done
echo "PASS  installed without Python and without Graphviz"
for c in harness-design-studio hds wireviz; do "$c" --version; done
work=$(mktemp -d)
cp /src/tests/fixtures/bench.yml /src/tests/fixtures/bench.meta.yaml "$work"
cd "$work"
rc=0
harness-design-studio export bench.yml -o out || rc=$?
if [ "$rc" -gt 1 ]; then echo "FAIL: export ended with $rc"; exit 1; fi
for f in bench.svg bench.png bench.html bench.bom.tsv bench.ods bench.drc.txt; do
  if [ ! -s "out/$f" ]; then echo "FAIL: export did not write $f"; exit 1; fi
done
echo "PASS  export: diagram (SVG, PNG with the bundled Graphviz), HTML, BOM, plan, rules"
rc=0
QT_QPA_PLATFORM=offscreen timeout 15 harness-design-studio-gui bench.yml || rc=$?
if [ "$rc" -ne 124 ]; then echo "FAIL: the Workbench ended after less than 15 s (rc $rc)"; exit 1; fi
echo "PASS  the Workbench starts and keeps running"
apt-get remove -y -qq harness-design-studio > /tmp/remove.log 2>&1
if [ -e /opt/harness-design-studio ] || [ -e /usr/bin/harness-design-studio ]; then
  echo "FAIL: apt remove left files"; exit 1
fi
echo "PASS  apt remove leaves no file"
