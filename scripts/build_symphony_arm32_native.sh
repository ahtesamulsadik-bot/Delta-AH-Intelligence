#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WORK="${ROOT}/.build/symphony-arm32"
SRC="${WORK}/llama.cpp"
BUILD="${WORK}/build-android"
PINNED_LLAMA_CPP_COMMIT="5090ef2882aa8c665218b633b840ef48afd186c0"

: "${ANDROID_NDK:?ANDROID_NDK must point to an installed Android NDK}"
test -x "${ANDROID_NDK}/toolchains/llvm/prebuilt/linux-x86_64/bin/clang"
printf "Using Android NDK at %s\\n" "${ANDROID_NDK}"

mkdir -p "${WORK}"
if [[ ! -d "${SRC}/.git" ]]; then
  git clone --filter=blob:none https://github.com/ggml-org/llama.cpp.git "${SRC}"
fi

git -C "${SRC}" fetch --depth 1 origin "${PINNED_LLAMA_CPP_COMMIT}"
git -C "${SRC}" checkout --detach "${PINNED_LLAMA_CPP_COMMIT}"
test "$(git -C "${SRC}" rev-parse HEAD)" = "${PINNED_LLAMA_CPP_COMMIT}"

cmake -S "${SRC}" -B "${BUILD}" \
  -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_TOOLCHAIN_FILE="${ANDROID_NDK}/build/cmake/android.toolchain.cmake" \
  -DANDROID_ABI=armeabi-v7a \
  -DANDROID_PLATFORM=android-28 \
  -DANDROID_STL=c++_static \
  -DGGML_NATIVE=OFF \
  -DGGML_OPENMP=OFF \
  -DGGML_LLAMAFILE=OFF \
  -DGGML_BACKEND_DL=OFF \
  -DLLAMA_OPENSSL=OFF \
  -DLLAMA_CURL=OFF \
  -DLLAMA_BUILD_COMMON=OFF \
  -DLLAMA_BUILD_APP=OFF \
  -DLLAMA_BUILD_TESTS=OFF \
  -DLLAMA_BUILD_EXAMPLES=OFF \
  -DLLAMA_BUILD_SERVER=OFF \
  -DBUILD_SHARED_LIBS=ON

cmake --build "${BUILD}" --config Release --parallel "${BUILD_JOBS:-2}"

mkdir -p "${ROOT}/dist/symphony-arm32"
find "${BUILD}" -type f -name '*.so' -exec cp -f {} "${ROOT}/dist/symphony-arm32/" \;
test -n "$(find "${ROOT}/dist/symphony-arm32" -maxdepth 1 -type f -name '*.so' -print -quit)"
printf 'Pinned llama.cpp: %s\n' "${PINNED_LLAMA_CPP_COMMIT}"
printf 'ARM32 shared libraries:\n'
find "${ROOT}/dist/symphony-arm32" -maxdepth 1 -type f -name '*.so' -printf '%f %s bytes\n' | sort
