#!/bin/sh
set -eu
umask 077
cd /srv/ai-data/lab/amd-inference-v1/benchmarks/p2
echo '33877470a8eb753f38a742a11099a2b4e0a40f03e01774f93338319c3c8ee802  ../p17d/ort_genai_c.h
526e57675ead86eb8e7229496f1d2128e97ad96e015f637e39b6b98b87e43176  ../p15/p15.c
43d584f596ef66820421317df32a79a95fc1d39ee46cb3971a870c08d8ba4baa  ../../manifests/p15/onnxruntime_c_api.h
b64036772115dbc6f06a900487ce22d34e862100db03e2ad62210758e27a19b2  ../../manifests/p15/onnxruntime_ep_c_api.h
5ce3b054e798eced8d14f5b86e98692fd33470463f96194ce0700a2d53dd8721  ../../manifests/p15/onnxruntime_error_code.h' | sha256sum -c -
rt=../../runtimes/hipep-0.5.6-blas150
test ! -e probe
cc -std=gnu17 -O2 -Wall -Wextra -Werror -I../../manifests/p15 p2.c -L"$rt/lib" -Wl,-rpath-link,"$rt/lib" -lonnxruntime-genai -ldl -o probe
chmod 600 probe
sha256sum probe
