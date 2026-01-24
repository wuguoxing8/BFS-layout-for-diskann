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
                        --data_path ./dataset/sift1b_1m.bin \
                        --index_path_prefix ./index/disk_index_sift1m_R32_L50_A1.2_QD8_64KB_1MB \
                        -R 32 \
                        -L 50 \
                        -B 90 \
                        -M 90 \
                        --QD 8 \
                        --use_graph_aware_layout 1
