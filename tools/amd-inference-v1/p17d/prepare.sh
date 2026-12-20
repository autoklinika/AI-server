#!/bin/sh
# Nowy katalog ze źródłami P1.7D obok zweryfikowanego P1.7.
set -eu
umask 077
cd /srv/ai-data/lab/amd-inference-v1/benchmarks/p17d
for f in bin lib ort_genai_c.h probe "$HOME/lab-test-p17d"; do
    if test -e "$f" || test -L "$f"; then exit 1; fi
done
cp ../p17/ort_genai_c.h .
cp -r ../p17/bin .
ln -s ../../runtimes/hipep-0.5.6/lib lib
sh build.sh
python3 -IB test.py
python3 -IB run.py
chmod 700 lab-test-p17d
ln -s "$PWD/lab-test-p17d" "$HOME/lab-test-p17d"
