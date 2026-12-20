#!/bin/sh
# Odtworzenie w świeżym katalogu benchmarks/p17 przy istniejącym środowisku P1.5.
set -eu
umask 077
cd /srv/ai-data/lab/amd-inference-v1/benchmarks/p17
test ! -e bin && test ! -e lib && test ! -e probe && test ! -e ort_genai_c.h || exit 1
curl -q --proto '=https' -fsSL https://raw.githubusercontent.com/microsoft/onnxruntime-genai/v0.20.0/src/ort_genai_c.h -o ort_genai_c.h
sh build.sh
mkdir bin
for name in clang++ ld.lld hip-compiler; do
    cp "../../runtimes/hipep-0.5.6/bin/$name" bin/
    chmod 600 "bin/$name"
done
ln -s ../../runtimes/hipep-0.5.6/lib lib
python3 -IB test.py
python3 -IB run.py
chmod 700 lab-test-p17
ln -s "$PWD/lab-test-p17" "$HOME/lab-test-p17"
