#!/bin/bash

# 判断 build 目录是否存在，如果不存在则创建
if [ ! -d "build" ]; then
    echo "Creating build directory..."
    mkdir build
else
    echo "Build directory already exists."
fi

# 进入 build 目录
cd ./build

# 运行 cmake 配置
cmake -DCMAKE_BUILD_TYPE=Release ..

# 判断是否指定了文件参数，如果指定了则仅编译指定的文件
if [ $# -eq 0 ]; then
    # 没有指定文件，默认编译所有
    echo "No file specified, running make all..."
    make -j
else
    # 指定了文件，编译指定的文件
    echo "Compiling specific file(s): $@"
    make -j "$@"
fi
