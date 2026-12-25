#!/usr/bin/env bash
# 자연스러운 목소리를 내는 프로그램 voxvoice를 만든다.  ./voice/build/build.sh linux|windows
# 필요한 것: git, cmake, ninja, g++, glslc, vulkan-headers, spirv-headers, libvulkan1. 윈도우용은 mingw-w64(posix)도.
set -Eeuo pipefail
what=${1:?linux 또는 windows}; here=$(cd -- "$(dirname -- "$(readlink -f -- "$0")")" && pwd)
work=${VOX_BUILD:-$HOME/.cache/vox-build}/voice; mkdir -p "$work"; cd "$work"
inc=${VULKAN_INCLUDE:-/usr/include}; lib=${VULKAN_LIB:-/usr/lib/x86_64-linux-gnu/libvulkan.so.1}; glslc=${GLSLC:-$(command -v glslc)}
if [[ ! -d qwentts ]]; then
  git clone -q https://github.com/ServeurpersoCom/qwentts.cpp.git qwentts
  git -C qwentts checkout -q f7e9ad57e01b2fb6a3f55785d683e09a19cc0153
  git -C qwentts submodule update -q --init
  git -C qwentts/ggml apply "$here/ggml.patch"
fi
how=(-G Ninja ../qwentts -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=OFF -DGGML_NATIVE=OFF -DGGML_AVX2=ON -DGGML_FMA=ON -DGGML_F16C=ON -DGGML_BMI2=ON -DGGML_OPENMP=OFF -DGGML_VULKAN=ON "-DVulkan_GLSLC_EXECUTABLE=$glslc")
flags=(-O2 -std=c++17 -DQWEN_STATIC -I../qwentts/src -isystem ../qwentts/ggml/include)
mkdir -p "$what"; cd "$what"
if [[ $what == linux ]]; then
  cmake "${how[@]}" "-DVulkan_INCLUDE_DIR=$inc" "-DVulkan_LIBRARY=$lib" "-DCMAKE_CXX_FLAGS=-I$inc"
  ninja qwen-core
  gcc -O2 -std=gnu11 -fno-builtin -c "$here/old.c" -o old.o           # 우분투 22.04의 glibc로도 돌게
  g++ "${flags[@]}" "$here/voxvoice.cpp" old.o -o voxvoice -static-libstdc++ -static-libgcc -Wl,--start-group $(find . -name '*.a' | grep -v 'httplib\|yyjson') -Wl,--end-group "$lib" -lpthread -ldl
  strip voxvoice; install -m755 voxvoice "$here/../voxvoice"
else
  m=x86_64-w64-mingw32
  { echo 'LIBRARY vulkan-1.dll'; echo EXPORTS; nm -D --defined-only "$lib" | awk '$3 ~ /^vk/{print $3}' | sed 's/@.*//' | sort -u; } > vulkan-1.def
  $m-dlltool -d vulkan-1.def -l libvulkan-1.a
  mkdir -p inc; cp -r "$inc"/{vulkan,vk_video,spirv} inc/
  printf 'set(CMAKE_SYSTEM_NAME Windows)\nset(CMAKE_SYSTEM_PROCESSOR x86_64)\nset(CMAKE_C_COMPILER %s-gcc-posix)\nset(CMAKE_CXX_COMPILER %s-g++-posix)\nset(CMAKE_RC_COMPILER %s-windres)\n' $m $m $m > tool.cmake
  cmake "${how[@]}" "-DCMAKE_TOOLCHAIN_FILE=$PWD/tool.cmake" "-DVulkan_INCLUDE_DIR=$PWD/inc" "-DVulkan_LIBRARY=$PWD/libvulkan-1.a" "-DCMAKE_CXX_FLAGS=-I$PWD/inc -D_WIN32_WINNT=0x0A00" -DCMAKE_C_FLAGS=-D_WIN32_WINNT=0x0A00
  ninja qwen-core
  $m-g++-posix -D_WIN32_WINNT=0x0A00 "${flags[@]}" "$here/voxvoice.cpp" -o voxvoice.exe -static -Wl,--start-group $(find . -name '*.a' | grep -v 'httplib\|yyjson\|libvulkan-1') -Wl,--end-group libvulkan-1.a -lpthread
  $m-strip voxvoice.exe; install -m755 voxvoice.exe "$here/../voxvoice.exe"
fi
