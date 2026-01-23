sudo blktrace -d /dev/sda -o - | sudo blkparse -i - > blktrace_output.txt
