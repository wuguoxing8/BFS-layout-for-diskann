#!/usr/bin/env python3
import argparse
import os
import random
import struct
import sys

SECTOR_LEN = 16384


def read_u32(f):
    data = f.read(4)
    if len(data) != 4:
        raise EOFError("Failed to read u32")
    return struct.unpack("<I", data)[0]


def read_u64(f):
    data = f.read(8)
    if len(data) != 8:
        raise EOFError("Failed to read u64")
    return struct.unpack("<Q", data)[0]


def read_base_metadata(path):
    with open(path, "rb") as f:
        npts = read_u32(f)
        ndims = read_u32(f)
    return npts, ndims


def read_disk_metadata(path):
    with open(path, "rb") as f:
        nr = read_u32(f)
        nc = read_u32(f)
        if nc != 1 or nr < 5:
            raise ValueError("Invalid disk index metadata header")
        meta = [read_u64(f) for _ in range(nr)]
    return meta


def get_node_sector(node_id, nnodes_per_sector, sectors_per_node):
    if nnodes_per_sector > 0:
        return 1 + (node_id // nnodes_per_sector)
    return 1 + (node_id * sectors_per_node)


def get_node_offset(node_id, nnodes_per_sector, max_node_len):
    if nnodes_per_sector == 0:
        return 0
    return (node_id % nnodes_per_sector) * max_node_len


def compare_float_vectors(a_bytes, b_bytes, ndims, eps):
    fmt = "<" + ("f" * ndims)
    a_vals = struct.unpack(fmt, a_bytes)
    b_vals = struct.unpack(fmt, b_bytes)
    for av, bv in zip(a_vals, b_vals):
        if abs(av - bv) > eps:
            return False
    return True


def check_layout(base_file, index_prefix, data_type, num_samples, seed, eps):
    disk_index = index_prefix + "_disk.index"
    if not os.path.exists(disk_index):
        raise FileNotFoundError(disk_index)

    base_npts, base_ndims = read_base_metadata(base_file)
    meta = read_disk_metadata(disk_index)

    disk_npts = meta[0]
    disk_ndims = meta[1]
    max_node_len = meta[3]
    nnodes_per_sector = meta[4]

    if disk_npts != base_npts or disk_ndims != base_ndims:
        raise ValueError("Base file metadata does not match disk index metadata")

    if data_type == "float":
        elem_size = 4
        read_vec = lambda b: compare_float_vectors(b[0], b[1], base_ndims, eps)
    elif data_type == "int8":
        elem_size = 1
        read_vec = lambda b: b[0] == b[1]
    elif data_type == "uint8":
        elem_size = 1
        read_vec = lambda b: b[0] == b[1]
    else:
        raise ValueError("Unsupported data_type: " + data_type)

    disk_bytes = disk_ndims * elem_size
    width_u32 = ((max_node_len - disk_bytes) // 4) - 2
    sectors_per_node = 1 if nnodes_per_sector > 0 else (max_node_len + SECTOR_LEN - 1) // SECTOR_LEN

    rng = random.Random(seed)
    num_samples = max(1, min(num_samples, disk_npts))
    samples = set()
    while len(samples) < num_samples:
        samples.add(rng.randrange(disk_npts))

    mismatches = 0
    checked = 0

    with open(disk_index, "rb") as index_f, open(base_file, "rb") as base_f:
        for new_id in samples:
            sector_id = get_node_sector(new_id, nnodes_per_sector, sectors_per_node)
            read_offset = sector_id * SECTOR_LEN
            read_len = sectors_per_node * SECTOR_LEN
            index_f.seek(read_offset, os.SEEK_SET)
            sector_buf = index_f.read(read_len)
            if len(sector_buf) != read_len:
                raise IOError("Failed to read disk index data for new_id=%d" % new_id)

            node_offset = get_node_offset(new_id, nnodes_per_sector, max_node_len)
            node_buf = sector_buf[node_offset:node_offset + max_node_len]
            node_coords = node_buf[:disk_bytes]
            nhood_ofs = disk_bytes
            old_id_ofs = nhood_ofs + 4 + (width_u32 * 4)
            old_id = struct.unpack("<I", node_buf[old_id_ofs:old_id_ofs + 4])[0]
            if old_id >= base_npts:
                raise ValueError("old_id out of range: %d for new_id=%d" % (old_id, new_id))

            base_offset = 8 + old_id * disk_bytes
            base_f.seek(base_offset, os.SEEK_SET)
            base_vec = base_f.read(disk_bytes)
            if len(base_vec) != disk_bytes:
                raise IOError("Failed to read base vector for old_id=%d" % old_id)

            if data_type == "float":
                ok = compare_float_vectors(node_coords, base_vec, base_ndims, eps)
            else:
                ok = (node_coords == base_vec)

            if not ok:
                mismatches += 1
                if mismatches <= 5:
                    print("Mismatch: new_id=%d old_id=%d" % (new_id, old_id))
            checked += 1

    print("Checked %d nodes, mismatches: %d" % (checked, mismatches))
    return 0 if mismatches == 0 else 1


def main():
    parser = argparse.ArgumentParser(description="Check disk.index vectors against base file.")
    parser.add_argument("--base_file", required=True)
    parser.add_argument("--index_path_prefix", required=True)
    parser.add_argument("--data_type", required=True, choices=["float", "int8", "uint8"])
    parser.add_argument("--num_samples", type=int, default=100)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--eps", type=float, default=1e-6)
    args = parser.parse_args()

    return check_layout(args.base_file, args.index_path_prefix, args.data_type, args.num_samples, args.seed, args.eps)


if __name__ == "__main__":
    sys.exit(main())
