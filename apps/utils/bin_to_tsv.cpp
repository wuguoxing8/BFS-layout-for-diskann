// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT license.

#include <iostream>
#include <fstream>
#include <vector>
#include <string>
#include <cstring>
#include <algorithm> // for std::min
#include "utils.h"   // 假设你有这个头文件，如果没有可以把 ROUND_UP 宏定义补上

// 如果没有 utils.h，可以取消下面这行的注释
// #define ROUND_UP(X, Y) ((((X) + ((Y) - 1)) / (Y)) * (Y))

template <class T>
void block_convert(std::ofstream &writer, std::ifstream &reader, T *read_buf, size_t npts, size_t ndims)
{
    // [修正] 原代码这里写死成 sizeof(float) 是有问题的
    // 改为 sizeof(T) 以适配 uint32, int8 等不同类型
    reader.read((char *)read_buf, npts * ndims * sizeof(T));

    for (size_t i = 0; i < npts; i++)
    {
        for (size_t d = 0; d < ndims; d++)
        {
            // 对于 int8/uint8，需要强转为 int 否则会被当成字符输出
            if constexpr (std::is_same_v<T, int8_t> || std::is_same_v<T, uint8_t>) {
                writer << (int)read_buf[d + i * ndims];
            } else {
                writer << read_buf[d + i * ndims];
            }

            if (d < ndims - 1)
                writer << "\t";
            else
                writer << "\n";
        }
    }
}

int main(int argc, char **argv)
{
    if (argc != 4)
    {
        std::cout << argv[0] << " <float/int8/uint8/uint32> input_bin output_tsv" << std::endl;
        exit(-1);
    }
    
    std::string type_string(argv[1]);
    
    // [新增] 检查支持 uint32
    if ((type_string != std::string("float")) && (type_string != std::string("int8")) &&
        (type_string != std::string("uint8")) && (type_string != std::string("uint32")))
    {
        std::cerr << "Error: type not supported. Use float/int8/uint8/uint32" << std::endl;
        exit(-1);
    }

    std::ifstream reader(argv[2], std::ios::binary);
    if (!reader.is_open()) {
        std::cerr << "Error: Could not open input file " << argv[2] << std::endl;
        exit(-1);
    }

    uint32_t npts_u32;
    uint32_t ndims_u32;
    reader.read((char *)&npts_u32, sizeof(uint32_t));
    reader.read((char *)&ndims_u32, sizeof(uint32_t));
    
    size_t npts = npts_u32;
    size_t ndims = ndims_u32;
    std::cout << "Dataset: #pts = " << npts << ", # dims = " << ndims << std::endl;

    size_t blk_size = 131072;
    // 使用 long long 防止溢出，虽然这里通常没事
    size_t nblks = (npts + blk_size - 1) / blk_size; 

    std::ofstream writer(argv[3]);
    if (!writer.is_open()) {
        std::cerr << "Error: Could not open output file " << argv[3] << std::endl;
        exit(-1);
    }

    // 分配缓冲区，按照最大可能的单元素大小 (float/uint32 都是 4 字节)
    char *read_buf = new char[blk_size * ndims * 4];
    
    for (size_t i = 0; i < nblks; i++)
    {
        size_t cblk_size = std::min(npts - i * blk_size, blk_size);
        
        if (type_string == std::string("float"))
            block_convert<float>(writer, reader, (float *)read_buf, cblk_size, ndims);
        else if (type_string == std::string("int8"))
            block_convert<int8_t>(writer, reader, (int8_t *)read_buf, cblk_size, ndims);
        else if (type_string == std::string("uint8"))
            block_convert<uint8_t>(writer, reader, (uint8_t *)read_buf, cblk_size, ndims);
        // [新增] uint32 处理分支
        else if (type_string == std::string("uint32"))
            block_convert<uint32_t>(writer, reader, (uint32_t *)read_buf, cblk_size, ndims);
            
        std::cout << "Block #" << i << " written" << std::endl;
    }

    delete[] read_buf;

    writer.close();
    reader.close();
    
    return 0;
}