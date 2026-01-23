#!/bin/bash
set -euo pipefail

cd /mnt/datb/DiskANN
export KMP_SHM=0 KMP_TMPDIR=/tmp

OUT_DIR="./res/trace"
mkdir -p "${OUT_DIR}"

TAG="${1:-sift1m_64kb_L100}"
DATASET="${2:-sift1m}"

GARBAGE_FILE="garbage_data.bin"
SIZE_GB=20
PREP_LOG="${OUT_DIR}/${TAG}_cache_flush.log"

DEV="/dev/sdb"
IOSTAT_LOG="${OUT_DIR}/${TAG}_iostat.log"
PIDSTAT_LOG="${OUT_DIR}/${TAG}_pidstat.log"
BLKTRACE_PREFIX="${OUT_DIR}/${TAG}_blk"
BLKTRACE_TXT="${OUT_DIR}/${TAG}_blktrace.txt"

cleanup() {
  stty sane >/dev/null 2>&1 || true
  if [ -n "${PIDSTAT_PID:-}" ]; then
    kill "${PIDSTAT_PID}" >/dev/null 2>&1 || true
  fi
  if [ -n "${IOSTAT_PID:-}" ]; then
    kill "${IOSTAT_PID}" >/dev/null 2>&1 || true
  fi
  if [ -n "${BLKTRACE_PID:-}" ]; then
    sudo kill "${BLKTRACE_PID}" >/dev/null 2>&1 || true
  fi
  if [ -n "${BLKTRACE_PREFIX:-}" ]; then
    sudo rm -f "${BLKTRACE_PREFIX}".* "${BLKTRACE_PREFIX}"* >/dev/null 2>&1 || true
  fi
}
trap cleanup EXIT

sudo rm -f "${BLKTRACE_PREFIX}".* "${BLKTRACE_PREFIX}"* >/dev/null 2>&1 || true

echo "Step 1: Preparing garbage data..."
if [ ! -f "$GARBAGE_FILE" ]; then
  echo "Creating $SIZE_GB GB REAL garbage file (this will take time)..."
  dd if=/dev/urandom of=$GARBAGE_FILE bs=1G count=$SIZE_GB oflag=direct status=none >>"${PREP_LOG}" 2>&1
fi

echo "Step 2: Flushing HW/RAID caches by reading garbage..."
dd if=$GARBAGE_FILE of=/dev/null bs=1G iflag=direct status=none >>"${PREP_LOG}" 2>&1

echo "Step 3: Flushing OS file system cache..."
sync
echo 3 | sudo tee /proc/sys/vm/drop_caches >/dev/null

echo "All Caches Flushed. Starting Benchmark..."

case "${DATASET}" in
  sift1m)
    INDEX_PREFIX="./index/disk_index_sift1m_R32_L50_A1.2_QD8_4KB"
    GT_FILE="./dataset/sift1b_1m_gt100.bin"
    ;;
  sift10m)
    INDEX_PREFIX="./index/disk_index_sift10m_R32_L50_A1.2_QD8_4KB"
    GT_FILE="./dataset/sift1b_10m_gt100.bin"
    ;;
  *)
    echo "Unknown dataset: ${DATASET}" >&2
    exit 1
    ;;
esac

QUERY_FILE="./dataset/sift1b_query_float.bin"
RESULT_PREFIX="${OUT_DIR}/disk_index_${DATASET}_R32_L50_A1.2_QD8_4KB"

sudo blktrace -d ${DEV} -o ${BLKTRACE_PREFIX} &
BLKTRACE_PID=$!

iostat -dxm 1 ${DEV} > "${IOSTAT_LOG}" &
IOSTAT_PID=$!

./build/apps/search_disk_index \
  --data_type float \
  --dist_fn l2 \
  --index_path_prefix "${INDEX_PREFIX}" \
  --query_file "${QUERY_FILE}" \
  --gt_file "${GT_FILE}" \
  -K 10 \
  -L 100 \
  --result_path "${RESULT_PREFIX}" &
SEARCH_PID=$!

pidstat -u -d -p ${SEARCH_PID} 1 > "${PIDSTAT_LOG}" &
PIDSTAT_PID=$!

wait ${SEARCH_PID}

kill ${PIDSTAT_PID} ${IOSTAT_PID} >/dev/null 2>&1 || true
sudo kill ${BLKTRACE_PID} >/dev/null 2>&1 || true

sudo blkparse -i ${BLKTRACE_PREFIX} -o "${BLKTRACE_TXT}"
sudo rm -f ${BLKTRACE_PREFIX}.*

echo "DONE: ${TAG}"
echo "outputs: ${OUT_DIR}"
