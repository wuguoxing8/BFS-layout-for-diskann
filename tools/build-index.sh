#!/bin/bash

if [ ! -d "index" ]; then
    echo "Creating index directory..."
    mkdir index
else
    echo "index directory already exists."
fi

# 直接执行命令
./build/apps/build_disk_index --data_type float \
                        --dist_fn l2 \
                        --data_path ./dataset/sift1b-float/sift1b_10m.bin \
                        --index_path_prefix ./index/disk_index_sift10m_R32_L50_A1.2_QD8_16KB \
                        -R 32 \
                        -L 50 \
                        -B 10 \
                        -M 10 \
                        --QD 8 \
                        --use_graph_aware_layout 1
