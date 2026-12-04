// Command gofsync writes small blocks and calls fsync after each block.
// Go calls the system call directly, so an LD_PRELOAD library cannot
// catch it. A seccomp filter can.
//
// Usage:
//
//	gofsync probe          print the result of fsync and fdatasync on fd 999
//	gofsync work <n> <dir> write <n> blocks of 4 KiB with fsync, print ms
package main

import (
	"fmt"
	"os"
	"path/filepath"
	"strconv"
	"syscall"
	"time"
)

func main() {
	if len(os.Args) < 2 {
		fmt.Fprintln(os.Stderr, "usage: gofsync probe | work <n> <dir>")
		os.Exit(2)
	}
	switch os.Args[1] {
	case "probe":
		// fd 999 is not open. The kernel gives EBADF. A nosync filter gives 0.
		e1 := syscall.Fsync(999)
		e2 := syscall.Fdatasync(999)
		fmt.Printf("fsync_badfd=%v fdatasync_badfd=%v\n", e1, e2)
	case "work":
		n, err := strconv.Atoi(os.Args[2])
		if err != nil {
			fmt.Fprintln(os.Stderr, err)
			os.Exit(2)
		}
		path := filepath.Join(os.Args[3], "gofsync.dat")
		f, err := os.OpenFile(path, os.O_CREATE|os.O_WRONLY|os.O_TRUNC, 0o644)
		if err != nil {
			fmt.Fprintln(os.Stderr, err)
			os.Exit(1)
		}
		buf := make([]byte, 4096)
		start := time.Now()
		for i := 0; i < n; i++ {
			if _, err := f.Write(buf); err != nil {
				fmt.Fprintln(os.Stderr, err)
				os.Exit(1)
			}
			if err := f.Sync(); err != nil {
				fmt.Fprintln(os.Stderr, "fsync:", err)
				os.Exit(1)
			}
		}
		fmt.Printf("ms=%d\n", time.Since(start).Milliseconds())
		f.Close()
		os.Remove(path)
	default:
		os.Exit(2)
	}
}
