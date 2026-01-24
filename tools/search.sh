#!/bin/bash

# ==========================================
# 1. 深度缓存清洗 (RAID & 硬件级)
# ==========================================
GARBAGE_FILE="garbage_data.bin"
# 确保文件大小 > RAM 的 1.2倍 (或者至少 > SSD 内部缓存，通常建议 20G+)
SIZE_GB=20

echo "Step 1: Preparing garbage data..."

# [关键修正] 使用 dd 从 /dev/urandom 或 /dev/zero 写入真实数据
# 只有写入了真实数据，读取时才会真正触发磁盘 I/O
# 注意：这步比较慢，只需要生成一次，以后复用即可
if [ ! -f "$GARBAGE_FILE" ]; then
    echo "Creating $SIZE_GB GB REAL garbage file (this will take time)..."
    # 使用 oflag=direct 确保直接落盘，不经过缓存
    dd if=/dev/urandom of=$GARBAGE_FILE bs=1G count=$SIZE_GB oflag=direct status=progress
fi

echo "Step 2: Flushing HW/RAID caches by reading garbage..."

# [关键修正] 使用 iflag=direct 强制绕过 OS 缓存直接从磁盘读
# 这样不仅填满 PageCache，还强制 SSD 控制器加载这些垃圾数据，把你的 Index 数据挤出 SSD DRAM
dd if=$GARBAGE_FILE of=/dev/null bs=1G iflag=direct status=progress

# ==========================================
# 2. 清理操作系统缓存 (RAM)
# ==========================================
echo "Step 3: Flushing OS file system cache..."
sync
echo 3 | sudo tee /proc/sys/vm/drop_caches >/dev/null

echo "All Caches Flushed. Starting Benchmark..."

# ==========================================
# 3. 运行实验
# ==========================================
./build/apps/search_disk_index \
  --data_type float \
  --dist_fn l2 \
  --index_path_prefix ./index/disk_index_sift1m_R32_L50_A1.2_QD8_64KB_1MB \
  --query_file dataset/sift1b_query_float.bin \
  --gt_file dataset/sift1b_1m_gt100.bin \
  -K 10 \
  -L 100 \
  -T 16 \
  --result_path ./res/disk_index_sift1m_R32_L50_A1.2_QD8_64KB_1MB
